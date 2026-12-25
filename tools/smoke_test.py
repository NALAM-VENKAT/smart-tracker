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
for i, name in enumerate(["overview", "expenses", "tasks", "shortcuts", "settings"]):
    w.nav.setCurrentRow(i)
    app.processEvents()
    w.grab().save(str(out / f"{name}.png"))
app.processEvents()
fw.grab().save(str(out / "widget_week.png"))
fw.range.set_index(1, emit=True)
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
print("SMOKE TEST OK ->", out)
