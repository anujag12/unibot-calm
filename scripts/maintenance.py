"""Data care. Run daily: scripts/maintenance.py clean [--days 30]
clean:   delete chats, analytics rows and Rasa events older than --days, and expired sessions.
migrate: once, for databases made before sessions were stored as hashes. Stop all services first."""

import argparse
import hashlib
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from unibot import analytics, auth  # noqa: E402
from unibot.db import connect  # noqa: E402


def clean(days: int) -> dict:
    limit = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    with connect() as db:
        messages = db.execute("DELETE FROM messages WHERE sent_at < ?", (limit,)).rowcount
    turns, events = analytics.delete_older_than(days)
    return {"messages": messages, "turns": turns, "events": events, "sessions": auth.purge_expired()}


def migrate() -> dict:
    """Replace raw session tokens (43 characters) by their hash, and unkeyed student hashes by keyed ones."""
    with connect() as db:
        students = [r[0] for r in db.execute("SELECT student_id FROM students")]
    old_names = {hashlib.sha256(("analytics:" + s).encode()).hexdigest()[:12]: analytics.student_hash(s) for s in students}
    with analytics.database() as db:
        senders = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='events'").fetchone():
            senders = [r[0] for r in db.execute("SELECT DISTINCT sender_id FROM events WHERE length(sender_id)=43")]
            for sender in senders:
                db.execute("UPDATE events SET sender_id=? WHERE sender_id=?", (auth.sender_id(sender), sender))
        rows = sum(db.execute("UPDATE turns SET student=? WHERE student=?", (new, old)).rowcount
                   for old, new in old_names.items())
    with analytics.database() as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    import sqlite3
    raw = sqlite3.connect(analytics.path())
    raw.execute("VACUUM")  # so the old values do not stay in free pages of the file
    raw.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    raw.close()
    return {"senders": len(senders), "turns": rows, "sessions": auth.purge_expired()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["clean", "migrate"])
    parser.add_argument("--days", type=int, default=30)
    options = parser.parse_args()
    if options.days < 1:
        parser.error("--days must be at least 1")
    print(clean(options.days) if options.command == "clean" else migrate())
