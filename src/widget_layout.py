"""How the floating widget is laid out: which parts show, in what order, and how much of the height each one gets."""
import json

PARTS = {"tasks": "Tasks", "section": "Timer and spending", "expense": "Quick expense", "shortcuts": "Pinned shortcuts"}
SIZED = ("tasks", "section", "shortcuts")  # quick expense is always one line
MIN_SHARE = 10
WIDTHS = (340, 520)
HEIGHTS = (420, 1000)


def default():
    return {"order": list(PARTS), "hidden": [], "custom": False, "width": 340, "height": 640,
            "share": {"tasks": 40, "section": 45, "shortcuts": 15}}


def load(db):
    """The saved layout. Anything missing or damaged falls back to the default."""
    out = default()
    try:
        got = json.loads(db.get("widget_layout") or "{}")
        order = [k for k in dict.fromkeys(got.get("order", [])) if k in PARTS]
        out["order"] = order + [k for k in PARTS if k not in order]
        hidden = [k for k in PARTS if k in got.get("hidden", [])]
        out["hidden"] = hidden if len(hidden) < len(PARTS) else []
        out["custom"] = got.get("custom") is True
        for key, (low, high) in (("width", WIDTHS), ("height", HEIGHTS)):
            out[key] = max(low, min(high, int(got.get(key, out[key]))))
        share = {k: int(got["share"][k]) for k in SIZED} if "share" in got else out["share"]
        if sum(share.values()) == 100 and min(share.values()) >= MIN_SHARE:
            out["share"] = share
    except (ValueError, TypeError, KeyError, AttributeError):
        return default()
    return out


def save(db, layout):
    db.set("widget_layout", json.dumps(layout))


def set_share(layout, key, value):
    """Give one part a new percentage. The other visible parts make room, keeping their own balance."""
    share = layout["share"]
    others = [k for k in SIZED if k != key and k not in layout["hidden"]]
    if not others or key in layout["hidden"]:
        return
    fixed = sum(share[k] for k in SIZED if k != key and k not in others)
    value = max(MIN_SHARE, min(value, 100 - fixed - MIN_SHARE * len(others)))
    share[key] = value
    split(share, others, 100 - fixed - value, MIN_SHARE)


def split(sizes, keys, total, least):
    """Spread total over keys in proportion to their current sizes, none below its minimum. Changes sizes."""
    low = least if isinstance(least, dict) else {k: least for k in keys}
    want = {k: max(1, sizes[k]) for k in keys}
    free, room = list(keys), total
    while free:
        weight = sum(want[k] for k in free)
        short = [k for k in free if room * want[k] / weight < low[k]]
        if not short:
            break
        for k in short:
            sizes[k] = low[k]
            room -= low[k]
            free.remove(k)
    weight = sum(want[k] for k in free)
    for i, k in enumerate(free):
        sizes[k] = room if i == len(free) - 1 else round(room * want[k] / weight)
        room -= sizes[k]
        weight -= want[k]


def visible_percent(layout):
    """Percentages of the parts that show, adding up to 100."""
    keys = [k for k in SIZED if k not in layout["hidden"]]
    out = {k: layout["share"][k] for k in keys}
    if keys:
        split(out, keys, 100, 0)
    return out


def heights(layout, keys, room, least):
    """Pixels for each part in keys, sharing room by percentage but never below least[key]."""
    out = {k: layout["share"][k] for k in keys}
    split(out, keys, max(room, sum(least[k] for k in keys)), least)
    return out
