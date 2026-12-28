"""Self-test for backups, quick add, hotkey, Pomodoro times and updates. Usage: python tools/features_test.py <dir>"""
import json
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from testkit import app, errors, fresh, out, wait

from PySide6.QtGui import QKeySequence

import backups
import hotkey
import main as app_main
import page_settings
import quickadd
import transitions
import updates
import version
from db import DB
from timers import Pomodoro, countdown_text, shared

transitions.ENABLED = False

# quick add; "now" is Wednesday 10 June 2026, 14:00
now = datetime(2026, 6, 10, 14, 0)
d = fresh()
d.set("currency", "₹")
names = {c["id"]: c["name"] for c in d.categories()}
for line, want in {
    "call mom tomorrow 5pm": ("call mom", "2026-06-11 17:00", ""),
    "Call mom at 5:30 pm": ("Call mom", "2026-06-10 17:30", ""),
    "standup 9am": ("standup", "2026-06-11 09:00", ""),  # 9:00 has passed today
    "10:30 standup friday": ("standup", "2026-06-12 10:30", ""),
    "gym next wednesday": ("gym", "2026-06-17", ""),
    "dentist on mon": ("dentist", "2026-06-15", ""),
    "buy sun cream": ("buy sun cream", "2026-06-10", ""),
    "buy 3 eggs": ("buy 3 eggs", "2026-06-10", ""),
    "5 pm meeting": ("meeting", "2026-06-10 17:00", ""),
    "25 dec party": ("party", "2026-12-25", ""),
    "renew passport jan 5th": ("renew passport", "2027-01-05", ""),
    "submit form in 2 weeks": ("submit form", "2026-06-24", ""),
    "water plants every day 8am": ("water plants", "2026-06-11 08:00", "daily"),
    "team call every monday 10:00": ("team call", "2026-06-15 10:00", "weekly"),
    "pay rent every month": ("pay rent", "2026-06-10", "monthly"),
    "trip day after tomorrow": ("trip", "2026-06-12", ""),
    "tomorrow": ("tomorrow", "2026-06-10", ""),
    "leap 29 feb": ("leap", "2028-02-29", ""),
    "party 31 feb": ("party", "2026-06-10", ""),
    "may call back": ("may call back", "2026-06-10", ""),
    "read chapter 5.30": ("read chapter 5.30", "2026-06-10", ""),
}.items():
    got = quickadd.parse(d, line, now)
    assert got["kind"] == "task" and (got["title"], got["due"], got["repeat"]) == want, (line, got)
for line, want in {
    "120 lunch": (120, "lunch", "2026-06-10", "Food"), "₹1,250.50 shoes": (1250.5, "shoes", "2026-06-10", "Shopping"),
    "lunch ₹80": (80, "lunch", "2026-06-10", "Food"), "40 for bus yesterday": (40, "bus", "2026-06-09", "Transport"),
    "60": (60, "", "2026-06-10", "Other"), "99 thing 5 june": (99, "thing", "2026-06-05", "Other"),
}.items():
    got = quickadd.parse(d, line, now)
    assert got["kind"] == "expense" and (got["amount"], got["note"], got["day"], names[got["category"]]) == want, (line, got)
health = next(i for i, n in names.items() if n == "Health")
d.add_expense(10, health, "2026-06-01", "Lunch")
assert quickadd.parse(d, "50 lunch", now)["category"] == health, "does not learn from last time"
assert quickadd.parse(d, "   ") is None
for junk in ("0", "₹", "1,2,3", "...", "at", "every", "in 999 weeks x", "99999999999999 x", "(", "\\", "12:99", "0 pm"):
    quickadd.describe(d, quickadd.parse(d, junk))

# daily backups
d = fresh()
d.add_expense(5, None, "2026-01-01")
keep = d.path.parent / "backups" / "mine.db"
for i in range(10):
    assert backups.run(d, date(2026, 1, 1) + timedelta(days=i)) and not backups.run(d, date(2026, 1, 1) + timedelta(days=i))
    keep.touch()
assert [p.name for p in backups.saved(d)] == [f"auto-2026-01-{n:02d}.db" for n in range(10, 3, -1)] and keep.exists()
assert len(DB(backups.saved(d)[0]).expenses()) == 1 and not list(keep.parent.glob("*.part"))

# hotkey
for good in ("Ctrl+Alt+T", "Ctrl+Shift+9", "Alt+F8", "Ctrl+Alt+Shift+F12"):
    assert hotkey.parse(good), good
for bad in ("", "T", "Ctrl+C", "F5", "Ctrl+Alt+Del", "Meta+Ctrl+T", "Ctrl+Alt+T, Ctrl+Alt+Y", "zzz"):
    assert not hotkey.parse(bad), bad
d = fresh()
shell = app_main.Shell(app, d, app_main.TitleBars())
shell.window.show()
shell.window.nav.setCurrentRow(5)
hotkey.active = hotkey.Hotkey(lambda: None, "Ctrl+Alt+Shift+F11")
d.set("hotkey", "Ctrl+Alt+Shift+F11")
rival = hotkey.Hotkey(lambda: None, "Ctrl+Alt+Shift+F9")
rival.close()
rival.id = 0x6000
assert hotkey.active.ok and rival._register(rival.id, "Ctrl+Alt+Shift+F9")


def settings():
    app.processEvents()
    return shell.window.stack.widget(5)


page = settings()
for keys in ("Ctrl+Alt+Shift+F9", "Ctrl+C"):  # taken, then unsuitable
    page.hotkey.setKeySequence(QKeySequence(keys))
    page.on_hotkey()
    assert page.hotkey_note.isVisible() and hotkey.current(d) == "Ctrl+Alt+Shift+F11", keys
page.hotkey.setKeySequence(QKeySequence("Ctrl+Alt+Shift+F10"))
page.on_hotkey()
wait(200)
assert hotkey.current(d) == "Ctrl+Alt+Shift+F10" and settings() is not page
assert "Ctrl+Alt+Shift+F10" in settings().hotkey.keySequence().toString()
rival.close()

# Pomodoro times
clock = [0.0]
p = Pomodoro(lambda: clock[0])
p.set_times(50, 10)
assert countdown_text(p.remaining()) == "50:00"
p.toggle()
clock[0] = 60
p.set_times(20, 7)
assert countdown_text(p.remaining()) == "49:00", "a running phase changed length"
clock[0] = 50 * 60
p.tick()
assert p.on_break and countdown_text(p.remaining()) == "07:00"
p.reset()
assert countdown_text(p.remaining()) == "20:00"
settings().focus.setValue(45)
settings().rest.setValue(15)
assert shared().pomodoro.focus == 45 and d.get("break_minutes") == "15"
wait(100)
shell.window.grab().save(str(out / "settings.png"))
settings().scroller.verticalScrollBar().setValue(9999)
app.processEvents()
shell.window.grab().save(str(out / "settings_end.png"))

# quick add on the Overview page and the widget
shell.window.nav.setCurrentRow(0)
home = shell.window.stack.widget(0)
home.quick.setText("call mom tomorrow 5pm")
app.processEvents()
assert home.quick_hint.text() == "Task, tomorrow 17:00"
shell.window.grab().save(str(out / "home.png"))
home.quick_add()
assert d.tasks("all")[0]["title"] == "call mom" and home.quick.text() == ""
w = shell.widget
w.show()
w.task_in.setText("120 lunch")
app.processEvents()
assert w.task_count.text() == "$120.00, Food"
w.grab().save(str(out / "widget.png"))
w.add_task()
assert d.expenses()[0]["amount"] == 120 and "lunch" == d.expenses()[0]["note"] and w.task_count.text() != "$120.00, Food"

# updates: against a stand-in for GitHub on this PC
reply = {"tag_name": "v1.10.0"}


class Fake(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode() if reply else b"<html>")

    def log_message(self, *a):
        pass


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
assert updates.number("v1.10.0") > updates.number("1.9") and updates.number("beta") is None
version.REPO = ""
u = updates.Updates(d, f"http://127.0.0.1:{server.server_port}/")
seen = []
u.found.connect(seen.append)
assert not u.check(), "looked for updates with no repository set"
version.REPO = "example/smart-tracker"
gone = updates.Updates(d, "http://127.0.0.1:1/")
assert gone.check()
wait(2600)
assert d.get("update_day") == "", "offline counted as a look"
assert u.check() and not u.check(), "asked twice at once"
wait(700)
assert not u.check(), "more than one look a day"
assert seen == ["1.10.0"] and updates.available(d) == "1.10.0", seen
for reply in ({"tag_name": "v0.9.0"}, {"tag_name": "v1.10.0"}, {}, {"tag_name": None}, []):
    d.set("update_day", "")
    u.check()
    wait(150)
assert seen == ["1.10.0"], seen
d.set("update_day", "")
d.set("update_check", "0")
assert not u.check()
version.VERSION = "1.10.0"
assert updates.available(d) == "", "still offered after updating"
version.VERSION = "1.0.0"
shell.window.rebuild()
settings().scroller.verticalScrollBar().setValue(9999)
shell.window.nav.setCurrentRow(5)
wait(100)
settings().scroller.verticalScrollBar().setValue(9999)
app.processEvents()
shell.window.grab().save(str(out / "settings_update.png"))
server.shutdown()
hotkey.active.close()
assert not errors, errors
print("FEATURES OK")
