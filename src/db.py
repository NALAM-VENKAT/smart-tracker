"""SQLite data layer for Smart Tracker. All data stays on the local machine."""
import calendar
import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

DEFAULT_SETTINGS = {
    "widget_panel": "amount",  # amount, pomodoro or stopwatch
    "widget_range": "0",  # 0 = week, 1 = month
    "currency": "$",
    "opacity": "95",
    "widget_locked": "0",
    "widget_collapsed": "0",
    "widget_visible": "1",
    "widget_x": "",
    "widget_y": "",
    "autostart": "0",
    "last_category": "",
    "theme": "developer",
    "font": "",  # a family from a font pack; empty = the Windows font
    "sidebar_small": "0",  # 1 = icons only
    "hotkey": "Ctrl+Alt+T",
    "focus_minutes": "25",
    "break_minutes": "5",
    "update_check": "1",
    "site_logos": "1",
    "update_day": "",  # last day it looked
    "update_found": "",  # newest version seen
    "widget_layout": "",  # Smart shortcut settings, as JSON
    "widget_shortcuts": "0",  # shortcut panel beside the widget
    "shortcut_filter": "all",
}

DEFAULT_CATEGORIES = [
    ("Food", "#f59e0b"), ("Transport", "#3b82f6"), ("Rent", "#8b5cf6"),
    ("Bills", "#ef4444"), ("Shopping", "#ec4899"), ("Health", "#10b981"),
    ("Entertainment", "#06b6d4"), ("Other", "#94a3b8"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL DEFAULT '#94a3b8',
    budget REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY, amount REAL NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    date TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', method TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
CREATE TABLE IF NOT EXISTS income (
    id INTEGER PRIMARY KEY, amount REAL NOT NULL, date TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS recurring (
    id INTEGER PRIMARY KEY, amount REAL NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '', method TEXT NOT NULL DEFAULT '',
    day INTEGER NOT NULL, last_added TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
    list_name TEXT NOT NULL DEFAULT 'Personal', priority INTEGER NOT NULL DEFAULT 1,
    due TEXT, repeat TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT, reminded INTEGER NOT NULL DEFAULT 0,
    anchor_day INTEGER, next_id INTEGER);
CREATE TABLE IF NOT EXISTS shortcuts (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, target TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT 'General', pinned INTEGER NOT NULL DEFAULT 0);
"""


# what every backup has had since the first release
BACKUP_COLUMNS = {
    "settings": {"key", "value"},
    "categories": {"id", "name", "color", "budget"},
    "expenses": {"id", "amount", "category_id", "date", "note", "method"},
    "tasks": {"id", "title", "notes", "list_name", "priority", "due", "repeat", "done", "completed_at", "reminded"},
    "shortcuts": {"id", "name", "target", "group_name", "pinned"},
}


def like(text):
    """A search pattern where % and _ mean themselves."""
    for ch in "\\%_":
        text = text.replace(ch, "\\" + ch)
    return f"%{text}%"


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / "smart-tracker"
    p.mkdir(parents=True, exist_ok=True)
    return p


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


class DB:
    def __init__(self, path=None):
        self.path = Path(path) if path else data_dir() / "smart-tracker.db"
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        try:
            self.con.execute("PRAGMA foreign_keys=ON")
            self._init()
        except sqlite3.Error:
            self.con.close()  # so a damaged file can be moved out of the way
            raise

    def _init(self):
        self.con.executescript(SCHEMA)
        # columns added after the first release (also needed when restoring an old backup)
        have = {r["name"] for r in self.con.execute("PRAGMA table_info(tasks)")}
        for col in ("anchor_day", "next_id"):
            if col not in have:
                self.con.execute(f"ALTER TABLE tasks ADD COLUMN {col} INTEGER")
        if not self.con.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
            self.con.executemany("INSERT INTO categories(name,color) VALUES(?,?)", DEFAULT_CATEGORIES)
        self.con.commit()

    # -- helpers
    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur.lastrowid

    # -- settings
    def get(self, key):
        r = self.q("SELECT value FROM settings WHERE key=?", (key,))
        return r[0][0] if r else DEFAULT_SETTINGS.get(key, "")

    def number(self, key, low, high):
        """A whole-number setting, kept in range. A damaged value falls back to the default."""
        try:
            v = int(self.get(key))
        except ValueError:
            v = int(DEFAULT_SETTINGS[key])
        return max(low, min(high, v))

    def set(self, key, value):
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))

    # -- categories
    def categories(self):
        return self.q("SELECT * FROM categories ORDER BY name")

    def add_category(self, name, color, budget=0):
        return self.x("INSERT INTO categories(name,color,budget) VALUES(?,?,?)", (name, color, budget))

    def update_category(self, cid, name, color, budget):
        self.x("UPDATE categories SET name=?,color=?,budget=? WHERE id=?", (name, color, budget, cid))

    def delete_category(self, cid):
        self.x("DELETE FROM categories WHERE id=?", (cid,))

    def default_category(self):
        """The category used last time, else "Other", else the first one."""
        cats = self.categories()
        ids = [c["id"] for c in cats]
        last = self.get("last_category")
        if last.isdigit() and int(last) in ids:
            return int(last)
        other = [c["id"] for c in cats if c["name"] == "Other"]
        return (other or ids or [None])[0]

    # -- expenses
    def add_expense(self, amount, category_id, day, note="", method=""):
        return self.x("INSERT INTO expenses(amount,category_id,date,note,method) VALUES(?,?,?,?,?)",
                      (amount, category_id, day, note, method))

    def update_expense(self, eid, amount, category_id, day, note, method):
        self.x("UPDATE expenses SET amount=?,category_id=?,date=?,note=?,method=? WHERE id=?",
               (amount, category_id, day, note, method, eid))

    def delete_expense(self, eid):
        self.x("DELETE FROM expenses WHERE id=?", (eid,))

    def expenses(self, month=None, category_id=None, text=""):
        sql = ("SELECT e.*, c.name AS cat_name, c.color AS cat_color FROM expenses e "
               "LEFT JOIN categories c ON c.id=e.category_id WHERE 1=1")
        args = []
        if month:
            sql += " AND substr(e.date,1,7)=?"; args.append(month)
        if category_id:
            sql += " AND e.category_id=?"; args.append(category_id)
        if text:
            sql += " AND (e.note LIKE ? ESCAPE '\\' OR e.method LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')"
            args += [like(text)] * 3
        return self.q(sql + " ORDER BY e.date DESC, e.id DESC", args)

    def month_total(self, month):
        return self.q("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE substr(date,1,7)=?", (month,))[0][0]

    def spend_on(self, day):
        return self.q("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE date=?", (day,))[0][0]

    def spend_by_day(self, start, end):
        rows = self.q("SELECT date, SUM(amount) FROM expenses WHERE date BETWEEN ? AND ? GROUP BY date", (start, end))
        return {r[0]: r[1] for r in rows}

    def range_total(self, start, end):
        return self.q("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE date BETWEEN ? AND ?", (start, end))[0][0]

    def month_by_category(self, month):
        return self.q("SELECT c.id AS id, COALESCE(c.name,'Uncategorized') AS name, "
                      "COALESCE(c.color,'#94a3b8') AS color, c.budget AS budget, SUM(e.amount) AS total "
                      "FROM expenses e LEFT JOIN categories c ON c.id=e.category_id "
                      "WHERE substr(e.date,1,7)=? GROUP BY c.id ORDER BY total DESC", (month,))

    def month_by_day(self, month):
        rows = self.q("SELECT CAST(substr(date,9,2) AS INTEGER) AS d, SUM(amount) AS t FROM expenses "
                      "WHERE substr(date,1,7)=? GROUP BY d", (month,))
        return {r["d"]: r["t"] for r in rows}

    def by_category(self, start, end):
        return self.q("SELECT c.id AS id, COALESCE(c.name,'Uncategorized') AS name, "
                      "COALESCE(c.color,'#94a3b8') AS color, c.budget AS budget, SUM(e.amount) AS total "
                      "FROM expenses e LEFT JOIN categories c ON c.id=e.category_id "
                      "WHERE e.date BETWEEN ? AND ? GROUP BY c.id ORDER BY total DESC", (start, end))

    # -- income
    def add_income(self, amount, day, note=""):
        return self.x("INSERT INTO income(amount,date,note) VALUES(?,?,?)", (amount, day, note))

    def update_income(self, iid, amount, day, note):
        self.x("UPDATE income SET amount=?,date=?,note=? WHERE id=?", (amount, day, note, iid))

    def delete_income(self, iid):
        self.x("DELETE FROM income WHERE id=?", (iid,))

    def incomes(self, start, end):
        return self.q("SELECT * FROM income WHERE date BETWEEN ? AND ? ORDER BY date DESC, id DESC", (start, end))

    def income_total(self, start, end):
        return self.q("SELECT COALESCE(SUM(amount),0) FROM income WHERE date BETWEEN ? AND ?", (start, end))[0][0]

    # -- recurring expenses
    def add_recurring(self, amount, category_id, note, method, day, last_added):
        return self.x("INSERT INTO recurring(amount,category_id,note,method,day,last_added) VALUES(?,?,?,?,?,?)",
                      (amount, category_id, note, method, day, last_added))

    def recurring(self):
        return self.q("SELECT r.*, c.name AS cat_name FROM recurring r "
                      "LEFT JOIN categories c ON c.id=r.category_id ORDER BY r.id")

    def delete_recurring(self, rid):
        self.x("DELETE FROM recurring WHERE id=?", (rid,))

    def apply_recurring(self, today=None):
        """Create the expenses for every month that has passed since a recurring item was last applied."""
        today = today or date.today()
        added = 0
        for r in self.recurring():
            y, m = map(int, r["last_added"].split("-"))
            cur = date(y, m, 1)
            while True:
                cur = add_months(cur, 1)
                d = date(cur.year, cur.month, min(r["day"], calendar.monthrange(cur.year, cur.month)[1]))
                if d > today:
                    break
                self.add_expense(r["amount"], r["category_id"], d.isoformat(), r["note"], r["method"])
                self.x("UPDATE recurring SET last_added=? WHERE id=?", (cur.strftime("%Y-%m"), r["id"]))
                added += 1
        return added

    # -- tasks
    def add_task(self, title, notes="", list_name="Personal", priority=1, due=None, repeat="", anchor_day=None):
        anchor_day = anchor_day or (int(due[8:10]) if due else None)
        return self.x("INSERT INTO tasks(title,notes,list_name,priority,due,repeat,anchor_day) VALUES(?,?,?,?,?,?,?)",
                      (title, notes, list_name, priority, due, repeat, anchor_day))

    def update_task(self, tid, title, notes, list_name, priority, due, repeat):
        old = self.task(tid)
        if old and old["due"] != due:  # a new date gets a new reminder and a new monthly day
            self.x("UPDATE tasks SET reminded=0, anchor_day=? WHERE id=?", (int(due[8:10]) if due else None, tid))
        self.x("UPDATE tasks SET title=?,notes=?,list_name=?,priority=?,due=?,repeat=? WHERE id=?",
               (title, notes, list_name, priority, due, repeat, tid))

    def delete_task(self, tid):
        self.x("DELETE FROM tasks WHERE id=?", (tid,))

    def task(self, tid):
        r = self.q("SELECT * FROM tasks WHERE id=?", (tid,))
        return r[0] if r else None

    def tasks(self, view="today", list_name=None):
        today = date.today().isoformat()
        order = " ORDER BY (due IS NULL), due, priority DESC, id"
        where, args = {
            "today": ("done=0 AND due IS NOT NULL AND substr(due,1,10)<=?", [today]),
            "upcoming": ("done=0 AND due IS NOT NULL AND substr(due,1,10)>?", [today]),
            "all": ("done=0", []),
            "completed": ("done=1", []),
        }[view]
        if list_name:
            where += " AND list_name=?"; args.append(list_name)
        if view == "completed":
            order = " ORDER BY completed_at DESC"
        return self.q(f"SELECT * FROM tasks WHERE {where}{order}", args)

    def tasks_for_widget(self):
        """Open tasks that are due today/overdue, then undated ones."""
        today = date.today().isoformat()
        return self.q("SELECT * FROM tasks WHERE done=0 AND (due IS NULL OR substr(due,1,10)<=?) "
                      "ORDER BY (due IS NULL), due, priority DESC, id", (today,))

    def list_names(self):
        names = {r[0] for r in self.q("SELECT DISTINCT list_name FROM tasks")}
        return sorted(names | {"Personal", "Work"})

    def set_done(self, tid, done):
        t = self.task(tid)
        if not t or bool(t["done"]) == bool(done):
            return
        self.x("UPDATE tasks SET done=?, completed_at=? WHERE id=?",
               (1 if done else 0, datetime.now().isoformat(timespec="seconds") if done else None, tid))
        if t["repeat"]:
            if done:
                self._add_next(t)
            else:
                self._remove_next(t)

    def _next_due(self, t):
        """The first date after this one that is not already in the past."""
        today = date.today()
        base = datetime.fromisoformat(t["due"]) if t["due"] else datetime.combine(today, datetime.min.time())
        anchor = t["anchor_day"] or base.day
        day, n = base.date(), 0
        while True:
            n += 1
            if t["repeat"] == "monthly":
                m = add_months(base.date().replace(day=1), n)
                day = m.replace(day=min(anchor, calendar.monthrange(m.year, m.month)[1]))
            else:
                day = base.date() + timedelta(days=n * (7 if t["repeat"] == "weekly" else 1))
            if day >= today:
                break
        timed = t["due"] and len(t["due"]) > 10
        return f"{day.isoformat()} {base:%H:%M}" if timed else day.isoformat()

    def _add_next(self, t):
        due = self._next_due(t)
        linked = self.task(t["next_id"]) if t["next_id"] else None
        if linked and linked["title"] == t["title"] and linked["repeat"] == t["repeat"]:
            return
        same = self.q("SELECT id FROM tasks WHERE done=0 AND title=? AND list_name=? AND repeat=? AND due=?",
                      (t["title"], t["list_name"], t["repeat"], due))
        if same:
            return
        nid = self.add_task(t["title"], t["notes"], t["list_name"], t["priority"], due, t["repeat"],
                            t["anchor_day"] or (int(t["due"][8:10]) if t["due"] else None))
        self.x("UPDATE tasks SET next_id=? WHERE id=?", (nid, t["id"]))

    def _remove_next(self, t):
        """Unticking takes back the next copy, unless it has been changed or finished since."""
        n = self.task(t["next_id"]) if t["next_id"] else None
        keys = ("title", "notes", "list_name", "priority", "repeat")
        if n and not n["done"] and all(n[k] == t[k] for k in keys) and n["due"] == self._next_due(t):
            self.delete_task(n["id"])
            self.x("UPDATE tasks SET next_id=NULL WHERE id=?", (t["id"],))

    def due_reminders(self):
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        return self.q("SELECT * FROM tasks WHERE done=0 AND reminded=0 AND length(due)>10 AND due<=?", (now,))

    def mark_reminded(self, tid):
        self.x("UPDATE tasks SET reminded=1 WHERE id=?", (tid,))

    # -- shortcuts
    def shortcuts(self, group=None, text=""):
        sql, args = "SELECT * FROM shortcuts WHERE 1=1", []
        if group:
            sql += " AND group_name=?"; args.append(group)
        if text:
            sql += " AND (name LIKE ? ESCAPE '\\' OR target LIKE ? ESCAPE '\\')"; args += [like(text)] * 2
        return self.q(sql + " ORDER BY pinned DESC, name COLLATE NOCASE", args)

    def pinned_shortcuts(self):
        return self.q("SELECT * FROM shortcuts WHERE pinned=1 ORDER BY name COLLATE NOCASE")

    def shortcut_groups(self):
        return [r[0] for r in self.q("SELECT DISTINCT group_name FROM shortcuts ORDER BY group_name")]

    def add_shortcut(self, name, target, group="General", pinned=0):
        return self.x("INSERT INTO shortcuts(name,target,group_name,pinned) VALUES(?,?,?,?)",
                      (name, target, group, pinned))

    def update_shortcut(self, sid, name, target, group, pinned):
        self.x("UPDATE shortcuts SET name=?,target=?,group_name=?,pinned=? WHERE id=?",
               (name, target, group, pinned, sid))

    def delete_shortcut(self, sid):
        self.x("DELETE FROM shortcuts WHERE id=?", (sid,))

    # -- backup / restore
    def backup(self, path):
        if Path(path).resolve() == self.path.resolve():  # copying a database onto itself never finishes
            raise ValueError("That is the file Smart Tracker is using. Choose another name or folder.")
        dest = sqlite3.connect(path)
        try:
            self.con.backup(dest)
        finally:
            dest.close()

    def restore(self, path):
        """Replace everything with a backup, after checking that it really is one."""
        if Path(path).resolve() == self.path.resolve():
            raise ValueError("That is the file Smart Tracker is already using.")
        src = sqlite3.connect(path)
        try:
            try:
                sound = src.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                have = {t: {r[1] for r in src.execute(f"PRAGMA table_info({t})")} for t in BACKUP_COLUMNS}
            except sqlite3.DatabaseError:
                sound, have = False, {}
            if not sound or any(not cols <= have[t] for t, cols in BACKUP_COLUMNS.items()):
                raise ValueError("This file is not a Smart Tracker backup, or it is damaged. Nothing was changed.")
            src.backup(self.con)
        finally:
            src.close()
        self._init()
