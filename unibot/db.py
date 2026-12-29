"""Database access and the demo's idea of "today"."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def db_path() -> Path:
    return Path(os.environ.get("UNIBOT_DB") or ROOT / "data" / "unibot.db")


@contextmanager
def connect():
    """One connection per operation; commits on success. WAL lets the web app and Rasa both write."""
    if not db_path().exists():
        raise FileNotFoundError("Database missing: run scripts/build_data.py")
    db = sqlite3.connect(db_path(), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def setting(key: str) -> str:
    with connect() as db:
        return db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()["value"]


def today() -> date:
    """The demo date, so that answers and tests do not change from day to day."""
    return date.fromisoformat(os.environ.get("UNIBOT_TODAY") or setting("reference_date"))
