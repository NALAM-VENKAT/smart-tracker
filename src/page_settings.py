import os
import sqlite3
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QKeySequenceEdit, QLineEdit, QMessageBox, QScrollArea, QSlider, QSpinBox, QVBoxLayout,
                               QWidget)

import backups
import hotkey
import updates
import version
from common import bus
from components import label, rule, text_button
from timers import shared

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "SmartTracker"


def set_autostart(enabled):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --tray'
            else:
                py = sys.executable.replace("python.exe", "pythonw.exe")
                cmd = f'"{py}" "{os.path.abspath(sys.argv[0])}" --tray'
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


def apply_minutes(db):
    shared().pomodoro.set_times(db.number("focus_minutes", 1, 180), db.number("break_minutes", 1, 60))


class SettingsPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.currency = QLineEdit(db.get("currency"))
        self.currency.setFixedWidth(80)
        self.currency.setMaxLength(4)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(40, 100)
        self.opacity.setValue(db.number("opacity", 40, 100))
        self.opacity.setFixedWidth(220)
        self.op_val = label(f"{self.opacity.value()}%", "muted")
        self.locked = QCheckBox("Keep the widget where it is")
        self.locked.setChecked(db.get("widget_locked") == "1")
        self.autostart = QCheckBox("Open Smart Tracker when you sign in to Windows")
        self.autostart.setChecked(db.get("autostart") == "1")

        self.hotkey = QKeySequenceEdit(QKeySequence(hotkey.current(db)))
        self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setFixedWidth(180)
        self.hotkey.setToolTip("Click here, then press the keys you want")
        self.hotkey_note = label("", "caption", True)
        self.hotkey_note.hide()
        self.focus = self.minutes("focus_minutes", 180)
        self.rest = self.minutes("break_minutes", 60)
        self.updates = QCheckBox("Tell me when a new version is out")
        self.updates.setChecked(db.get("update_check") == "1")
        self.logos = QCheckBox("Download website logos for shortcuts")
        self.logos.setChecked(db.get("site_logos") == "1")

        page = QWidget()
        self.scroller = QScrollArea()
        self.scroller.setWidget(page)
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroller)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(0)
        lay.addWidget(label("Settings", "pageTitle"))
        lay.addSpacing(26)

        def section(title, desc, rows, last=False):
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
            if last:
                return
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
        section("Floating widget", f"{hotkey.current(db)} shows or hides it from anywhere.",
                [("Show or hide", self.hotkey), ("", self.hotkey_note), ("Opacity", opw), ("", self.locked)])
        section("Pomodoro", "A timer that is already running keeps its length.",
                [("Focus", self.focus), ("Break", self.rest)])
        section("General", "Currency is used for every amount in the app.",
                [("Currency symbol", self.currency), ("", self.autostart), ("", self.logos)])

        about = [("Version", label(version.VERSION, "strong"))]
        if version.REPO:
            about.append(("", self.updates))
            self.get_new = text_button("")
            self.get_new.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(updates.page())))
            self.show_update()
            about.append(("", self.get_new))
        backup = text_button("Back up")
        restore = text_button("Restore")
        daily = text_button("Daily backups", ghost=True)
        daily.setToolTip("Open the folder with the automatic backups")
        daily.clicked.connect(self.open_backups)
        backup.clicked.connect(self.backup)
        restore.clicked.connect(self.restore)
        br = QHBoxLayout()
        br.setSpacing(8)
        br.setContentsMargins(0, 0, 0, 0)
        br.addWidget(backup)
        br.addWidget(restore)
        br.addWidget(daily)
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
        head.addWidget(label("Everything is stored on this PC only. It is backed up every day, and the last 7 days are kept.",
                             "caption", True))
        head.addStretch(1)
        g.addLayout(head, 0, 0, 2, 1)
        g.addWidget(brw, 0, 1, 1, 2, Qt.AlignLeft)
        g.addWidget(path, 1, 1, 1, 2, Qt.AlignLeft)
        lay.addLayout(g)
        lay.addSpacing(22)
        lay.addWidget(rule())
        lay.addSpacing(22)
        section("About", "Smart Tracker is free and open source." if version.REPO else "", about, last=True)
        lay.addStretch(1)

        self.currency.editingFinished.connect(lambda: self.save("currency", self.currency.text().strip() or "$"))
        self.opacity.valueChanged.connect(self.on_opacity)
        self.locked.toggled.connect(lambda v: self.save("widget_locked", int(v)))
        self.autostart.toggled.connect(self.on_autostart)
        self.hotkey.editingFinished.connect(self.on_hotkey)
        for w in (self.focus, self.rest):
            w.valueChanged.connect(self.on_minutes)
        self.updates.toggled.connect(lambda v: self.save("update_check", int(v)))
        self.logos.toggled.connect(self.on_logos)

    def on_logos(self, on):
        self.save("site_logos", int(on))
        bus.data_changed.emit()  # fetches any that are missing

    def showEvent(self, e):
        self.show_update()
        super().showEvent(e)

    def show_update(self):
        """A button for the newer version, once one has been found."""
        if version.REPO:
            new = updates.available(self.db)
            self.get_new.setText(f"Get version {new}")
            self.get_new.setHidden(not new)

    def minutes(self, key, most):
        s = QSpinBox()
        s.setRange(1, most)
        s.setSuffix(" min")
        s.setButtonSymbols(QAbstractSpinBox.NoButtons)
        s.setFixedWidth(90)
        s.setValue(self.db.number(key, 1, most))
        return s

    def on_minutes(self):
        self.db.set("focus_minutes", self.focus.value())
        self.db.set("break_minutes", self.rest.value())
        shared().pomodoro.set_times(self.focus.value(), self.rest.value())

    def on_hotkey(self):
        text = self.hotkey.keySequence().toString(QKeySequence.PortableText)
        old = hotkey.current(self.db)
        if text == old and not (hotkey.active and not hotkey.active.ok):
            self.hotkey_note.hide()
            return
        problem = hotkey.choose(self.db, text)
        if problem:
            self.hotkey.setKeySequence(QKeySequence(old))
            self.hotkey_note.setText(problem)
            self.hotkey_note.show()
        else:
            bus.appearance_changed.emit()  # the combination is named in several places

    def open_backups(self):
        d = backups.folder(self.db)
        d.mkdir(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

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
            self.load()  # the tick goes back to what is true

    def backup(self):
        name = f"smart-tracker-backup-{datetime.now():%Y-%m-%d}.db"
        p, _ = QFileDialog.getSaveFileName(self, "Back up data", name, "Smart Tracker backup (*.db)")
        if p:
            try:
                self.db.backup(p)
            except (OSError, ValueError, sqlite3.Error) as e:
                QMessageBox.warning(self, "Couldn't back up", f"Your data was not saved there. Choose another place.\n\n{e}")
                return
            QMessageBox.information(self, "Backed up", f"Your data was saved to\n{p}")

    def restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "Restore from backup", str(backups.folder(self.db)), "Smart Tracker backup (*.db)")
        if not p:
            return
        if QMessageBox.question(self, "Restore backup", "Restoring replaces all current expenses, income, tasks "
                                "and shortcuts with the backup. Restore now?") != QMessageBox.Yes:
            return
        window = self.window()  # this page is rebuilt when the backup has another theme
        try:
            safety = self.restore_from(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(window, "Couldn't restore", str(e))
            return
        QMessageBox.information(window, "Restored", "Your data was restored from the backup.\n\n"
                                f"What you had before was saved to\n{safety}")

    def restore_from(self, path):
        """Restore a backup, keeping a copy of the current data first. Returns where that copy is."""
        safety = self.db.path.with_name(f"before-restore-{datetime.now():%Y-%m-%d-%H%M%S}.db")
        self.db.backup(safety)
        own = {k: self.db.get(k) for k in ("autostart", "hotkey")}  # belong to this PC, not to the backup
        self.db.restore(path)
        for k, v in own.items():
            self.db.set(k, v)
        self.db.apply_recurring()  # the months since the backup was made
        apply_minutes(self.db)
        self.load()
        bus.data_changed.emit()
        bus.settings_changed.emit()
        bus.appearance_changed.emit()
        return safety

    def load(self):
        """Show the stored settings without saving them back."""
        widgets = (self.currency, self.opacity, self.locked, self.autostart, self.focus, self.rest, self.updates, self.logos)
        for w in widgets:
            w.blockSignals(True)
        self.currency.setText(self.db.get("currency"))
        self.opacity.setValue(self.db.number("opacity", 40, 100))
        self.op_val.setText(f"{self.opacity.value()}%")
        self.locked.setChecked(self.db.get("widget_locked") == "1")
        self.autostart.setChecked(self.db.get("autostart") == "1")
        self.focus.setValue(self.db.number("focus_minutes", 1, 180))
        self.rest.setValue(self.db.number("break_minutes", 1, 60))
        self.updates.setChecked(self.db.get("update_check") == "1")
        self.logos.setChecked(self.db.get("site_logos") == "1")
        for w in widgets:
            w.blockSignals(False)
