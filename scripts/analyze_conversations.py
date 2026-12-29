"""Summarise data/conversation.db: what students ask, which flows run, speed, and where the assistant fails.
Usage: .venv/bin/python scripts/analyze_conversations.py [path-to-conversation.db]"""

import json
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

DB = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[1] / "data" / "conversation.db")
db = sqlite3.connect(DB)
db.row_factory = sqlite3.Row
tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def pct(values, q):
    return sorted(values)[min(len(values) - 1, int(len(values) * q))] if values else 0


print(f"Database: {DB}\n")
if "turns" in tables:
    turns = db.execute("SELECT * FROM turns").fetchall()
    ms = [t["latency_ms"] for t in turns if not t["error"]]
    print(f"== Web turns: {len(turns)} in {len({t['conversation'] for t in turns})} chats, {len({t['student'] for t in turns})} students")
    if ms:
        print(f"   answer time: median {statistics.median(ms) / 1000:.1f}s, 90th percentile {pct(ms, 0.9) / 1000:.1f}s, slowest {max(ms) / 1000:.1f}s")
    print(f"   assistant unavailable: {sum(t['error'] for t in turns)}")
    unknown = [t for t in turns if "I don't know" in t["bot_text"]]
    print(f"   'I don't know' answers: {len(unknown)}")
    for t in unknown[:10]:
        print(f"      - {t['user_text'][:90]}")
    print("   by channel:", dict(Counter(t["channel"] for t in turns)))
    print("   slowest questions:")
    for t in sorted(turns, key=lambda t: -t["latency_ms"])[:5]:
        print(f"      {t['latency_ms'] / 1000:5.1f}s  {t['user_text'][:80]}")

if "events" in tables:
    flows, commands, actions, fallbacks = Counter(), Counter(), Counter(), 0
    users = 0
    for row in db.execute("SELECT type_name, data FROM events ORDER BY id"):
        data = json.loads(row["data"])
        kind = row["type_name"]
        if kind == "user":
            users += 1
            for command in (data.get("parse_data", {}).get("commands") or []):
                commands[command.get("command", "?")] += 1
        elif kind == "flow_started":
            flows[data.get("flow_id", "?")] += 1
        elif kind == "action":
            actions[data.get("name", "?")] += 1
            if data.get("name") in ("utter_no_relevant_answer_found", "utter_cannot_handle"):
                fallbacks += 1
    print(f"\n== Rasa events: {users} user messages")
    print("   flows started:", dict(flows.most_common()))
    print("   commands:", dict(commands.most_common()))
    print("   fallbacks (no answer / cannot handle):", fallbacks)
    print("   top actions:", dict(actions.most_common(8)))
