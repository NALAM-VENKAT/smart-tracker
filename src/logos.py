"""Website logos. Each is downloaded once from the website itself and kept beside the data, so it shows offline."""
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from PySide6.QtCore import QBuffer, QByteArray, QObject, QRect, Qt, QUrl
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from common import bus, is_url
from db import data_dir

LIMIT = 1_000_000  # bytes; anything bigger is not a logo
folder = None  # set by Fetcher to the folder beside the open database


def site(target):
    """'youtube.com/watch?v=1' -> 'https://youtube.com', or None when there is no website to ask."""
    t = target.strip()
    if not is_url(t) or t.lower().startswith("mailto:"):
        return None
    try:
        parts = urlsplit(t if "://" in t else "https://" + t)
        parts.port  # raises for a mistyped port
    except ValueError:
        return None
    host = parts.netloc.rsplit("@", 1)[-1].lower()  # never a user name or password
    return f"{parts.scheme}://{host}" if parts.scheme in ("http", "https") and host else None


def path(address):
    return (folder or data_dir() / "logos") / (hashlib.sha1(address.encode()).hexdigest()[:16] + ".png")


def stored(target):
    """The saved logo file for a website shortcut, or None."""
    address = site(target)
    found = address and path(address)
    return found if found and found.exists() else None


def brightness(color):
    return (299 * color.red() + 587 * color.green() + 114 * color.blue()) / 1000


def icon(file, background):
    """The saved logo, on a contrasting square if it would vanish into the theme (a black logo on black)."""
    image = QImage(str(file)).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    colors = [image.pixelColor(x, y) for x in range(0, image.width(), 4) for y in range(0, image.height(), 4)]
    seen = [brightness(c) for c in colors if c.alpha() > 128]
    under = brightness(QColor(background))
    if not seen or sum(abs(v - under) < 60 for v in seen) < 0.8 * len(seen):
        return QIcon(QPixmap.fromImage(image))
    backed = QPixmap(64, 64)
    backed.fill(Qt.transparent)
    p = QPainter(backed)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f2f2f2" if under < 128 else "#242424"))
    p.drawRoundedRect(0, 0, 64, 64, 14, 14)
    p.drawImage(QRect(8, 8, 48, 48), image)
    p.end()
    return QIcon(backed)


def picture(data):
    """The largest picture in the downloaded bytes (an .ico holds several), or None."""
    buf = QBuffer()
    buf.setData(QByteArray(data))
    buf.open(QBuffer.ReadOnly)
    reader = QImageReader(buf)
    best = QImage()
    for i in range(max(1, min(reader.imageCount(), 16))):
        if i and not reader.jumpToImage(i):
            break
        size = reader.size()
        if size.width() > 1024 or size.height() > 1024:
            continue
        image = reader.read()
        if image.width() > best.width():
            best = image
    if best.isNull():
        return None
    return best.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation) if best.width() > 64 else best


class IconLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "link" and re.search(r"(^|\s|-)icon", a.get("rel", "").lower()) and a.get("href"):
            if "mask" not in a["rel"].lower() and ".svg" not in a["href"].lower():
                self.found.append(a["href"])


class Fetcher(QObject):
    """Tries /favicon.ico first, then the icon the site's front page names."""

    def __init__(self, db):
        super().__init__()
        global folder
        folder = db.path.parent / "logos"
        self.db = db
        self.tried = set()  # not asked again until the app restarts
        self.net = QNetworkAccessManager(self)
        bus.data_changed.connect(self.check)

    def check(self):
        if self.db.get("site_logos") != "1":
            return
        for row in self.db.shortcuts():
            address = site(row["target"])
            if address and address not in self.tried and not path(address).exists():
                self.tried.add(address)
                self.get(address, address + "/favicon.ico", "icon")

    def get(self, address, url, step):
        req = QNetworkRequest(QUrl(url))
        req.setHeader(QNetworkRequest.UserAgentHeader, "smart-tracker")
        req.setTransferTimeout(10_000)
        reply = self.net.get(req)
        reply.downloadProgress.connect(lambda got, _: got > LIMIT and reply.abort())
        reply.finished.connect(lambda: self.done(reply, address, step))

    def done(self, reply, address, step):
        reply.deleteLater()
        if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) is None:
            self.tried.discard(address)  # offline: a later check tries again
            return
        ok = reply.error() == QNetworkReply.NoError
        data = bytes(reply.readAll()) if ok else b""
        if step == "page":
            links = IconLinks()
            links.feed(data.decode("utf-8", "replace"))
            try:
                url = urljoin(reply.url().toString(), links.found[0]) if links.found else ""
            except ValueError:  # the page names an address that isn't one
                url = ""
            if url.lower().startswith(("http://", "https://")):
                self.get(address, url, "named")
            return
        image = picture(data) if data else None
        if image:
            path(address).parent.mkdir(parents=True, exist_ok=True)
            if image.save(str(path(address)), "PNG"):
                bus.data_changed.emit()
        elif step == "icon":
            self.get(address, address + "/", "page")
