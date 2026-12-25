import os
import sys
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QSlider,
                               QVBoxLayout, QWidget)

from common import bus
from components import label, rule, text_button

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "SmartTracker"


def set_autostart(enabled):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}"'
            else:
                py = sys.executable.replace("python.exe", "pythonw.exe")
                cmd = f'"{py}" "{os.path.abspath(sys.argv[0])}"'
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


class SettingsPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.currency = QLineEdit(db.get("currency"))
        self.currency.setFixedWidth(80)
        self.currency.setMaxLength(4)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(40, 100)
        self.opacity.setValue(int(db.get("opacity")))
        self.opacity.setFixedWidth(220)
        self.op_val = label(f"{self.opacity.value()}%", "muted")
        self.locked = QCheckBox("Keep the widget where it is")
        self.locked.setChecked(db.get("widget_locked") == "1")
        self.autostart = QCheckBox("Open Smart Tracker when you sign in to Windows")
        self.autostart.setChecked(db.get("autostart") == "1")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(0)
        lay.addWidget(label("Settings", "pageTitle"))
        lay.addSpacing(26)

        def section(title, desc, rows):
            g = QGridLayout()
            g.setHorizontalSpacing(24)
            g.setVerticalSpacing(14)
            g.setColumnMinimumWidth(0, 240)
            g.setColumnStretch(2, 1)
            head = QVBoxLayout()
            head.setSpacing(3)
            head.addWidget(label(title, "section"))
            head.addWidget(label(desc, "caption", True))
            head.addStretch(1)
            g.addLayout(head, 0, 0, max(1, len(rows)), 1)
            for i, (name, w) in enumerate(rows):
                if name:
                    g.addWidget(label(name, "muted"), i, 1)
                    g.addWidget(w, i, 2, Qt.AlignLeft)
                else:
                    g.addWidget(w, i, 1, 1, 2, Qt.AlignLeft)
            lay.addLayout(g)
            lay.addSpacing(22)
            lay.addWidget(rule())
            lay.addSpacing(22)

        op = QHBoxLayout()
        op.setSpacing(12)
        op.addWidget(self.opacity)
        op.addWidget(self.op_val)
        opw = QWidget()
        opw.setLayout(op)
        op.setContentsMargins(0, 0, 0, 0)
        section("Floating widget", "Ctrl+Alt+T shows or hides it from anywhere.",
                [("Opacity", opw), ("", self.locked)])
        section("General", "Currency is used for every amount in the app.",
                [("Currency symbol", self.currency), ("", self.autostart)])

        backup = text_button("Back up")
        restore = text_button("Restore")
        backup.clicked.connect(self.backup)
        restore.clicked.connect(self.restore)
        br = QHBoxLayout()
        br.setSpacing(8)
        br.setContentsMargins(0, 0, 0, 0)
        br.addWidget(backup)
        br.addWidget(restore)
        brw = QWidget()
        brw.setLayout(br)
        path = label(str(db.path), "caption")
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        g = QGridLayout()
        g.setHorizontalSpacing(24)
        g.setVerticalSpacing(10)
        g.setColumnMinimumWidth(0, 240)
        g.setColumnStretch(2, 1)
        head = QVBoxLayout()
        head.setSpacing(3)
        head.addWidget(label("Your data", "section"))
        head.addWidget(label("Everything is stored on this PC only.", "caption", True))
        g.addLayout(head, 0, 0, 2, 1)
        g.addWidget(brw, 0, 1, 1, 2, Qt.AlignLeft)
        g.addWidget(path, 1, 1, 1, 2, Qt.AlignLeft)
        lay.addLayout(g)
        lay.addStretch(1)

        self.currency.editingFinished.connect(lambda: self.save("currency", self.currency.text().strip() or "$"))
        self.opacity.valueChanged.connect(self.on_opacity)
        self.locked.toggled.connect(lambda v: self.save("widget_locked", int(v)))
        self.autostart.toggled.connect(self.on_autostart)

    def save(self, key, value):
        self.db.set(key, value)
        bus.settings_changed.emit()

    def on_opacity(self, v):
        self.op_val.setText(f"{v}%")
        self.save("opacity", v)

    def on_autostart(self, on):
        try:
            set_autostart(on)
            self.save("autostart", int(on))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Couldn't change startup", f"Windows refused the change: {e}")

    def backup(self):
        name = f"smart-tracker-backup-{datetime.now():%Y-%m-%d}.db"
        p, _ = QFileDialog.getSaveFileName(self, "Back up data", name, "Smart Tracker backup (*.db)")
        if p:
            self.db.backup(p)
            QMessageBox.information(self, "Backed up", f"Your data was saved to\n{p}")

    def restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "Restore from backup", "", "Smart Tracker backup (*.db)")
        if not p:
            return
        if QMessageBox.question(self, "Restore backup", "Restoring replaces all current expenses, tasks and "
                                "shortcuts with the backup. Restore now?") != QMessageBox.Yes:
            return
        try:
            self.db.restore(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Couldn't restore", str(e))
            return
        bus.data_changed.emit()
        bus.settings_changed.emit()
        QMessageBox.information(self, "Restored", "Your data was restored from the backup.")
