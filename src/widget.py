"""The always-on-top floating widget: tasks, a timer/stopwatch/spending section, quick expense and shortcuts."""
from datetime import date, timedelta

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

import hotkey
import icons
import quickadd
from common import bus, money, month_series, open_target, parse_amount, plain, shortcut_icon, toggle_task, week_series
from components import BarChart, TaskList, clear_layout, icon_button, label, rule, text_button
from income import add_income
import widget_layout as wl
from morph import Morph
from shortcut_panel import ShortcutPanel
from page_shortcuts import shortcut_menu
from theme import C, family
import transitions
from timers import PomodoroView, StopwatchView

PIN, PIN_GAP = 34, 5  # pinned shortcut buttons
CHART = 96
NO_LIMIT = 16777215
PANELS = [("Timer (Pomodoro)", "pomodoro"), ("Stopwatch", "stopwatch"), ("Amount used", "amount")]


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
        self._closing = False
        self._bare = False  # leaves the frame out while taking a picture
        self.morph = Morph(self)
        self.shortcuts = ShortcutPanel(db)
        self.shortcuts.close_requested.connect(lambda: self.set_shortcuts(False))
        self.collapsed = db.get("widget_collapsed") == "1"

        # header
        logo = QLabel()
        logo.setPixmap(icons.pixmap("logo", C["strong"], 16))
        self.title = label("Smart Tracker", "brand")
        self.summary = label("", "caption")
        self.b_sc = icon_button("grid", "Shortcuts", 26, 14)
        self.b_sc.clicked.connect(lambda: self.set_shortcuts(not self.shortcuts.is_open))
        b_col = icon_button("minimize", "Collapse", 26, 14)
        b_open = icon_button("expand", "Open Smart Tracker", 26, 14)
        b_hide = icon_button("close", f"Hide ({hotkey.current(db)} brings it back)", 26, 14)
        b_col.clicked.connect(self.toggle_collapse)
        b_open.clicked.connect(self.open_app.emit)
        b_hide.clicked.connect(self.hide_requested.emit)
        self.b_col = b_col
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(logo)
        head.addWidget(self.title)
        head.addStretch(1)
        for b in (self.b_sc, b_col, b_open, b_hide):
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
        self.task_in.setPlaceholderText("Add a task, or an expense like 120 lunch")
        self.task_in.textChanged.connect(self.show_hint)
        self.task_in.addAction(icons.icon("plus", C["faint"], 14), QLineEdit.LeadingPosition)
        self.task_in.returnPressed.connect(self.add_task)

        # one section at a time: Pomodoro, stopwatch or spending
        self.panel = QComboBox()
        for name, key in PANELS:
            self.panel.addItem(name, key)
        self.panel.activated.connect(self.on_panel)
        self.range = QComboBox()
        self.range.addItems(["Weekly", "Monthly"])
        self.range.activated.connect(self.on_range)
        sh = QHBoxLayout()
        sh.setSpacing(6)
        sh.addWidget(self.panel, 3)
        sh.addWidget(self.range, 2)
        self.spend_total = label("", "figureSm")
        self.spend_note = label("", "caption")
        figs = QHBoxLayout()
        figs.setSpacing(8)
        figs.addWidget(self.spend_total, 0, Qt.AlignBottom)
        figs.addWidget(self.spend_note, 0, Qt.AlignBottom)
        figs.addStretch(1)
        self.chart = BarChart(CHART)
        spend = QWidget()
        spl = QVBoxLayout(spend)
        spl.setContentsMargins(0, 0, 0, 0)
        spl.setSpacing(8)
        spl.addLayout(figs)
        self.balance = label("", "caption")
        more = text_button("Add income", ghost=True)
        more.clicked.connect(lambda: add_income(self.db, self))
        money_row = QHBoxLayout()
        money_row.addWidget(self.balance, 1)
        money_row.addWidget(more)
        spl.addLayout(money_row)
        spl.addWidget(self.chart)
        self.sections = {"pomodoro": PomodoroView(), "stopwatch": StopwatchView(), "amount": spend}

        # quick expense
        self.amount = QLineEdit()
        self.amount.setPlaceholderText(db.get("currency") + " 0.00")
        self.amount.setFixedWidth(84)
        self.cat = QComboBox()
        self.cat.setFixedWidth(118)
        self.cat.activated.connect(lambda _: self.db.set("last_category", self.cat.currentData()))
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note")
        add = QPushButton()
        add.setObjectName("primary")
        add.setIcon(icons.icon("plus", C["on_accent"], 14, C["on_accent"]))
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

        self.sc_grid = QGridLayout()
        self.sc_grid.setContentsMargins(0, 0, 0, 0)
        self.sc_grid.setSpacing(PIN_GAP)
        self.sc_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)

        # the four parts; apply_layout puts them in the user's order with lines between them
        self.parts = {k: QWidget() for k in wl.PARTS}
        for key, items in (("tasks", (th, self.tasks, self.task_in)), ("section", (sh, *self.sections.values())),
                           ("expense", (erow,)), ("shortcuts", (self.sc_grid,))):
            box = QVBoxLayout(self.parts[key])
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(8)
            for item in items:
                box.addWidget(item) if isinstance(item, QWidget) else box.addLayout(item)
        self.body = QWidget()
        self.body_box = QVBoxLayout(self.body)
        self.body_box.setContentsMargins(0, 0, 0, 0)
        self.body_box.setSpacing(8)
        self.lines = {}
        for key in wl.PARTS:
            line = QWidget()
            ll = QVBoxLayout(line)
            ll.setContentsMargins(0, 5, 0, 5)
            ll.addWidget(rule())
            self.lines[key] = line
        self.layout_ = wl.load(db)
        self.wide = self.layout_["width"]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 16)
        lay.setSpacing(10)
        lay.setSizeConstraint(QLayout.SetFixedSize)
        lay.addLayout(head)
        lay.addWidget(self.summary)
        lay.addWidget(self.body)

        bus.data_changed.connect(self.refresh)
        bus.settings_changed.connect(self.apply_settings)
        bus.layout_changed.connect(self.change_layout)
        self.apply_settings()
        self.restore_position()

    def apply_settings(self):
        self.setWindowOpacity(self.db.number("opacity", 40, 100) / 100)
        self.shortcuts.setWindowOpacity(self.db.number("opacity", 40, 100) / 100)
        # only the window itself is transparent (rounded corners); children keep the app styles
        self.setStyleSheet(f"""
            QWidget#floatRoot{{background:transparent}}
            QLineEdit,QComboBox{{padding:5px 8px}}
            QWidget#taskRow{{border:none;border-radius:6px}}
            QWidget#taskRow:hover{{background:{C['hover']}}}
        """)
        self.amount.setPlaceholderText(self.db.get("currency") + " 0.00")
        self.collapsed = self.db.get("widget_collapsed") == "1"
        self.range.setCurrentIndex(self.db.number("widget_range", 0, 1))
        self.panel.setCurrentIndex(max(0, self.panel.findData(self.db.get("widget_panel"))))
        self.apply_layout()
        self.refresh()

    def paintEvent(self, _):
        if self._bare:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setBrush(QColor(C["bg"]))
        p.setPen(QPen(QColor(C["line2"]), 1))
        p.drawRoundedRect(r, 12, 12)

    # -- data
    def refresh(self):
        self.end_resize()  # new data lands on a settled layout
        db = self.db
        rows = db.tasks_for_widget()
        today_spend = db.spend_on(date.today().isoformat())
        self.open_text = f"{len(rows)} open" if rows else ""
        self.show_hint()
        self.summary.setText(f"{len(rows)} open {'task' if len(rows) == 1 else 'tasks'}, "
                             f"{money(db, today_spend)} spent today")
        self.summary.setVisible(self.collapsed)

        self.tasks.set_tasks(rows[:20])

        self.refresh_chart()
        for key, w in self.sections.items():
            w.setVisible(key == self.panel.currentData())
        self.range.setVisible(self.panel.currentData() == "amount")

        self.cat.blockSignals(True)
        self.cat.clear()
        for c in db.categories():
            self.cat.addItem(c["name"], c["id"])
        self.cat.setCurrentIndex(max(0, self.cat.findData(db.default_category())))
        self.cat.blockSignals(False)

        self.fit()
        self.b_col.setIcon(icons.icon("chev_down" if self.collapsed else "minimize", C["muted"], 14, C["strong"]))
        self.b_col.setToolTip("Expand" if self.collapsed else "Collapse")
        self.apply_state()

    # -- layout chosen in Smart shortcut settings
    def apply_layout(self):
        """Put the parts in order."""
        lo = self.layout_ = wl.load(self.db)
        self.wide = lo["width"]
        self.body.setFixedWidth(self.wide - 32)
        while self.body_box.count():
            self.body_box.takeAt(0)
        for key in lo["order"]:
            self.body_box.addWidget(self.lines[key])
            self.body_box.addWidget(self.parts[key])

    def change_layout(self):
        self.end_resize()
        before = self.geometry()
        self.anchor(before)
        self.apply_layout()
        self.fit()
        self.apply_state()
        self.hold_corner(before)

    def fit(self):
        """Give every part its height: whatever its content needs, or the user's share."""
        lo = self.layout_
        pins = self.db.pinned_shortcuts()
        shown = [k for k in lo["order"] if k not in lo["hidden"] and (k != "shortcuts" or pins)]
        before = None
        for key in lo["order"]:
            self.parts[key].setVisible(key in shown)
            # a line above every part but the first; quick expense sits right under the spending it adds to
            self.lines[key].setVisible(key in shown and before is not None and (before, key) != ("section", "expense"))
            before = key if key in shown else before

        timers = [self.sections["pomodoro"], self.sections["stopwatch"]]
        for part in self.parts.values():
            part.setMinimumHeight(0)
            part.setMaximumHeight(NO_LIMIT)
        for t in timers:
            t.set_space(None)
        self.chart.setFixedHeight(CHART)
        self.tasks.setFixedHeight(min(176, max(40, self.tasks.content_height())))
        columns = (self.wide - 32 + PIN_GAP) // (PIN + PIN_GAP)
        row = 32 + PIN_GAP
        if not lo["custom"]:
            self.show_pins(pins[:8], columns)
            return

        self.show_pins(pins[:1], columns)
        spend = self.sections["amount"]
        around_tasks = self.parts["tasks"].sizeHint().height() - self.tasks.height()
        around_chart = spend.sizeHint().height() - CHART
        picker = max(self.panel.sizeHint().height(), self.range.sizeHint().height()) + 8
        least = {"tasks": around_tasks + 40, "shortcuts": 32,
                 "section": picker + max(around_chart + 56, *(t.sizeHint().height() for t in timers))}
        sized = [k for k in shown if k in wl.SIZED]
        for k in sized:
            self.parts[k].setFixedHeight(least[k])
        self.body_box.invalidate()
        lay = self.layout()
        margins = lay.contentsMargins()
        frame = margins.top() + margins.bottom() + lay.itemAt(0).sizeHint().height() + lay.spacing()
        fixed = frame + self.body_box.sizeHint().height() - sum(least[k] for k in sized)
        total = min(lo["height"], self.screen_area(self.geometry()).height() - 16)
        size = wl.heights(lo, sized, total - fixed, least)
        for k in sized:
            self.parts[k].setFixedHeight(size[k])
        if "tasks" in size:
            self.tasks.setFixedHeight(size["tasks"] - around_tasks)
        if "section" in size:
            self.chart.setFixedHeight(size["section"] - picker - around_chart)
            for t in timers:
                t.set_space(size["section"] - picker)
        if "shortcuts" in size:
            self.show_pins(pins[:max(1, (size["shortcuts"] + PIN_GAP) // row) * columns], columns)

    def show_pins(self, pins, columns):
        clear_layout(self.sc_grid)
        for i, r in enumerate(pins):
            b = QPushButton()
            b.setIcon(shortcut_icon(r, 16))
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(PIN, 32)
            b.setStyleSheet("padding:0")
            b.setToolTip(plain(f"{r['name']}\n{r['target']}"))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=r["target"]: open_target(self, t))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(
                lambda pos, b=b, r=dict(r): shortcut_menu(self, self.db, r, b.mapToGlobal(pos)))
            self.sc_grid.addWidget(b, i // columns, i % columns)
            b.show()  # counted in the height straight away

    def refresh_chart(self):
        db = self.db
        if self.range.currentIndex() == 0:
            vals, labs, tips, hi = week_series(db)
            self.spend_note.setText("this week")
        else:
            vals, labs, tips, hi = month_series(db)
            labs = [l if l in ("1", "15") or l == str(len(vals)) else "" for l in
                    [str(i + 1) for i in range(len(vals))]]
            self.spend_note.setText("this month")
        self.spend_total.setText(money(db, sum(vals)))
        today = date.today()
        if self.range.currentIndex() == 0:
            monday = today - timedelta(days=today.weekday())
            start, end = monday.isoformat(), (monday + timedelta(days=6)).isoformat()
        else:
            start, end = f"{today:%Y-%m}-01", f"{today:%Y-%m}-31"
        income = db.income_total(start, end)
        self.balance.setText(f"Income {money(db, income)}, left {money(db, income - sum(vals))}" if income
                             else f"No income added this {'week' if self.range.currentIndex() == 0 else 'month'}")
        self.chart.set_data(vals, labs, tips, hi, lambda v: money(db, v))

    def on_panel(self, _):
        """Switch section, gliding to the new height."""
        self.db.set("widget_panel", self.panel.currentData())
        self.end_resize()
        m = self.morph
        animate = transitions.ENABLED and self.isVisible()
        before = self.geometry()
        a = self.anchor(before)
        if animate:
            old = self.picture()
            m.pics, m.rects = [old, old], [before, before]
            m.top = m.foot = 0
            m.setWindowOpacity(self.windowOpacity())
            m.begin("panel", 0.0, self.stage(before, a))
            self.setWindowOpacity(0)

        self.refresh()
        self.apply_state()
        self.hold_corner(before)
        if animate:
            section = self.sections[self.panel.currentData()]
            m.top = section.mapTo(self, QPoint()).y()
            m.foot = self.height() - m.top - section.height()
            m.pics[1] = self.picture()
            m.rects[1] = self.geometry()
            m.run(1.0, self.reveal)

    def on_range(self, i):
        self.db.set("widget_range", i)
        transitions.cross_fade(self.sections["amount"], self.refresh_chart)

    def on_toggle(self, tid, done):
        toggle_task(self.db, tid, done)

    def show_hint(self, *_):
        """While typing, show how the line will be saved; otherwise the number of open tasks."""
        item = quickadd.parse(self.db, self.task_in.text())
        self.task_count.setText(quickadd.describe(self.db, item) or self.open_text)

    def add_task(self):
        item = quickadd.parse(self.db, self.task_in.text())
        if item:
            quickadd.save(self.db, item)
            self.task_in.clear()
            bus.data_changed.emit()

    def add_expense(self):
        amt = parse_amount(self.amount.text(), self.db.get("currency"))
        if amt is None:
            self.amount.setStyleSheet(f"border:1px solid {C['muted']}")
            self.amount.setFocus()
            self.amount.selectAll()
            return
        self.amount.setStyleSheet("")
        self.db.add_expense(amt, self.cat.currentData(), date.today().isoformat(), self.note.text().strip(), "")
        self.db.set("last_category", self.cat.currentData() or "")
        self.amount.clear()
        self.note.clear()
        bus.data_changed.emit()

    def toggle_collapse(self):
        """Glide diagonally between the full and collapsed sizes. Pressing again part-way turns it round."""
        m = self.morph
        turning = m.running and m.mode == "size"
        if not turning:
            self.end_resize()
        animate = transitions.ENABLED and self.isVisible()
        before = self.geometry()
        self.collapsed = not self.collapsed
        self.db.set("widget_collapsed", int(self.collapsed))
        self.b_col.setIcon(icons.icon("chev_down" if self.collapsed else "minimize", C["muted"], 14, C["strong"]))
        self.b_col.setToolTip("Expand" if self.collapsed else "Collapse")
        goal = 0.0 if self.collapsed else 1.0
        end = int(not self.collapsed)

        if turning:  # both sizes and pictures are already known
            self.apply_state()
            self.setGeometry(m.rects[end])
            self.save_position()
            m.run(goal, self.reveal)
            return

        a = self.anchor(before)
        if animate:
            m.pics[1 - end] = self.picture()
            m.rects[1 - end] = before
            m.rects[end] = before
            m.setWindowOpacity(self.windowOpacity())
            m.begin("size", 1.0 - goal, self.stage(before, a))
            self.setWindowOpacity(0)

        self.apply_state()
        self.hold_corner(before)
        if animate:
            m.pics[end] = self.picture()
            m.rects[end] = self.geometry()
            m.run(goal, self.reveal)

    def anchor(self, rect):
        """The corner nearest the screen's corner stays where it is. Returns the screen area."""
        a = self.screen_area(rect)
        self.morph.right = rect.center().x() > a.center().x()
        self.morph.bottom = a.bottom() - rect.bottom() < rect.top() - a.top()
        return a

    def stage(self, rect, a):
        """Where the stand-in window sits: big enough for every size the widget takes."""
        w, h = max(self.wide, rect.width()), a.height()
        return QRect(rect.right() + 1 - w if self.morph.right else rect.x(),
                     rect.bottom() + 1 - h if self.morph.bottom else rect.y(), w, h)

    def hold_corner(self, before):
        self.move(before.right() + 1 - self.width() if self.morph.right else before.x(),
                  before.bottom() + 1 - self.height() if self.morph.bottom else before.y())
        self.snap_into_screen()
        self.save_position()

    def apply_state(self):
        self.summary.setVisible(self.collapsed)
        self.body.setVisible(not self.collapsed)
        for w in (*self.sections.values(), *self.parts.values(), self.body):  # inner sizes first, or the outer is stale
            w.layout().activate()
        self.layout().activate()
        self.adjustSize()

    def picture(self, frame=False):
        """The widget as it looks now, on a see-through background."""
        ratio = self.devicePixelRatioF()
        pm = QPixmap(self.size() * ratio)
        pm.setDevicePixelRatio(ratio)
        pm.fill(Qt.transparent)
        self._bare = not frame
        self.render(pm, QPoint(), QRegion(), QWidget.DrawChildren)
        self._bare = False
        return pm

    def reveal(self):
        """Swap the stand-in for the real window."""
        self.repaint()
        self.setWindowOpacity(self.db.number("opacity", 40, 100) / 100)

    def end_resize(self):
        """Jump to the end of any motion."""
        self.morph.finish()

    def screen_area(self, rect):
        return (QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()).availableGeometry()

    # -- shortcut panel beside the widget
    def set_shortcuts(self, on):
        self.db.set("widget_shortcuts", int(on))
        if on:
            self.panel_follows(self.geometry())
        self.shortcuts.slide(on)

    def panel_follows(self, rect):
        self.shortcuts.follow(rect)

    def settled(self):
        """The widget has stopped moving or has just appeared: put the panel where it belongs."""
        if self.isVisible() and not self._closing and not self.morph.isVisible():
            self.panel_follows(self.geometry())
            if self.db.get("widget_shortcuts") == "1":
                self.shortcuts.slide(True)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.settled)

    def moveEvent(self, e):
        super().moveEvent(e)
        if not self.morph.isVisible():
            self.panel_follows(self.geometry())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self.morph.isVisible():
            self.panel_follows(self.geometry())

    def closeEvent(self, e):
        if e.spontaneous():  # Alt+F4: hide like the X button does, so the app knows it is hidden
            e.ignore()
            self.hide_requested.emit()
        else:
            super().closeEvent(e)

    def dispose(self):
        """Take the widget and its two helper windows down for good."""
        self.morph.finish()
        self.save_position()
        for w in (self.shortcuts, self.morph, self):
            w.hide()
            w.deleteLater()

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
        try:
            pos = QPoint(int(x), int(y))
        except (ValueError, OverflowError):
            pass  # first start, or a damaged setting
        if pos:
            if not any(s.availableGeometry().contains(pos) for s in QGuiApplication.screens()):
                pos = None
        if pos is None:
            a = QGuiApplication.primaryScreen().availableGeometry()
            pos = QPoint(a.right() - self.width() - 24, a.top() + 60)
        self.move(pos)
        self.snap_into_screen()

    def toggle_visible(self):
        """Open or close diagonally from the nearest corner. Pressing again part-way turns it round."""
        m = self.morph
        show = not self.isVisible() or self._closing
        self._closing = not show
        self.db.set("widget_visible", int(show))
        turning = m.running and m.mode == "show"
        if not turning:
            self.end_resize()
        full = self.db.number("opacity", 40, 100) / 100
        if not show:
            self.shortcuts.slide(False)  # comes back with the widget
        if not transitions.ENABLED:
            self.setWindowOpacity(full)
            if show:
                self.show()
                self.raise_()
            else:
                self._hidden()
            return
        if not turning:
            if show:
                self.setWindowOpacity(0)
                self.show()
                self.apply_state()
            g = self.geometry()
            a = self.screen_area(g)
            m.right = g.center().x() > a.center().x()
            m.bottom = a.bottom() - g.bottom() < g.top() - a.top()
            m.rects = [g, g]
            m.pics = [None, self.picture(frame=True)]
            m.setWindowOpacity(full)
            m.begin("show", 0.0 if show else 1.0, g)
            self.setWindowOpacity(0)
        m.run(1.0 if show else 0.0, self.reveal if show else self._hidden)

    def _hidden(self):
        self.hide()
        self._closing = False
        self.setWindowOpacity(self.db.number("opacity", 40, 100) / 100)
