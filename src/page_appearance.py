"""Settings > Appearance: color themes and font packs."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QMessageBox,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import fonts
import themes
from common import bus
from components import label, rule, text_button
from theme import C, default_family, font

COLS = 4


class ThemeCard(QAbstractButton):
    """A small drawing of the app in one theme, with its name underneath."""
    chosen = Signal(str)

    def __init__(self, key, current):
        super().__init__()
        self.key, self.colors = key, themes.THEMES[key]
        self.setCheckable(True)
        self.setChecked(current)
        self.setText(themes.NAMES[key])
        self.setAccessibleName(themes.NAMES[key])
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(112)
        self.setMinimumWidth(130)
        self.setMaximumWidth(230)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(self._click)

    def _click(self):
        self.setChecked(True)
        self.chosen.emit(self.key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t, on = self.colors, self.isChecked()
        r = QRectF(2, 2, self.width() - 4, 80)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.save()
        p.setClipPath(path)
        p.fillRect(r, QColor(t["bg"]))
        side = QRectF(r.x(), r.y(), 34, r.height())
        p.fillRect(side, QColor(t["raised"]))
        p.setPen(Qt.NoPen)

        def bar(x, y, w, h, color, radius=2):
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(r.x() + x, r.y() + y, w, h), radius, radius)

        for i, c in enumerate(("strong", "muted", "muted")):
            bar(8, 13 + i * 11, 18, 3, t[c])
        x, w = 46, r.width() - 58
        bar(x, 12, w * .46, 5, t["strong"])
        bar(x, 23, w * .72, 3, t["muted"])
        for i, h in enumerate((10, 18, 13, 24, 8)):
            bar(x + i * 11, 66 - h, 7, h, t["accent" if i == 3 else "bar"], 1.5)
        bar(r.width() - 38, 54, 26, 12, t["accent"], 3)
        p.restore()
        ring = C["strong"] if on or self.hasFocus() else C["faint"] if self.underMouse() else C["line2"]
        p.setPen(QPen(QColor(ring), 2 if on else 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 8, 8)
        p.setFont(font(9))
        p.setPen(QColor(C["strong"] if on else C["muted"]))
        name = p.fontMetrics().elidedText(self.text(), Qt.ElideRight, int(r.width()))
        p.drawText(QRectF(2, 86, r.width(), 22), Qt.AlignLeft | Qt.AlignVCenter, name)


class AppearancePage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        current = db.get("theme")
        if current not in themes.THEMES:
            current = themes.DEFAULT

        page = QWidget()
        self.scroller = QScrollArea()
        self.scroller.setWidget(page)
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroller)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 26, 32, 24)
        lay.setSpacing(0)
        lay.addWidget(label("Appearance", "pageTitle"))
        lay.addSpacing(24)

        # font
        self.font_box = QComboBox()
        self.font_box.setMinimumWidth(240)
        self.font_box.addItem(f"{default_family()} (default)", "")
        for name in fonts.families(db):
            self.font_box.addItem(name, name)
        self.font_box.setCurrentIndex(max(0, self.font_box.findData(db.get("font"))))
        self.font_box.activated.connect(lambda _: self.use_font(self.font_box.currentData()))
        add = text_button("Add font pack", "plus")
        add.clicked.connect(self.pick_fonts)
        self.remove = text_button("Remove", "trash", ghost=True)
        self.remove.setVisible(bool(self.font_box.currentData()))
        self.remove.clicked.connect(self.remove_font)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.font_box)
        row.addWidget(add)
        row.addWidget(self.remove)
        row.addStretch(1)
        lay.addWidget(label("Font", "section"))
        lay.addSpacing(3)
        lay.addWidget(label("Add a .zip font pack, or .ttf, .otf and .ttc files. The whole app and the widget use it.",
                            "caption", True))
        lay.addSpacing(12)
        lay.addLayout(row)
        lay.addSpacing(22)
        lay.addWidget(rule())
        lay.addSpacing(22)

        # themes
        self.cards = {}
        rest = [k for k in themes.THEMES if k != themes.DEFAULT]
        dark = [k for k in rest if themes.is_dark(themes.THEMES[k])]
        light = [k for k in rest if k not in dark]
        lay.addWidget(label("Theme", "section"))
        lay.addSpacing(12)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        for c in range(COLS):
            grid.setColumnStretch(c, 1)
        line = 0
        for title, keys in (("", [themes.DEFAULT]), ("Dark", dark), ("Light", light)):
            if title:
                grid.addWidget(label(title, "caption"), line, 0, 1, COLS)
                line += 1
            for i, key in enumerate(keys):
                card = ThemeCard(key, key == current)
                card.chosen.connect(self.use_theme)
                self.cards[key] = card
                grid.addWidget(card, line + i // COLS, i % COLS)
            line += (len(keys) - 1) // COLS + 1
        lay.addLayout(grid)
        lay.addStretch(1)

    def use_theme(self, key):
        for k, card in self.cards.items():
            card.setChecked(k == key)
        if key != self.db.get("theme"):
            self.db.set("theme", key)
            bus.appearance_changed.emit()

    def use_font(self, family):
        if family != self.db.get("font"):
            self.db.set("font", family)
            bus.appearance_changed.emit()

    def pick_fonts(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add font pack", "",
                                                "Font packs and fonts (*.zip *.ttf *.otf *.ttc)")
        if paths:
            self.add_fonts(paths)

    def add_fonts(self, paths):
        try:
            family = fonts.add(self.db, paths)
        except fonts.FontPackError as e:
            QMessageBox.warning(self, "Couldn't add fonts", str(e))
            return
        self.db.set("font", family)
        bus.appearance_changed.emit()

    def remove_font(self):
        found = fonts.pack_of(self.db, self.font_box.currentData())
        if not found:
            self.use_font("")
            return
        names = ", ".join(found[1][:4]) + (f" and {len(found[1]) - 4} more" if len(found[1]) > 4 else "")
        if QMessageBox.question(self, "Remove font pack", f"Remove {names} from Smart Tracker?\n"
                                "The original files you added it from are not touched.") == QMessageBox.Yes:
            fonts.remove(self.db, self.font_box.currentData())
            self.db.set("font", "")
            bus.appearance_changed.emit()
