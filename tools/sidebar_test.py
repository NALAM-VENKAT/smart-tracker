"""Self-test for the sidebar that shrinks to icons. Usage: python tools/sidebar_test.py <output_dir>"""
from testkit import app, errors, fresh, out, wait

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from main_window import PAGES, SMALL, WIDE, MainWindow

d = fresh()
w = MainWindow(d)
w.show()
wait(100)
assert w.side.width() == WIDE
w.grab().save(str(out / "wide.png"))
page = w.stack.width()
w.side_button.click()
wait(60)
assert SMALL < w.side.width() < WIDE, "does not slide"
wait(400)
assert w.side.width() == SMALL and w.stack.width() == page + WIDE - SMALL and d.get("sidebar_small") == "1"
assert not w.brand.isVisible() and not w.hint.isVisible()
assert w.nav.horizontalScrollBar().maximum() == 0 and w.side_button.geometry().right() < SMALL
for i, (name, _, _) in enumerate(PAGES):
    item = w.nav.item(i)
    QTest.mouseClick(w.nav.viewport(), Qt.LeftButton, Qt.NoModifier, w.nav.visualItemRect(item).center())
    assert w.stack.currentIndex() == i and item.toolTip() == name and item.text() == ""
wait(300)
w.nav.setCurrentRow(0)
wait(300)
w.grab().save(str(out / "small.png"))
assert w.logo.isVisible() and w.logo.y() < w.side_button.y() and w.logo.x() == w.side_button.x(), "logo not on top"
w.logo.click()  # the logo expands it too
wait(400)
assert w.side.width() == WIDE and w.logo.y() == w.side_button.y()
w.logo.click()
wait(300)
assert w.side.width() == WIDE, "logo should only expand"
w.side_button.click()
wait(400)
w.rebuild()  # theme change
wait(300)
assert w.side.width() == SMALL and MainWindow(d).side.width() == SMALL, "not remembered"
w.side_button.click()
wait(60)
w.side_button.click()  # turned round part-way
wait(400)
assert w.side.width() == SMALL and w.nav.item(0).text() == ""
w.toggle_sidebar()
wait(400)
assert w.side.width() == WIDE and w.nav.item(0).text() == "Overview" and w.brand.isVisible() and w.hint.isVisible()
w.side_button.click()
w.rebuild()  # theme change while it moves
wait(400)
assert w.side.width() == SMALL
assert not errors, errors
print("SIDEBAR OK")
