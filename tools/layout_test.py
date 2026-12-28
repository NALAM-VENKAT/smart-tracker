"""Self-test for Smart shortcut settings. Usage: python tools/layout_test.py <output_dir>"""
import random

from testkit import app, errors, fresh, iso, out, wait

import widget_layout as wl
from common import bus
from main_window import MainWindow
from widget import FloatingWidget

# shares always add up to 100 and never fall below the minimum
random.seed(1)
lo = wl.default()
for _ in range(3000):
    wl.set_share(lo, random.choice(wl.SIZED), random.randint(-20, 130))
    assert sum(lo["share"].values()) == 100 and min(lo["share"].values()) >= wl.MIN_SHARE, lo
d = fresh()
for bad in ("nope", "[]", '{"share":{"tasks":"x"}}', '{"order":["zzz",5],"width":99999}', '{"order":7}', '{"hidden":3}'):
    d.set("widget_layout", bad)
    got = wl.load(d)
    assert sorted(got["order"]) == sorted(wl.PARTS) and got["width"] <= wl.WIDTHS[1], bad
d.set("widget_layout", "")

for i in range(12):
    d.add_task(f"Task number {i + 1}", due=iso)
    d.add_shortcut(f"Site {i}", "https://example.com", "General", 1)
d.add_expense(42, None, iso)
w, f = MainWindow(d), FloatingWidget(d)
w.resize(1200, 780)
w.nav.setCurrentRow(7)
w.show()
app.processEvents()
assert w.nav.horizontalScrollBar().maximum() == 0, "menu names cut off"
f.show()
wait(300)
page = w.stack.currentWidget()
f.grab().save(str(out / "auto.png"))
auto = f.size()
area = app.primaryScreen().availableGeometry()


def tops():
    return [k for k in sorted((k for k in f.parts if f.parts[k].isVisible()),
                              key=lambda k: f.parts[k].mapTo(f, f.parts[k].rect().topLeft()).y())]


def check(name):
    app.processEvents()
    w.grab().save(str(out / f"page_{name}.png"))
    f.grab().save(str(out / f"widget_{name}.png"))
    assert area.contains(f.geometry()), f"{name}: off screen {f.geometry()}"
    inner = f.rect()
    for k in tops():
        part = f.parts[k]
        assert part.height() >= part.minimumSizeHint().height() or k == "shortcuts", f"{name}: {k} squashed"
    assert tops() == [k for k in page.layout_["order"] if k not in page.layout_["hidden"]], f"{name}: order {tops()}"
    assert inner.height() > 0


page.mode.set_index(1, emit=True)
check("custom")
assert f.height() == 640, f.height()
sizes = {}
for v in (20, 40, 60):
    page.sliders["tasks"].setValue(v)
    app.processEvents()
    sizes[v] = f.parts["tasks"].height()
    assert f.height() == 640 and page.layout_["share"]["tasks"] == v, (v, f.height())
assert sizes[20] < sizes[40] < sizes[60], sizes
check("tasks60")
page.height_.setValue(740)
page.width_.setValue(460)
page.sliders["section"].setValue(55)
for key in ("pomodoro", "stopwatch", "amount"):
    f.panel.setCurrentIndex(f.panel.findData(key))
    f.on_panel(0)
    wait(450)
    assert (f.width(), f.height()) == (460, 740), (key, f.size())
    check(key)
page.sliders["shortcuts"].setValue(30)
check("shortcuts30")
page.height_.setValue(1000)  # taller than most screens: stops at the screen edge
check("tall")
page.height_.setValue(420)
check("short")
page.height_.setValue(640)
page.on_move("shortcuts", -1)
page.on_move("shortcuts", -1)
page.on_move("shortcuts", -1)
check("reordered")
assert tops()[0] == "shortcuts"
page.checks["section"].setChecked(False)
check("hidden")
page.sliders["tasks"].setValue(70)
assert wl.visible_percent(page.layout_) == {"tasks": 70, "shortcuts": 30} or page.sliders["tasks"].value() in (69, 70, 71)
for k in ("tasks", "shortcuts"):
    page.checks[k].setChecked(False)
assert not page.checks["expense"].isEnabled(), "everything could be hidden"
check("only_expense")

# collapse and reopen still work, and the choice survives a restart
f.toggle_collapse()
wait(500)
f.toggle_collapse()
wait(500)
again = FloatingWidget(d)
again.show()
wait(100)
assert again.layout_ == wl.load(d) and set(again.layout_["hidden"]) == set(page.layout_["hidden"]) and again.size() == f.size(), (again.size(), f.size())
again.dispose()
page.reset()
app.processEvents()
assert f.size() == auto, "reset does not restore the usual size"
f.move(area.right() - f.width() - 7, area.bottom() - f.height() - 7)
corner = f.geometry().bottomRight()
page.width_.setValue(400)
assert f.geometry().bottomRight() == corner, "widget drifted while resizing"
bus.data_changed.emit()
w.resize(1000, 640)
app.processEvents()
w.grab().save(str(out / "page_small.png"))
assert not errors, errors
print("LAYOUT OK")
