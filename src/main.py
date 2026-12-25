"""Smart Tracker: expenses + to-do + shortcuts, with an always-on-top floating widget."""
import ctypes
import os
import sys
import tempfile
from ctypes import wintypes
from datetime import date

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QLockFile, QObject, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

import icons
import theme
from common import bus
from db import DB
from main_window import MainWindow
from page_settings import set_autostart
from timers import shared
from widget import FloatingWidget

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
HOTKEY_ID = 0x5354


class HotkeyFilter(QAbstractNativeEventFilter):
    """Global Ctrl+Alt+T via the Win32 RegisterHotKey API."""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.ok = bool(ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT,
                                                           ord("T")))

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                self.callback()
                return True, 0
        return False, 0

    def close(self):
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)


class DarkTitleBars(QObject):
    """Give every top-level window a black Windows 11 title bar to match the app."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and not obj.property("_dark_tb"):
            obj.setProperty("_dark_tb", True)
            try:
                hwnd = int(obj.winId())
                dwm = ctypes.windll.dwmapi
                on = ctypes.c_int(1)
                dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)  # immersive dark mode
                black = ctypes.c_int(0x000000)
                dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(black), 4)  # caption color
                border = ctypes.c_int(0x242424)
                dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), 4)  # border color
                text = ctypes.c_int(0xE2E2E2)
                dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text), 4)  # caption text color
            except Exception:  # noqa: BLE001  (older Windows: keep the default title bar)
                pass
        return False


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Smart Tracker")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icons.app_icon())
    app.setFont(theme.font(10))
    title_bars = DarkTitleBars()
    app.installEventFilter(title_bars)

    lock = QLockFile(os.path.join(tempfile.gettempdir(), "smart-tracker.lock"))
    if not lock.tryLock(200):
        QMessageBox.information(None, "Smart Tracker", "Smart Tracker is already running.\n"
                                "Look for its icon in the system tray, or press Ctrl+Alt+T.")
        return 0

    db = DB()
    db.apply_recurring()
    if db.get("autostart") == "1" and getattr(sys, "frozen", False):
        try:
            set_autostart(True)  # keeps the startup entry current (new options, moved exe)
        except OSError:
            pass
    app.setStyleSheet(theme.stylesheet())

    window = MainWindow(db)
    widget = FloatingWidget(db)
    widget.open_app.connect(window.show_front)
    widget.hide_requested.connect(widget.toggle_visible)
    if db.get("widget_visible") == "1":
        widget.show()
    if "--tray" not in sys.argv:  # started by Windows at sign-in: stay in the tray
        window.show()

    # tray icon
    tray = QSystemTrayIcon(icons.app_icon(), app)
    tray.setToolTip("Smart Tracker")
    menu = QMenu()
    a_open = QAction("Open Smart Tracker", menu)
    a_widget = QAction("Show or hide widget\tCtrl+Alt+T", menu)
    a_quit = QAction("Quit", menu)
    a_open.triggered.connect(window.show_front)
    a_widget.triggered.connect(widget.toggle_visible)

    def quit_app():
        window.closing_for_real = True
        widget.save_position()
        hotkey.close()
        tray.hide()
        app.quit()

    a_quit.triggered.connect(quit_app)
    for a in (a_open, a_widget):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(a_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: window.show_front() if r == QSystemTrayIcon.DoubleClick
                           else widget.toggle_visible() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    hotkey = HotkeyFilter(widget.toggle_visible)
    app.installNativeEventFilter(hotkey)
    if not hotkey.ok:
        tray.showMessage("Smart Tracker", "Ctrl+Alt+T is used by another app, so the global hotkey is off. "
                         "Use the tray icon instead.", QSystemTrayIcon.Warning, 6000)

    # Pomodoro phase changes, shown even while the window is hidden
    def pomodoro_notice(title, message):
        QApplication.beep()
        tray.showMessage(title, message, QSystemTrayIcon.Information, 8000)

    shared().pomodoro.phase_ended.connect(pomodoro_notice)

    # due-time reminders
    def check_reminders():
        for t in db.due_reminders():
            db.mark_reminded(t["id"])
            tray.showMessage("Task due", t["title"], QSystemTrayIcon.Information, 8000)

    timer = QTimer()
    timer.timeout.connect(check_reminders)
    timer.start(20_000)
    check_reminders()

    # when the date changes, add recurring expenses and redraw "today"
    seen = [date.today()]

    def check_day():
        if date.today() != seen[0]:
            seen[0] = date.today()
            db.apply_recurring()
            bus.data_changed.emit()

    day_timer = QTimer()
    day_timer.timeout.connect(check_day)
    day_timer.start(60_000)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
