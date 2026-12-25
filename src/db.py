"""SQLite data layer for Smart Tracker. All data stays on the local machine."""
import calendar
import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

DEFAULT_SETTINGS = {
    "widget_range": "0",  # 0 = week, 1 = month
    "currency": "$",
    "opacity": "95",
    "widget_locked": "0",
    "widget_collapsed": "0",
    "widget_visible": "1",
    "widget_x": "",
    "widget_y": "",
    "autostart": "0",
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
CREATE TABLE IF NOT EXISTS recurring (
    id INTEGER PRIMARY KEY, amount REAL NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '', method TEXT NOT NULL DEFAULT '',
    day INTEGER NOT NULL, last_added TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
    list_name TEXT NOT NULL DEFAULT 'Personal', priority INTEGER NOT NULL DEFAULT 1,
    due TEXT, repeat TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT, reminded INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS shortcuts (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, target TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT 'General', pinned INTEGER NOT NULL DEFAULT 0);
"""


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
        self.con.execute("PRAGMA foreign_keys=ON")
        self._init()

    def _init(self):
        self.con.executescript(SCHEMA)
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
            sql += " AND (e.note LIKE ? OR e.method LIKE ? OR c.name LIKE ?)"
            args += [f"%{text}%"] * 3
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
    def add_task(self, title, notes="", list_name="Personal", priority=1, due=None, repeat=""):
        return self.x("INSERT INTO tasks(title,notes,list_name,priority,due,repeat) VALUES(?,?,?,?,?,?)",
                      (title, notes, list_name, priority, due, repeat))

    def update_task(self, tid, title, notes, list_name, priority, due, repeat):
        self.x("UPDATE tasks SET title=?,notes=?,list_name=?,priority=?,due=?,repeat=?,reminded=0 WHERE id=?",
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
        if not t:
            return
        self.x("UPDATE tasks SET done=?, completed_at=? WHERE id=?",
               (1 if done else 0, datetime.now().isoformat(timespec="seconds") if done else None, tid))
        if done and t["repeat"]:
            base = datetime.fromisoformat(t["due"]) if t["due"] else datetime.combine(date.today(), datetime.min.time())
            step = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}.get(t["repeat"])
            nxt = base + step if step else datetime.combine(add_months(base.date(), 1), base.time())
            due = nxt.strftime("%Y-%m-%d %H:%M") if t["due"] and len(t["due"]) > 10 else nxt.strftime("%Y-%m-%d")
            self.add_task(t["title"], t["notes"], t["list_name"], t["priority"], due, t["repeat"])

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
            sql += " AND (name LIKE ? OR target LIKE ?)"; args += [f"%{text}%"] * 2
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
        dest = sqlite3.connect(path)
        try:
            self.con.backup(dest)
        finally:
            dest.close()

    def restore(self, path):
        src = sqlite3.connect(path)
        try:
            if not src.execute("SELECT name FROM sqlite_master WHERE name='expenses'").fetchone():
                raise ValueError("This file is not a Smart Tracker backup.")
            src.backup(self.con)
        finally:
            src.close()
        self._init()
