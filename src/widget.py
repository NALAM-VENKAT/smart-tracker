"""The always-on-top floating widget: tasks, a week/month spending chart, quick expense and shortcuts."""
from datetime import date, timedelta

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

import icons
from common import bus, money, month_series, open_target, shortcut_icon, week_series
from components import BarChart, Segmented, TaskList, clear_layout, icon_button, label, rule
from theme import C, family

WIDTH = 340


class FloatingWidget(QWidget):
    open_app = Signal()
    hide_requested = Signal()

    def __init__(self, db):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.db = db
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName("floatRoot")
        self.setWindowTitle("Smart Tracker")
        self._drag = None
        self.collapsed = db.get("widget_collapsed") == "1"

        # header
        logo = QLabel()
        logo.setPixmap(icons.pixmap("logo", C["strong"], 16))
        self.title = label("Smart Tracker", "brand")
        self.summary = label("", "caption")
        b_col = icon_button("minimize", "Collapse", 26, 14)
        b_open = icon_button("expand", "Open Smart Tracker", 26, 14)
        b_hide = icon_button("close", "Hide (Ctrl+Alt+T brings it back)", 26, 14)
        b_col.clicked.connect(self.toggle_collapse)
        b_open.clicked.connect(self.open_app.emit)
        b_hide.clicked.connect(self.hide_requested.emit)
        self.b_col = b_col
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(logo)
        head.addWidget(self.title)
        head.addStretch(1)
        for b in (b_col, b_open, b_hide):
            head.addWidget(b)

        # tasks
        self.task_count = label("", "caption")
        th = QHBoxLayout()
        th.addWidget(label("Tasks", "section"))
        th.addStretch(1)
        th.addWidget(self.task_count)
        self.tasks = TaskList(compact=True, empty_text="Nothing due today.")
        self.tasks.toggled.connect(self.on_toggle)
        self.tasks.open_requested.connect(lambda _: self.open_app.emit())
        self.task_in = QLineEdit()
        self.task_in.setPlaceholderText("Add a task")
        self.task_in.addAction(icons.icon("plus", C["faint"], 14), QLineEdit.LeadingPosition)
        self.task_in.returnPressed.connect(self.add_task)

        # spending chart
        self.range = Segmented(["Week", "Month"], int(db.get("widget_range") or 0))
        self.range.changed.connect(self.on_range)
        sh = QHBoxLayout()
        sh.addWidget(label("Spending", "section"))
        sh.addStretch(1)
        sh.addWidget(self.range)
        self.spend_total = label("", "figureSm")
        self.spend_note = label("", "caption")
        figs = QHBoxLayout()
        figs.setSpacing(8)
        figs.addWidget(self.spend_total, 0, Qt.AlignBottom)
        figs.addWidget(self.spend_note, 0, Qt.AlignBottom)
        figs.addStretch(1)
        self.chart = BarChart(96)

        # quick expense
        self.amount = QLineEdit()
        self.amount.setPlaceholderText(db.get("currency") + " 0.00")
        self.amount.setFixedWidth(84)
        self.cat = QComboBox()
        self.cat.setFixedWidth(118)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note")
        add = QPushButton()
        add.setObjectName("primary")
        add.setIcon(icons.icon("plus", C["bg"], 14, C["bg"]))
        add.setIconSize(QSize(14, 14))
        add.setFixedSize(32, 32)
        add.setToolTip("Add expense for today")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(self.add_expense)
        self.amount.returnPressed.connect(self.add_expense)
        self.note.returnPressed.connect(self.add_expense)
        erow = QHBoxLayout()
        erow.setSpacing(6)
        for w in (self.amount, self.cat, self.note, add):
            erow.addWidget(w)

        self.sc_row = QHBoxLayout()
        self.sc_row.setSpacing(6)

        self.body = QWidget()
        self.body.setFixedWidth(WIDTH - 32)
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        bl.addLayout(th)
        bl.addWidget(self.tasks)
        bl.addWidget(self.task_in)
        bl.addSpacing(6)
        bl.addWidget(rule())
        bl.addSpacing(6)
        bl.addLayout(sh)
        bl.addLayout(figs)
        bl.addWidget(self.chart)
        bl.addSpacing(2)
        bl.addLayout(erow)
        self.sc_wrap = QWidget()
        sw = QVBoxLayout(self.sc_wrap)
        sw.setContentsMargins(0, 6, 0, 0)
        sw.setSpacing(12)
        sw.addWidget(rule())
        sw.addLayout(self.sc_row)
        bl.addWidget(self.sc_wrap)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 16)
        lay.setSpacing(10)
        lay.setSizeConstraint(QLayout.SetFixedSize)
        lay.addLayout(head)
        lay.addWidget(self.summary)
        lay.addWidget(self.body)

        bus.data_changed.connect(self.refresh)
        bus.settings_changed.connect(self.apply_settings)
        self.apply_settings()
        self.restore_position()

    def apply_settings(self):
        self.setWindowOpacity(int(self.db.get("opacity")) / 100)
        # only the window itself is transparent (rounded corners); children keep the app styles
        self.setStyleSheet(f"""
            QWidget#floatRoot{{background:transparent}}
            QLineEdit,QComboBox{{padding:5px 8px}}
            QWidget#taskRow:hover{{background:{C['hover']}}}
        """)
        self.amount.setPlaceholderText(self.db.get("currency") + " 0.00")
        self.refresh()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setBrush(QColor(C["bg"]))
        p.setPen(QPen(QColor(C["line2"]), 1))
        p.drawRoundedRect(r, 12, 12)

    # -- data
    def refresh(self):
        db = self.db
        rows = db.tasks_for_widget()
        today_spend = db.spend_on(date.today().isoformat())
        self.task_count.setText(f"{len(rows)} open" if rows else "")
        self.summary.setText(f"{len(rows)} open {'task' if len(rows) == 1 else 'tasks'}, "
                             f"{money(db, today_spend)} spent today")
        self.summary.setVisible(self.collapsed)

        self.tasks.set_tasks(rows[:20])
        self.tasks.setFixedHeight(min(176, max(40, self.tasks.content_height())))

        self.refresh_chart()

        cur = self.cat.currentData()
        self.cat.blockSignals(True)
        self.cat.clear()
        for c in db.categories():
            self.cat.addItem(c["name"], c["id"])
        if cur is not None:
            self.cat.setCurrentIndex(max(0, self.cat.findData(cur)))
        self.cat.blockSignals(False)

        clear_layout(self.sc_row)
        pins = db.pinned_shortcuts()[:8]
        for r in pins:
            b = QPushButton()
            b.setIcon(shortcut_icon(r, 16))
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(34, 32)
            b.setStyleSheet("padding:0")
            b.setToolTip(f"{r['name']}\n{r['target']}")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=r["target"]: open_target(self, t))
            self.sc_row.addWidget(b)
        self.sc_row.addStretch(1)
        self.sc_wrap.setVisible(bool(pins))

        self.body.setVisible(not self.collapsed)
        self.b_col.setIcon(icons.icon("chev_down" if self.collapsed else "minimize", C["muted"], 14, C["strong"]))
        self.b_col.setToolTip("Expand" if self.collapsed else "Collapse")
        self.adjustSize()

    def refresh_chart(self):
        db = self.db
        if self.range.index == 0:
            vals, labs, tips, hi = week_series(db)
            self.spend_note.setText("this week")
        else:
            vals, labs, tips, hi = month_series(db)
            labs = [l if l in ("1", "15") or l == str(len(vals)) else "" for l in
                    [str(i + 1) for i in range(len(vals))]]
            self.spend_note.setText("this month")
        self.spend_total.setText(money(db, sum(vals)))
        self.chart.set_data(vals, labs, tips, hi, lambda v: money(db, v))

    def on_range(self, i):
        self.db.set("widget_range", i)
        self.refresh_chart()

    def on_toggle(self, tid, done):
        self.db.set_done(tid, done)
        bus.data_changed.emit()

    def add_task(self):
        t = self.task_in.text().strip()
        if t:
            self.db.add_task(t, due=date.today().isoformat())
            self.task_in.clear()
            bus.data_changed.emit()

    def add_expense(self):
        txt = self.amount.text().strip().replace(",", "").lstrip(self.db.get("currency")).strip()
        try:
            amt = float(txt)
            if amt <= 0:
                raise ValueError
        except ValueError:
            self.amount.setStyleSheet(f"border:1px solid {C['muted']}")
            self.amount.setFocus()
            self.amount.selectAll()
            return
        self.amount.setStyleSheet("")
        self.db.add_expense(amt, self.cat.currentData(), date.today().isoformat(), self.note.text().strip(), "")
        self.amount.clear()
        self.note.clear()
        bus.data_changed.emit()

    def toggle_collapse(self):
        self.collapsed = not self.collapsed
        self.db.set("widget_collapsed", int(self.collapsed))
        self.refresh()
        self.snap_into_screen()
        self.save_position()

    # -- dragging / position
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.db.get("widget_locked") != "1":
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.snap_into_screen()
            self.save_position()

    def mouseDoubleClickEvent(self, e):
        if e.position().y() < 44:
            self.toggle_collapse()

    def snap_into_screen(self):
        """Keep the widget on screen and stick to an edge when released close to it."""
        scr = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        g = self.frameGeometry()
        x, y = g.x(), g.y()
        if abs(x - a.left()) < 24:
            x = a.left() + 8
        if abs(a.right() - g.right()) < 24:
            x = a.right() - g.width() - 7
        if abs(y - a.top()) < 24:
            y = a.top() + 8
        if abs(a.bottom() - g.bottom()) < 24:
            y = a.bottom() - g.height() - 7
        x = max(a.left(), min(x, a.right() - g.width() + 1))
        y = max(a.top(), min(y, a.bottom() - g.height() + 1))
        self.move(x, y)

    def save_position(self):
        self.db.set("widget_x", self.x())
        self.db.set("widget_y", self.y())

    def restore_position(self):
        x, y = self.db.get("widget_x"), self.db.get("widget_y")
        pos = None
        if x != "" and y != "":
            pos = QPoint(int(x), int(y))
            if not any(s.availableGeometry().contains(pos) for s in QGuiApplication.screens()):
                pos = None
        if pos is None:
            a = QGuiApplication.primaryScreen().availableGeometry()
            pos = QPoint(a.right() - self.width() - 24, a.top() + 60)
        self.move(pos)
        self.snap_into_screen()

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
        self.db.set("widget_visible", int(self.isVisible()))
