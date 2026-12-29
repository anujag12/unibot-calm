"""Read results/load/run.jsonl and print what failed, grouped by scenario, plus timing. Also joins the conversation database."""

import json
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "load" / "run.jsonl"
rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
by = defaultdict(list)
for row in rows:
    by[row["scenario"]].append(row)
bad = {name: turns for name, turns in by.items() if any(t["failed"] for t in turns)}
seconds = [r["seconds"] for r in rows]
print(f"{len(by)} scenarios, {len(rows)} turns, {len(by) - len(bad)} scenarios clean, {len(bad)} with problems")
print(f"turn time: median {statistics.median(seconds):.1f}s, 90th percentile {sorted(seconds)[int(len(seconds) * 0.9)]:.1f}s, slowest {max(seconds):.1f}s")
groups = Counter(r["group"] for r in rows if r["failed"])
print("problems by group:", dict(groups))
for name, turns in bad.items():
    print(f"\n--- {name} ({turns[0]['student']})")
    for t in turns:
        mark = "X" if t["failed"] else " "
        print(f" {mark} Q: {t['message'][:100]}\n   A ({t['seconds']}s): {t['reply'][:260]!r}")
        for why in t["failed"]:
            print(f"     -> {why}")
