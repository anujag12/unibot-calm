"""Demo login.

The browser holds a random token in a cookie. Everything stored on the server (sessions table, Rasa sender ID,
analytics) uses only the SHA-256 of that token, so reading a database never gives anyone a working cookie.
Identity never passes through the chat."""

import hashlib
import hmac
import secrets
import time

from .db import connect

PBKDF2_ROUNDS = 200_000  # must match scripts/build_data.py
IDLE_SECONDS = 30 * 60
DUMMY_SALT, DUMMY_HASH = "00" * 16, "00" * 32  # used for unknown IDs, so they take as long as real ones


def sender_id(token: str) -> str:
    """The server-side name of a session: the only form that is stored or sent to Rasa."""
    return hashlib.sha256((token or "").encode()).hexdigest()


def login(student_id: str, password: str):
    """Return a new session token, or None for a wrong ID or password."""
    student_id = (student_id or "").strip().upper()
    with connect() as db:
        row = db.execute("SELECT password_salt, password_hash FROM students WHERE student_id=?",
                         (student_id,)).fetchone()
        salt, expected = (row["password_salt"], row["password_hash"]) if row else (DUMMY_SALT, DUMMY_HASH)
        digest = hashlib.pbkdf2_hmac("sha256", (password or "").encode(), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()
        if not hmac.compare_digest(digest, expected) or not row:
            return None
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (sender_id(token), student_id, time.time()))
    return token


SIDE = "-side"  # a second Rasa conversation of the same session, for questions asked during an open repair report


def student_for_sender(sender: str, now: float = None):
    """The logged-in student for a Rasa sender ID. Unknown and idle sessions give None."""
    sender = (sender or "").removesuffix(SIDE)
    now = time.time() if now is None else now
    with connect() as db:
        row = db.execute("SELECT student_id, last_seen FROM sessions WHERE token=?", (sender or "",)).fetchone()
        if not row:
            return None
        if now - row["last_seen"] > IDLE_SECONDS:
            _end(db, sender)
            return None
        db.execute("UPDATE sessions SET last_seen=? WHERE token=?", (now, sender))
    return row["student_id"]


def student_for(token: str, now: float = None):
    """The logged-in student for a browser cookie."""
    return student_for_sender(sender_id(token), now)


def rotate(token: str, now: float = None):
    """Start a fresh conversation for the same student: a new token (so Rasa starts a new tracker) and the old one ends."""
    student_id = student_for(token, now)
    if not student_id:
        return None
    new = secrets.token_urlsafe(32)
    with connect() as db:
        _end(db, sender_id(token))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (sender_id(new), student_id, time.time() if now is None else now))
    return new


def logout(token: str) -> None:
    with connect() as db:
        _end(db, sender_id(token))


def _end(db, sender: str) -> None:
    db.execute("DELETE FROM sessions WHERE token=?", (sender,))
    db.execute("DELETE FROM photo_suggestions WHERE token=?", (sender,))


def purge_expired(now: float = None) -> int:
    """Remove idle sessions, and rows from before tokens were hashed."""
    limit = (time.time() if now is None else now) - IDLE_SECONDS
    with connect() as db:
        gone = db.execute("DELETE FROM sessions WHERE last_seen < ? OR length(token) != 64", (limit,)).rowcount
        db.execute("DELETE FROM photo_suggestions WHERE token NOT IN (SELECT token FROM sessions)")
    return gone
