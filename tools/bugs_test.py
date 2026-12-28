"""Self-test for bugs that were found and fixed. Usage: python tools/bugs_test.py <output_dir>"""
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

from testkit import app, errors, fresh, iso, out, wait

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

import common
from datetime import date

import main as app_main
import page_expenses
import transitions
from db import DB
from main_window import MainWindow
from page_shortcuts import normalize_url
from page_todo import TaskDialog
from widget import FloatingWidget

transitions.ENABLED = False
said = []
for kind in ("warning", "information"):
    setattr(QMessageBox, kind, staticmethod(lambda *a, kind=kind, **k: said.append((kind, a[1]))))


def refused(action):
    try:
        action()
    except ValueError:
        return True
    return False


# backup and restore
d = fresh()
d.add_expense(5, None, iso, "100% _real_")
assert refused(lambda: d.backup(d.path)) and refused(lambda: d.restore(d.path)), "copy onto itself"
other = Path(tempfile.mkdtemp()) / "other.db"
con = sqlite3.connect(other)
con.execute("CREATE TABLE expenses(x)")
con.commit()
con.close()
junk = other.with_name("junk.db")
junk.write_bytes(b"garbage" * 500)
for f in (other, junk):
    assert refused(lambda f=f: d.restore(f)) and len(d.expenses()) == 1, f"{f.name} damaged the data"
w = MainWindow(d)
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(d.path), ""))
w.stack.widget(5).backup()
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out), ""))  # a folder can't be written as a file
w.stack.widget(1).export()
assert [k for k, _ in said] == ["warning", "warning"], said

# damaged data file: set aside, never deleted
bad = other.with_name("smart-tracker.db")
bad.write_bytes(b"garbage" * 500)
assert app_main.open_db(bad).expenses() == [] and len(list(bad.parent.glob("damaged-*.db"))) == 1
d.set("opacity", "abc")
d.set("widget_range", "9")
f = FloatingWidget(d)
MainWindow(d)

# text is shown and kept exactly as typed
tid = d.add_task("<b>Milk</b> & eggs", notes="<h1>x</h1>\n1 < 2", due=iso)
assert TaskDialog(d, d.task(tid)).values()[:2] == ("<b>Milk</b> & eggs", "<h1>x</h1>\n1 < 2")
assert len(d.expenses(text="100%")) == 1 and not d.expenses(text="5%") and len(d.expenses(text="_real_")) == 1

# addresses
assert normalize_url("localhost:3000") == "http://localhost:3000" and normalize_url("a.com") == "https://a.com"
assert common.is_url("steam://run/10") and common.is_url("ftp://a.b") and not common.is_url(r"C:\x") \
    and not common.is_url("C:/x")

# the Expenses page moves on when a new month starts, but not off a month you are looking at
page = w.stack.widget(1)


class NextMonth(date):
    @classmethod
    def today(cls):
        return cls(2031, 5, 1)


real, page_expenses.date = page_expenses.date, NextMonth
page.refresh()
assert page.month == "2031-05", page.month
page.shift(-3)
page.refresh()
assert page.month == "2031-02"
page_expenses.date = real

# Alt+F4 on the widget or panel hides it properly
from PySide6.QtCore import QCoreApplication  # noqa: E402


class AltF4(QCloseEvent):
    def spontaneous(self):
        return True


f.hide_requested.connect(f.toggle_visible)
f.toggle_visible()
f.set_shortcuts(True)
f.shortcuts.closeEvent(AltF4())
assert not f.shortcuts.is_open and d.get("widget_shortcuts") == "0"
f.closeEvent(AltF4())
assert not f.isVisible() and d.get("widget_visible") == "0"
QCoreApplication.processEvents()
# the mouse wheel must not change controls it passes over
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

import main as app_main
from main_window import MainWindow

guard = app_main.WheelGuard()
app.installEventFilter(guard)
d = fresh()
w = MainWindow(d)
w.resize(1000, 640)
w.show()


def wheel(target):  # through the window, as Windows sends it
    QTest.wheelEvent(w.windowHandle(), QPointF(target.mapTo(w, target.rect().center())), QPoint(0, -120))
    wait(50)


w.nav.setCurrentRow(5)
wait(400)
s = w.stack.widget(5)
for control in (s.focus, s.rest, s.opacity):
    was = control.value()
    s.scroller.verticalScrollBar().setValue(0)
    wheel(control)
    assert control.value() == was, control
    assert s.scroller.verticalScrollBar().value() > 0, "page did not scroll"

# "&" in a name, damaged position, refused startup change, recurring expenses after a restore
d.add_shortcut("R&D <b>", "https://example.com/?a=<b>", "General", 1)
d.set("widget_x", "abc")
from widget import FloatingWidget

FloatingWidget(d).dispose()
home = w.stack.widget(0)

# the widget's task list and pinned shortcuts keep their full height after a change
from common import bus

t = fresh()
f = FloatingWidget(t)
f.show()
wait(100)
for n in range(1, 4):
    t.add_task(f"Task {n}", due=date.today().isoformat())
    t.add_shortcut(f"Site {n}", "https://example.com", "General", 1)
    bus.data_changed.emit()
    now = f.size()
    wait(80)
    need = f.tasks.content_height()
    assert need >= 30 * n and f.tasks.height() == max(40, need), (n, f.tasks.height(), need)
    assert f.size() == now, "the widget changed size late"
f.grab().save(str(out / "widget_tasks.png"))
f.dispose()
home.refresh()
assert any(b.text() == "R&&D <b>" for b in home.findChildren(QPushButton))
import page_settings


def refuse(on):
    raise OSError("no")


real, page_settings.set_autostart = page_settings.set_autostart, refuse
warn, page_settings.QMessageBox.warning = page_settings.QMessageBox.warning, lambda *a: None
s.autostart.setChecked(True)
assert not s.autostart.isChecked() and d.get("autostart") == "0"
page_settings.set_autostart, page_settings.QMessageBox.warning = real, warn
from db import add_months

old = d.path.with_name("old.db")
d.add_recurring(50, None, "sub", "", 1, add_months(date.today(), -2).strftime("%Y-%m"))
d.backup(old)
s.restore_from(old)
assert len(d.expenses(text="sub")) == 2, "months since the backup are missing"
app.processEvents()

assert not errors, errors
print("BUGS OK")
