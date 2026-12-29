"""The shortcut panel that slides out sideways from the floating widget: a 4 x 2 grid with a category filter."""
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QToolButton, QVBoxLayout, QWidget

import transitions
from common import bus, matches_filter, open_target, plain, shortcut_filters, shortcut_icon
from components import clear_layout, icon_button, label, text_button
from page_shortcuts import add_shortcut, shortcut_menu
from theme import C

COLS, ROWS = 4, 2
PER_PAGE = COLS * ROWS
TILE = QSize(78, 78)
SPACE = 6
PAD = 12
WIDTH = PAD * 2 + TILE.width() * COLS + SPACE * (COLS - 1)
HEIGHT = PAD * 2 + 32 + 10 + TILE.height() * ROWS + SPACE * (ROWS - 1)
GAP = 8  # between the widget and the panel
SLIDE_MS = 280


class Card(QWidget):
    """The visible panel. It slides inside a window that stays the same size, which keeps the motion smooth."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("floatCard")
        self.setFixedSize(WIDTH, HEIGHT)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(C["bg"]))
        p.setPen(QPen(QColor(C["line2"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 12, 12)


class ShortcutPanel(QWidget):
    close_requested = Signal()

    def __init__(self, db):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("floatRoot")
        self.setWindowTitle("Smart Tracker shortcuts")
        self.setFixedSize(WIDTH, HEIGHT)
        self.setStyleSheet("QWidget#floatRoot,QWidget#floatCard{background:transparent}"
                           "QComboBox{padding:5px 8px}")
        self.db = db
        self.page = 0
        self.on_right = True
        self.shown = 0.0  # 0 = tucked behind the widget, 1 = fully out
        self.is_open = False
        self.anim = None

        self.card = Card(self)
        self.filter = QComboBox()
        self.filter.activated.connect(self.on_filter)
        self.prev = icon_button("chev_left", "Previous", 26, 14)
        self.next = icon_button("chev_right", "Next", 26, 14)
        self.pages = label("", "caption")
        self.prev.clicked.connect(lambda: self.turn(-1))
        self.next.clicked.connect(lambda: self.turn(1))
        add = icon_button("plus", "Add shortcut", 26, 14)
        close = icon_button("close", "Close shortcuts", 26, 14)
        add.clicked.connect(self.add)
        close.clicked.connect(self.close_requested)
        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(self.filter, 1)
        head.addSpacing(4)
        for w in (self.prev, self.pages, self.next, add, close):
            head.addWidget(w)

        self.grid = QGridLayout()
        self.grid.setSpacing(SPACE)
        self.empty = QWidget()
        el = QVBoxLayout(self.empty)
        el.setSpacing(10)
        self.empty_text = label("", "muted")
        self.empty_text.setAlignment(Qt.AlignCenter)
        first = text_button("Add shortcut", "plus")
        first.clicked.connect(self.add)
        el.addStretch(1)
        el.addWidget(self.empty_text)
        el.addWidget(first, 0, Qt.AlignHCenter)
        el.addStretch(1)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(PAD, PAD, PAD, PAD)
        lay.setSpacing(10)
        lay.addLayout(head)
        lay.addLayout(self.grid)
        lay.addWidget(self.empty, 1)
        lay.addStretch(0)

        bus.data_changed.connect(self.refresh)
        self.refresh()

    # -- content
    def refresh(self):
        self.filter.clear()
        kinds, groups = shortcut_filters(self.db)
        for name, key in kinds:
            self.filter.addItem(name, key)
        if groups:
            self.filter.insertSeparator(self.filter.count())
            for name, key in groups:
                self.filter.addItem(name, key)
        self.filter.setCurrentIndex(max(0, self.filter.findData(self.db.get("shortcut_filter"))))
        self.show_page()

    def show_page(self):
        key = self.filter.currentData()
        rows = [r for r in self.db.shortcuts() if matches_filter(r, key)]
        count = max(1, -(-len(rows) // PER_PAGE))
        self.page = max(0, min(self.page, count - 1))
        clear_layout(self.grid)
        part = rows[self.page * PER_PAGE:(self.page + 1) * PER_PAGE]
        for i in range(PER_PAGE if part else 0):
            if i < len(part):
                w = self.tile(part[i])
            else:  # blank cells keep a short page's tiles in the same places
                w = QWidget()
                w.setFixedSize(TILE)
            self.grid.addWidget(w, i // COLS, i % COLS)
        self.pages.setText(f"{self.page + 1}/{count}")
        for w in (self.prev, self.pages, self.next):
            w.setVisible(count > 1)
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(self.page < count - 1)
        self.empty_text.setText("No shortcuts yet" if key == "all" else "Nothing in this category yet")
        self.empty.setVisible(not rows)

    def tile(self, row):
        b = QToolButton()
        b.setObjectName("tile")
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setIcon(shortcut_icon(row, 32))
        b.setIconSize(QSize(32, 32))
        b.setFixedSize(TILE)
        b.ensurePolished()
        name = b.fontMetrics().elidedText(row["name"], Qt.ElideRight, TILE.width() - 12)
        b.setText(name.replace("&", "&&"))
        b.setToolTip(plain(f"{row['name']}\n{row['target']}"))
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: open_target(self, row["target"]))
        b.setContextMenuPolicy(Qt.CustomContextMenu)
        b.customContextMenuRequested.connect(lambda pos: shortcut_menu(self, self.db, row, b.mapToGlobal(pos)))
        return b

    def on_filter(self, _):
        self.db.set("shortcut_filter", self.filter.currentData())
        self.page = 0
        self.show_page()

    def turn(self, step):
        self.page += step
        self.show_page()

    def wheelEvent(self, e):
        if e.angleDelta().y():
            self.turn(-1 if e.angleDelta().y() > 0 else 1)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_requested.emit()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        if e.spontaneous():  # Alt+F4 closes it like the X button
            e.ignore()
            self.close_requested.emit()
        else:
            super().closeEvent(e)

    def add(self):
        key = self.filter.currentData() or ""
        before = {r["id"] for r in self.db.shortcuts()}
        add_shortcut(self, self.db, key[6:] if key.startswith("group:") else "General")
        new = next((r for r in self.db.shortcuts() if r["id"] not in before), None)
        if new:
            self.reveal(new["id"])

    def reveal(self, shortcut_id):
        """Turn to the page holding a shortcut, showing everything if the category would hide it."""
        ids = [r["id"] for r in self.db.shortcuts() if matches_filter(r, self.filter.currentData())]
        if shortcut_id not in ids:
            self.db.set("shortcut_filter", "all")
            self.filter.setCurrentIndex(self.filter.findData("all"))
            ids = [r["id"] for r in self.db.shortcuts()]
        self.page = ids.index(shortcut_id) // PER_PAGE
        self.show_page()

    # -- position and motion
    def follow(self, rect):
        """Sit beside the widget: on its right if there is room, else on its left."""
        a = (QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        right = rect.right() + 1 + GAP
        left = rect.left() - GAP - WIDTH
        self.on_right = right + WIDTH <= a.right() + 1 or left < a.left()
        x = right if self.on_right else left
        x = max(a.left(), min(x, a.right() + 1 - WIDTH))
        y = max(a.top(), min(rect.top(), a.bottom() - 7 - HEIGHT))
        self.move(x, y)
        self._place_card()

    def _place_card(self):
        hidden = round((1 - self.shown) * WIDTH)
        self.card.move(QPoint(-hidden if self.on_right else hidden, 0))

    def slide(self, out):
        """Open or close. Asking for the other direction part-way turns it round."""
        if out == self.is_open:
            return
        self.is_open = out
        if self.anim:
            self.anim.stop()
            self.anim = None
        start, goal = self.shown, float(out)

        def step(t):
            self.shown = start + (goal - start) * t
            self._place_card()

        def done():
            self.anim = None
            if not self.is_open:
                self.hide()

        if out:
            self._place_card()
            self.show()
            self.raise_()
        if transitions.ENABLED and self.isVisible():
            self.anim = transitions.animation(self, SLIDE_MS, step, done)
        else:
            step(1.0)
            done()
