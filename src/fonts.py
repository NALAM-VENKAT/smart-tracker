"""Font packs added by the user. A pack is one folder of font files next to the database."""
import re
import shutil
import zipfile
from pathlib import Path

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFontDatabase

FONT_TYPES = (".ttf", ".otf", ".ttc")
MAX_FILE = 40 * 1024 * 1024
MAX_PACK = 200 * 1024 * 1024
MAX_FILES = 300

_packs = {}  # folder -> (font ids, family names)


class FontPackError(Exception):
    pass


def folder(db):
    return db.path.parent / "fonts"


def _register(data):
    """Load from memory, so Windows never locks the file. Returns (id, families), or None if it isn't a font."""
    fid = QFontDatabase.addApplicationFontFromData(QByteArray(data))
    names = QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
    if names:
        return fid, names
    if fid != -1:
        QFontDatabase.removeApplicationFont(fid)
    return None


def load(db):
    """Make every saved pack available. Safe to call again."""
    root = folder(db)
    if not root.is_dir():
        return
    for d in sorted(p for p in root.iterdir() if p.is_dir() and p not in _packs):
        ids, names = [], set()
        for f in sorted(d.iterdir()):
            if f.suffix.lower() in FONT_TYPES:
                try:
                    got = _register(f.read_bytes())
                except OSError:
                    continue
                if got:
                    ids.append(got[0])
                    names.update(got[1])
        if names:
            _packs[d] = (ids, names)


def families(db):
    root = folder(db)
    return sorted({n for d, (_, names) in _packs.items() if d.parent == root for n in names}, key=str.lower)


def _read(paths):
    """Yield (file name, bytes) for each font in the chosen files, looking inside zip files."""
    total = count = 0

    def check(size):
        nonlocal total, count
        total, count = total + size, count + 1
        if size > MAX_FILE or total > MAX_PACK or count > MAX_FILES:
            raise FontPackError("This font pack is too large. Try adding fewer fonts at a time.")

    for path in map(Path, paths):
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    name = re.split(r"[\\/]", info.filename)[-1]  # the file name only, never its folder
                    if info.is_dir() or name.startswith(".") or not name.lower().endswith(FONT_TYPES):
                        continue
                    check(info.file_size)
                    yield name, z.read(info)
        elif path.suffix.lower() in FONT_TYPES:
            check(path.stat().st_size)
            yield path.name, path.read_bytes()


def add(db, paths):
    """Save a pack from .ttf/.otf/.ttc files or a .zip. Returns the family to switch to."""
    good, ids, names = [], [], set()
    try:
        for name, data in _read(paths):
            got = _register(data)
            if got:
                good.append((name, data))
                ids.append(got[0])
                names.update(got[1])
        if not good:
            raise FontPackError("No usable fonts in there. Choose .ttf, .otf or .ttc files, or a .zip that has them. "
                                "Web fonts (.woff) don't work here.")
        first = min(names, key=lambda n: (len(n), n))
        stem = Path(paths[0]).stem if len(paths) == 1 else first
        base = re.sub(r"[^\w\- ]", "", stem).strip()[:60] or "font"
        d, n = folder(db) / base, 2
        while d.exists():
            d, n = folder(db) / f"{base} {n}", n + 1
        d.mkdir(parents=True)
        try:
            for i, (name, data) in enumerate(good):
                clean = re.sub(r"[^\w\-. ]", "_", name)[-80:]
                (d / f"{i:03d}-{clean}").write_bytes(data)
        except OSError:
            shutil.rmtree(d, ignore_errors=True)
            raise
    except Exception as e:
        for fid in ids:
            QFontDatabase.removeApplicationFont(fid)
        if isinstance(e, FontPackError):
            raise
        if isinstance(e, (zipfile.BadZipFile, RuntimeError, NotImplementedError)):  # damaged or password-protected
            raise FontPackError("This .zip can't be opened. It may be damaged or need a password.") from e
        raise FontPackError(f"The font pack couldn't be added: {e}") from e
    _packs[d] = (ids, names)
    return first


def pack_of(db, family):
    """The pack a family came from and every family in it, or None."""
    for d, (_, names) in _packs.items():
        if d.parent == folder(db) and family in names:
            return d, sorted(names)
    return None


def remove(db, family):
    found = pack_of(db, family)
    if found:
        for fid in _packs.pop(found[0])[0]:
            QFontDatabase.removeApplicationFont(fid)
        shutil.rmtree(found[0], ignore_errors=True)
