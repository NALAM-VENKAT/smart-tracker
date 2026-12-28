"""The shortcut that shows or hides the widget from anywhere (Win32 RegisterHotKey)."""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, Qt
from PySide6.QtGui import QKeySequence

DEFAULT = "Ctrl+Alt+T"
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000

active = None  # the running Hotkey, once the app has started


def parse(text):
    """(modifiers, key code) for Windows, or None if the combination can't work as a global shortcut."""
    seq = QKeySequence(text, QKeySequence.PortableText)
    if seq.count() != 1:
        return None
    combo = seq[0]
    held, key = combo.keyboardModifiers(), int(combo.key())
    if held & (Qt.MetaModifier | Qt.KeypadModifier):
        return None
    mods = sum(m for flag, m in ((Qt.ControlModifier, MOD_CONTROL), (Qt.AltModifier, MOD_ALT),
                                 (Qt.ShiftModifier, MOD_SHIFT)) if held & flag)
    count = bin(mods).count("1")
    f1 = int(Qt.Key_F1)
    if f1 <= key < f1 + 24 and count >= 1:
        return mods, 0x70 + key - f1
    if (ord("A") <= key <= ord("Z") or ord("0") <= key <= ord("9")) and count >= 2:  # Ctrl+C and friends stay free
        return mods, key
    return None


def current(db):
    text = db.get("hotkey")
    return text if parse(text) else DEFAULT


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, callback, text):
        super().__init__()
        self.callback = callback
        self.id = 0x5354
        self.ok = self._register(self.id, text)

    def _register(self, hid, text):
        mods, key = parse(text)
        return bool(ctypes.windll.user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, key))

    def change(self, text):
        """Switch to another combination. The old one is kept if Windows refuses the new one."""
        other = self.id ^ 1
        if not self._register(other, text):
            return False
        self.close()
        self.id, self.ok = other, True
        return True

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self.id:
                self.callback()
                return True, 0
        return False, 0

    def close(self):
        ctypes.windll.user32.UnregisterHotKey(None, self.id)


def choose(db, text):
    """Save a new combination. Returns what went wrong, or an empty string."""
    if not parse(text):
        return "Use two of Ctrl, Alt and Shift with a letter or number, or one of them with F1 to F12."
    if active and (text != current(db) or not active.ok) and not active.change(text):
        return f"{text} is already used by Windows or another app."
    db.set("hotkey", text)
    return ""
