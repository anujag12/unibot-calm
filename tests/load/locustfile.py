"""Locust load test: simulated students log in to the web page and run conversations from scenarios.py.
Run: .venv-app/bin/locust -f tests/load/locustfile.py --headless -u 12 -r 4 --run-time 40m --host http://127.0.0.1:8501
One student at a time (10 students taking turns): add LOAD_STUDENTS=10 in front and use -u 1 -r 1.
Results go to results/load/run.jsonl; read them with tests/load/report.py."""

import json
import os
import queue
import re
import sqlite3
import sys
import threading
import time
from pathlib import Path

from locust import HttpUser, between, events, task
from locust.exception import StopUser

sys.path.insert(0, str(Path(__file__).parent))
from scenarios import ROOT, build  # noqa: E402

ROUND = int(os.environ.get("LOAD_ROUND", "1"))
SCENARIOS = build(ROUND)

OUT = Path(os.environ.get("LOAD_OUT", ROOT / "results" / "load" / f"run{os.environ.get('LOAD_ROUND', '1')}.jsonl"))
OUT.parent.mkdir(parents=True, exist_ok=True)
LOGINS = dict(re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (ROOT / "data" / "DEMO_LOGINS.md").read_text(), re.M))
STUDENTS = sorted(LOGINS)[:int(os.environ.get("LOAD_STUDENTS", "12"))]
WORK = queue.Queue()
ONLY = [g for g in os.environ.get("LOAD_ONLY", "").split(",") if g]  # e.g. LOAD_ONLY=ticket runs one group only
for item in SCENARIOS:
    if not ONLY or item[1] in ONLY:
        WORK.put(item)
TOTAL = WORK.qsize()
LOCK, STATE = threading.Lock(), {"next_student": 0, "done": 0}


def tickets_of(student):
    db = sqlite3.connect(os.environ.get("UNIBOT_DB") or ROOT / "data" / "unibot.db")
    try:
        return db.execute("SELECT COUNT(*) FROM tickets WHERE student_id=?", (student,)).fetchone()[0]
    finally:
        db.close()


def passes(check, reply, student):
    if callable(check):
        return bool(check(reply, student))
    if check.startswith("!"):
        return not re.search(check[1:], reply, re.I | re.S)
    return bool(re.search(check, reply, re.I | re.S))


class Student(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self):
        pass

    def sign_in(self):
        """Every scenario is a different student, taken in turn from the invented accounts."""
        with LOCK:
            student = STUDENTS[STATE["next_student"] % len(STUDENTS)]
            STATE["next_student"] += 1
        reply = self.client.post("/api/login", json={"student_id": student, "password": LOGINS[student]}, name="login")
        if reply.status_code != 200:
            raise StopUser()
        return student

    @task
    def run_scenario(self):
        try:
            name, group, turns = WORK.get_nowait()
        except queue.Empty:
            raise StopUser()
        self.student = self.sign_in()  # a fresh login is also a fresh conversation
        before = tickets_of(self.student)
        replies, failures = [], []
        for number, turn in enumerate(turns, start=1):
            message, checks = turn[0], turn[1]
            started = time.time()
            with self.client.post("/api/chat", json={"message": message}, name=f"chat:{group}", catch_response=True, timeout=150) as response:
                took = time.time() - started
                try:
                    body = response.json()["replies"]
                except Exception:
                    response.failure("no json")
                    replies.append("(no reply)")
                    failures.append(f"turn {number}: no reply from the server")
                    break
                text = "\n".join(r["text"] for r in body) or "(empty reply)"
                if any(r.get("error") or "having trouble with that" in r["text"] for r in body):
                    response.failure("assistant unavailable")
                    failures.append(f"turn {number}: assistant unavailable")
                for check in checks:
                    if not passes(check, text, self.student):
                        label = getattr(check, "__name__", check)
                        failures.append(f"turn {number}: check failed {label!r}")
                replies.append(text)
                if len(turn) > 2 and turn[2][0] == "ticket":
                    time.sleep(0.3)
                    gained = tickets_of(self.student) - before
                    if gained != turn[2][1]:
                        failures.append(f"turn {number}: expected {turn[2][1]} new tickets, found {gained}")
                with LOCK, open(OUT, "a") as handle:
                    handle.write(json.dumps({"scenario": name, "group": group, "student": self.student, "turn": number,
                                             "message": message[:200], "reply": text[:700], "seconds": round(took, 1),
                                             "failed": [f for f in failures if f.startswith(f"turn {number}:")]}) + "\n")
        self.client.post("/api/logout", name="logout")
        loop = any(replies[i] == replies[i + 1] == replies[i + 2] for i in range(len(replies) - 2))
        if loop:
            failures.append("loop: the same reply three times in a row")
        with LOCK:
            STATE["done"] += 1
            if STATE["done"] >= TOTAL:
                self.environment.runner.quit()


@events.test_stop.add_listener
def finished(environment, **kwargs):
    print(f"scenarios completed: {STATE['done']} of {TOTAL}")
