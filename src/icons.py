"""Hand-drawn line icons on a 24px grid, one stroke weight, so the whole app shares one icon voice."""
import math
import os
import tempfile

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

STROKE = 1.6


def _poly(p, *pts, close=False):
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    if close:
        path.closeSubpath()
    p.drawPath(path)


def _draw(p, name, color):
    if name == "home":
        _poly(p, (3.5, 11.5), (12, 4.5), (20.5, 11.5))
        _poly(p, (6, 9.5), (6, 19.5), (18, 19.5), (18, 9.5))
        _poly(p, (10, 19.5), (10, 14.5), (14, 14.5), (14, 19.5))
    elif name == "card":
        p.drawRoundedRect(QRectF(3.5, 6, 17, 12.5), 2.5, 2.5)
        _poly(p, (3.5, 10), (20.5, 10))
        _poly(p, (7, 14.8), (10.5, 14.8))
    elif name == "tasks":
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 4, 4)
        _poly(p, (8.2, 12.2), (10.8, 14.8), (15.8, 9.4))
    elif name == "link":
        p.save()
        p.translate(12, 12)
        p.rotate(-45)
        p.drawRoundedRect(QRectF(-9.5, -3.6, 10.5, 7.2), 3.6, 3.6)
        p.drawRoundedRect(QRectF(-1, -3.6, 10.5, 7.2), 3.6, 3.6)
        p.restore()
    elif name == "settings":
        for y, kx in ((7, 9), (12, 15.5), (17, 7.5)):
            _poly(p, (4, y), (kx - 2.2, y))
            _poly(p, (kx + 2.2, y), (20, y))
            p.drawEllipse(QPointF(kx, y), 2.2, 2.2)
    elif name == "timer":
        p.drawEllipse(QPointF(12, 13.5), 7, 7)
        _poly(p, (12, 9.8), (12, 13.5), (14.4, 15))
        _poly(p, (9.8, 3.5), (14.2, 3.5))
    elif name == "grid":
        for x in (4.5, 13.5):
            for y in (4.5, 13.5):
                p.drawRoundedRect(QRectF(x, y, 6, 6), 1.5, 1.5)
    elif name == "palette":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        half = QPainterPath(QPointF(12, 3.5))
        half.arcTo(QRectF(3.5, 3.5, 17, 17), 90, 180)
        half.closeSubpath()
        p.fillPath(half, QColor(color))
    elif name == "plus":
        _poly(p, (12, 5.5), (12, 18.5))
        _poly(p, (5.5, 12), (18.5, 12))
    elif name == "calendar":
        p.drawRoundedRect(QRectF(4, 5.5, 16, 14.5), 2.5, 2.5)
        _poly(p, (4, 10), (20, 10))
        _poly(p, (8.5, 3.5), (8.5, 7))
        _poly(p, (15.5, 3.5), (15.5, 7))
    elif name == "repeat":
        path = QPainterPath()
        r = QRectF(5, 5, 14, 14)
        path.arcMoveTo(r, 100)
        path.arcTo(r, 100, 260)
        p.drawPath(path)
        _poly(p, (16.4, 13.8), (19, 11.4), (21.4, 14))
    elif name in ("flag", "flag_fill"):
        _poly(p, (6, 20.5), (6, 4))
        if name == "flag_fill":
            p.setBrush(QColor(color))
        _poly(p, (6, 4.5), (17.5, 4.5), (15, 8.5), (17.5, 12.5), (6, 12.5), close=True)
        p.setBrush(Qt.NoBrush)
    elif name == "trash":
        _poly(p, (4.5, 7), (19.5, 7))
        _poly(p, (9.5, 7), (9.5, 4.5), (14.5, 4.5), (14.5, 7))
        _poly(p, (6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7))
    elif name == "edit":
        _poly(p, (5, 19), (5.6, 15.4), (15.5, 5.5), (18.5, 8.5), (8.6, 18.4), close=True)
    elif name == "chev_left":
        _poly(p, (14.5, 6), (8.5, 12), (14.5, 18))
    elif name == "chev_right":
        _poly(p, (9.5, 6), (15.5, 12), (9.5, 18))
    elif name == "chev_up":
        _poly(p, (6, 14.5), (12, 8.5), (18, 14.5))
    elif name == "layout":
        p.drawRoundedRect(QRectF(5, 3.5, 14, 17), 2.5, 2.5)
        _poly(p, (5, 10.5), (19, 10.5))
        _poly(p, (5, 15.5), (19, 15.5))
    elif name == "chev_down":
        _poly(p, (6, 9.5), (12, 15.5), (18, 9.5))
    elif name == "minimize":
        _poly(p, (6.5, 12), (17.5, 12))
    elif name == "expand":
        _poly(p, (13.5, 4.5), (19.5, 4.5), (19.5, 10.5))
        _poly(p, (19.5, 4.5), (11.5, 12.5))
        _poly(p, (17, 14), (17, 19.5), (4.5, 19.5), (4.5, 7), (10, 7))
    elif name == "close":
        _poly(p, (6.5, 6.5), (17.5, 17.5))
        _poly(p, (17.5, 6.5), (6.5, 17.5))
    elif name == "folder":
        _poly(p, (3.5, 6), (9.5, 6), (11.5, 8.5), (20.5, 8.5), (20.5, 18.5), (3.5, 18.5), close=True)
    elif name == "file":
        _poly(p, (6, 3.5), (14, 3.5), (18.5, 8), (18.5, 20.5), (6, 20.5), close=True)
        _poly(p, (14, 3.5), (14, 8), (18.5, 8))
    elif name == "app":
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 3.5, 3.5)
        _poly(p, (4, 8.5), (20, 8.5))
    elif name == "globe":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawEllipse(QRectF(8.2, 3.5, 7.6, 17))
        _poly(p, (3.5, 12), (20.5, 12))
    elif name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
        _poly(p, (15, 15), (19.5, 19.5))
    elif name == "export":
        _poly(p, (12, 4), (12, 15))
        _poly(p, (7.5, 10.5), (12, 15), (16.5, 10.5))
        _poly(p, (5, 19.5), (19, 19.5))
    elif name == "tag":
        _poly(p, (4, 4), (11.5, 4), (20, 12.5), (12.5, 20), (4, 11.5), close=True)
        p.drawEllipse(QPointF(8.2, 8.2), 1.3, 1.3)
    elif name == "tick":
        p.setPen(QPen(QColor(color), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        _poly(p, (6, 12.5), (10.2, 16.5), (18, 8))
    elif name == "logo":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        _poly(p, (8.3, 12.2), (11, 14.8), (15.9, 9.4))
    elif name == "dot":
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(12, 12), 3, 3)


def pixmap(name, color, size=18, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 24, size / 24)
    p.setPen(QPen(QColor(color), STROKE * max(1.0, 24 / size * 0.75), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    _draw(p, name, color)
    p.end()
    return pm


def icon(name, color=None, size=18, active_color=None):
    from theme import C
    ic = QIcon()
    ic.addPixmap(pixmap(name, color or C["muted"], size), QIcon.Normal, QIcon.Off)
    ic.addPixmap(pixmap(name, active_color or C["strong"], size), QIcon.Selected, QIcon.Off)
    ic.addPixmap(pixmap(name, active_color or C["strong"], size), QIcon.Active, QIcon.Off)
    return ic


_cache_dir = os.path.join(tempfile.gettempdir(), "smart-tracker-ui")


def png_path(name, color, size):
    """Write an icon to a PNG so stylesheets can reference it."""
    os.makedirs(_cache_dir, exist_ok=True)
    path = os.path.join(_cache_dir, f"{name}-{color.strip('#')}-{size}.png")
    if not os.path.exists(path):
        pixmap(name, color, size, 2.0).save(path)
    return path.replace("\\", "/")


def app_icon_pixmap(size=256):
    """Black rounded tile with a grey ring and check."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#2e2e2e"), size * 0.02))
    p.setBrush(QColor("#000000"))
    m = size * 0.04
    p.drawRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), size * 0.22, size * 0.22)
    p.scale(size / 24, size / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#e2e2e2"), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawEllipse(QPointF(12, 12), 6.6, 6.6)
    _poly(p, (9.3, 12.2), (11.3, 14.2), (14.9, 10.2))
    p.end()
    return pm


def app_icon():
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(app_icon_pixmap(s))
    return ic
