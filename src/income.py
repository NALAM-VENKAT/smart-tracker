"""Adding, changing and removing income."""
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QAbstractItemView, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLineEdit,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from common import bus, money
from components import dialog_buttons, money_spin, text_button


class IncomeDialog(QDialog):
    def __init__(self, db, row=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit income" if row else "Add income")
        self.setMinimumWidth(420)
        self.amount = money_spin(db)
        self.amount.setValue(row["amount"] if row else 0)
        self.date = QDateEdit(QDate.fromString(row["date"], "yyyy-MM-dd") if row else QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd d MMM yyyy")
        self.note = QLineEdit(row["note"] if row else "")
        self.note.setPlaceholderText("Salary, freelance, gift")
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)
        form.addRow("Amount", self.amount)
        form.addRow("Date", self.date)
        form.addRow("From", self.note)
        bb = dialog_buttons(self, "Save" if row else "Add income")
        bb.accepted.connect(self._ok)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(18)
        lay.addLayout(form)
        lay.addWidget(bb)
        self.amount.setFocus()
        self.amount.selectAll()

    def _ok(self):
        if self.amount.value() <= 0:
            self.amount.setFocus()
            self.amount.selectAll()
            return
        self.accept()

    def values(self):
        return self.amount.value(), self.date.date().toString("yyyy-MM-dd"), self.note.text().strip()


def add_income(db, parent):
    d = IncomeDialog(db, parent=parent)
    from page_shortcuts import place_below  # here to keep the import order simple
    place_below(d, parent)
    if d.exec():
        db.add_income(*d.values())
        bus.data_changed.emit()


class IncomeListDialog(QDialog):
    def __init__(self, db, start, end, title, parent=None):
        super().__init__(parent)
        self.db, self.start, self.end = db, start, end
        self.setWindowTitle(f"Income, {title}")
        self.setMinimumSize(520, 360)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Date", "From", "Amount"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda _: self.edit())
        add = text_button("Add income", "plus")
        edit = text_button("Edit", "edit", ghost=True)
        remove = text_button("Delete", "trash", ghost=True)
        add.clicked.connect(self.add)
        edit.clicked.connect(self.edit)
        remove.clicked.connect(self.delete)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addStretch(1)
        row.addWidget(edit)
        row.addWidget(remove)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addWidget(self.table, 1)
        lay.addLayout(row)
        self.reload()

    def reload(self):
        rows = self.db.incomes(self.start, self.end)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            day = QDate.fromString(r["date"], "yyyy-MM-dd").toString("ddd d MMM")
            for j, text in enumerate((day, r["note"], money(self.db, r["amount"]))):
                item = QTableWidgetItem(text)
                if j == 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                item.setData(Qt.UserRole, dict(r))
                self.table.setItem(i, j, item)

    def current(self):
        r = self.table.currentRow()
        return self.table.item(r, 0).data(Qt.UserRole) if r >= 0 else None

    def add(self):
        add_income(self.db, self)
        self.reload()

    def edit(self):
        row = self.current()
        if not row:
            return
        d = IncomeDialog(self.db, row=row, parent=self)
        if d.exec():
            self.db.update_income(row["id"], *d.values())
            bus.data_changed.emit()
            self.reload()

    def delete(self):
        row = self.current()
        if row and QMessageBox.question(self, "Delete income",
                                        f"Delete {money(self.db, row['amount'])} on {row['date']}?") == QMessageBox.Yes:
            self.db.delete_income(row["id"])
            bus.data_changed.emit()
            self.reload()
