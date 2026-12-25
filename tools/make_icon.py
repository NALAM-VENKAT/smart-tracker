"""Generate assets/icon.ico from the app's painted icon."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtGui import QGuiApplication  # noqa: E402

import icons  # noqa: E402

app = QGuiApplication([])
out = root / "assets" / "icon.ico"
out.parent.mkdir(exist_ok=True)
ok = icons.app_icon_pixmap(256).save(str(out), "ICO")
print("icon written" if ok else "FAILED", out)
sys.exit(0 if ok else 1)
