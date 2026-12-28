"""Shared set-up for the self-tests: an app, throwaway databases, and a list of errors raised in callbacks."""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import theme  # noqa: E402
from db import DB  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setFont(theme.font(10))
app.setStyleSheet(theme.stylesheet())
iso = date.today().isoformat()
errors = []
sys.excepthook = lambda t, v, tb: (errors.append(v), sys.__excepthook__(t, v, tb))


def fresh():
    return DB(Path(tempfile.mkdtemp()) / "t.db")


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
