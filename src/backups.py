"""One automatic backup a day, keeping the last seven."""
import os
import sqlite3
from datetime import date

KEEP = 7


def folder(db):
    return db.path.parent / "backups"


def saved(db):
    """Automatic backups, newest first."""
    return sorted(folder(db).glob("auto-????-??-??.db"), reverse=True)


def run(db, today=None):
    """Back up unless today's is already there. Returns True if one was made."""
    target = folder(db) / f"auto-{today or date.today():%Y-%m-%d}.db"
    if target.exists():
        return False
    part = target.with_suffix(".part")
    try:
        target.parent.mkdir(exist_ok=True)
        part.unlink(missing_ok=True)
        db.backup(part)
        os.replace(part, target)  # a backup that was cut short never counts as one
        for old in saved(db)[KEEP:]:
            old.unlink()
    except (OSError, sqlite3.Error):  # full disk or a locked file: try again tomorrow or at the next start
        return False
    return True
