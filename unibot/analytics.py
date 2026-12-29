"""Conversation analytics. data/conversation.db holds two things:
  - events: every Rasa event (written by Rasa's SQL tracker store): messages, commands, flows, slots, actions
  - turns:  one row per web message, with the reply, how long it took and whether the assistant was down
Student IDs are stored only as a keyed hash. The key is not in the database, so the IDs cannot be guessed back from it."""

import hashlib
import hmac
import logging
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .db import ROOT

SCHEMA = """CREATE TABLE IF NOT EXISTS turns(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, conversation TEXT NOT NULL, student TEXT NOT NULL,
  channel TEXT NOT NULL, user_text TEXT NOT NULL, bot_text TEXT NOT NULL, latency_ms INTEGER NOT NULL,
  error INTEGER NOT NULL DEFAULT 0)"""
CONVERSATION_LENGTH = 16  # a conversation ID is the first 16 characters of the Rasa sender ID
logger = logging.getLogger("unibot.analytics")


def path() -> str:
    return os.environ.get("UNIBOT_CONVERSATION_DB") or str(ROOT / "data" / "conversation.db")


@contextmanager
def database():
    db = sqlite3.connect(path(), timeout=10)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def key() -> bytes:
    """The secret for student hashes: UNIBOT_ANALYTICS_KEY, or a private file created on first use."""
    if os.environ.get("UNIBOT_ANALYTICS_KEY"):
        return os.environ["UNIBOT_ANALYTICS_KEY"].encode()
    file = Path(path()).parent / ".analytics_key"
    try:
        handle = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w") as out:
            out.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return file.read_text().strip().encode()


def student_hash(student_id: str) -> str:
    return hmac.new(key(), student_id.encode(), hashlib.sha256).hexdigest()[:16]


def log_turn(conversation: str, student_id: str, channel: str, user_text: str, bot_text: str,
             latency_ms: int, error: bool) -> None:
    """Never lets a logging problem break the chat. A public demo (UNIBOT_SHARED=1) keeps no analysis rows."""
    if os.environ.get("UNIBOT_SHARED") == "1":
        return
    try:
        with database() as db:
            db.execute("INSERT INTO turns(ts, conversation, student, channel, user_text, bot_text, latency_ms, error) "
                       "VALUES (?,?,?,?,?,?,?,?)", (datetime.now().isoformat(timespec="seconds"), conversation,
                                                    student_hash(student_id), channel, user_text, bot_text,
                                                    latency_ms, int(error)))
    except (sqlite3.Error, OSError):
        logger.warning("could not save an analytics row")


def _has_events(db) -> bool:
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone())


def delete_conversation(conversation: str) -> None:
    """Remove every trace of one chat. The caller must have checked that it belongs to the student."""
    with database() as db:
        db.execute("DELETE FROM turns WHERE conversation=?", (conversation,))
        if _has_events(db):
            db.execute("DELETE FROM events WHERE substr(sender_id, 1, ?)=?", (CONVERSATION_LENGTH, conversation))


def finished_conversations(live: set, before: float) -> set:
    """Conversations in Rasa's events without a session and without an event since this time."""
    with database() as db:
        rows = db.execute("SELECT substr(sender_id, 1, ?) AS c, MAX(timestamp) FROM events GROUP BY c",
                          (CONVERSATION_LENGTH,)).fetchall() if _has_events(db) else []
    return {c for c, last in rows if c not in live and last < before}


def delete_older_than(days: float) -> tuple:
    """Retention: remove turns and Rasa events older than this. Returns how many of each."""
    limit = datetime.now() - timedelta(days=days)
    with database() as db:
        turns = db.execute("DELETE FROM turns WHERE ts < ?", (limit.isoformat(timespec="seconds"),)).rowcount
        events = db.execute("DELETE FROM events WHERE timestamp < ?", (limit.timestamp(),)).rowcount if _has_events(db) else 0
    return turns, events
