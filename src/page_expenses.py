import calendar
import csv
from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget, QAbstractSpinBox, QSizePolicy, QScrollArea, QFrame)

import icons
from common import bus, money, money_short, month_series, week_series
from components import BarChart, Segmented, clear_layout, dialog_buttons, icon_button, label, money_spin, rule, text_button
from income import IncomeListDialog, add_income
from theme import C
from transitions import cross_fade

METHODS = ["Card", "Cash", "UPI", "Bank transfer", "Other"]


def month_add(month, n):
    y, m = map(int, month.split("-"))
    t = y * 12 + (m - 1) + n
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def month_label(month):
    y, m = map(int, month.split("-"))
    return f"{calendar.month_name[m]} {y}"


class ExpenseDialog(QDialog):
    def __init__(self, db, row=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit expense" if row else "Add expense")
        self.setMinimumWidth(420)
        self.amount = money_spin(db)
        self.amount.setValue(row["amount"] if row else 0)
        self.cat = QComboBox()
        self.cat.addItem("Uncategorized", None)
        for c in db.categories():
            self.cat.addItem(c["name"], c["id"])
        self.cat.setCurrentIndex(max(0, self.cat.findData(row["category_id"] if row else db.default_category())))
        self.date = QDateEdit(QDate.fromString(row["date"], "yyyy-MM-dd") if row else QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd d MMM yyyy")
        self.method = QComboBox()
        self.method.setEditable(True)
        self.method.addItems(METHODS)
        self.method.setCurrentText(row["method"] if row else "Card")
        self.note = QLineEdit(row["note"] if row else "")
        self.note.setPlaceholderText("What was it for?")
        self.repeat = QCheckBox("Repeat every month on this date")
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)
        form.addRow("Amount", self.amount)
        form.addRow("Category", self.cat)
        form.addRow("Date", self.date)
        form.addRow("Paid with", self.method)
        form.addRow("Note", self.note)
        if not row:
            form.addRow("", self.repeat)
        bb = dialog_buttons(self, "Save" if row else "Add expense")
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
        return (self.amount.value(), self.cat.currentData(), self.date.date().toString("yyyy-MM-dd"),
                self.note.text().strip(), self.method.currentText().strip())


class CategoryEditDialog(QDialog):
    def __init__(self, db, cat=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit category" if cat else "New category")
        self.setMinimumWidth(360)
        self.color = cat["color"] if cat else "#828282"
        self.name = QLineEdit(cat["name"] if cat else "")
        self.budget = money_spin(db)
        self.budget.setSpecialValueText("No budget")
        self.budget.setValue(cat["budget"] if cat else 0)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)
        form.addRow("Name", self.name)
        form.addRow("Monthly budget", self.budget)
        bb = dialog_buttons(self)
        bb.accepted.connect(lambda: self.name.text().strip() and self.accept())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(18)
        lay.addLayout(form)
        lay.addWidget(bb)

    def values(self):
        return self.name.text().strip(), self.color, self.budget.value()


class CategoriesDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Categories")
        self.setMinimumSize(440, 420)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Category", "Monthly budget"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.itemDoubleClicked.connect(lambda _: self.edit())
        add = text_button("New category", "plus")
        edit = text_button("Edit", "edit", ghost=True)
        dele = text_button("Delete", "trash", ghost=True)
        add.clicked.connect(self.add)
        edit.clicked.connect(self.edit)
        dele.clicked.connect(self.delete)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addStretch(1)
        row.addWidget(edit)
        row.addWidget(dele)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addWidget(label("Set a monthly budget to see how close you are on the Expenses page.", "caption", True))
        lay.addWidget(self.table, 1)
        lay.addLayout(row)
        self.reload()

    def reload(self):
        cats = self.db.categories()
        self.table.setRowCount(len(cats))
        for i, c in enumerate(cats):
            a = QTableWidgetItem(c["name"])
            a.setData(Qt.UserRole, dict(c))
            b = QTableWidgetItem(money(self.db, c["budget"]) if c["budget"] else "None")
            b.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(i, 0, a)
            self.table.setItem(i, 1, b)

    def _current(self):
        r = self.table.currentRow()
        return self.table.item(r, 0).data(Qt.UserRole) if r >= 0 else None

    def add(self):
        d = CategoryEditDialog(self.db, parent=self)
        if d.exec():
            try:
                self.db.add_category(*d.values())
            except Exception:  # noqa: BLE001
                QMessageBox.warning(self, "Category exists", "A category with that name already exists.")
            self.reload()
            bus.data_changed.emit()

    def edit(self):
        c = self._current()
        if not c:
            return
        d = CategoryEditDialog(self.db, c, self)
        if d.exec():
            try:
                self.db.update_category(c["id"], *d.values())
            except Exception:  # noqa: BLE001
                QMessageBox.warning(self, "Category exists", "A category with that name already exists.")
            self.reload()
            bus.data_changed.emit()

    def delete(self):
        c = self._current()
        if c and QMessageBox.question(self, "Delete category", f"Delete “{c['name']}”? Its expenses are kept "
                                      "and marked Uncategorized.") == QMessageBox.Yes:
            self.db.delete_category(c["id"])
            self.reload()
            bus.data_changed.emit()


class RecurringDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Recurring expenses")
        self.setMinimumSize(520, 360)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Note", "Category", "Day", "Amount"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(36)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2, 3):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        stop = text_button("Stop repeating", "trash", ghost=True)
        stop.clicked.connect(self.delete)
        row = QHBoxLayout()
        row.addWidget(label("To add one, tick “Repeat every month” when adding an expense.", "caption"))
        row.addStretch(1)
        row.addWidget(stop)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addWidget(self.table, 1)
        lay.addLayout(row)
        self.reload()

    def reload(self):
        rows = self.db.recurring()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["note"] or "No note", r["cat_name"] or "Uncategorized", f"Day {r['day']}",
                    money(self.db, r["amount"])]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setData(Qt.UserRole, r["id"])
                self.table.setItem(i, j, it)

    def delete(self):
        r = self.table.currentRow()
        if r >= 0:
            self.db.delete_recurring(self.table.item(r, 0).data(Qt.UserRole))
            self.reload()


class ExpensesPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.month = self.this_month = date.today().strftime("%Y-%m")

        prev = icon_button("chev_left", "Previous month")
        nxt = icon_button("chev_right", "Next month")
        prev.clicked.connect(lambda: cross_fade(self, lambda: self.shift(-1)))
        nxt.clicked.connect(lambda: cross_fade(self, lambda: self.shift(1)))
        self.mlabel = label("", "section")
        self.mlabel.setMinimumWidth(130)
        self.mlabel.setAlignment(Qt.AlignCenter)
        add = text_button("Add expense", "plus", primary=True)
        add.clicked.connect(self.add)
        # secondary actions live in the header; they drop their labels when the window is narrow
        inc = text_button("Add income", "plus")
        inc.clicked.connect(lambda: add_income(self.db, self))
        cats = text_button("Categories", "tag", ghost=True)
        rec = text_button("Recurring", "repeat", ghost=True)
        exp = text_button("Export", "export", ghost=True)
        cats.clicked.connect(lambda: CategoriesDialog(self.db, self).exec())
        rec.clicked.connect(lambda: RecurringDialog(self.db, self).exec())
        exp.clicked.connect(self.export)
        self.actions = [(cats, "Categories", "Categories and budgets"), (rec, "Recurring", "Recurring expenses"),
                        (exp, "Export", "Export all expenses to a CSV file")]
        self.income_button = inc
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(label("Expenses", "pageTitle"))
        top.addSpacing(20)
        top.addWidget(prev)
        top.addWidget(self.mlabel)
        top.addWidget(nxt)
        top.addStretch(1)
        for b, _, _ in self.actions:
            top.addWidget(b)
        top.addSpacing(8)
        top.addWidget(inc)
        top.addSpacing(4)
        top.addWidget(add)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search expenses")
        self.search.setMinimumWidth(150)
        self.search.addAction(icons.icon("search", C["faint"], 16), QLineEdit.LeadingPosition)
        self.catf = QComboBox()
        self.catf.setMinimumWidth(140)
        self.catf.setMaximumWidth(220)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(self.search, 3)
        bar.addWidget(self.catf, 2)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Date", "Category", "Note", "Paid with", "Amount"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setFocusPolicy(Qt.StrongFocus)
        delete_key = QShortcut(QKeySequence(Qt.Key_Delete), self.table)
        delete_key.setContext(Qt.WidgetShortcut)
        delete_key.activated.connect(self.delete)
        h = self.table.horizontalHeader()
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        for i in (0, 1, 3, 4):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.table.horizontalHeaderItem(4).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.menu)
        self.table.itemDoubleClicked.connect(lambda _: self.edit())
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.empty.setContentsMargins(4, 12, 4, 0)
        self.empty.setSizePolicy(self.empty.sizePolicy().horizontalPolicy(), QSizePolicy.Expanding)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addLayout(bar)
        left.addWidget(self.table, 1)
        left.addWidget(self.empty)

        # summary column
        self.period = Segmented(["Week", "Month"], 1)
        self.period.changed.connect(lambda _: cross_fade(self.summary_col, self.refresh))
        self.inc_value, self.spent_value = label("", "strong"), label("", "strong")
        self.total = label("", "figure")
        self.total_cap = label("", "caption")
        self.delta = label("", "caption", True)
        see = text_button("See income", ghost=True)
        see.clicked.connect(self.show_income)
        self.chart = BarChart(150)
        self.cats = QGridLayout()
        self.cats.setHorizontalSpacing(10)
        self.cats.setVerticalSpacing(4)
        self.cats.setColumnStretch(0, 1)
        right = QVBoxLayout()
        right.setSpacing(6)
        head = QHBoxLayout()
        self.period_label = label("", "section")
        head.addWidget(self.period_label)
        head.addStretch(1)
        head.addWidget(self.period)
        right.addLayout(head)
        right.addSpacing(8)
        for name, value in (("Income", self.inc_value), ("Spent", self.spent_value)):
            line = QHBoxLayout()
            line.addWidget(label(name, "muted"))
            line.addStretch(1)
            line.addWidget(value)
            right.addLayout(line)
        right.addSpacing(6)
        right.addWidget(rule())
        right.addSpacing(6)
        right.addWidget(self.total_cap)
        right.addWidget(self.total)
        right.addWidget(self.delta)
        right.addWidget(see, 0, Qt.AlignLeft)
        right.addSpacing(12)
        right.addWidget(label("Daily", "section"))
        right.addSpacing(4)
        right.addWidget(self.chart)
        right.addSpacing(18)
        right.addWidget(label("By category", "section"))
        right.addSpacing(6)
        right.addLayout(self.cats)
        right.addStretch(1)
        inner = QWidget()
        inner.setLayout(right)
        rw = QScrollArea()  # scrolls when the window is short
        rw.setWidget(inner)
        rw.setWidgetResizable(True)
        rw.setFrameShape(QFrame.NoFrame)
        rw.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rw.setFixedWidth(330)
        self.summary_col = rw
        right.setContentsMargins(24, 0, 10, 0)

        body = QHBoxLayout()
        body.setSpacing(0)
        body.addLayout(left, 1)
        sep = QFrame()
        sep.setObjectName("vrule")
        body.addSpacing(24)
        body.addWidget(sep)
        body.addWidget(rw)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(18)
        lay.addLayout(top)
        lay.addLayout(body, 1)

        self.search.textChanged.connect(self.refresh)
        self.catf.currentIndexChanged.connect(self.refresh)
        bus.data_changed.connect(self.refresh)
        bus.settings_changed.connect(self.refresh)
        self.refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < 960
        self.income_button.setText("Income" if narrow else "Add income")
        for b, text, tip in self.actions:
            b.setText("" if narrow else text)
            b.setToolTip(tip)
        self.summary_col.setFixedWidth(290 if narrow else 330)
        self.table.setColumnHidden(3, self.width() < 900)  # "Paid with" gives way to the note

    def shift(self, n):
        self.month = month_add(self.month, n)
        self.refresh()

    def refresh(self):
        now = date.today().strftime("%Y-%m")
        if now != self.this_month:  # a new month began while the app was open
            if self.month == self.this_month:
                self.month = now
            self.this_month = now
        db = self.db
        self.mlabel.setText(month_label(self.month))
        cur = self.catf.currentData()
        self.catf.blockSignals(True)
        self.catf.clear()
        self.catf.addItem("All categories", None)
        for c in db.categories():
            self.catf.addItem(c["name"], c["id"])
        self.catf.setCurrentIndex(max(self.catf.findData(cur), 0))
        self.catf.blockSignals(False)

        rows = db.expenses(self.month, self.catf.currentData(), self.search.text().strip())
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            d = date.fromisoformat(r["date"])
            cells = [f"{d.strftime('%a')} {d.day} {d.strftime('%b')}", r["cat_name"] or "Uncategorized",
                     r["note"], r["method"], money(db, r["amount"])]
            for j, txt in enumerate(cells):
                it = QTableWidgetItem(txt)
                if j == 4:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    it.setForeground(QColor(C["strong"]))
                if j in (0, 3):
                    it.setForeground(QColor(C["muted"]))
                if j == 0:
                    it.setData(Qt.UserRole, dict(r))
                self.table.setItem(i, j, it)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        filtered = self.search.text().strip() or self.catf.currentIndex() > 0
        self.empty.setText("No expenses match these filters." if filtered else
                           "No expenses in this month yet. Use Add expense to record one.")
        if not rows:
            self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)

        week = self.period.index == 0
        start, end = self.period_range()
        spent = db.range_total(start, end)
        income = db.income_total(start, end)
        name = "This week" if week else month_label(self.month)
        self.period_label.setText(name)
        self.inc_value.setText(money(db, income))
        self.spent_value.setText(money(db, spent))
        when_text = "this week" if week else f"in {month_label(self.month)}"
        if not income:
            self.total_cap.setText("Remaining")
            self.total.setText("Not set")
        else:
            self.total_cap.setText("Remaining" if income >= spent else "Spent more than you received")
            self.total.setText(money(db, income - spent))
        note = [] if income else [f"Add income to see what you have left {when_text}."]
        today = date.today()
        if week:
            monday = today - timedelta(days=today.weekday())
            before = db.range_total((monday - timedelta(days=7)).isoformat(), (today - timedelta(days=7)).isoformat())
            now, what = db.range_total(monday.isoformat(), today.isoformat()), "this point last week"
        else:
            prev_m = month_add(self.month, -1)
            now, before = spent, db.month_total(prev_m)
            what = calendar.month_name[int(prev_m[5:])]
            if self.month == today.strftime("%Y-%m") and today.day < calendar.monthrange(today.year, today.month)[1]:
                py, pm = map(int, prev_m.split("-"))
                last = min(today.day, calendar.monthrange(py, pm)[1])
                before = db.range_total(f"{prev_m}-01", f"{prev_m}-{last:02d}")
                now, what = db.range_total(f"{self.month}-01", today.isoformat()), f"this point in {what}"
        if before > 0:
            diff = now - before
            note.append(f"Spending is {money(db, abs(diff))} {'higher' if diff > 0 else 'lower'} than {what}.")
        self.delta.setText(" ".join(note))
        self.delta.setVisible(bool(note))

        vals, labs, tips, hi = week_series(db) if week else month_series(db, self.month)
        self.chart.set_data(vals, labs, tips, hi, lambda v: money(db, v))

        clear_layout(self.cats)
        by_cat = db.by_category(start, end)
        used = {c["id"] for c in by_cat}
        top = max([c["total"] for c in by_cat] + [1])
        rows_out = [(c["name"], c["total"], 0 if week else c["budget"] or 0) for c in by_cat]  # budgets are monthly
        for c in db.categories():  # categories with a budget but no spending yet
            if not week and c["budget"] and c["id"] not in used:
                rows_out.append((c["name"], 0, c["budget"]))
        if not rows_out:
            self.cats.addWidget(label("Spending by category appears here.", "muted"), 0, 0, 1, 2)
        for i, (name, amt, budget) in enumerate(rows_out):
            n = label(name)
            a = label(money(db, amt) + (f" of {money_short(db, budget)}" if budget else ""), "muted")
            a.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            ratio = amt / budget if budget else amt / top
            bar.setValue(int(min(1, ratio) * 1000))
            if budget and amt > budget:
                bar.setObjectName("over")
                a.setText(f"{money(db, amt - budget)} over {money_short(db, budget)}")
                a.setObjectName("strong")
            self.cats.addWidget(n, i * 2, 0)
            self.cats.addWidget(a, i * 2, 1)
            self.cats.addWidget(bar, i * 2 + 1, 0, 1, 2)
            self.cats.setRowMinimumHeight(i * 2 + 1, 14)

    def period_range(self):
        """First and last day shown in the summary: this week, or the month being viewed."""
        if self.period.index == 0:
            monday = date.today() - timedelta(days=date.today().weekday())
            return monday.isoformat(), (monday + timedelta(days=6)).isoformat()
        return f"{self.month}-01", f"{self.month}-31"

    def show_income(self):
        start, end = self.period_range()
        title = "this week" if self.period.index == 0 else month_label(self.month)
        IncomeListDialog(self.db, start, end, title, self).exec()

    def selected(self):
        r = self.table.currentRow()
        return self.table.item(r, 0).data(Qt.UserRole) if r >= 0 else None

    def add(self):
        d = ExpenseDialog(self.db, parent=self)
        if d.exec():
            v = d.values()
            self.db.add_expense(*v)
            self.db.set("last_category", v[1] or "")
            if d.repeat.isChecked():
                self.db.add_recurring(v[0], v[1], v[3], v[4], int(v[2][8:10]), v[2][:7])
                self.db.apply_recurring()  # a back-dated repeat fills in the months since
            bus.data_changed.emit()

    def edit(self):
        r = self.selected()
        if not r:
            return
        d = ExpenseDialog(self.db, row=r, parent=self)
        if d.exec():
            self.db.update_expense(r["id"], *d.values())
            bus.data_changed.emit()

    def delete(self):
        r = self.selected()
        if r and QMessageBox.question(self, "Delete expense",
                                      f"Delete {money(self.db, r['amount'])} on {r['date']}?") == QMessageBox.Yes:
            self.db.delete_expense(r["id"])
            bus.data_changed.emit()

    def menu(self, pos):
        if not self.table.itemAt(pos):
            return
        m = QMenu(self)
        a_e = m.addAction(icons.icon("edit", C["muted"], 14), "Edit")
        a_d = m.addAction(icons.icon("trash", C["muted"], 14), "Delete")
        act = m.exec(self.table.viewport().mapToGlobal(pos))
        if act == a_e:
            self.edit()
        elif act == a_d:
            self.delete()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export expenses", "expenses.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["Date", "Category", "Note", "Paid with", "Amount"])
                for r in self.db.expenses():
                    w.writerow([r["date"], r["cat_name"] or "Uncategorized", r["note"], r["method"],
                                f"{r['amount']:.2f}"])
        except OSError as e:
            QMessageBox.warning(self, "Couldn't export", f"The file couldn't be saved. If it is open in Excel, close it "
                                f"and try again.\n\n{e}")
            return
        QMessageBox.information(self, "Exported", f"All expenses were exported to\n{path}")
