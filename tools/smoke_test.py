"""Smoke test: builds every page with a throwaway database and saves screenshots.
Usage: python tools/smoke_test.py <output_dir>   (set QT_QPA_PLATFORM=windows for real fonts)
"""
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

import theme  # noqa: E402
import transitions  # noqa: E402

transitions.ENABLED = False  # screenshots and checks should see the finished state
from db import DB  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setFont(theme.font(10))
app.setStyleSheet(theme.stylesheet())
print("fonts:", theme.family(), "/", theme.family(True))

from main_window import MainWindow  # noqa: E402
from widget import FloatingWidget  # noqa: E402

db = DB(Path(tempfile.mkdtemp()) / "test.db")
cats = {c["name"]: c["id"] for c in db.categories()}
today = date.today()
data = [("Food", 12.5, "Lunch"), ("Transport", 40, "Metro card"), ("Rent", 900, "Rent"), ("Food", 23.4, "Groceries"),
        ("Bills", 60, "Internet"), ("Shopping", 80, "Shoes"), ("Food", 18, "Dinner"), ("Health", 32, "Pharmacy"),
        ("Entertainment", 15, "Cinema"), ("Food", 9.5, "Coffee and snacks")]
for i, (cat, amt, note) in enumerate(data):
    db.add_expense(amt, cats[cat], (today - timedelta(days=i)).isoformat(), note, "Card")
db.add_expense(250, cats["Food"], (today.replace(day=1) - timedelta(days=3)).isoformat(), "Last month", "Card")
db.update_category(cats["Food"], "Food", "#f59e0b", 60)
db.update_category(cats["Transport"], "Transport", "#3b82f6", 120)
db.add_task("Pay electricity bill", due=today.isoformat(), priority=2)
db.add_task("Call the bank about the card", due=(today - timedelta(days=1)).isoformat())
db.add_task("Plan the weekend trip", due=(today + timedelta(days=2)).isoformat() + " 18:00", repeat="weekly")
db.add_task("Submit the timesheet", due=today.isoformat() + " 17:30", list_name="Work")
db.add_task("Read two chapters")
db.add_shortcut("Documents", str(Path.home() / "Documents"), "General", 1)
db.add_shortcut("Python docs", "https://docs.python.org", "Work", 1)
db.add_shortcut("Desktop", str(Path.home() / "Desktop"), "Personal", 1)
db.add_shortcut("Notepad", r"C:\Windows\System32\notepad.exe", "Work", 0)

db.add_income(3000, today.replace(day=1).isoformat(), "Salary")

# logic checks
t = db.add_task("Repeating", due=today.isoformat(), repeat="daily")
db.set_done(t, True)
assert any(r["title"] == "Repeating" and r["due"] == (today + timedelta(days=1)).isoformat()
           for r in db.q("SELECT * FROM tasks WHERE done=0")), "repeat task not created"
db.add_recurring(10, cats["Bills"], "Streaming", "Card", 1,
                 (today.replace(day=1) - timedelta(days=70)).strftime("%Y-%m"))
assert db.apply_recurring() >= 2 and db.apply_recurring() == 0, "recurring logic"
db.backup(out / "backup.db")
db2 = DB(out / "restore_check.db")
db2.restore(out / "backup.db")
assert len(db2.expenses()) == len(db.expenses()), "restore mismatch"

w = MainWindow(db)
fw = FloatingWidget(db)
fw.show()
w.show()
for i, name in enumerate(["overview", "expenses", "tasks", "timers", "shortcuts", "settings", "appearance"]):
    w.nav.setCurrentRow(i)
    app.processEvents()
    w.grab().save(str(out / f"{name}.png"))
app.processEvents()
fw.grab().save(str(out / "widget_week.png"))
fw.range.setCurrentIndex(1)
fw.on_range(1)
app.processEvents()
fw.grab().save(str(out / "widget_month.png"))
fw.toggle_collapse()
app.processEvents()
fw.grab().save(str(out / "widget_collapsed.png"))

# responsive check: expenses at the minimum and default window sizes
w.nav.setCurrentRow(1)
for wd, ht in ((1000, 640), (1200, 780)):
    w.resize(wd, ht)
    app.processEvents()
    w.grab().save(str(out / f"expenses_{wd}.png"))
    page = w.stack.currentWidget()
    s, c = page.search.geometry(), page.catf.geometry()
    assert s.right() < c.left(), f"search and category filter overlap at {wd}px"

# shortcut dialog: website validation and normalisation
from page_shortcuts import ShortcutDialog  # noqa: E402
d = ShortcutDialog(db)
d.show()
d.target.setText("youtube.com")
app.processEvents()
d.grab().save(str(out / "shortcut_dialog.png"))
d._ok()
assert d.target.text() == "https://youtube.com" and d.result() == 1, "url not normalised"
d2 = ShortcutDialog(db)
d2.target.setText("not a site")
d2._ok()
assert d2.result() == 0 and d2.error.isVisibleTo(d2), "bad url accepted"
# regression checks
from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from common import parse_amount  # noqa: E402
from components import TaskRow  # noqa: E402


def fresh():
    return DB(Path(tempfile.mkdtemp()) / "t.db")


def open_titles(d):
    return [r["due"] for r in d.tasks("all")]


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


errors = []
sys.excepthook = lambda t, v, tb: (errors.append(v), sys.__excepthook__(t, v, tb))
iso = today.isoformat()

# two quick ticks are both saved
d = fresh()
d.add_task("one", due=iso)
d.add_task("two", due=iso)
m = MainWindow(d)
m.show()
m.nav.setCurrentRow(2)
app.processEvents()
rows = m.stack.currentWidget().list.findChildren(TaskRow)
rows[0].check.click()
wait(100)
rows[1].check.click()
wait(900)
assert len(d.tasks("completed")) == 2 and not errors, f"quick ticks lost: {errors}"

# tick, untick, tick leaves one next copy
d = fresh()
t = d.add_task("gym", due=iso, repeat="daily")
d.set_done(t, True)
d.set_done(t, False)
assert open_titles(d) == [iso], "untick did not take back the next copy"
d.set_done(t, True)
d.set_done(t, True)
assert len(d.tasks("all")) == 1, "duplicate repeat"

# monthly tasks keep their day of the month
d = fresh()
t = d.add_task("rent", due="2099-01-31", repeat="monthly")
seen = []
for _ in range(3):
    d.set_done(t, True)
    t, due = d.tasks("all")[0]["id"], d.tasks("all")[0]["due"]
    seen.append(due)
assert seen == ["2099-02-28", "2099-03-31", "2099-04-30"], seen

# a late repeat never comes back already overdue
d = fresh()
t = d.add_task("water", due=(today - timedelta(days=5)).isoformat(), repeat="daily")
d.set_done(t, True)
assert open_titles(d) == [iso], "late repeat still overdue"

# amounts
for text, want in (("12,50", 12.5), ("1,250", 1250), ("1,00,000", 100000), ("$ 9.99", 9.99), (".5", 0.5),
                   ("inf", None), ("nan", None), ("-4", None), ("0", None), ("1,2,3", None), ("abc", None)):
    assert parse_amount(text, "$") == want, f"amount {text!r} -> {parse_amount(text, '$')}"

# default category is "Other", then whatever was used last
d = fresh()
ids = {c["name"]: c["id"] for c in d.categories()}
f = FloatingWidget(d)
assert f.cat.currentText() == "Other"
f.cat.setCurrentIndex(f.cat.findData(ids["Food"]))
f.amount.setText("12,50")
f.add_expense()
assert d.expenses()[0]["amount"] == 12.5 and FloatingWidget(d).cat.currentText() == "Food"

# Delete key on a selected expense
m = MainWindow(d)
m.show()
m.activateWindow()
m.nav.setCurrentRow(1)
app.processEvents()
page = m.stack.currentWidget()
asked = []
ask = QMessageBox.question
QMessageBox.question = staticmethod(lambda *a, **k: (asked.append(1), QMessageBox.Yes)[1])
pos = page.table.visualItemRect(page.table.item(0, 2)).center()
QTest.mouseClick(page.table.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
QTest.keyClick(app.focusWidget() or m, Qt.Key_Delete)
QMessageBox.question = ask
assert asked and not d.expenses(), "Delete key did nothing"

# restore keeps a safety copy, refreshes Settings, and leaves the startup choice alone
old_backup = out / "old_backup.db"
src = fresh()
src.set("currency", "Rs")
src.set("autostart", 1)
src.backup(old_backup)
d = fresh()
d.add_expense(7, None, iso)
restored_window = MainWindow(d)
settings = restored_window.stack.widget(5)
safety = settings.restore_from(str(old_backup))
assert settings.currency.text() == "Rs" and not settings.autostart.isChecked() and d.get("autostart") == "0"
assert len(DB(safety).expenses()) == 1, "no safety copy"

# a database from the first version gains the new columns
import sqlite3  # noqa: E402

old_path = Path(tempfile.mkdtemp()) / "v1.db"
con = sqlite3.connect(old_path)
con.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', "
            "list_name TEXT NOT NULL DEFAULT 'Personal', priority INTEGER NOT NULL DEFAULT 1, due TEXT, "
            "repeat TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0, completed_at TEXT, "
            "reminded INTEGER NOT NULL DEFAULT 0)")
con.execute("INSERT INTO tasks(title,due,repeat) VALUES('old',?,'weekly')", (iso,))
con.commit()
con.close()
d = DB(old_path)
d.set_done(1, True)
assert open_titles(d) == [(today + timedelta(days=7)).isoformat()], "old database upgrade"
assert not errors, errors

# stopwatch and Pomodoro, driven by a fake clock
from timers import Pomodoro, Stopwatch, countdown_text, stopwatch_text  # noqa: E402

now = [0.0]
sw = Stopwatch(lambda: now[0])
sw.start()
now[0] = 61.5
sw.pause()
now[0] = 500
assert stopwatch_text(sw.elapsed()) == "01:01.5", "stopwatch pause"
sw.start()
now[0] = 501
assert sw.elapsed() == 62.5, "stopwatch resume"
sw.reset()
assert sw.elapsed() == 0 and not sw.running

po = Pomodoro(lambda: now[0])
notes = []
po.phase_ended.connect(lambda title, _: notes.append(title))
assert countdown_text(po.remaining()) == "25:00"
po.toggle()
now[0] += 25 * 60
po.tick()
assert po.on_break and po.running and po.done_count == 1 and countdown_text(po.remaining()) == "05:00"
now[0] += 5 * 60
po.tick()
assert not po.on_break and not po.running and notes == ["Focus session done", "Break over"]
po.skip()
assert po.on_break and not po.running and po.done_count == 1
po.reset()
assert not po.on_break and countdown_text(po.remaining()) == "25:00"

# the Timers page and the widget show the same clocks
td = fresh()
tw, tf = MainWindow(td), FloatingWidget(td)
tw.nav.setCurrentRow(3)
tw.show()
tf.show()
page = tw.stack.currentWidget()


def choose(key):
    tf.panel.setCurrentIndex(tf.panel.findData(key))
    tf.on_panel(0)
    app.processEvents()
    tf.grab().save(str(out / f"widget_{key}.png"))
    assert [k for k, v in tf.sections.items() if v.isVisible()] == [key]
    assert tf.range.isVisible() == (key == "amount")


choose("amount")
choose("pomodoro")
tf.sections["pomodoro"].start.click()
page.stopwatch.start.click()
wait(1300)
assert page.pomodoro.value.text() == tf.sections["pomodoro"].value.text() < "25:00", "Pomodoro not shared"
assert page.stopwatch.value.text() == tf.sections["stopwatch"].value.text() >= "00:01.0", "stopwatch not shared"
assert page.pomodoro.start.text() == "Pause"
tw.grab().save(str(out / "timers_pomodoro.png"))
page.pick.set_index(1, emit=True)
app.processEvents()
tw.grab().save(str(out / "timers_stopwatch.png"))
choose("stopwatch")
again = FloatingWidget(td)
assert again.panel.currentData() == "stopwatch", "widget choice not remembered"
assert not errors, errors

# income and what remains
from income import IncomeListDialog  # noqa: E402

d = fresh()
d.add_income(1000, iso, "Salary")
d.add_expense(250, None, iso)
m = MainWindow(d)
m.nav.setCurrentRow(1)
m.show()
pg = m.stack.currentWidget()
assert pg.total.text() == "$750.00" and pg.inc_value.text() == "$1,000.00" and pg.spent_value.text() == "$250.00"
pg.period.set_index(0, emit=True)
app.processEvents()
assert pg.total.text() == "$750.00" and pg.period_label.text() == "This week"
m.grab().save(str(out / "expenses_week.png"))
lst = IncomeListDialog(d, f"{iso[:7]}-01", f"{iso[:7]}-31", "month")
assert lst.table.rowCount() == 1
f = FloatingWidget(d)
assert f.balance.text() == "Income $1,000.00, left $750.00", f.balance.text()
pg.period.set_index(1, emit=True)

# transitions run and clean up after themselves
transitions.ENABLED = True
m.nav.setCurrentRow(2)
assert m.stack.findChildren(transitions.Fade), "no page fade"
for row in (3, 0, 1):
    m.nav.setCurrentRow(row)
wait(600)
assert not m.stack.findChildren(transitions.Fade), "fade left behind"
if not f.isVisible():
    f.toggle_visible()
wait(300)
f.toggle_visible()
wait(60)
f.toggle_visible()  # pressed again while fading out
wait(400)
assert f.isVisible() and d.get("widget_visible") == "1", "widget did not come back"
f.toggle_visible()
wait(400)
assert not f.isVisible() and d.get("widget_visible") == "0"
assert not errors, errors

print("SMOKE TEST OK ->", out)

# diagonal motion: both sides change together, the near corner stays put, a second press turns it round
f.toggle_visible()
wait(500)
assert f.isVisible() and not f.morph.running and f.windowOpacity() > .5
f.move(app.primaryScreen().availableGeometry().right() - f.width() - 7, 8)
start = f.geometry()
f.toggle_collapse()
small, big = f.morph.rects
assert small.width() < big.width() and small.height() < big.height(), "no diagonal change"
assert small.topRight() == big.topRight(), "corner moved"
for i, at in enumerate((0.75, 0.5, 0.25)):
    f.morph.anim.pause()
    f.morph.p = at
    f.morph.grab().save(str(out / f"morph_{i}.png"))
    w_now, h_now = f.morph.card().width(), f.morph.card().height()
    assert abs((w_now - small.width()) / (big.width() - small.width())
               - (h_now - small.height()) / (big.height() - small.height())) < .01, "not a straight diagonal"
f.toggle_collapse()  # turn round part-way
assert f.morph.p == 0.25 and not f.collapsed
wait(600)
assert not f.morph.running and not f.morph.isVisible() and f.geometry() == start and f.windowOpacity() > .5
f.toggle_collapse()
wait(600)
assert f.collapsed and f.geometry() == small
f.toggle_collapse()
wait(100)
f.toggle_visible()  # close in the middle of expanding
wait(100)
f.morph.grab().save(str(out / "morph_closing.png"))
wait(500)
assert not f.isVisible() and not f.morph.isVisible()
assert not errors, errors
print("MORPH OK")

# switching section glides to the new height, with the near corner held still
f.toggle_visible()
wait(500)
if f.collapsed:
    f.toggle_collapse()
    wait(600)


def pick(key):
    f.panel.setCurrentIndex(f.panel.findData(key))
    f.on_panel(0)


area = app.primaryScreen().availableGeometry()
for edge in ("top", "bottom"):
    pick("amount")
    wait(500)
    f.move(area.right() - f.width() - 7, 8 if edge == "top" else area.bottom() - f.height() - 7)
    tall = f.geometry()
    for key in ("stopwatch", "amount", "pomodoro", "amount"):
        was = f.geometry()
        pick(key)
        a, b = f.morph.rects
        assert f.morph.running and a == was and b == f.geometry(), "no height animation"
        assert (a.top() == b.top()) if edge == "top" else (a.bottom() == b.bottom()), "corner moved"
        f.morph.anim.pause()
        for i, at in enumerate((0.0, 0.5, 1.0)):
            f.morph.p = at
            f.morph.grab().save(str(out / f"panel_{edge}_{key}_{i}.png"))
        f.morph.p = 0.5
        mid = f.morph.card().height()
        assert abs(mid - (a.height() + b.height()) / 2) <= 1, "height not in between"
        f.morph.anim.resume()
        wait(500)
        assert not f.morph.running and not f.morph.isVisible() and f.windowOpacity() > .5
        assert f.geometry() == b, "settled at a different size from the one animated to"
    assert f.geometry() == tall, "did not return to the same place"
assert not errors, errors
print("PANEL OK")
