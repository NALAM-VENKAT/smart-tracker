"""Self-test for the shortcut panel. Usage: python tools/panel_test.py <output_dir>"""
from testkit import app, errors, fresh, out, wait

from PySide6.QtWidgets import QToolButton

import shortcut_panel
from widget import FloatingWidget

# shortcut panel: opens beside the widget, filters by category, pages, follows and closes

d = fresh()
exe = r"C:\Windows\System32\notepad.exe"
for i in range(9):
    d.add_shortcut(f"App number {i}", exe, "Work" if i < 2 else "General", 0)
d.add_shortcut("Docs & help", "https://docs.python.org", "Study", 1)
d.add_shortcut("Windows", "C:\\Windows", "General", 0)
f = FloatingWidget(d)
f.toggle_visible()
wait(600)
sp = f.shortcuts
area = app.primaryScreen().availableGeometry()
assert not sp.isVisible(), "panel open without being asked"
f.b_sc.click()
wait(120)
assert sp.isVisible() and sp.anim and 0 < sp.shown < 1, "panel does not move"
box = sp.box()
assert 0.55 * sp.width() < box.width() < sp.width() and 0.55 * sp.height() < box.height() < sp.height(), box
assert box.top() == 0 and (box.left() == 0 if sp.on_right else box.right() == sp.width()), "wrong corner"
assert sp.pic and not sp.card.isVisible()
sp.grab().save(str(out / "panel_opening.png"))
wait(500)
assert sp.shown == 1.0 and sp.card.x() == 0 and d.get("widget_shortcuts") == "1"


def tiles():
    app.processEvents()
    cells = [sp.grid.itemAt(i).widget() for i in range(sp.grid.count())]
    found = [c for c in cells if c.objectName() == "tile"]
    shown = [c for c in sp.card.findChildren(QToolButton) if c.isVisible()]
    assert len(shown) == len(found), "old tiles still showing"
    assert all(c.x() == 12 + (i % 4) * 84 for i, c in enumerate(found)), "tiles out of line"
    return found


assert len(tiles()) == 8 and sp.pages.text() == "1/2"
assert len({t.x() for t in tiles()}) == 4 and len({t.y() for t in tiles()}) == 2, "not a 4 x 2 grid"
sp.grab().save(str(out / "panel_all.png"))
sp.next.click()
assert len(tiles()) == 3 and sp.pages.text() == "2/2"
sp.grab().save(str(out / "panel_page2.png"))
for key, n in (("link", 1), ("app", 8), ("file", 0), ("folder", 1), ("group:Work", 2), ("group:Study", 1), ("all", 8)):
    sp.filter.setCurrentIndex(sp.filter.findData(key))
    sp.on_filter(0)
    assert len(tiles()) == n, f"{key}: {len(tiles())} tiles"
    if key in ("file", "folder"):
        sp.grab().save(str(out / f"panel_{key}.png"))
opened = []
shortcut_panel.open_target = lambda parent, target: opened.append(target)
tiles()[0].click()
assert opened == ["https://docs.python.org"], opened  # pinned first
for x in (area.left() + 8, area.right() - f.width() - 7):
    f.move(x, area.top() + 8)
    app.processEvents()
    assert area.contains(sp.geometry()) and not sp.geometry().intersects(f.geometry()), "panel misplaced"
f.move(area.right() - f.width() - 7, area.bottom() - f.height() - 7)
f.toggle_collapse()
wait(150)
wait(600)
assert area.contains(sp.geometry()) and not sp.geometry().intersects(f.geometry()), "panel lost after collapse"
f.grab().save(str(out / "widget_collapsed_new.png"))
f.toggle_visible()
wait(600)
assert not sp.isVisible() and not f.isVisible(), "panel left behind"
f.toggle_visible()
wait(900)
assert sp.isVisible() and sp.is_open, "panel did not come back"
f.b_sc.click()
wait(80)
f.b_sc.click()  # turned round part-way
wait(500)
assert sp.isVisible() and sp.shown == 1.0
sp.close_requested.emit()
wait(500)
assert not sp.isVisible() and d.get("widget_shortcuts") == "0"
assert not errors, errors
print("SHORTCUT PANEL OK")
