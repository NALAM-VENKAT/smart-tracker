from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget)

import icons
from components import label
from page_expenses import ExpensesPage
from page_home import HomePage
from page_settings import SettingsPage
from page_shortcuts import ShortcutsPage
from page_todo import TodoPage
from theme import C
from timers import TimersPage
from transitions import cross_fade

PAGES = [("Overview", "home", HomePage), ("Expenses", "card", ExpensesPage), ("Tasks", "tasks", TodoPage),
         ("Timers", "timer", TimersPage), ("Shortcuts", "link", ShortcutsPage), ("Settings", "settings", SettingsPage)]


class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.setWindowTitle("Smart Tracker")
        self.setWindowIcon(icons.app_icon())
        self.resize(1200, 780)
        self.setMinimumSize(1000, 640)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(212)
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
        self.stack = QStackedWidget()
        for name, ic, cls in PAGES:
            self.nav.addItem(QListWidgetItem(icons.icon(ic, C["muted"], 18, C["strong"]), name))
            self.stack.addWidget(cls(db))
        self.nav.currentRowChanged.connect(lambda i: cross_fade(self.stack, lambda: self.stack.setCurrentIndex(i)))
        self.nav.setCurrentRow(0)
        hint = label("Ctrl+Alt+T shows or hides the floating widget", "caption", True)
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
        self.setCentralWidget(central)
        self.closing_for_real = False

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
