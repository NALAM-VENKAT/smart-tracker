"""Looks once a day for a newer release on GitHub. Nothing about the user is sent, and nothing is downloaded."""
import json
import re
from datetime import date

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

import version


def number(text):
    """'v1.10.2' -> (1, 10, 2), or None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", str(text).strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def page():
    return f"https://github.com/{version.REPO}/releases/latest"


def available(db):
    """The newer version found earlier, or an empty string."""
    found = db.get("update_found")
    return found if version.REPO and (number(found) or (0,)) > number(version.VERSION) else ""


class Updates(QObject):
    found = Signal(str)

    def __init__(self, db, url=None):
        super().__init__()
        self.db, self.url = db, url
        self.asking = False
        self.net = QNetworkAccessManager(self)
        self.net.finished.connect(self._done)

    def check(self):
        """Ask GitHub, unless it is switched off, already done today, or there is nowhere to ask."""
        today = date.today().isoformat()
        if self.asking or not version.REPO or self.db.get("update_check") != "1" or self.db.get("update_day") == today:
            return False
        self.asking = True
        req = QNetworkRequest(QUrl(self.url or f"https://api.github.com/repos/{version.REPO}/releases/latest"))
        req.setHeader(QNetworkRequest.UserAgentHeader, "smart-tracker")
        req.setTransferTimeout(15_000)
        self.net.get(req)
        return True

    def _done(self, reply):
        self.asking = False
        reply.deleteLater()
        if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) is None:
            return  # offline: the next check tries again
        self.db.set("update_day", date.today().isoformat())
        if reply.error() != QNetworkReply.NoError:
            return  # for example, no release yet
        try:
            tag = json.loads(bytes(reply.readAll()))["tag_name"]
        except (ValueError, KeyError, TypeError):
            return
        new = number(tag)
        if new and new > number(version.VERSION):
            text = ".".join(map(str, new))
            if text != self.db.get("update_found"):  # say it once per version
                self.db.set("update_found", text)
                self.found.emit(text)
