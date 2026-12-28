"""Self-test for themes and font packs. Usage: python tools/appearance_test.py <output_dir>"""
import os
import tempfile
import zipfile
from pathlib import Path

from testkit import app, errors, fresh, iso, out, wait

from PySide6.QtWidgets import QMessageBox

import fonts
import main as app_main
import theme
import themes
import transitions
from db import DB
from widget import FloatingWidget

exe = r"C:\Windows\System32\notepad.exe"

# every theme is complete and readable
for key, t in themes.THEMES.items():
    assert set(t) == set(themes.DEVELOPER), key
    if key != themes.DEFAULT:
        for role, least in (("text", 4.5), ("muted", 4.5), ("strong", 4.5)):
            for on in ("bg", "raised", "hover"):
                assert themes.contrast(t[role], t[on]) >= least, f"{key}: {role} on {on}"
        assert themes.contrast(t["strong"], t["select"]) >= 4.5, f"{key}: selected text"
        assert themes.contrast(t["accent"], t["bg"]) >= 3, f"{key}: accent"
        assert themes.contrast(t["on_accent"], t["accent"]) >= 3.9, f"{key}: button text"

# themes and font packs, through the same code the app uses
d = DB(Path(tempfile.mkdtemp()) / "look.db")
for name, target in (("Notepad", exe), ("Python docs", "https://docs.python.org"), ("Windows", "C:\\Windows")):
    d.add_shortcut(name, target, "General", 1)
d.add_task("Water the plants", due=iso)
d.add_expense(42, None, iso)
d.set("widget_shortcuts", 1)
shell = app_main.Shell(app, d, app_main.TitleBars())
shell.window.show()
shell.widget.show()
shell.window.nav.setCurrentRow(6)
wait(500)
shell.window.grab().save(str(out / "appearance.png"))


def look():
    return shell.window.stack.currentWidget()


transitions.ENABLED = False  # the finished state is what matters here
for key in themes.THEMES:
    bar = look().scroller.verticalScrollBar()
    bar.setValue(bar.maximum())
    was = bar.value()
    look().cards[key].click()
    wait(120)
    assert d.get("theme") == key and theme.C["bg"] == themes.THEMES[key]["bg"], key
    assert look().cards[key].isChecked() and look().scroller.verticalScrollBar().value() == was, "page jumped"
    assert shell.widget.shortcuts.isVisible(), "panel lost on theme change"
    shell.window.grab().save(str(out / f"theme_{key}.png"))
    shell.window.nav.setCurrentRow(0)
    wait(60)
    shell.window.grab().save(str(out / f"home_{key}.png"))
    shell.widget.grab().save(str(out / f"widget_{key}.png"))
    shell.widget.shortcuts.grab().save(str(out / f"panel_{key}.png"))
    shell.window.nav.setCurrentRow(6)
    wait(60)
transitions.ENABLED = True
wait(300)
floats = [x for x in app.topLevelWidgets() if isinstance(x, FloatingWidget) and x.db is d]
assert len(floats) == 1, f"{len(floats)} widgets after changing themes"
look().cards[themes.DEFAULT].click()
wait(700)

win = Path(os.environ["WINDIR"]) / "Fonts"
pack = out / "Test pack.zip"
with zipfile.ZipFile(pack, "w") as z:
    z.write(win / "consola.ttf", "fonts/../../consola.ttf")
    z.write(win / "georgia.ttf", "georgia.ttf")
    z.writestr("readme.txt", "hello")
    z.writestr("broken.ttf", "not a font")
look().add_fonts([str(pack)])
wait(700)
assert fonts.families(d) == ["Consolas", "Georgia"] and theme.family() == d.get("font") == "Georgia"
saved = [x for x in d.path.parent.rglob("*") if x.is_file() and x.suffix == ".ttf"]
assert len(saved) == 2 and all(x.parent == d.path.parent / "fonts" / "Test pack" for x in saved), saved
look().use_font("Consolas")
wait(700)
shell.window.grab().save(str(out / "font_consolas.png"))
fonts._packs.clear()  # as after a restart
theme.use(d)
assert theme.family() == "Consolas", "font not remembered"
warned = []
warn = QMessageBox.warning
QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a[2]))
bad = out / "bad.zip"
bad.write_text("nope")
look().add_fonts([str(bad)])
look().add_fonts([str(win / "win.ini")])
QMessageBox.warning = warn
assert len(warned) == 2 and theme.family() == "Consolas", warned
ask = QMessageBox.question
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
look().remove_font()
wait(700)
QMessageBox.question = ask
assert not fonts.families(d) and theme.family() == theme.default_family() and not list((d.path.parent / "fonts").iterdir())

# a backup with another theme redraws the app when restored
other = fresh()
other.set("theme", "monokai")
other.backup(out / "monokai.db")
shell.window.nav.setCurrentRow(5)
shell.window.stack.currentWidget().restore_from(str(out / "monokai.db"))
wait(700)
assert theme.C["bg"] == "#272822"
assert not errors, errors
print("APPEARANCE OK")
