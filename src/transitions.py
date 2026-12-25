"""Short cross-fades. A picture of the old view fades away over the new one, so live widgets are never touched."""
from PySide6.QtCore import QEasingCurve, Qt, QVariantAnimation
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

ENABLED = True
FADE_MS = 190


def animation(parent, ms, on_value, on_done=None, curve=QEasingCurve.OutCubic):
    """Run on_value from 0 to 1, easing out unless another curve is given."""
    a = QVariantAnimation(parent)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(curve)
    a.valueChanged.connect(on_value)
    if on_done:
        a.finished.connect(on_done)
    a.start()
    return a


class Fade(QWidget):
    def __init__(self, parent, picture):
        super().__init__(parent)
        self.setObjectName("fade")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)  # clicks go straight to the new view
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background:transparent")
        self.picture, self.opacity = picture, 1.0
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.anim = animation(self, FADE_MS, self.step, self.deleteLater)

    def step(self, t):
        self.opacity = 1.0 - t
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(self.opacity)
        p.drawPixmap(0, 0, self.picture)


def cross_fade(container, change):
    """Apply change() to what is inside container, fading from how it looked before."""
    if not ENABLED or not container.isVisible():
        change()
        return
    picture = container.grab()
    for old in container.findChildren(Fade, options=Qt.FindDirectChildrenOnly):
        old.hide()
        old.deleteLater()
    change()
    Fade(container, picture)
