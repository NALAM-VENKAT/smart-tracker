"""Diagonal open/close and collapse/expand for the floating widget, and the height change between sections.

The real window is never resized frame by frame (Windows stutters when a see-through window moves and grows at the
same time). It jumps to its final state while invisible, and a stand-in window of fixed size paints the motion
from pictures of the widget.
"""
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

import transitions
from theme import C

SIZE_MS = 340
SHOW_MS = 280
PANEL_MS = 300
HEAD = 43  # height of the title row
BUTTONS = 144  # width of the four buttons at the right of the title row
RADIUS = 12
SMALL = 0.55  # size the widget grows from when it opens


def mix(a, b, t):
    return a + (b - a) * t


class Morph(QWidget):
    """p runs between 0 and 1: collapsed to expanded ("size"), gone to shown ("show"), old section to new ("panel")."""

    def __init__(self, owner):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.owner = owner
        self.mode, self.p, self.goal = None, 0.0, 0.0
        self.rects, self.pics = [QRect(), QRect()], [None, None]
        self.right = self.bottom = False  # which corner stays put
        self.top = self.foot = 0  # heights that stay the same above and below the changing section
        self.anim = None
        self.done = None

    @property
    def running(self):
        return self.anim is not None

    def begin(self, mode, p, area):
        self.mode, self.p = mode, p
        self.setGeometry(area)
        self.show()
        self.raise_()
        self.repaint()

    def run(self, goal, done):
        """Move from wherever p is now to goal, so a second press turns it round without a jump."""
        if self.anim:
            self.anim.stop()
        start, self.goal, self.done = self.p, goal, done

        def step(t):
            self.p = mix(start, goal, t)
            self.update()
            if self.mode == "size":
                self.owner.panel_follows(self.card().translated(self.pos()).toRect())

        if self.mode == "size":
            ms, curve = SIZE_MS, QEasingCurve.InOutCubic
        elif self.mode == "panel":
            ms, curve = PANEL_MS, QEasingCurve.InOutCubic
        else:
            ms, curve = SHOW_MS, QEasingCurve.OutCubic
        self.anim = transitions.animation(self, ms, step, self.finish, curve)

    def finish(self):
        if not self.anim:
            return
        self.anim.stop()
        self.anim = None
        self.done()
        self.hide()
        self.owner.settled()

    # -- drawing
    def card(self):
        """Where the widget's outline is right now, in this window's coordinates."""
        a, b = self.rects
        if self.mode != "show":
            t = self.p
            r = QRectF(mix(a.x(), b.x(), t), mix(a.y(), b.y(), t),
                       mix(a.width(), b.width(), t), mix(a.height(), b.height(), t))
        else:
            s = mix(SMALL, 1.0, self.p)
            w, h = b.width() * s, b.height() * s
            r = QRectF(b.x() + (b.width() - w if self.right else 0),
                       b.y() + (b.height() - h if self.bottom else 0), w, h)
        return r.translated(-self.x(), -self.y())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = self.card()
        edge = r.adjusted(.5, .5, -.5, -.5)
        if self.mode == "show":
            p.setOpacity(self.p)
            p.drawPixmap(r, self.pics[1], QRectF(self.pics[1].rect()))
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["bg"]))
        p.drawRoundedRect(edge, RADIUS, RADIUS)
        clip = QPainterPath()
        clip.addRoundedRect(edge, RADIUS, RADIUS)
        p.setClipPath(clip)
        if self.mode == "panel":
            self.paint_panel(p, r)
        else:
            self.paint_size(p, r)
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(C["line2"]), 1))
        p.drawRoundedRect(edge, RADIUS, RADIUS)

    def paint_panel(self, p, r):
        """The top stays, the bottom rows ride the moving edge, and the section between swaps over."""
        old, new = self.pics
        top, foot = self.top, self.foot

        def part(pic, y, clip_y, height, opacity=1.0):
            p.save()
            p.setClipRect(QRectF(r.left(), clip_y, r.width(), max(0.0, height)), Qt.IntersectClip)
            p.setOpacity(opacity)
            p.drawPixmap(QPointF(r.left(), y), pic)
            p.restore()

        middle = r.height() - top - foot
        own = [x.height() - top - foot for x in self.rects]  # never show a picture's bottom rows twice
        part(new, r.top(), r.top(), top)
        part(old, r.top(), r.top() + top, min(middle, own[0]), max(0.0, 1 - 2 * self.p))  # old section leaves first
        part(new, r.top(), r.top() + top, min(middle, own[1]), max(0.0, (self.p - .3) / .7))
        part(new, r.bottom() - self.rects[1].height(), r.bottom() - foot, foot)

    def paint_size(self, p, r):
        small, full = self.pics
        full_w = self.rects[1].width()

        def part(pic, x, area, opacity=1.0):
            p.save()
            p.setClipRect(area, Qt.IntersectClip)
            p.setOpacity(opacity)
            p.drawPixmap(QPointF(x, r.top()), pic)
            p.restore()

        # below the title: the content shrinks with the card, so nothing gets sliced off at the side
        k = r.width() / full_w
        p.save()
        p.setClipRect(QRectF(r.left(), r.top() + HEAD, r.width(), r.height() - HEAD), Qt.IntersectClip)
        p.setOpacity(max(0.0, (self.p - .2) / .8))
        p.translate(r.left(), r.top() + HEAD)
        p.scale(k, k)
        p.drawPixmap(QPointF(0, -HEAD), full)
        p.restore()
        part(small, r.left(), QRectF(r.left(), r.top() + HEAD, r.width(), r.height() - HEAD),
             max(0.0, 1 - 3 * self.p))  # the one-line summary of the collapsed widget
        # title row: name rides the left edge, buttons ride the right edge
        part(full, r.left(), QRectF(r.left(), r.top(), r.width() - BUTTONS, HEAD))
        pic = full if self.p > .5 else small
        width = self.rects[1 if self.p > .5 else 0].width()
        part(pic, r.right() - width, QRectF(r.right() - BUTTONS, r.top(), BUTTONS, HEAD))

    def mousePressEvent(self, e):
        # pressing the title row part-way turns a collapse round
        if self.mode == "size" and e.position().y() - self.card().top() < HEAD:
            self.owner.toggle_collapse()
