from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget)

import hotkey
import icons
import transitions
from components import label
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

    def build(self, row=0):
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(228)
        brand = QHBoxLayout()
        brand.setSpacing(9)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("logo", C["strong"], 18))
        brand.addWidget(logo)
        brand.addWidget(label("Smart Tracker", "brand"))
        brand.addStretch(1)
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
        hint = label(f"{hotkey.current(self.db)} shows or hides the floating widget", "caption", True)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 22, 14, 18)
        sl.setSpacing(0)
        sl.addLayout(brand)
        sl.addSpacing(24)
        sl.addWidget(self.nav, 1)
        sl.addWidget(hint)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)  # also discards the one before it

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
