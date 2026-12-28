"""Self-test for bugs that were found and fixed. Usage: python tools/bugs_test.py <output_dir>"""
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

from testkit import app, errors, fresh, iso, out

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

import common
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
assert not errors, errors
print("BUGS OK")
