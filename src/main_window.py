from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QBoxLayout, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget)

import hotkey
import icons
import transitions
from components import icon_button, label
from page_appearance import AppearancePage
from page_expenses import ExpensesPage
from page_home import HomePage
from page_layout import LayoutPage
from page_settings import SettingsPage
from page_shortcuts import ShortcutsPage
from page_todo import TodoPage
from theme import C
from timers import TimersPage
from transitions import Fade, cross_fade

PAGES = [("Overview", "home", HomePage), ("Expenses", "card", ExpensesPage), ("Tasks", "tasks", TodoPage),
         ("Timers", "timer", TimersPage), ("Shortcuts", "link", ShortcutsPage), ("Settings", "settings", SettingsPage),
         ("Appearance", "palette", AppearancePage),
         ("Smart shortcut settings", "layout", LayoutPage)]

WIDE, SMALL = 228, 64  # sidebar
SLIDE_MS = 180


class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle("Smart Tracker")
        self.setWindowIcon(icons.app_icon())
        self.resize(1200, 780)
        self.setMinimumSize(1000, 640)
        self.closing_for_real = False
        self.build()
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.toggle_sidebar)

    def build(self, row=0):
        side = QFrame()
        side.setObjectName("sidebar")
        self.side = side
        self.side_anim = None
        self.logo = icon_button("logo", "", 32, 18)
        self.logo.setIcon(icons.icon("logo", C["strong"], 18, C["strong"]))
        self.logo.clicked.connect(lambda: self.db.get("sidebar_small") == "1" and self.toggle_sidebar())
        self.brand = label("Smart Tracker", "brand")
        self.side_button = icon_button("chev_left", "", 32, 16)
        self.side_button.clicked.connect(self.toggle_sidebar)
        self.top = QBoxLayout(QBoxLayout.LeftToRight)  # the arrow moves under the logo when there is no room beside it
        self.top.setSpacing(4)
        self.top.setContentsMargins(6, 0, 0, 0)  # in line with the icons below
        self.top.addWidget(self.logo)
        self.top.addWidget(self.brand, 1)
        self.top.addWidget(self.side_button)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setSpacing(1)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        for name, ic, cls in PAGES:
            self.nav.addItem(QListWidgetItem(icons.icon(ic, C["muted"], 18, C["strong"]), name))
            self.stack.addWidget(cls(self.db))
        self.nav.currentRowChanged.connect(lambda i: cross_fade(self.stack, lambda: self.stack.setCurrentIndex(i)))
        self.nav.setCurrentRow(row)
        self.hint = label(f"{hotkey.current(self.db)} shows or hides the floating widget", "caption", True)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 18)
        sl.setSpacing(0)
        sl.addLayout(self.top)
        sl.addSpacing(18)
        sl.addWidget(self.nav, 1)
        sl.addWidget(self.hint)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        small = self.db.get("sidebar_small") == "1"
        self.side.setFixedWidth(SMALL if small else WIDE)
        self.show_names(not small)
        self.setCentralWidget(central)  # also discards the one before it

    def show_names(self, on):
        """Names beside the icons, or icons alone with the name as a tooltip."""
        self.brand.setVisible(on)
        self.top.setDirection(QBoxLayout.LeftToRight if on else QBoxLayout.TopToBottom)
        self.side_button.setIcon(icons.icon("chev_left" if on else "chev_right", C["muted"], 16, C["strong"]))
        self.logo.setToolTip("" if on else "Expand the sidebar (Ctrl+B)")
        self.hint.setVisible(on)
        for i, (name, _, _) in enumerate(PAGES):
            item = self.nav.item(i)
            item.setText(name if on else "")
            item.setToolTip("" if on else name)
            item.setData(Qt.AccessibleTextRole, name)
        self.side_button.setToolTip(f"{'Minimize' if on else 'Expand'} the sidebar (Ctrl+B)")

    def toggle_sidebar(self):
        """Slide between names and icons. Pressing again part-way turns it round."""
        small = self.db.get("sidebar_small") != "1"
        self.db.set("sidebar_small", int(small))
        if self.side_anim:
            self.side_anim.stop()
            self.side_anim = None
        start, goal = self.side.width(), SMALL if small else WIDE
        self.brand.hide()  # no room for these while it moves
        self.hint.hide()
        self.top.setDirection(QBoxLayout.TopToBottom)

        def step(t):
            self.side.setFixedWidth(round(start + (goal - start) * t))

        def done():
            self.side_anim = None
            self.show_names(not small)

        if transitions.ENABLED and self.isVisible():
            self.side_anim = transitions.animation(self.side, SLIDE_MS, step, done)
        else:
            step(1.0)
            done()

    def rebuild(self):
        """Draw everything again in the current theme and font, staying on the same page and scroll position."""
        picture = self.grab() if transitions.ENABLED and self.isVisible() else None
        old = getattr(self.stack.currentWidget(), "scroller", None)
        at = old.verticalScrollBar().value() if old else 0
        self.build(self.nav.currentRow())
        new = getattr(self.stack.currentWidget(), "scroller", None)
        if new:
            QTimer.singleShot(0, new, lambda: new.verticalScrollBar().setValue(at))
        if picture:
            Fade(self, picture)

    def show_front(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self.closing_for_real:
            e.accept()
        else:  # closing the window keeps the app and the widget running in the tray
            e.ignore()
            self.hide()
