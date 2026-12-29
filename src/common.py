"""Shared helpers: event bus, money formatting, spending series, opening shortcuts."""
import os
import re
from html import escape
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QFileInfo, QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileIconProvider, QMessageBox

import icons
from theme import C


class Bus(QObject):
    data_changed = Signal()
    settings_changed = Signal()
    layout_changed = Signal()  # Smart shortcut settings
    appearance_changed = Signal()  # theme or font: everything is drawn again


bus = Bus()


def toggle_task(db, tid, done):
    """Save straight away; redraw a moment later so the tick can be seen."""
    db.set_done(tid, done)
    QTimer.singleShot(380, bus.data_changed.emit)


def parse_amount(text, currency=""):
    """Turn typed text into a positive amount, or None. Accepts 1,250 / 1,00,000 / 12.50 / 12,50."""
    t = text.strip()
    if currency and t.startswith(currency):
        t = t[len(currency):].strip()
    if re.fullmatch(r"\d{1,3}(,\d{2,3})*,\d{3}(\.\d*)?", t):  # thousands or lakh separators
        t = t.replace(",", "")
    elif re.fullmatch(r"\d+,\d{1,2}", t):  # comma used as the decimal point
        t = t.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d*)?|\.\d+", t):
        return None
    v = round(float(t), 2)
    return v if 0 < v <= 1e9 else None


def plain(text):
    """Tooltip text shown exactly as typed, even if it looks like HTML."""
    return "<qt>" + escape(text).replace("\n", "<br>") + "</qt>" if "<" in text else text


def money(db, v):
    sign = "-" if v < 0 else ""
    return f"{sign}{db.get('currency')}{abs(v):,.2f}"


def money_short(db, v):
    cur = db.get("currency")
    if v >= 10000:
        return f"{cur}{v / 1000:,.0f}k"
    return f"{cur}{v:,.0f}"


def week_series(db, today=None):
    """Mon..Sun of the current week: values, labels, tooltips, index of today."""
    today = today or date.today()
    start = today - timedelta(days=today.weekday())
    days = [start + timedelta(days=i) for i in range(7)]
    totals = db.spend_by_day(days[0].isoformat(), days[-1].isoformat())
    return ([totals.get(d.isoformat(), 0) for d in days], [d.strftime("%a")[:2] for d in days],
            [d.strftime("%A, %d %b") for d in days], today.weekday())


def month_series(db, month=None, today=None):
    import calendar
    today = today or date.today()
    month = month or today.strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    n = calendar.monthrange(y, m)[1]
    days = [date(y, m, d) for d in range(1, n + 1)]
    totals = db.spend_by_day(days[0].isoformat(), days[-1].isoformat())
    labels = [str(d.day) if d.day in (1, 8, 15, 22, 29) else "" for d in days]
    hi = today.day - 1 if (today.year, today.month) == (y, m) else None
    return ([totals.get(d.isoformat(), 0) for d in days], labels, [d.strftime("%A, %d %b") for d in days], hi)


def is_url(target):
    t = target.strip().lower()
    return t.startswith(("www.", "mailto:")) or bool(re.match(r"[a-z][a-z0-9+.\-]+://", t))


def open_target(parent, target):
    """Open a file, folder, app or URL. Returns True on success."""
    target = target.strip()
    try:
        if is_url(target):
            url = target if "://" in target or target.lower().startswith("mailto:") else "https://" + target
            return QDesktopServices.openUrl(QUrl(url))
        if not os.path.exists(target):
            raise FileNotFoundError("The file or folder no longer exists.")
        os.startfile(target)
        return True
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(parent, "Couldn't open shortcut",
                            f"{target}\n\n{e}\nEdit the shortcut to point to the new location.")
        return False


KIND_FILTERS = [("All shortcuts", "all"), ("Links", "link"), ("Apps", "app"), ("Files", "file"), ("Folders", "folder")]


def shortcut_filters(db):
    """Choices for a category dropdown: by type, then the user's own groups. Each is (name, key)."""
    return KIND_FILTERS, [(g, "group:" + g) for g in db.shortcut_groups()]


def matches_filter(row, key):
    if not key or key == "all":
        return True
    if key.startswith("group:"):
        return row["group_name"] == key[6:]
    kind = shortcut_kind(row["target"])
    if kind == "globe" or row["target"].lower().endswith(".url"):
        kind = "link"
    return kind == key


_provider = None


def shortcut_kind(target):
    if is_url(target):
        return "globe"
    if os.path.isdir(target):
        return "folder"
    if target.lower().endswith((".exe", ".lnk", ".url", ".bat", ".cmd")):
        return "app"
    return "file"


def shortcut_icon(row, size=18):
    """Monochrome icon by type; real program icons are kept for apps."""
    global _provider
    kind = shortcut_kind(row["target"])
    if kind == "globe":
        import logos  # here because logos uses this module
        found = logos.stored(row["target"])
        if found:
            return logos.icon(found, C["bg"])
    if kind == "app" and os.path.exists(row["target"]):
        _provider = _provider or QFileIconProvider()
        return _provider.icon(QFileInfo(row["target"]))
    return icons.icon(kind, C["text"], size, C["strong"])


def default_name(target):
    t = target.strip().rstrip("/\\")
    if is_url(t):
        host = t.split("://", 1)[-1].split("/")[0]
        return host.removeprefix("www.") or t
    p = Path(t)
    return (p.stem if p.suffix.lower() in (".lnk", ".exe", ".url") else p.name) or t
