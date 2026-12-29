import os
import re

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QMenu, QMessageBox, QSizePolicy, QVBoxLayout,
                               QWidget)

import icons
from common import bus, default_name, is_url, open_target, plain, shortcut_icon
from components import Segmented, dialog_buttons, label, text_button
from theme import C


KINDS = ["Website", "File or app", "Folder"]
PLACEHOLDERS = ["youtube.com or https://mail.google.com", r"C:\Users\you\Documents\report.xlsx",
                r"C:\Users\you\Downloads"]
HINTS = ["Paste any web address. https:// is added for you if it's missing.",
         "Choose a document or a program (.exe or shortcut).", "Choose a folder to open in File Explorer."]


def normalize_url(text):
    t = text.strip()
    if not t:
        return t
    if "://" not in t and not t.lower().startswith("mailto:"):
        local = re.match(r"(localhost|127\.0\.0\.1)([:/]|$)", t, re.I)  # programs you run yourself rarely have https
        t = ("http://" if local else "https://") + t
    return t


class ShortcutDialog(QDialog):
    def __init__(self, db, row=None, target="", group="General", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit shortcut" if row else "New shortcut")
        self.setMinimumWidth(520)
        start = target or (row["target"] if row else "")
        kind = 0 if (not start or is_url(start)) else (2 if os.path.isdir(start) else 1)

        self.kind = Segmented(KINDS, kind)
        self.kind.changed.connect(self._sync)
        self.kind.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.target = QLineEdit(start)
        self.browse = text_button("Choose")
        self.browse.clicked.connect(self._pick)
        trow = QHBoxLayout()
        trow.setSpacing(6)
        trow.addWidget(self.target, 1)
        trow.addWidget(self.browse)
        self.hint = label("", "caption", True)
        self.error = label("", "strong")
        self.error.setStyleSheet("font-size:9pt")
        self.error.hide()

        self.name = QLineEdit(row["name"] if row else "")
        self.name.setPlaceholderText("Optional, uses the site or file name")
        self.group = QComboBox()
        self.group.setEditable(True)
        self.group.addItems(sorted(set(db.shortcut_groups()) | {"General", "Work", "Personal"}))
        self.group.setCurrentText(row["group_name"] if row else group)
        self.pinned = QCheckBox("Pin to the widget and Overview")
        self.pinned.setChecked(bool(row["pinned"]) if row else True)

        tcol = QVBoxLayout()
        tcol.setSpacing(6)
        tcol.addLayout(trow)
        tcol.addWidget(self.hint)
        tcol.addWidget(self.error)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)
        form.addRow("Type", self.kind)
        form.addRow("Opens", tcol)
        form.addRow("Name", self.name)
        form.addRow("Group", self.group)
        form.addRow("", self.pinned)
        bb = dialog_buttons(self, "Save" if row else "Add shortcut")
        bb.accepted.connect(self._ok)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(18)
        lay.addLayout(form)
        lay.addWidget(bb)
        self._sync()
        self.target.setFocus()

    def _sync(self, *_):
        k = self.kind.index
        self.target.setPlaceholderText(PLACEHOLDERS[k])
        self.hint.setText(HINTS[k])
        self.browse.setVisible(k != 0)
        self.error.hide()

    def _pick(self):
        if self.kind.index == 2:
            p = QFileDialog.getExistingDirectory(self, "Choose a folder")
        else:
            p, _ = QFileDialog.getOpenFileName(self, "Choose a file or program")
        if p:
            self.target.setText(p.replace("/", "\\"))

    def _ok(self):
        t = self.target.text().strip()
        msg = ""
        if not t:
            msg = "Enter a web address." if self.kind.index == 0 else "Choose what this shortcut opens."
        elif self.kind.index == 0:
            host = normalize_url(t).split("://", 1)[-1].split("/")[0]
            if "." not in host and not host.startswith("localhost") and not t.lower().startswith("mailto:"):
                msg = "That doesn't look like a web address. Try something like youtube.com."
            else:
                self.target.setText(normalize_url(t))
        elif not os.path.exists(t):
            msg = "Nothing exists at that location. Use Choose to pick it."
        if msg:
            self.error.setText(msg)
            self.error.show()
            self.target.setFocus()
            return
        self.accept()

    def values(self):
        t = self.target.text().strip()
        return (self.name.text().strip() or default_name(t), t,
                self.group.currentText().strip() or "General", int(self.pinned.isChecked()))


def place_below(d, parent):
    """A window opened from the widget or its shortcut grid goes underneath them and in front, never behind."""
    host = parent.window() if parent else None
    if not host or not host.windowFlags() & Qt.WindowStaysOnTopHint:
        return
    d.setWindowFlag(Qt.WindowStaysOnTopHint)
    d.adjustSize()
    g = host.frameGeometry()
    a = (QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()).availableGeometry()
    w, h = max(d.width(), d.minimumWidth()), d.height() + 40  # with its title bar
    x = max(a.left(), min(g.center().x() - w // 2, a.right() + 1 - w))
    if g.bottom() + 8 + h <= a.bottom():
        y = g.bottom() + 8
    elif g.top() - 8 - h >= a.top():  # no room underneath
        y = g.top() - 8 - h
    else:  # nor above: beside it
        y = max(a.top(), min(g.top(), a.bottom() + 1 - h))
        x = g.left() - 8 - w if g.left() - 8 - w >= a.left() else min(g.right() + 8, a.right() + 1 - w)
    d.move(x, y)


def add_shortcut(parent, db, group="General"):
    d = ShortcutDialog(db, group=group, parent=parent)
    place_below(d, parent)
    if d.exec():
        db.add_shortcut(*d.values())
        bus.data_changed.emit()


def remove_shortcut(parent, db, r):
    box = QMessageBox(QMessageBox.Question, "Remove shortcut", f"Remove “{r['name']}” from Smart Tracker?\n"
                      "The app, file or website itself is not touched.", QMessageBox.Yes | QMessageBox.No, parent)
    box.setTextFormat(Qt.PlainText)
    place_below(box, parent)
    if box.exec() == QMessageBox.Yes:
        db.delete_shortcut(r["id"])
        bus.data_changed.emit()


def shortcut_menu(parent, db, r, pos):
    """Right-click menu for one shortcut, wherever it is shown."""
    m = QMenu(parent)
    a_open = m.addAction(icons.icon("expand", C["muted"], 14), "Open")
    a_pin = m.addAction(icons.icon("dot", C["muted"], 14), "Unpin" if r["pinned"] else "Pin to widget")
    a_edit = m.addAction(icons.icon("edit", C["muted"], 14), "Edit")
    m.addSeparator()
    a_del = m.addAction(icons.icon("trash", C["muted"], 14), "Remove")
    act = m.exec(pos)
    if act is None:
        return
    if act == a_open:
        open_target(parent, r["target"])
    elif act == a_pin:
        db.update_shortcut(r["id"], r["name"], r["target"], r["group_name"], 0 if r["pinned"] else 1)
        bus.data_changed.emit()
    elif act == a_edit:
        d = ShortcutDialog(db, row=r, parent=parent)
        place_below(d, parent)
        if d.exec():
            db.update_shortcut(r["id"], *d.values())
            bus.data_changed.emit()
    elif act == a_del:
        remove_shortcut(parent, db, r)


class ShortcutList(QListWidget):
    launched = Signal(object)
    dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("tiles")
        self.setViewMode(QListView.IconMode)
        self.setIconSize(QSize(26, 26))
        self.setGridSize(QSize(142, 100))
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setWordWrap(True)
        self.setUniformItemSizes(True)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        item = self.itemAt(e.position().toPoint())
        super().mouseReleaseEvent(e)
        if item and e.button() == Qt.LeftButton:
            self.launched.emit(item)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        out = [u.toLocalFile().replace("/", "\\") if u.isLocalFile() else u.toString() for u in e.mimeData().urls()]
        if out:
            self.dropped.emit(out)
            e.acceptProposedAction()


class ShortcutsPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.search.addAction(icons.icon("search", C["faint"], 16), QLineEdit.LeadingPosition)
        self.search.setMaximumWidth(260)
        self.group = QComboBox()
        self.group.setMinimumWidth(140)
        add = text_button("Add shortcut", "plus", primary=True)
        add.clicked.connect(self.add)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Shortcuts", "pageTitle"))
        top.addStretch(1)
        top.addWidget(self.search)
        top.addWidget(self.group)
        self.removing = text_button("Remove", "trash")
        self.removing.setCheckable(True)
        self.removing.toggled.connect(self.set_removing)
        top.addWidget(self.removing)
        top.addWidget(add)

        self.list = ShortcutList()
        self.list.launched.connect(self.on_click)
        QShortcut(QKeySequence(QKeySequence.Delete), self.list, self.remove_selected, context=Qt.WidgetShortcut)
        self.list.dropped.connect(self.on_drop)
        self.list.customContextMenuRequested.connect(self.menu)
        self.empty = label("Add the files, folders and sites you open every day. "
                           "You can also drag them onto this page.", "muted", True)
        self.hint = label("", "caption")
        self.set_removing(False)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(14)
        lay.addLayout(top)
        lay.addWidget(self.empty)
        lay.addWidget(self.list, 1)
        lay.addWidget(self.hint)

        self.search.textChanged.connect(self.refresh)
        self.group.currentIndexChanged.connect(self.refresh)
        bus.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cur = self.group.currentText()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem("All groups")
        self.group.addItems(self.db.shortcut_groups())
        self.group.setCurrentIndex(max(self.group.findText(cur), 0))
        self.group.blockSignals(False)
        grp = self.group.currentText() if self.group.currentIndex() > 0 else None
        self.list.clear()
        rows = self.db.shortcuts(grp, self.search.text().strip())
        for r in rows:
            it = QListWidgetItem(shortcut_icon(r, 26), r["name"])
            it.setData(Qt.UserRole, dict(r))
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            it.setToolTip(plain(f"{r['target']}\n{r['group_name']}{', pinned' if r['pinned'] else ''}"))
            it.setSizeHint(QSize(142, 100))
            self.list.addItem(it)
        self.empty.setVisible(not rows and not self.search.text())

    def set_removing(self, on):
        self.removing.setText("Done" if on else "Remove")
        self.hint.setText("Click a shortcut to remove it. Click Done when you have finished." if on else
                          "Click to open. Right-click to edit, pin or remove. Drag files, folders or links here to add them.")

    def on_click(self, item):
        r = item.data(Qt.UserRole)
        if self.removing.isChecked():
            remove_shortcut(self, self.db, r)
        else:
            open_target(self, r["target"])

    def remove_selected(self):
        item = self.list.currentItem()
        if item:
            remove_shortcut(self, self.db, item.data(Qt.UserRole))

    def hideEvent(self, e):
        self.removing.setChecked(False)  # leaving the page ends removing
        super().hideEvent(e)

    def _current_group(self):
        return self.group.currentText() if self.group.currentIndex() > 0 else "General"

    def add(self):
        add_shortcut(self, self.db, self._current_group())

    def on_drop(self, targets):
        for t in targets:
            self.db.add_shortcut(default_name(t), t, self._current_group(), 0)
        bus.data_changed.emit()

    def menu(self, pos):
        it = self.list.itemAt(pos)
        if it:
            shortcut_menu(self, self.db, it.data(Qt.UserRole), self.list.viewport().mapToGlobal(pos))
