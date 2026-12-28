"""One line in, an expense or a task out: "120 lunch", "call mom tomorrow 5pm"."""
import re
from datetime import date, datetime, time, timedelta

from common import money, parse_amount

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DAY = r"(mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t|tember)?|"
         r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
HINTS = {  # words that point at one of the categories the app starts with
    "Food": "food lunch dinner breakfast coffee tea snack snacks grocery groceries restaurant pizza biryani milk",
    "Transport": "transport bus metro train taxi cab uber ola auto fuel petrol diesel parking flight",
    "Rent": "rent", "Bills": "bill bills electricity water internet wifi recharge phone gas",
    "Shopping": "shopping clothes shoes shirt amazon flipkart",
    "Health": "health doctor medicine medicines pharmacy hospital gym",
    "Entertainment": "entertainment movie movies cinema netflix game games concert",
}


class _Line:
    """The text, with the parts that were understood taken out as they are found."""

    def __init__(self, text):
        self.text = text

    def take(self, pattern):
        m = re.search(rf"(?<![\w/.:-]){pattern}(?![\w/:-])", self.text, re.I)
        if m:
            self.text = (self.text[:m.start()] + " " + self.text[m.end():])
        return m

    def rest(self):
        return re.sub(r"\s+", " ", self.text).strip(" ,")


def _day_number(word):
    return next(i for i, d in enumerate(DAYS) if d.startswith(word[:3].lower()))


def _date(line, today, past=False):
    if line.take("yesterday") if past else None:
        return today - timedelta(days=1)
    if not past:
        if line.take("day after tomorrow"):
            return today + timedelta(days=2)
        if line.take("(?:tomorrow|tmrw|tmr)"):
            return today + timedelta(days=1)
    if line.take("(?:today|tonight)"):
        return today
    if not past:
        m = line.take(r"in (\d{1,3}) (day|week)s?")
        if m:
            return today + timedelta(days=int(m[1]) * (7 if m[2].lower() == "week" else 1))
        # short names are also words ("sun cream"), so they need "on" or "next", or to come last
        m = line.take(rf"(?:on |next |this )({'|'.join(DAYS)}|{DAY[1:-1]})") or line.take(f"({'|'.join(DAYS)})") \
            or line.take(rf"{DAY}(?=\s*$)")
        if m:
            return today + timedelta(days=(_day_number(m[1]) - today.weekday() - 1) % 7 + 1)
    m = line.take(rf"(?:on )?(\d{{1,2}})(?:st|nd|rd|th)? {MONTH}")
    day, month = (m[1], m[2]) if m else (None, None)
    if not m:
        m = line.take(rf"(?:on )?{MONTH} (\d{{1,2}})(?:st|nd|rd|th)?")
        day, month = (m[2], m[1]) if m else (None, None)
    if m:
        month = MONTHS.index(month[:3].lower()) + 1
        years = [today.year, today.year - 1] if past else range(today.year, today.year + 9)  # 29 Feb can be far off
        for y in years:
            try:
                d = date(y, month, int(day))
            except ValueError:
                continue
            if (d <= today) if past else (d >= today):
                return d
    return None


def _time(line):
    m = line.take(r"(?:at |by )?(\d{1,2})(?:[:.](\d{2}))? ?([ap])\.?m\.?")
    if m and 1 <= int(m[1]) <= 12 and int(m[2] or 0) < 60:
        return time(int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0), int(m[2] or 0))
    m = line.take(r"(?:at |by )?([01]?\d|2[0-3]):([0-5]\d)")
    return time(int(m[1]), int(m[2])) if m else None


def _repeat(line, today):
    """(repeat, first day or None)"""
    m = line.take(rf"every ({'|'.join(DAYS)}|{DAY[1:-1]})")
    if m:
        return "weekly", today + timedelta(days=(_day_number(m[1]) - today.weekday()) % 7)
    m = line.take("every (day|week|month)")
    return ({"day": "daily", "week": "weekly", "month": "monthly"}[m[1].lower()] if m else ""), None


def _expense(text, currency):
    """(amount, what is left) if the line starts with an amount or has one with the currency sign."""
    sign = re.escape(currency)
    m = re.match(rf"\s*(?:{sign}\s*)?([\d.,]*\d)(?=\s|$)(.*)", text, re.S)
    if m and re.match(rf"\s*(?:[ap]\.?m\b|{MONTH}\b|o'?clock\b)", m[2], re.I) and not text.strip().startswith(currency):
        m = None  # "5 pm meeting", "25 dec party"
    if m:
        return parse_amount(m[1]), m[2]
    m = re.search(rf"(?<!\S){sign}\s*([\d.,]*\d)(?!\S)", text) if currency else None
    if m:
        return parse_amount(m[1]), text[:m.start()] + " " + text[m.end():]
    return None, text


def _category(db, note):
    """The category this note had last time, else one named or hinted at in it, else the usual one."""
    if note:
        last = db.q("SELECT category_id FROM expenses WHERE note=? COLLATE NOCASE AND category_id IS NOT NULL "
                    "ORDER BY id DESC LIMIT 1", (note,))
        if last:
            return last[0][0]
    words = set(re.findall(r"\w+", note.lower()))
    cats = db.categories()
    for c in cats:
        if c["name"].lower() in words:
            return c["id"]
    for c in cats:
        if words & set(HINTS.get(c["name"], "").split()):
            return c["id"]
    return db.default_category()


def parse(db, text, now=None):
    """What the line means, as a dict, or None if it is empty."""
    text = text.strip()
    if not text:
        return None
    now = now or datetime.now()
    today = now.date()
    amount, rest = _expense(text, db.get("currency"))
    if amount is not None:
        line = _Line(rest)
        day = _date(line, today, past=True) or today
        note = re.sub(r"^(?:for|on) ", "", line.rest(), flags=re.I)
        return {"kind": "expense", "amount": amount, "note": note, "day": day.isoformat(),
                "category": _category(db, note)}
    line = _Line(text)
    repeat, first = _repeat(line, today)
    at = _time(line)
    day = _date(line, today) or first
    if day is None:
        day = today + timedelta(days=1) if at and datetime.combine(today, at) <= now else today
    if not line.rest():  # only a date or time: keep it as the name
        return {"kind": "task", "title": text, "due": today.isoformat(), "repeat": ""}
    due = day.isoformat() + (f" {at:%H:%M}" if at else "")
    return {"kind": "task", "title": line.rest(), "due": due, "repeat": repeat}


def describe(db, item):
    """Short text that shows how a line was understood, before it is saved."""
    from page_todo import due_text
    if not item:
        return ""
    if item["kind"] == "task":
        return "Task, " + due_text(item["due"])[0].lower() + (f", {item['repeat']}" if item["repeat"] else "")
    names = {c["id"]: c["name"] for c in db.categories()}
    day = due_text(item["day"])[0].lower()
    return f"{money(db, item['amount'])}, {names.get(item['category'], 'Uncategorized')}" + \
        ("" if day == "today" else f", {day}")


def save(db, item):
    if item["kind"] == "expense":
        db.add_expense(item["amount"], item["category"], item["day"], item["note"], "")
    else:
        db.add_task(item["title"], due=item["due"], repeat=item["repeat"])
