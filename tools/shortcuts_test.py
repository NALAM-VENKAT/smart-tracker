"""Website logos (from a local server) and removing shortcuts."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from testkit import app, errors, fresh, out, wait

from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QMessageBox

import common
import logos
from common import bus
from page_shortcuts import ShortcutDialog, ShortcutsPage, place_below
from widget import FloatingWidget


def png(color):
    image = QImage(32, 32, QImage.Format_ARGB32)
    image.fill(QColor(color))
    buf = QBuffer()
    buf.open(QBuffer.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


asked = []


def server(pages):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            body = pages.get(self.path)
            self.send_response(200 if body else 404)
            self.end_headers()
            self.wfile.write(body or b"no")

        def log_message(self, *_):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}"


plain_site = server({"/favicon.ico": png("#ff0000")})
named_site = server({"/": b'<link rel="shortcut icon" href="/img/logo.png">', "/img/logo.png": png("#00ff00")})
bare_site = server({})

assert logos.site("youtube.com/a?b") is None  # typed addresses are stored with https:// by the form
assert logos.site("www.youtube.com/a") == "https://www.youtube.com"
assert logos.site("https://me:secret@Example.com/x") == "https://example.com"
assert logos.site("mailto:a@b.com") is None and logos.site("http://[bad") is None

db = fresh()
fetcher = logos.Fetcher(db)
for name, url in (("Plain", plain_site + "/a"), ("Named", named_site), ("Bare", bare_site)):
    db.add_shortcut(name, url, "General", 1)

db.set("site_logos", "0")
fetcher.check()
wait(300)
assert not asked, asked

db.set("site_logos", "1")
bus.data_changed.emit()
wait(1500)
color = lambda url: QImage(str(logos.stored(url))).pixelColor(5, 5).name()  # noqa: E731
assert color(plain_site) == "#ff0000" and color(named_site) == "#00ff00"
assert logos.stored(bare_site) is None
assert common.shortcut_icon({"target": plain_site}).pixmap(16, 16).toImage().pixelColor(8, 8).name() == "#ff0000"
count = len(asked)
bus.data_changed.emit()
wait(300)
assert len(asked) == count, asked  # nothing is asked twice

page = ShortcutsPage(db)
page.resize(800, 500)
page.show()
widget = FloatingWidget(db)
widget.show()
wait(200)
page.grab().save(str(out / "shortcuts.png"))
widget.grab().save(str(out / "widget.png"))
assert all(b.contextMenuPolicy() == Qt.CustomContextMenu for b in widget.sc_grid.parentWidget().findChildren(
    type(widget.sc_grid.itemAt(0).widget())) if b.toolTip().startswith(("Plain", "Named", "Bare")))

# a logo the colour of the theme gets a backing, so it can still be seen
dark = out / "dark.png"
dark.write_bytes(png("#101010"))
corner = lambda bg: logos.icon(dark, bg).pixmap(64, 64).toImage().pixelColor(32, 2).name()  # noqa: E731
assert corner("#000000") == "#f2f2f2" and corner("#ffffff") == "#101010"

# the New shortcut window opens in front of the grid, underneath it when there is room
area = app.primaryScreen().availableGeometry()
widget.shortcuts.show()
widget.shortcuts.move(area.left() + 200, area.top())
wait(100)
d = ShortcutDialog(db, parent=widget.shortcuts)
place_below(d, widget.shortcuts)
d.show()
wait(100)
assert d.windowFlags() & Qt.WindowStaysOnTopHint
assert not d.frameGeometry().intersects(widget.shortcuts.frameGeometry()), (d.frameGeometry(), widget.shortcuts.frameGeometry())
assert d.frameGeometry().top() > widget.shortcuts.frameGeometry().bottom()
d.close()

# 1. a shortcut added from the grid is on screen afterwards, whatever the filter and page were
import shortcut_panel
from page_shortcuts import ShortcutDialog as Form

panel = widget.shortcuts
for i in range(9):
    db.add_shortcut(f"Site {i}", f"https://s{i}.invalid", "General", 0)
db.set("site_logos", "0")
db.set("shortcut_filter", "folder")
bus.data_changed.emit()
exec_was = Form.exec
Form.exec = lambda self: (self.target.setText("zz-last.invalid"), self.kind.index, self.name.setText("Zz last"), 1)[-1]
panel.add()
Form.exec = exec_was
names = [panel.grid.itemAt(i).widget().toolTip() for i in range(panel.grid.count())]
assert any("Zz last" in n for n in names), ("added shortcut not shown", panel.filter.currentText(), panel.pages.text())

# 2. the edit, remove and income windows of the widget are also in front
import income
import page_shortcuts

seen = []
box_exec, dialog_exec = QMessageBox.exec, Form.exec
QMessageBox.exec = lambda self: seen.append(bool(self.windowFlags() & Qt.WindowStaysOnTopHint)) or QMessageBox.No
page_shortcuts.remove_shortcut(widget, db, db.shortcuts()[0])
income_exec = income.IncomeDialog.exec
income.IncomeDialog.exec = lambda self: seen.append(bool(self.windowFlags() & Qt.WindowStaysOnTopHint)) or 0
income.add_income(db, widget)
QMessageBox.exec, income.IncomeDialog.exec = box_exec, income_exec
assert seen == [True, True], ("window can hide behind the widget", seen)

# 3. a page naming a broken icon address is ignored, not an error
odd = server({"/": b'<link rel="icon" href="http://[broken">'})
db.set("site_logos", "1")
db.add_shortcut("Odd", odd, "General", 0)
fetcher.check()
wait(1000)
assert not errors, errors
for r in db.shortcuts()[:]:
    if r["name"] not in ("Plain", "Named", "Bare"):
        db.delete_shortcut(r["id"])
bus.data_changed.emit()

opened = []
common.QDesktopServices.openUrl = lambda u: opened.append(u) or True
answer = [QMessageBox.No]
QMessageBox.exec = lambda self: answer[0]
page.removing.setChecked(True)
assert page.removing.text() == "Done"
page.on_click(page.list.item(0))
assert len(db.shortcuts()) == 3 and not opened
answer[0] = QMessageBox.Yes
page.on_click(page.list.item(0))
assert len(db.shortcuts()) == 2 and page.list.count() == 2 and not opened
page.list.setCurrentRow(0)
page.remove_selected()
assert len(db.shortcuts()) == 1
page.hide()
assert not page.removing.isChecked()
widget.dispose()
assert not errors, errors
print("ok")
