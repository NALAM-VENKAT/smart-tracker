"""Reusable UI pieces: check button, task rows, bar chart, segmented toggle."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QDoubleSpinBox, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QSizePolicy, QToolTip, QVBoxLayout, QWidget)

import icons
import transitions
from theme import C, font


# ---------- small helpers
def label(text="", role=None, wrap=False):
    lab = QLabel()
    lab.setTextFormat(Qt.PlainText)  # names and notes are shown as typed, never as HTML
    lab.setText(text)
    if role:
        lab.setObjectName(role)
    lab.setWordWrap(wrap)
    return lab


def rule():
    f = QFrame()
    f.setObjectName("rule")
    return f


def icon_button(name, tip, size=30, icon_size=16):
    b = QPushButton()
    b.setObjectName("icon")
    b.setIcon(icons.icon(name, C["muted"], icon_size, C["strong"]))
    b.setIconSize(QSize(icon_size, icon_size))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def text_button(text, icon_name=None, primary=False, ghost=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif ghost:
        b.setObjectName("ghost")
    if icon_name:
        col = C["on_accent"] if primary else C["muted"]
        b.setIcon(icons.icon(icon_name, col, 16, C["on_accent"] if primary else C["strong"]))
        b.setIconSize(QSize(16, 16))
    b.setCursor(Qt.PointingHandCursor)
    return b


def dialog_buttons(dialog, ok_text="Save"):
    bb = QDialogButtonBox()
    ok = bb.addButton(ok_text, QDialogButtonBox.AcceptRole)
    ok.setObjectName("primary")
    ok.setDefault(True)
    bb.addButton("Cancel", QDialogButtonBox.RejectRole)
    bb.rejected.connect(dialog.reject)
    return bb


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()  # deletion comes a moment later; never show old and new together
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def money_spin(db):
    s = QDoubleSpinBox()
    s.setRange(0, 1e9)
    s.setDecimals(2)
    s.setPrefix(db.get("currency") + " ")
    s.setButtonSymbols(QAbstractSpinBox.NoButtons)
    s.setGroupSeparatorShown(True)
    return s


# ---------- round check button
class CheckButton(QAbstractButton):
    def __init__(self, size=20, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Mark as done")
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        r = QRectF(1.5, 1.5, s - 3, s - 3)
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent"]))
            p.drawEllipse(r)
            p.setPen(QPen(QColor(C["on_accent"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            k = s / 20
            p.drawPolyline([QPointF(6 * k, 10.3 * k), QPointF(8.8 * k, 13 * k), QPointF(14 * k, 7.4 * k)])
        else:
            p.setPen(QPen(QColor(C["text"] if self._hover else C["faint"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
            if self._hover:
                p.setPen(QPen(QColor(C["muted"]), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                k = s / 20
                p.drawPolyline([QPointF(6 * k, 10.3 * k), QPointF(8.8 * k, 13 * k), QPointF(14 * k, 7.4 * k)])


# ---------- task row
class MetaItem(QWidget):
    def __init__(self, icon_name, text, strong=False):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, C["strong"] if strong else C["faint"], 13))
        t = label(text)
        t.setObjectName("strong" if strong else "caption")
        if strong:
            t.setStyleSheet("font-size:9pt")
        lay.addWidget(ic)
        lay.addWidget(t)


class TaskRow(QWidget):
    toggled = Signal(int, bool)
    open_requested = Signal(int)
    menu_requested = Signal(int, object)

    def __init__(self, task, compact=False):
        super().__init__()
        from common import plain
        from page_todo import due_text  # avoid import cycle at module load
        self.task_id = task["id"]
        self.setObjectName("taskRow")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setCursor(Qt.PointingHandCursor)

        self.check = CheckButton(18 if compact else 20)
        self.check.setChecked(bool(task["done"]))
        self.check.toggled.connect(self._on_toggle)

        self.title = label(task["title"])
        self.title.setFont(font(10 if compact else 10.5))
        self.title.setWordWrap(not compact)
        self._style_title(bool(task["done"]))

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        text_col.addWidget(self.title)
        due, overdue = due_text(task["due"])
        meta = QHBoxLayout()
        meta.setSpacing(14)
        if due and not (compact and due == "Today" and not overdue):
            meta.addWidget(MetaItem("calendar", f"{due}, overdue" if overdue else due, strong=overdue))
        if not compact:
            if task["repeat"]:
                meta.addWidget(MetaItem("repeat", task["repeat"].capitalize()))
            meta.addWidget(MetaItem("tag", task["list_name"]))
        meta.addStretch(1)
        if meta.count() > 1:
            text_col.addLayout(meta)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 7 if compact else 9, 10, 7 if compact else 9)
        lay.setSpacing(11)
        lay.addWidget(self.check, 0, Qt.AlignTop)
        lay.addLayout(text_col, 1)
        if task["priority"] == 2:
            fl = QLabel()
            fl.setPixmap(icons.pixmap("flag_fill", C["text"], 14))
            fl.setToolTip("High priority")
            lay.addWidget(fl, 0, Qt.AlignTop)
        if task["notes"]:
            self.setToolTip(plain(task["notes"]))

    def _style_title(self, done):
        f = self.title.font()
        f.setStrikeOut(done)
        self.title.setFont(f)
        self.title.setStyleSheet(f"color:{C['faint'] if done else C['strong']}")

    def _on_toggle(self, on):
        self._style_title(on)
        self.toggled.emit(self.task_id, on)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.open_requested.emit(self.task_id)

    def contextMenuEvent(self, e):
        self.menu_requested.emit(self.task_id, e.globalPos())


class TaskList(QScrollArea):
    toggled = Signal(int, bool)
    open_requested = Signal(int)
    menu_requested = Signal(int, object)

    def __init__(self, compact=False, empty_text="No tasks"):
        super().__init__()
        self.compact = compact
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setStyleSheet("background:transparent")
        self.box = QVBoxLayout(inner)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(1)
        self.setWidget(inner)
        self.viewport().setStyleSheet("background:transparent")
        self.empty_text = empty_text
        self.count = 0

    def set_tasks(self, rows):
        clear_layout(self.box)
        self.count = len(rows)
        for r in rows:
            row = TaskRow(r, self.compact)
            row.toggled.connect(self.toggled)
            row.open_requested.connect(self.open_requested)
            row.menu_requested.connect(self.menu_requested)
            self.box.addWidget(row)
            row.show()  # a row that is not shown yet counts as empty when the list is measured
        if not rows:
            e = label(self.empty_text, "muted")
            e.setContentsMargins(8, 10, 8, 10)
            self.box.addWidget(e)
            e.show()
        self.box.addStretch(1)

    def content_height(self):
        self.widget().adjustSize()
        return self.widget().sizeHint().height()


# ---------- bar chart
class BarChart(QWidget):
    """Monochrome bar chart. The highlighted bar (today) uses the light grey."""

    def __init__(self, height=150):
        super().__init__()
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self.values, self.labels, self.tips, self.highlight = [], [], [], None
        self.fmt = lambda v: f"{v:,.2f}"
        self._bars = []
        self._hover = None
        self._heights, self._anim = [], None  # bar heights as drawn, 0..1 of the tallest

    def set_data(self, values, labels, tips=None, highlight=None, fmt=None):
        self.values, self.labels = list(values), list(labels)
        self.tips = tips or labels
        self.highlight = highlight
        if fmt:
            self.fmt = fmt
        top = max(self.values, default=0) or 1
        goal = [max(0, v) / top for v in self.values]
        if self._anim:
            self._anim.stop()
            self._anim = None
        start = self._heights if len(self._heights) == len(goal) else [0.0] * len(goal)
        if start == goal or not transitions.ENABLED:
            self._heights = goal
        else:
            def step(t):
                self._heights = [a + (b - a) * t for a, b in zip(start, goal)]
                self.update()

            self._heights = list(start)
            self._anim = transitions.animation(self, 320, step)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        top, bottom, left, right = 18, 20, 2, 2
        ch = h - top - bottom
        n = len(self.values)
        self._bars = []
        p.setPen(QPen(QColor(C["line"]), 1))
        p.drawLine(QPointF(left, top + ch + .5), QPointF(w - right, top + ch + .5))
        if not n:
            return
        vmax = max(self.values) or 1
        # top reference line with the max value
        p.setPen(QPen(QColor(C["hover"]), 1, Qt.DashLine))
        p.drawLine(QPointF(left, top + .5), QPointF(w - right, top + .5))
        p.drawLine(QPointF(left, top + ch / 2 + .5), QPointF(w - right, top + ch / 2 + .5))
        small = QFont(font(8))
        p.setFont(small)
        if max(self.values) > 0:
            p.setPen(QColor(C["faint"]))
            p.drawText(QRectF(left, 0, w - left - right, top - 3), Qt.AlignRight | Qt.AlignBottom, self.fmt(vmax))
        slot = (w - left - right) / n
        bw = max(2.0, min(26.0, slot * (0.58 if n <= 12 else 0.62)))
        for i, v in enumerate(self.values):
            x = left + slot * i + (slot - bw) / 2
            level = self._heights[i] if i < len(self._heights) else 0
            bh = 0 if level <= 0 else max(2.0, ch * level)
            rect = QRectF(x, top + ch - bh, bw, bh)
            self._bars.append(QRectF(left + slot * i, top, slot, ch + bottom))
            col = C["accent"] if i == self.highlight else (C["muted"] if i == self._hover else C["bar"])
            if bh > 0:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(rect, min(3, bw / 2), min(3, bw / 2))
            else:
                p.setPen(QPen(QColor(C["line2"]), 1))
                p.drawLine(QPointF(x, top + ch - .5), QPointF(x + bw, top + ch - .5))
            lab = self.labels[i] if i < len(self.labels) else ""
            if lab:
                p.setPen(QColor(C["strong"] if i == self.highlight else C["faint"]))
                p.drawText(QRectF(left + slot * i - 10, top + ch + 4, slot + 20, bottom - 4),
                           Qt.AlignHCenter | Qt.AlignTop, lab)

    def mouseMoveEvent(self, e):
        pos = e.position()
        hit = next((i for i, r in enumerate(self._bars) if r.contains(pos)), None)
        if hit != self._hover:
            self._hover = hit
            self.update()
        if hit is not None:
            QToolTip.showText(e.globalPosition().toPoint(), f"{self.tips[hit]}\n{self.fmt(self.values[hit])}", self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, e):
        self._hover = None
        self.update()


# ---------- segmented toggle
class Segmented(QFrame):
    changed = Signal(int)

    def __init__(self, options, current=0):
        super().__init__()
        self.setObjectName("segbox")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self.buttons = []
        for i, text in enumerate(options):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.set_index(i, emit=True))
            lay.addWidget(b)
            self.buttons.append(b)
        self.set_index(current)

    def set_index(self, i, emit=False):
        for j, b in enumerate(self.buttons):
            b.setChecked(i == j)
        self.index = i
        if emit:
            self.changed.emit(i)
