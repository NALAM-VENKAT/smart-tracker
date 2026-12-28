"""Smart shortcut settings: what the floating widget shows, in what order, and how big each part is."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSlider, QVBoxLayout, QWidget

import hotkey
import widget_layout as wl
from common import bus
from components import Segmented, clear_layout, icon_button, label, rule, text_button
from theme import C, font


class Preview(QWidget):
    """A scale drawing of the widget."""
    SCALE = .5

    def __init__(self):
        super().__init__()
        self.setFixedWidth(int(wl.WIDTHS[1] * self.SCALE) + 4)
        self.setMinimumHeight(int(wl.HEIGHTS[0] * self.SCALE))
        self.layout_ = wl.default()

    def show_layout(self, layout):
        self.layout_ = layout
        self.setFixedHeight(int((layout["height"] if layout["custom"] else 600) * self.SCALE) + 4)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lo = self.layout_
        w = lo["width"] * self.SCALE
        r = QRectF(1, 1, w, self.height() - 2)
        p.setPen(QPen(QColor(C["line2"]), 1))
        p.setBrush(QColor(C["bg"]))
        p.drawRoundedRect(r, 8, 8)
        p.setFont(font(8.5))
        p.setPen(QColor(C["strong"]))
        p.drawText(QRectF(11, 6, w - 20, 18), Qt.AlignLeft | Qt.AlignVCenter, "Smart Tracker")
        shown = [k for k in lo["order"] if k not in lo["hidden"]]
        percent = wl.visible_percent(lo)
        gap, top, line = 6, 28, 20
        room = r.height() - top - 8 - gap * (len(shown) - 1) - (line if "expense" in shown else 0)
        y = r.y() + top
        for k in shown:
            h = line if k == "expense" else room * percent[k] / 100
            box = QRectF(9, y, w - 16, h)
            p.setPen(QPen(QColor(C["line"]), 1))
            p.setBrush(QColor(C["raised"]))
            p.drawRoundedRect(box, 5, 5)
            p.setPen(QColor(C["text"]))
            text = wl.PARTS[k] + (f"  {percent[k]}%" if lo["custom"] and k in percent else "")
            p.drawText(box, Qt.AlignCenter, text)
            y += h + gap


class LayoutPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.layout_ = wl.load(db)
        self.sliders, self.checks, self.percents = {}, {}, {}

        self.mode = Segmented(["Automatic", "My own sizes"], int(self.layout_["custom"]))
        self.mode.changed.connect(self.on_mode)
        self.mode_note = label("", "caption", True)
        self.width_, self.width_text = self.slider(wl.WIDTHS, "width")
        self.height_, self.height_text = self.slider(wl.HEIGHTS, "height")
        reset = text_button("Reset to default")
        reset.clicked.connect(self.reset)

        size = QGridLayout()
        size.setHorizontalSpacing(16)
        size.setVerticalSpacing(12)
        size.setColumnStretch(1, 1)
        for i, (name, s, t) in enumerate((("Width", self.width_, self.width_text),
                                          ("Height", self.height_, self.height_text))):
            size.addWidget(label(name, "muted"), i, 0)
            size.addWidget(s, i, 1)
            size.addWidget(t, i, 2)

        self.rows = QGridLayout()
        self.rows.setHorizontalSpacing(12)
        self.rows.setVerticalSpacing(10)
        self.rows.setColumnStretch(1, 1)

        left = QVBoxLayout()
        left.setSpacing(0)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode)
        mode_row.addStretch(1)
        for item in (label("Size", "section"), 10, mode_row, 8, self.mode_note, 16, size, 22, rule(), 22,
                     label("Parts", "section"), 3,
                     label("Tick what the widget shows, use the arrows to reorder, and drag a slider to give a part more "
                           "of the height. The others adjust to fit.", "caption", True), 14, self.rows, 22, reset):
            if isinstance(item, int):
                left.addSpacing(item)
            elif isinstance(item, QWidget):
                left.addWidget(item, 0, Qt.AlignLeft if item is reset else Qt.Alignment())
            else:
                left.addLayout(item)
        left.addStretch(1)

        self.preview = Preview()
        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(label("Preview", "section"))
        right.addWidget(self.preview)
        right.addStretch(1)
        cols = QHBoxLayout()
        cols.setSpacing(36)
        cols.addLayout(left, 1)
        cols.addLayout(right)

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
        lay.addWidget(label("Smart shortcut settings", "pageTitle"))
        lay.addSpacing(4)
        lay.addWidget(label(f"Choose how the floating widget ({hotkey.current(db)}) looks. Changes show on it straight away.",
                            "caption", True))
        lay.addSpacing(24)
        lay.addLayout(cols, 1)
        self.build_rows()
        self.sync()

    def slider(self, limits, key):
        s = QSlider(Qt.Horizontal)
        s.setRange(*limits)
        s.setPageStep(20)
        s.setValue(self.layout_[key])
        s.valueChanged.connect(lambda v: self.on_size(key, v))
        text = label("", "muted")
        text.setMinimumWidth(56)
        text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return s, text

    def build_rows(self):
        clear_layout(self.rows)
        order = self.layout_["order"]
        for i, key in enumerate(order):
            check = QCheckBox(wl.PARTS[key])
            check.toggled.connect(lambda on, k=key: self.on_show(k, on))
            up = icon_button("chev_up", f"Move {wl.PARTS[key]} up", 26, 14)
            down = icon_button("chev_down", f"Move {wl.PARTS[key]} down", 26, 14)
            up.setEnabled(i > 0)
            down.setEnabled(i < len(order) - 1)
            up.clicked.connect(lambda _=False, k=key: self.on_move(k, -1))
            down.clicked.connect(lambda _=False, k=key: self.on_move(k, 1))
            self.checks[key] = check
            self.rows.addWidget(check, i, 0)
            if key in wl.SIZED:
                s = QSlider(Qt.Horizontal)
                s.setRange(wl.MIN_SHARE, 100 - wl.MIN_SHARE)
                s.valueChanged.connect(lambda v, k=key: self.on_share(k, v))
                pct = label("", "muted")
                pct.setMinimumWidth(56)
                pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.sliders[key], self.percents[key] = s, pct
                self.rows.addWidget(s, i, 1)
                self.rows.addWidget(pct, i, 2)
            else:
                self.rows.addWidget(label("Always one line", "caption"), i, 1)
            self.rows.addWidget(up, i, 3)
            self.rows.addWidget(down, i, 4)

    def sync(self):
        """Show the layout in the controls without triggering them."""
        lo = self.layout_
        custom, hidden = lo["custom"], lo["hidden"]
        controls = [self.width_, self.height_, *self.checks.values(), *self.sliders.values()]
        for w in controls:
            w.blockSignals(True)
        self.mode.set_index(int(custom))
        self.mode_note.setText("Set the height, then share it out between the parts below." if custom else
                               "The widget grows and shrinks to fit what is in it.")
        self.width_.setValue(lo["width"])
        self.height_.setValue(lo["height"])
        self.width_text.setText(f"{lo['width']} px")
        self.height_text.setText(f"{lo['height']} px" if custom else "Auto")
        self.height_.setEnabled(custom)
        percent = wl.visible_percent(lo)
        for k, c in self.checks.items():
            c.setChecked(k not in hidden)
            c.setEnabled(k in hidden or len(hidden) < len(wl.PARTS) - 1)  # something always shows
        for k, s in self.sliders.items():
            s.setEnabled(custom and k in percent and len(percent) > 1)
            s.setMaximum(100 if len(percent) == 1 else 100 - wl.MIN_SHARE)
            s.setValue(percent.get(k, wl.MIN_SHARE))
            self.percents[k].setText("Hidden" if k in hidden else f"{percent[k]}%" if custom else "Auto")
        for w in controls:
            w.blockSignals(False)
        self.preview.show_layout(lo)

    def changed(self):
        wl.save(self.db, self.layout_)
        self.sync()
        bus.layout_changed.emit()

    def on_mode(self, i):
        self.layout_["custom"] = bool(i)
        self.changed()

    def on_size(self, key, value):
        self.layout_[key] = value
        self.changed()

    def on_show(self, key, on):
        hidden = self.layout_["hidden"]
        if on and key in hidden:
            hidden.remove(key)
        elif not on and key not in hidden:
            hidden.append(key)
        self.changed()

    def on_move(self, key, step):
        order = self.layout_["order"]
        i = order.index(key)
        j = max(0, min(len(order) - 1, i + step))
        order[i], order[j] = order[j], order[i]
        self.build_rows()
        self.changed()

    def on_share(self, key, value):
        lo = self.layout_
        if lo["hidden"]:  # percentages on screen leave hidden parts out; store them the same way
            percent = wl.visible_percent(lo)
            spare = [k for k in wl.SIZED if k in lo["hidden"]]
            room = 100 - wl.MIN_SHARE * len(spare)
            others = [k for k in percent if k != key]
            percent[key] = max(wl.MIN_SHARE, min(value, 100 - wl.MIN_SHARE * len(others)))
            wl.split(percent, others, 100 - percent[key], wl.MIN_SHARE)
            wl.split(percent, list(percent), room, wl.MIN_SHARE)
            lo["share"] = {**percent, **{k: wl.MIN_SHARE for k in spare}}
        else:
            wl.set_share(lo, key, value)
        self.changed()

    def reset(self):
        self.layout_ = wl.default()
        self.build_rows()
        self.changed()
