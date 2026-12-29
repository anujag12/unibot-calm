"""Run the test conversations in tests/conversations/*.yml through the web page's own API and write a report.

    .venv-app/bin/python scripts/evaluate.py --name local            # the services must be running
    .venv-app/bin/python scripts/evaluate.py --check                 # only check the files, needs no services

Each conversation is a fresh login, so questions about personal records work. The format is explained in
tests/conversations/README.md. Exit code 1 means that something failed."""

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "tests" / "conversations"
KEYS = {"user", "expect", "never", "expect_any"}


def as_list(value) -> list:
    return [] if value is None else [str(v) for v in value] if isinstance(value, list) else [str(value)]


def load(folder: Path) -> list:
    """All conversations. Raises ValueError with the file and name if one is not usable."""
    found, names = [], set()
    for path in sorted(folder.glob("*.yml")):
        for case in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            name = case.get("name") if isinstance(case, dict) else None
            where = f"{path.name}: {name or 'a conversation without a name'}"
            if not name or name in names:
                raise ValueError(f"{where}: every conversation needs its own name")
            names.add(name)
            turns = case.get("turns")
            if not isinstance(turns, list) or not turns:
                raise ValueError(f"{where}: 'turns' is missing")
            for turn in turns:
                if not isinstance(turn, dict) or not turn.get("user") or set(turn) - KEYS:
                    raise ValueError(f"{where}: a turn needs 'user' and may have {sorted(KEYS - {'user'})}")
            if not any(set(turn) - {"user"} for turn in turns):
                raise ValueError(f"{where}: nothing is checked, so it could never fail")
            found.append({"name": str(name), "topic": str(case.get("topic", path.stem)),
                          "student": str(case.get("student", "S1001")), "turns": turns})
    return found


def problems(turn: dict, reply: str) -> list:
    """Plain text checks, ignoring upper and lower case."""
    text = reply.lower()
    out = [f"missing: {want}" for want in as_list(turn.get("expect")) if want.lower() not in text]
    out += [f"must not appear: {bad}" for bad in as_list(turn.get("never")) if bad.lower() in text]
    options = as_list(turn.get("expect_any"))
    if options and not any(o.lower() in text for o in options):
        out.append("none of: " + " | ".join(options))
    return out


def run(case: dict, url: str, password: str) -> dict:
    session, turns = requests.Session(), []
    session.post(url + "/api/login", json={"student_id": case["student"], "password": password}, timeout=30).raise_for_status()
    for turn in case["turns"]:
        started = time.perf_counter()
        response = session.post(url + "/api/chat", json={"message": turn["user"]}, timeout=300)
        while response.status_code == 429:  # the message limit, not the assistant's fault
            time.sleep(5)
            started = time.perf_counter()
            response = session.post(url + "/api/chat", json={"message": turn["user"]}, timeout=300)
        seconds = round(time.perf_counter() - started, 1)
        replies = response.json().get("replies", []) if response.ok else []
        text = "\n".join(r["text"] for r in replies)
        failed = problems(turn, text)
        if not response.ok or any(r.get("error") for r in replies):
            failed.append("the assistant was not available")
        turns.append({"user": turn["user"], "reply": text, "seconds": seconds, "failed": failed})
    session.post(url + "/api/logout", timeout=30)
    return {**case, "turns": turns, "passed": not any(t["failed"] for t in turns)}


def report(results: list, name: str) -> str:
    seconds = sorted(t["seconds"] for r in results for t in r["turns"])
    passed = sum(r["passed"] for r in results)
    lines = [f"# Evaluation: {name}", "", f"{datetime.now():%Y-%m-%d %H:%M}. {passed} of {len(results)} conversations passed "
             f"({100 * passed / len(results):.0f}%).", "",
             f"Answer time: median {statistics.median(seconds):.1f} s, 95th percentile "
             f"{seconds[min(len(seconds) - 1, int(len(seconds) * 0.95))]:.1f} s, slowest {seconds[-1]:.1f} s.", "",
             "| Topic | Passed | Total |", "| --- | --- | --- |"]
    for topic in sorted({r["topic"] for r in results}):
        group = [r for r in results if r["topic"] == topic]
        lines.append(f"| {topic} | {sum(r['passed'] for r in group)} | {len(group)} |")
    for r in results:
        if not r["passed"]:
            lines += ["", f"## Failed: {r['name']}"]
            for t in r["turns"]:
                lines += [f"- **Student:** {t['user']}", f"  **UniBot:** {' '.join(t['reply'].split())[:300]}"]
                lines += [f"  - {why}" for why in t["failed"]]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8501")
    parser.add_argument("--name", default="local", help="which setup this is, for example local or hosted")
    parser.add_argument("--folder", type=Path, default=FOLDER, help="another folder with conversations, such as tests/regression")
    parser.add_argument("--topic", help="run only this topic")
    parser.add_argument("--check", action="store_true", help="check the files without running them")
    options = parser.parse_args()
    try:
        cases = [c for c in load(options.folder) if not options.topic or c["topic"] == options.topic]
    except (ValueError, yaml.YAMLError) as error:
        print(error)
        return 1
    print(f"{len(cases)} conversations found in {options.folder.resolve().relative_to(ROOT)}")
    if options.check or not cases:
        return 0
    logins = dict(re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (ROOT / "data" / "DEMO_LOGINS.md").read_text(), re.M))
    results = []
    for case in cases:
        results.append(run(case, options.url, logins[case["student"]]))
        print("PASS" if results[-1]["passed"] else "FAIL", case["name"], flush=True)
    out = ROOT / "results" / "evaluation" / f"{datetime.now():%Y%m%d-%H%M}-{re.sub(r'[^a-z0-9-]+', '-', options.name.lower())}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    out.with_suffix(".md").write_text(report(results, options.name), encoding="utf-8")
    print(f"Report: {out.with_suffix('.md').relative_to(ROOT)}")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
