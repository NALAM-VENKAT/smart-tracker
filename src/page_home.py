import calendar
from datetime import date, timedelta

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

import icons
import quickadd
from common import bus, money, month_series, open_target, plain, shortcut_icon, toggle_task, week_series
from components import BarChart, Segmented, TaskList, clear_layout, label, rule
from page_expenses import month_add
from page_todo import edit_task, task_menu
from page_shortcuts import shortcut_menu
from theme import C


class Figure(QWidget):
    """A caption over a large number, with a quiet note underneath."""

    def __init__(self, caption):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.cap = label(caption, "caption")
        self.value = label("", "figure")
        self.note = label("", "caption")
        lay.addWidget(self.cap)
        lay.addWidget(self.value)
        lay.addWidget(self.note)


class HomePage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.title = label("", "pageTitle")

        self.quick = QLineEdit()
        self.quick.setPlaceholderText("Quick add: 120 lunch, or call mom tomorrow 5pm")
        self.quick.addAction(icons.icon("plus", C["faint"], 16), QLineEdit.LeadingPosition)
        self.quick.setMaximumWidth(460)
        self.quick.setMinimumWidth(380)
        self.quick.returnPressed.connect(self.quick_add)
        self.quick.textChanged.connect(self.show_hint)
        self.quick_hint = label("", "caption")
        qrow = QHBoxLayout()
        qrow.setSpacing(12)
        qrow.addWidget(self.quick, 1)
        qrow.addWidget(self.quick_hint, 1)

        self.f_today, self.f_week, self.f_month = Figure("Today"), Figure("This week"), Figure("This month")
        figs = QHBoxLayout()
        figs.setSpacing(56)
        for f in (self.f_today, self.f_week, self.f_month):
            figs.addWidget(f)
        figs.addStretch(1)

        # tasks column
        self.task_count = label("", "caption")
        th = QHBoxLayout()
        th.addWidget(label("Tasks for today", "section"))
        th.addStretch(1)
        th.addWidget(self.task_count)
        self.tasks = TaskList(empty_text="Nothing due today.")
        self.tasks.toggled.connect(self.on_toggle)
        self.tasks.open_requested.connect(lambda tid: edit_task(self, self.db, tid))
        self.tasks.menu_requested.connect(lambda tid, pos: task_menu(self, self.db, tid, pos))
        tcol = QVBoxLayout()
        tcol.setSpacing(10)
        tcol.addLayout(th)
        tcol.addWidget(self.tasks, 1)

        # spending column
        self.range = Segmented(["Week", "Month"])
        self.range.changed.connect(lambda _: self.refresh_chart())
        sh = QHBoxLayout()
        sh.addWidget(label("Spending", "section"))
        sh.addStretch(1)
        sh.addWidget(self.range)
        self.chart = BarChart(190)
        self.chart_note = label("", "caption")
        scol = QVBoxLayout()
        scol.setSpacing(10)
        scol.addLayout(sh)
        scol.addSpacing(6)
        scol.addWidget(self.chart)
        scol.addWidget(self.chart_note)
        scol.addStretch(1)

        cols = QHBoxLayout()
        cols.setSpacing(40)
        cols.addLayout(tcol, 1)
        cols.addLayout(scol, 1)

        # shortcuts
        self.sc_grid = QGridLayout()
        self.sc_grid.setHorizontalSpacing(8)
        self.sc_grid.setVerticalSpacing(8)

        page = QWidget()
        scroll = QScrollArea()  # scrolls when the window is short
        scroll.setWidget(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 26, 32, 24)
        lay.setSpacing(0)
        lay.addWidget(self.title)
        lay.addSpacing(14)
        lay.addLayout(qrow)
        lay.addSpacing(20)
        lay.addLayout(figs)
        lay.addSpacing(26)
        lay.addWidget(rule())
        lay.addSpacing(22)
        lay.addLayout(cols, 1)
        lay.addSpacing(18)
        lay.addWidget(rule())
        lay.addSpacing(16)
        lay.addWidget(label("Pinned shortcuts", "section"))
        lay.addSpacing(10)
        lay.addLayout(self.sc_grid)

        bus.data_changed.connect(self.refresh)
        bus.settings_changed.connect(self.refresh)
        self.refresh()

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def show_hint(self):
        self.quick_hint.setText(quickadd.describe(self.db, quickadd.parse(self.db, self.quick.text())))

    def quick_add(self):
        item = quickadd.parse(self.db, self.quick.text())
        if item:
            quickadd.save(self.db, item)
            self.quick.clear()
            bus.data_changed.emit()

    def on_toggle(self, tid, done):
        toggle_task(self.db, tid, done)

    def refresh(self):
        db = self.db
        today = date.today()
        self.title.setText(f"{today.strftime('%A')}, {today.day} {today.strftime('%B')}")

        self.f_today.value.setText(money(db, db.spend_on(today.isoformat())))
        self.f_today.note.setText("")
        wk_start = today - timedelta(days=today.weekday())
        wk = db.range_total(wk_start.isoformat(), today.isoformat())
        last_wk = db.range_total((wk_start - timedelta(days=7)).isoformat(), (today - timedelta(days=7)).isoformat())
        self.f_week.value.setText(money(db, wk))
        self.f_week.note.setText(self._compare(wk, last_wk, "this point last week"))
        month = today.strftime("%Y-%m")
        self.f_month.value.setText(money(db, db.month_total(month)))
        # compare like with like: up to the same day last month (all of it on the last day of this month)
        prev = month_add(month, -1)
        last_day = calendar.monthrange(today.year, today.month)[1]
        py, pm = map(int, prev.split("-"))
        prev_end = calendar.monthrange(py, pm)[1]
        if today.day < last_day:
            prev_end = min(today.day, prev_end)
        so_far = db.range_total(f"{month}-01", today.isoformat())
        before = db.range_total(f"{prev}-01", f"{prev}-{prev_end:02d}")
        self.f_month.note.setText(self._compare(so_far, before, "this point last month"))

        rows = db.tasks_for_widget()
        self.task_count.setText(f"{len(rows)} open" if rows else "")
        self.tasks.set_tasks(rows)

        self.refresh_chart()

        clear_layout(self.sc_grid)
        pins = db.pinned_shortcuts()
        for i, r in enumerate(pins[:10]):
            b = QPushButton(r["name"].replace("&", "&&"))
            b.setIcon(shortcut_icon(r))
            b.setIconSize(QSize(16, 16))
            b.setToolTip(plain(r["target"]))
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("text-align:left;padding:8px 12px")
            b.clicked.connect(lambda _=False, t=r["target"]: open_target(self, t))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(
                lambda pos, b=b, r=dict(r): shortcut_menu(self, self.db, r, b.mapToGlobal(pos)))
            self.sc_grid.addWidget(b, i // 5, i % 5)
        if not pins:
            self.sc_grid.addWidget(label("Right-click a shortcut on the Shortcuts page and choose Pin to show it here.",
                                         "muted"), 0, 0)

    def _compare(self, now, before, what):
        if before <= 0:
            return ""
        diff = now - before
        if abs(diff) < 0.005:
            return f"Same as {what}"
        return f"{money(self.db, abs(diff))} {'more' if diff > 0 else 'less'} than {what}"

    def refresh_chart(self):
        db = self.db
        if self.range.index == 0:
            vals, labs, tips, hi = week_series(db)
            note = f"Total this week {money(db, sum(vals))}, daily average {money(db, sum(vals[:hi + 1]) / (hi + 1))}"
        else:
            vals, labs, tips, hi = month_series(db)
            days = (hi + 1) if hi is not None else len(vals)
            note = f"Total this month {money(db, sum(vals))}, daily average {money(db, sum(vals[:days]) / days)}"
        self.chart.set_data(vals, labs, tips, hi, lambda v: money(db, v))
        self.chart_note.setText(note)
