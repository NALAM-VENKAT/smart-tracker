"""Smart Tracker: expenses + to-do + shortcuts, with an always-on-top floating widget."""
import ctypes
import os
import sqlite3
import sys
import tempfile
import traceback
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QLockFile, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QMenu, QMessageBox, QSlider,
                               QSystemTrayIcon, QWidget)

import backups
import hotkey
import icons
import theme
import themes
from common import bus
from db import DB, data_dir
from logos import Fetcher
from main_window import MainWindow
from page_settings import apply_minutes, set_autostart
from timers import shared
from updates import Updates, page as update_page
from widget import FloatingWidget


def log_errors():
    """Keep unexpected errors in errors.log beside the data; the finished app has no console to show them."""
    def hook(kind, value, tb):
        try:
            path = data_dir() / "errors.log"
            old = path.read_text(encoding="utf-8")[-50_000:] if path.exists() else ""
            path.write_text(f"{old}\n{datetime.now():%Y-%m-%d %H:%M:%S}\n"
                            + "".join(traceback.format_exception(kind, value, tb)), encoding="utf-8")
        except OSError:
            pass
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook


def open_db(path=None):
    """Open the data. A damaged file is set aside, not deleted, so the app can still start."""
    path = Path(path) if path else data_dir() / "smart-tracker.db"
    try:
        return DB(path)
    except sqlite3.DatabaseError as e:
        if not any(t in str(e) for t in ("not a database", "malformed")):
            raise  # locked or unreadable: the data itself may be fine
    aside = path.with_name(f"damaged-{datetime.now():%Y-%m-%d-%H%M%S}.db")
    path.rename(aside)
    db = DB(path)
    QMessageBox.warning(None, "Your data couldn't be read", "The data file is damaged, so Smart Tracker started with an "
                        f"empty one. To get your data back, use Settings, Restore: the daily backups are there.\n\nThe damaged file was kept at\n{aside}")
    return db


def colorref(color):
    r, g, b = themes.rgb(color)
    return r | g << 8 | b << 16


class TitleBars(QObject):
    """Give every top-level window a Windows 11 title bar in the colors of the theme."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and not obj.property("_tb_done"):
            obj.setProperty("_tb_done", True)
            self.paint(obj)
        return False

    def paint(self, window):
        try:
            hwnd = int(window.winId())
            # dark mode, caption, border and caption text
            for attribute, value in ((20, int(themes.is_dark(theme.C))), (35, colorref(theme.C["bg"])),
                                     (34, colorref(theme.C["line"])), (36, colorref(theme.C["strong"]))):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(ctypes.c_int(value)), 4)
        except Exception:  # noqa: BLE001  (older Windows: keep the default title bar)
            pass

    def refresh(self):
        for w in QApplication.topLevelWidgets():
            if w.property("_tb_done"):
                self.paint(w)


class WheelGuard(QObject):
    """The mouse wheel scrolls the page. It never changes a slider, number or dropdown that is under the pointer."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel and isinstance(obj, (QSlider, QAbstractSpinBox, QComboBox)):
            event.ignore()  # goes on to the page behind it
            return True
        return False


class Shell(QObject):
    """Holds the main window and the floating widget, and draws both again when the theme or font changes."""
    redrawn = Signal()

    def __init__(self, app, db, title_bars):
        super().__init__()
        self.app, self.db, self.title_bars = app, db, title_bars
        theme.apply(app, db)
        self.window = MainWindow(db)
        self.widget = self.make_widget()
        # queued: the click that asked for the change finishes before its page is replaced
        bus.appearance_changed.connect(self.redraw, Qt.QueuedConnection)

    def make_widget(self):
        w = FloatingWidget(self.db)
        w.open_app.connect(self.window.show_front)
        w.hide_requested.connect(w.toggle_visible)
        return w

    def toggle_widget(self):
        self.widget.toggle_visible()

    def redraw(self):
        old = self.widget
        old.dispose()
        theme.apply(self.app, self.db)
        self.window.rebuild()
        self.widget = self.make_widget()
        if self.db.get("widget_visible") == "1":
            self.widget.show()
        self.title_bars.refresh()
        self.redrawn.emit()


def main():
    log_errors()
    app = QApplication(sys.argv)
    app.setApplicationName("Smart Tracker")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icons.app_icon())
    app.setFont(theme.font(10))
    title_bars = TitleBars()
    app.installEventFilter(title_bars)
    wheel_guard = WheelGuard()
    app.installEventFilter(wheel_guard)

    lock = QLockFile(os.path.join(tempfile.gettempdir(), "smart-tracker.lock"))
    lock.setStaleLockTime(0)  # the app runs for days; only a crashed copy leaves a stale lock
    if not lock.tryLock(200):
        QMessageBox.information(None, "Smart Tracker", "Smart Tracker is already running.\n"
                                "Look for its icon in the system tray.")
        return 0

    db = open_db()
    backups.run(db)
    db.apply_recurring()
    apply_minutes(db)
    if db.get("autostart") == "1" and getattr(sys, "frozen", False):
        try:
            set_autostart(True)  # keeps the startup entry current (new options, moved exe)
        except OSError:
            pass

    shell = Shell(app, db, title_bars)
    window = shell.window
    if db.get("widget_visible") == "1":
        shell.widget.show()
    if "--tray" not in sys.argv:  # started by Windows at sign-in: stay in the tray
        window.show()

    # tray icon
    tray = QSystemTrayIcon(icons.app_icon(), app)
    tray.setToolTip("Smart Tracker")
    menu = QMenu()
    a_open = QAction("Open Smart Tracker", menu)
    a_widget = QAction(menu)
    name_widget = lambda: a_widget.setText(f"Show or hide widget\t{hotkey.current(db)}")  # noqa: E731
    name_widget()
    shell.redrawn.connect(name_widget)
    a_quit = QAction("Quit", menu)
    a_open.triggered.connect(window.show_front)
    a_widget.triggered.connect(shell.toggle_widget)

    def quit_app():
        window.closing_for_real = True
        shell.widget.save_position()
        hotkey.active.close()
        tray.hide()
        app.quit()

    a_quit.triggered.connect(quit_app)
    for a in (a_open, a_widget):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(a_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: window.show_front() if r == QSystemTrayIcon.DoubleClick
                           else shell.toggle_widget() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    hotkey.active = hotkey.Hotkey(shell.toggle_widget, hotkey.current(db))
    app.installNativeEventFilter(hotkey.active)
    if not hotkey.active.ok:
        tray.showMessage("Smart Tracker", f"{hotkey.current(db)} is used by another app. "
                         "Choose another combination in Settings.", QSystemTrayIcon.Warning, 6000)

    offer = [False]  # whether the last message was about an update

    def notify(title, message):
        offer[0] = False
        tray.showMessage(title, message, QSystemTrayIcon.Information, 8000)

    # Pomodoro phase changes, shown even while the window is hidden
    def pomodoro_notice(title, message):
        QApplication.beep()
        notify(title, message)

    shared().pomodoro.phase_ended.connect(pomodoro_notice)

    # a newer version: say so once, then keep a button in Settings
    updates = Updates(db)

    def update_notice(number):
        notify("Update available", f"Smart Tracker {number} is out. Click here to see it.")
        offer[0] = True

    updates.found.connect(update_notice)
    tray.messageClicked.connect(lambda: offer[0] and QDesktopServices.openUrl(QUrl(update_page())))
    QTimer.singleShot(8_000, updates.check)
    update_timer = QTimer()  # looks once a day; this only tries again after being offline
    update_timer.timeout.connect(updates.check)
    update_timer.start(3_600_000)

    # website logos for shortcuts: at start, after a change, and hourly in case the PC was offline
    site_logos = Fetcher(db)
    QTimer.singleShot(2_000, site_logos.check)
    update_timer.timeout.connect(site_logos.check)

    # due-time reminders
    def check_reminders():
        due = db.due_reminders()
        for t in due:
            db.mark_reminded(t["id"])
            notify("Task due", t["title"])
        if due:
            bus.data_changed.emit()  # show them as overdue

    timer = QTimer()
    timer.timeout.connect(check_reminders)
    timer.start(20_000)
    check_reminders()

    # when the date changes, add recurring expenses and redraw "today"
    seen = [date.today()]

    def check_day():
        if date.today() != seen[0]:
            seen[0] = date.today()
            backups.run(db)
            db.apply_recurring()
            bus.data_changed.emit()

    day_timer = QTimer()
    day_timer.timeout.connect(check_day)
    day_timer.start(60_000)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
