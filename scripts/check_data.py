"""Check the generated data against the minimum sizes and that rebuilding gives the same result."""

import hashlib
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Everything is built in a temporary folder; the live database is never touched.
DATA = Path(tempfile.mkdtemp())


def build_and_fingerprint() -> str:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data.py"), str(DATA)], check=True, capture_output=True)
    db = sqlite3.connect(DATA / "unibot.db")
    digest = hashlib.sha256("\n".join(db.iterdump()).encode())
    db.close()
    for page in sorted((DATA / "docs").glob("*.txt")) + [DATA / "DEMO_LOGINS.md"]:
        digest.update(page.read_bytes())
    return digest.hexdigest()


first, second = build_and_fingerprint(), build_and_fingerprint()
committed = ROOT / "data" / "docs"
db = sqlite3.connect(DATA / "unibot.db")
count = lambda sql: db.execute(sql).fetchone()[0]
docs = list((DATA / "docs").glob("*.txt"))
text = " ".join(p.read_text(encoding="utf-8") for p in docs)
names = [f"{a} {b}" for a, b in db.execute("SELECT first_name, last_name FROM students")]

checks = {
    "same data on every build": first == second,
    "pages in data/docs are up to date": {p.name: p.read_text() for p in committed.glob("*.txt")}
    == {p.name: p.read_text() for p in (DATA / "docs").glob("*.txt")},
    "students >= 100": count("SELECT COUNT(*) FROM students") >= 100,
    "professors >= 80": count("SELECT COUNT(*) FROM professors") >= 80,
    "rooms and services >= 100": count("SELECT COUNT(*) FROM places WHERE kind != 'office'") >= 100,
    "menu covers 4 weeks of 5 days": count("SELECT COUNT(DISTINCT week*10+weekday) FROM menu") == 20,
    "policy pages >= 20": len(docs) >= 20,
    "every student has a course": count("SELECT COUNT(*) FROM students WHERE student_id NOT IN "
                                        "(SELECT student_id FROM enrolments)") == 0,
    "no student names or IDs in public pages": not any(n in text for n in names) and "S10" not in text,
    "no two exams share a date and room": not db.execute(
        "SELECT 1 FROM courses GROUP BY exam_date, exam_room HAVING COUNT(*) > 1").fetchall(),
    "every course has a lecture and a seminar": count("SELECT COUNT(*) FROM classes") == 2 * count("SELECT COUNT(*) FROM courses"),
    "no room has two classes at once": not db.execute(
        "SELECT 1 FROM classes GROUP BY room, weekday, start HAVING COUNT(*) > 1").fetchall(),
    "no student has two classes at once": not db.execute(
        "SELECT 1 FROM classes c JOIN enrolments e ON e.course_code=c.course_code "
        "GROUP BY e.student_id, c.weekday, c.start HAVING COUNT(*) > 1").fetchall(),
    "no professor has two classes at once": not db.execute(
        "SELECT 1 FROM classes c JOIN courses o ON o.code=c.course_code GROUP BY o.professor_id, c.weekday, c.start HAVING COUNT(*) > 1").fetchall(),
    "no class during the professor's office hours": not db.execute(
        "SELECT 1 FROM classes c JOIN courses o ON o.code=c.course_code JOIN office_hours h ON h.professor_id=o.professor_id "
        'AND h.weekday=c.weekday AND h.start < c."end" AND h."end" > c.start').fetchall(),
    "database links are valid": not db.execute("PRAGMA foreign_key_check").fetchall(),
    "rooms named in pages exist": all(
        count(f"SELECT COUNT(*) FROM places WHERE code='{room}'")
        for room in __import__("re").findall(r"\b[A-DS]-\d{3}\b", text)),
}
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", name)
print("overdue loans:", count("SELECT COUNT(*) FROM loans WHERE due_on < '2027-01-11'"),
      "| exam registrations:", count("SELECT COUNT(*) FROM exam_registrations"),
      "| cancellations:", count("SELECT COUNT(*) FROM cancellations"))
sys.exit(0 if all(checks.values()) else 1)
