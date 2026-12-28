"""Colors and fonts in use, and the application stylesheet."""
from PySide6.QtGui import QFont, QFontDatabase

import fonts
import themes

C = dict(themes.THEMES[themes.DEFAULT])  # the colors in use; changed in place, so every module sees a new theme

_fam = {}
_custom = ""  # a family from a font pack


def default_family(display=False):
    key = "display" if display else "text"
    if key not in _fam:
        have = set(QFontDatabase.families())
        want = "Segoe UI Variable Display" if display else "Segoe UI Variable Text"
        _fam[key] = want if want in have else ("Segoe UI Variable" if "Segoe UI Variable" in have else "Segoe UI")
    return _fam[key]


def family(display=False):
    return _custom or default_family(display)


def use(db):
    """Take the theme and font from the settings. Unknown ones (say, from another PC's backup) fall back."""
    global _custom
    fonts.load(db)
    C.update(themes.THEMES.get(db.get("theme"), themes.THEMES[themes.DEFAULT]))
    name = db.get("font")
    _custom = name if name in fonts.families(db) else ""


def apply(app, db):
    use(db)
    app.setFont(font(10))
    app.setStyleSheet(stylesheet())


def font(pt=10, weight=QFont.Normal, display=False):
    f = QFont(family(display))
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


QSS = """
QWidget{background:@bg;color:@text;font-family:"@ftext";font-size:10pt}
QLabel,QCheckBox,QRadioButton{background:transparent}
QLabel#pageTitle{font-family:"@fdisp";font-size:18pt;font-weight:600;color:@strong}
QLabel#section{font-size:11pt;font-weight:600;color:@strong}
QLabel#figure{font-family:"@fdisp";font-size:24pt;font-weight:600;color:@strong}
QLabel#figureSm{font-family:"@fdisp";font-size:14pt;font-weight:600;color:@strong}
QLabel#caption{font-size:9pt;color:@muted}
QLabel#muted{color:@muted}
QLabel#strong{color:@strong}
QLabel#brand{font-size:10.5pt;font-weight:600;color:@strong}

QLineEdit,QComboBox,QDateEdit,QTimeEdit,QDoubleSpinBox,QSpinBox,QTextEdit{
  background:@raised;border:1px solid @line;border-radius:6px;padding:6px 9px;color:@strong;
  selection-background-color:@select;selection-color:@strong}
QLineEdit:hover,QComboBox:hover,QDateEdit:hover,QTimeEdit:hover,QDoubleSpinBox:hover,QTextEdit:hover{border-color:@line2}
QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QTimeEdit:focus,QDoubleSpinBox:focus,QTextEdit:focus{border-color:@faint}
QLineEdit:disabled,QDateEdit:disabled,QTimeEdit:disabled{color:@faint}
QComboBox::drop-down,QDateEdit::drop-down{border:none;width:26px}
QComboBox::down-arrow,QDateEdit::down-arrow{image:url("@chev");width:12px;height:12px}
QTimeEdit::up-button,QTimeEdit::down-button{width:0;border:none}
QComboBox QAbstractItemView{background:@raised;border:1px solid @line2;outline:0;padding:4px;
  selection-background-color:@hover;selection-color:@strong}

QPushButton{background:@raised;border:1px solid @line;border-radius:6px;padding:6px 14px;color:@text}
QPushButton:hover{background:@hover;border-color:@line2;color:@strong}
QPushButton:pressed{background:@select}
QPushButton:focus{border-color:@faint}
QPushButton#primary{background:@accent;color:@on_accent;border:none;font-weight:600}
QPushButton#primary:hover{background:@accent_hover}
QPushButton#primary:pressed{background:@accent_press}
QPushButton#ghost{background:transparent;border:none;padding:6px 10px}
QPushButton#ghost:hover{background:@hover}
QPushButton#icon{background:transparent;border:none;padding:0;border-radius:6px}
QPushButton#icon:hover{background:@hover}
QPushButton#seg{background:transparent;border:none;border-radius:5px;padding:4px 12px;color:@muted;font-size:9pt}
QPushButton#seg:hover{color:@text}
QPushButton#seg:checked{background:@select;color:@strong}
QToolButton#tile{background:@raised;border:1px solid @line;border-radius:8px;padding:8px 2px 4px;color:@text;font-size:8.5pt}
QToolButton#tile:hover{background:@hover;border-color:@line2;color:@strong}
QToolButton#tile:pressed{background:@select}
QToolButton#tile:focus{border-color:@faint}
QFrame#segbox{background:@raised;border:1px solid @line;border-radius:7px}

QListWidget#nav{background:@bg;border:none;outline:0}
QListWidget#nav::item{padding:8px 10px;border-radius:6px;color:@muted;margin:1px 0}
QListWidget#nav::item:hover{background:@raised;color:@text}
QListWidget#nav::item:selected{background:@hover;color:@strong}
QFrame#sidebar{background:@bg;border-right:1px solid @line}

QFrame#panel{background:@bg;border:1px solid @line;border-radius:10px}
QFrame#rule{background:@line;border:none;min-height:1px;max-height:1px}
QFrame#vrule{background:@line;border:none;min-width:1px;max-width:1px}
QWidget#taskRow{background:transparent;border-bottom:1px solid @hover}
QWidget#taskRow:hover{background:@raised}

QListWidget{background:@bg;border:none;outline:0}
QListWidget::item{border-radius:8px;padding:6px;color:@text}
QListWidget::item:hover{background:@raised}
QListWidget#tiles::item{background:@raised;border:1px solid @line;margin:0 10px 10px 0;padding:12px 6px 6px}
QListWidget#tiles::item:hover{background:@hover;border-color:@line2}
QListWidget::item:selected{background:@hover;color:@strong}

QTableWidget{background:@bg;border:none;outline:0;gridline-color:transparent}
QTableWidget::item{border-bottom:1px solid @raised;padding:0 10px;color:@text}
QTableWidget::item:hover{background:@raised}
QTableWidget::item:selected{background:@hover;color:@strong}
QHeaderView{background:@bg}
QHeaderView::section{background:@bg;color:@muted;border:none;border-bottom:1px solid @line;
  padding:8px 13px;font-size:9pt}

QScrollArea{border:none;background:transparent}
QScrollBar:vertical{background:transparent;width:8px;margin:2px}
QScrollBar::handle:vertical{background:@line2;border-radius:3px;min-height:28px}
QScrollBar:horizontal{background:transparent;height:8px;margin:2px}
QScrollBar::handle:horizontal{background:@line2;border-radius:3px;min-width:28px}
QScrollBar::add-line,QScrollBar::sub-line,QScrollBar::add-page,QScrollBar::sub-page{height:0;width:0;background:none}

QCheckBox{spacing:9px}
QCheckBox::indicator{width:16px;height:16px;border:1px solid @faint;border-radius:4px;background:@bg}
QCheckBox::indicator:hover{border-color:@muted}
QCheckBox::indicator:checked{background:@accent;border-color:@accent;image:url("@tick")}
QSlider::groove:horizontal{background:@line2;height:3px;border-radius:1px}
QSlider::sub-page:horizontal{background:@muted;border-radius:1px}
QSlider::handle:horizontal{background:@accent;width:14px;height:14px;margin:-6px 0;border-radius:7px}
QSlider::sub-page:horizontal:disabled{background:@line2}
QSlider::handle:horizontal:disabled{background:@faint}
QProgressBar{background:@hover;border:none;border-radius:2px;max-height:4px;min-height:4px}
QProgressBar::chunk{background:@faint;border-radius:2px}
QProgressBar#over::chunk{background:@strong}

QMenu{background:@raised;border:1px solid @line2;padding:5px;border-radius:8px}
QMenu::item{padding:6px 24px 6px 12px;border-radius:5px;color:@text}
QMenu::item:selected{background:@hover;color:@strong}
QMenu::separator{height:1px;background:@line;margin:4px 6px}
QToolTip{background:@raised;color:@strong;border:1px solid @line2;padding:5px 8px}

QDialog{background:@bg}
QCalendarWidget QWidget#qt_calendar_navigationbar{background:@raised}
QCalendarWidget QToolButton{background:transparent;color:@strong;border:none;padding:4px 8px}
QCalendarWidget QToolButton:hover{background:@hover;border-radius:4px}
QCalendarWidget QAbstractItemView{background:@bg;color:@text;selection-background-color:@select;
  selection-color:@strong;outline:0}
QCalendarWidget QAbstractItemView:disabled{color:@faint}
"""


def stylesheet():
    import icons
    s = QSS.replace("@ftext", family()).replace("@fdisp", family(True))
    s = s.replace("@chev", icons.png_path("chev_down", C["muted"], 12))
    s = s.replace("@tick", icons.png_path("tick", C["on_accent"], 16))
    for k, v in sorted(C.items(), key=lambda kv: -len(kv[0])):
        s = s.replace("@" + k, v)
    return s
