from datetime import date, datetime

from PySide6.QtCore import QDate, QSize, QTime, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMenu,
                               QMessageBox, QTextEdit, QTimeEdit, QVBoxLayout, QWidget)

import icons
from common import bus, toggle_task
from components import Segmented, TaskList, dialog_buttons, label, text_button
from theme import C
from transitions import cross_fade

PRIORITIES = [("Low", 0), ("Normal", 1), ("High", 2)]
REPEATS = [("Doesn't repeat", ""), ("Every day", "daily"), ("Every week", "weekly"), ("Every month", "monthly")]


def due_text(due):
    """Human friendly due string, plus whether it is overdue."""
    if not due:
        return "", False
    has_time = len(due) > 10
    dt = datetime.strptime(due, "%Y-%m-%d %H:%M" if has_time else "%Y-%m-%d")
    d = dt.date()
    diff = (d - date.today()).days
    text = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(diff, f"{dt.strftime('%a')} {d.day} {dt.strftime('%b')}")
    if has_time:
        text += dt.strftime(" %H:%M")
    overdue = dt < datetime.now() if has_time else d < date.today()
    return text, overdue


class TaskDialog(QDialog):
    def __init__(self, db, task=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit task" if task else "New task")
        self.setMinimumWidth(460)
        self.title = QLineEdit(task["title"] if task else "")
        self.title.setPlaceholderText("What needs doing?")
        self.notes = QTextEdit()
        self.notes.setAcceptRichText(False)
        self.notes.setPlainText(task["notes"] if task else "")
        self.notes.setPlaceholderText("Notes")
        self.notes.setFixedHeight(72)
        self.list = QComboBox()
        self.list.setEditable(True)
        self.list.addItems(db.list_names())
        self.list.setCurrentText(task["list_name"] if task else "Personal")
        self.prio = QComboBox()
        for n, v in PRIORITIES:
            self.prio.addItem(n, v)
        self.prio.setCurrentIndex(task["priority"] if task else 1)
        self.repeat = QComboBox()
        for n, v in REPEATS:
            self.repeat.addItem(n, v)
        if task and task["repeat"] in [v for _, v in REPEATS]:
            self.repeat.setCurrentIndex([v for _, v in REPEATS].index(task["repeat"]))

        self.has_due = QCheckBox("Due")
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd d MMM yyyy")
        self.has_time = QCheckBox("at")
        self.time = QTimeEdit(QTime(9, 0))
        self.time.setDisplayFormat("HH:mm")
        self.time.setButtonSymbols(QTimeEdit.NoButtons)
        due = task["due"] if task else date.today().isoformat()
        if due:
            self.has_due.setChecked(True)
            self.date.setDate(QDate.fromString(due[:10], "yyyy-MM-dd"))
            if len(due) > 10:
                self.has_time.setChecked(True)
                self.time.setTime(QTime.fromString(due[11:], "HH:mm"))
        drow = QHBoxLayout()
        drow.setSpacing(8)
        for w in (self.has_due, self.date, self.has_time, self.time):
            drow.addWidget(w)
        drow.addStretch(1)
        self.has_due.toggled.connect(self._sync)
        self.has_time.toggled.connect(self._sync)
        self._sync()

        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)
        form.addRow("Task", self.title)
        form.addRow("Notes", self.notes)
        form.addRow("Date", drow)
        form.addRow("Repeat", self.repeat)
        form.addRow("List", self.list)
        form.addRow("Priority", self.prio)
        bb = dialog_buttons(self, "Save task" if task else "Add task")
        bb.accepted.connect(self._ok)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(18)
        lay.addLayout(form)
        lay.addWidget(bb)

    def _sync(self):
        on = self.has_due.isChecked()
        self.date.setEnabled(on)
        self.has_time.setEnabled(on)
        self.time.setEnabled(on and self.has_time.isChecked())

    def _ok(self):
        if not self.title.text().strip():
            self.title.setFocus()
            self.title.setPlaceholderText("Enter a task name to save")
            return
        self.accept()

    def values(self):
        due = None
        if self.has_due.isChecked():
            due = self.date.date().toString("yyyy-MM-dd")
            if self.has_time.isChecked():
                due += " " + self.time.time().toString("HH:mm")
        return (self.title.text().strip(), self.notes.toPlainText().strip(),
                self.list.currentText().strip() or "Personal", self.prio.currentData(), due,
                self.repeat.currentData())


def task_menu(parent, db, tid, pos):
    t = db.task(tid)
    if not t:
        return
    m = QMenu(parent)
    a_e = m.addAction(icons.icon("edit", C["muted"], 14), "Edit")
    a_d = m.addAction(icons.icon("trash", C["muted"], 14), "Delete")
    act = m.exec(pos)
    if act == a_e:
        edit_task(parent, db, tid)
    elif act == a_d:
        if QMessageBox.question(parent, "Delete task", f"Delete “{t['title']}”?") == QMessageBox.Yes:
            db.delete_task(tid)
            bus.data_changed.emit()


def edit_task(parent, db, tid):
    t = db.task(tid)
    if not t:
        return
    d = TaskDialog(db, task=t, parent=parent)
    if d.exec():
        db.update_task(tid, *d.values())
        bus.data_changed.emit()


class TodoPage(QWidget):
    VIEWS = [("Today", "today"), ("Upcoming", "upcoming"), ("All", "all"), ("Done", "completed")]
    EMPTY = {"today": "Nothing due today. Add a task above.", "upcoming": "No upcoming tasks with a date.",
             "all": "No open tasks.", "completed": "Tasks you finish will appear here."}

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.view = Segmented([n for n, _ in self.VIEWS])
        self.view.changed.connect(lambda _: cross_fade(self.list, self.refresh))
        self.listf = QComboBox()
        self.listf.setMinimumWidth(140)
        top = QHBoxLayout()
        top.addWidget(label("Tasks", "pageTitle"))
        top.addStretch(1)
        top.addWidget(self.view)
        top.addSpacing(8)
        top.addWidget(self.listf)

        self.quick = QLineEdit()
        self.quick.setPlaceholderText("Add a task for today, then press Enter")
        self.quick.addAction(icons.icon("plus", C["muted"], 16), QLineEdit.LeadingPosition)
        self.quick.returnPressed.connect(self.quick_add)
        detail = text_button("New task", "plus", primary=True)
        detail.clicked.connect(self.add_detailed)
        qrow = QHBoxLayout()
        qrow.setSpacing(8)
        qrow.addWidget(self.quick, 1)
        qrow.addWidget(detail)

        self.count = label("", "caption")
        self.list = TaskList()
        self.list.setMaximumWidth(900)
        self.list.toggled.connect(self.on_toggle)
        self.list.open_requested.connect(lambda tid: edit_task(self, self.db, tid))
        self.list.menu_requested.connect(lambda tid, pos: task_menu(self, self.db, tid, pos))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(14)
        lay.addLayout(top)
        lay.addLayout(qrow)
        lay.addWidget(self.count)
        lay.addWidget(self.list, 1)

        self.listf.currentIndexChanged.connect(self.refresh)
        bus.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cur = self.listf.currentText()
        self.listf.blockSignals(True)
        self.listf.clear()
        self.listf.addItem("All lists")
        self.listf.addItems(self.db.list_names())
        self.listf.setCurrentIndex(max(self.listf.findText(cur), 0))
        self.listf.blockSignals(False)
        lname = self.listf.currentText() if self.listf.currentIndex() > 0 else None
        view = self.VIEWS[self.view.index][1]
        rows = self.db.tasks(view, lname)
        self.list.empty_text = self.EMPTY[view]
        self.list.set_tasks(rows)
        n = len(rows)
        self.count.setText(f"{n} completed" if view == "completed" else f"{n} open" if n else "")

    def on_toggle(self, tid, done):
        toggle_task(self.db, tid, done)

    def quick_add(self):
        t = self.quick.text().strip()
        if t:
            self.db.add_task(t, due=date.today().isoformat())
            self.quick.clear()
            bus.data_changed.emit()

    def add_detailed(self):
        d = TaskDialog(self.db, parent=self)
        if d.exec():
            self.db.add_task(*d.values())
            bus.data_changed.emit()
