"""Stopwatch and Pomodoro: shared clocks, the views that show them, and the Timers page."""
import math
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QStackedWidget, QVBoxLayout, QWidget

from components import Segmented, label, text_button
from theme import C, font
from transitions import cross_fade

FOCUS_MINUTES, BREAK_MINUTES = 25, 5


class Stopwatch:
    """Elapsed time worked out from a clock, so it stays right even if a screen update is late."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    @property
    def running(self):
        return self._since is not None

    def elapsed(self):
        return self._banked + (self.clock() - self._since if self.running else 0)

    def start(self):
        if not self.running:
            self._since = self.clock()

    def pause(self):
        self._banked = self.elapsed()
        self._since = None

    def reset(self):
        self._banked, self._since = 0.0, None


class StopwatchTimer(QObject):
    """A stopwatch that tells its views when to redraw."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.watch = Stopwatch()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.changed)

    def toggle(self):
        if self.watch.running:
            self.watch.pause()
            self.timer.stop()
        else:
            self.watch.start()
            self.timer.start(100)
        self.changed.emit()

    def reset(self):
        self.watch.reset()
        self.timer.stop()
        self.changed.emit()


class Pomodoro(QObject):
    """Focus, then a break, then it waits for the next start. 25 and 5 minutes unless changed in Settings."""
    changed = Signal()
    phase_ended = Signal(str, str)  # notification title and message

    def __init__(self, clock=time.monotonic):
        super().__init__()
        self.watch = Stopwatch(clock)
        self.on_break = False
        self.focus, self.rest = FOCUS_MINUTES, BREAK_MINUTES
        self.minutes = self.focus  # length of the phase in progress
        self.done_count = 0  # focus sessions finished since the app started
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    @property
    def running(self):
        return self.watch.running

    def length(self):
        return self.minutes * 60

    def set_times(self, focus, rest):
        """New lengths. A phase already under way keeps the length it started with."""
        self.focus, self.rest = focus, rest
        if self.watch.elapsed() == 0:
            self.minutes = rest if self.on_break else focus
        self.changed.emit()

    def remaining(self):
        return max(0.0, self.length() - self.watch.elapsed())

    def toggle(self):
        if self.running:
            self.watch.pause()
            self.timer.stop()
        else:
            self.watch.start()
            self.timer.start(200)
        self.changed.emit()

    def reset(self):
        """Back to a fresh focus phase."""
        self.timer.stop()
        self.watch.reset()
        self.on_break = False
        self.minutes = self.focus
        self.changed.emit()

    def skip(self):
        """Jump to the other phase without counting it."""
        self._switch(keep_running=self.running)

    def tick(self):
        if self.running and self.remaining() <= 0:
            if self.on_break:
                self._switch(keep_running=False)
                self.phase_ended.emit("Break over", f"Press Start when you're ready for the next {self.focus} minutes.")
            else:
                self.done_count += 1
                self._switch(keep_running=True)
                self.phase_ended.emit("Focus session done", f"Take a {self.rest} minute break. It has started.")
        else:
            self.changed.emit()

    def _switch(self, keep_running):
        self.on_break = not self.on_break
        self.minutes = self.rest if self.on_break else self.focus
        self.watch.reset()
        if keep_running:
            self.watch.start()
        else:
            self.timer.stop()
        self.changed.emit()


def stopwatch_text(seconds):
    tenths = int(seconds * 10)
    s, t = divmod(tenths, 10)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}.{t}" if h else f"{m:02d}:{s:02d}.{t}"


def countdown_text(seconds):
    m, s = divmod(math.ceil(seconds), 60)
    return f"{m:02d}:{s:02d}"


class Timers:
    def __init__(self):
        self.pomodoro = Pomodoro()
        self.stopwatch = StopwatchTimer()


_shared = None


def shared():
    """The clocks used by both the Timers page and the floating widget."""
    global _shared
    _shared = _shared or Timers()
    return _shared


def draw_time(p, text, center, pt, max_width):
    """Draw a time centred on a point. Every digit gets the same width, so nothing shifts as it counts."""
    while True:
        f = font(pt, QFont.DemiBold, display=True)
        m = QFontMetricsF(f)
        digit = max(m.horizontalAdvance(d) for d in "0123456789")
        cells = [digit if ch.isdigit() else m.horizontalAdvance(ch) for ch in text]
        if sum(cells) <= max_width or pt <= 10:
            break
        pt -= 1
    p.setFont(f)
    p.setPen(QColor(C["strong"]))
    x = center.x() - sum(cells) / 2
    for ch, w in zip(text, cells):
        p.drawText(QRectF(x - 4, center.y() - m.height() / 2, w + 8, m.height()), Qt.AlignCenter, ch)
        x += w


class TimeText(QWidget):
    """The time on its own, centred (floating widget)."""

    def __init__(self, pt=24):
        super().__init__()
        self._text = ""
        self.set_size(pt)

    def set_size(self, pt):
        self.pt = pt
        self.setFixedHeight(int(QFontMetricsF(font(pt, QFont.DemiBold, display=True)).height()) + 2)
        self.update()

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_time(p, self._text, QRectF(self.rect()).center(), self.pt, self.width())


class Dial(QWidget):
    """A ring of 60 tick marks that light up, with the time in the middle (Timers page)."""
    SIZE = 340

    def __init__(self, pt=42):
        super().__init__()
        self._text, self.pt = "", pt
        self.above, self.below, self.lit = "", "", 0
        self.setFixedSize(self.SIZE, self.SIZE)

    def text(self):
        return self._text

    def set_state(self, text, above, below, lit):
        self._text, self.above, self.below, self.lit = text, above, below, lit
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QRectF(self.rect()).center()
        outer = self.SIZE / 2 - 4
        for i in range(60):
            a = math.radians(i * 6 - 90)
            major = i % 5 == 0
            inner = outer - (16 if major else 10)
            p.setPen(QPen(QColor(C["accent"] if i < self.lit else C["faint"] if major else C["bar"]),
                          2.2 if major else 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x() + inner * math.cos(a), c.y() + inner * math.sin(a)),
                       QPointF(c.x() + outer * math.cos(a), c.y() + outer * math.sin(a)))
        draw_time(p, self._text, c, self.pt, self.SIZE - 72)
        p.setFont(font(10))
        p.setPen(QColor(C["muted"]))
        p.drawText(QRectF(0, c.y() - 74, self.SIZE, 24), Qt.AlignCenter, self.above)
        p.drawText(QRectF(0, c.y() + 50, self.SIZE, 24), Qt.AlignCenter, self.below)


def button_row(*buttons):
    row = QHBoxLayout()
    row.setSpacing(6)
    row.addStretch(1)
    for b in buttons:
        row.addWidget(b)
    row.addStretch(1)
    return row


class TimerView(QWidget):
    """One timer, centred: a dial on the Timers page (big), a compact time in the widget."""

    def __init__(self, model, big, extra=()):
        super().__init__()
        self.model, self.big = model, big
        self.start = text_button("Start", primary=big)
        self.start.setMinimumWidth(92 if big else 78)
        reset = text_button("Reset", ghost=True)
        self.start.clicked.connect(model.toggle)
        reset.clicked.connect(model.reset)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if big:
            self.value = Dial()
            lay.setSpacing(28)
            lay.addWidget(self.value, 0, Qt.AlignHCenter)
        else:
            self.caption = label("", "caption")
            self.caption.setAlignment(Qt.AlignCenter)
            self.value = TimeText()
            self.bar = QProgressBar()
            self.bar.setRange(0, 60)
            self.bar.setTextVisible(False)
            lay.setSpacing(6)
            lay.addStretch(1)
            lay.addWidget(self.caption)
            lay.addWidget(self.value)
            lay.addWidget(self.bar)
            lay.addSpacing(4)
        lay.addLayout(button_row(self.start, reset, *extra))
        if not big:
            lay.addStretch(1)
        model.changed.connect(self.refresh)
        self.refresh()

    def set_space(self, height):
        """Fill a given height in the widget, with bigger digits when there is room. None = natural size."""
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        self.value.set_size(24)
        if height is not None:
            spare = height - self.sizeHint().height()
            self.value.set_size(max(24, min(56, 24 + int(spare * .3))))
            self.setFixedHeight(height)

    def show_state(self, text, above, below, lit, running, started):
        if self.big:
            self.value.set_state(text, above, below, lit)
        else:
            self.caption.setText(f"{above}, {below}" if below else above)
            self.value.setText(text)
            self.bar.setValue(lit)
        self.start.setText("Pause" if running else "Resume" if started else "Start")


class PomodoroView(TimerView):
    def __init__(self, big=False):
        model = shared().pomodoro
        skip = text_button("Skip", ghost=True)
        skip.setToolTip("Switch between focus and break")
        skip.clicked.connect(model.skip)
        super().__init__(model, big, [skip])

    def refresh(self):
        p = self.model
        done = f"{p.done_count} done" if p.done_count else ""
        self.show_state(countdown_text(p.remaining()), f"{p.minutes} minute {'break' if p.on_break else 'focus'}", done,
                        math.floor(60 * (1 - p.remaining() / p.length())), p.running, p.watch.elapsed() > 0)


class StopwatchView(TimerView):
    def __init__(self, big=False):
        super().__init__(shared().stopwatch, big)

    def refresh(self):
        w = self.model.watch
        seconds = w.elapsed()
        started = seconds > 0
        self.show_state(stopwatch_text(seconds), "Running" if w.running else "Paused" if started else "Ready", "",
                        int(seconds) % 60 + 1 if started else 0, w.running, started)


class TimersPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.pick = Segmented(["Pomodoro", "Stopwatch"])
        self.pomodoro, self.stopwatch = PomodoroView(True), StopwatchView(True)
        self.views = QStackedWidget()
        self.views.addWidget(self.pomodoro)
        self.views.addWidget(self.stopwatch)
        self.pick.changed.connect(lambda i: cross_fade(self.views, lambda: self.views.setCurrentIndex(i)))
        top = QHBoxLayout()
        top.addWidget(label("Timers", "pageTitle"))
        top.addStretch(1)
        top.addWidget(self.pick)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 20)
        lay.setSpacing(0)
        lay.addLayout(top)
        lay.addStretch(1)
        lay.addWidget(self.views, 0)
        lay.addStretch(1)
