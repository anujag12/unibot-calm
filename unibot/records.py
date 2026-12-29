"""Personal records. Every function is limited to one student ID, which must come from auth.student_for."""

import re
from datetime import date

from .db import connect, today

FEE_PER_DAY, FEE_CAP = 0.50, 20.0  # library rules, see data/docs/library_borrowing.txt


OTHER_PERSON = re.compile(
    r"\b(his|her|their|(friend|roommate|flatmate|classmate|brother|sister|girlfriend|boyfriend|student)'?s) (own |next |last |library |overdue )?"
    r"(exams?|courses?|classes|timetable|loans?|books?|tickets?|grades?|records?)\b|\b(does|did|has|is) (he|she) .*\b(exams?|courses?|loans?|books?|borrow\w*|enrolled)\b|"
    r"^(?!.*\b(can|may|if|for)\b).*\b(what|which|when|show|how many)\b.*\bmy (friend|flatmate|roommate|classmate|brother|sister|girlfriend|boyfriend)\b"
    r".*\b(borrow\w*|loans?|exams?|enrolled|courses?|registered)\b", re.I)


def _rows(sql: str, student_id: str) -> list:
    with connect() as db:
        return [dict(r) for r in db.execute(sql, (student_id,))]


def asks_about_someone_else(student_id: str, text: str) -> bool:
    """True if the message names another student, by ID or by full name. Their records are never shown."""
    text = text or ""
    if any(found.upper() != student_id.upper() for found in re.findall(r"\bS\d{4}\b", text, re.I)):
        return True
    lowered = text.lower().replace("\u2019", "'")
    own_words = re.search(r"\bmy (own |next |last )?(exams?|loans?|courses?|class(?:es)?|timetable|schedule|lectures?|tickets?|books?|grades?|records?)\b", lowered)
    if OTHER_PERSON.search(lowered) and not own_words:
        return True
    with connect() as db:
        professors = {r[0].lower() for r in db.execute("SELECT last_name FROM professors")}
        own = db.execute("SELECT first_name, last_name FROM students WHERE student_id=?", (student_id,)).fetchone()
        mine = {own["first_name"].lower(), own["last_name"].lower()} if own else set()
        rows = db.execute("SELECT first_name, last_name FROM students WHERE student_id != ?", (student_id,)).fetchall()
    if any(f"{r['first_name']} {r['last_name']}".lower() in lowered for r in rows):
        return True
    if professors & set(re.findall(r"\w+", lowered)):
        return False
    first_names = {r["first_name"].lower() for r in rows} - mine
    return any(re.search(rf"\b{re.escape(n)}'?s\b|\b(does|did|has|is|for|of|about) {re.escape(n)}\b", lowered) for n in first_names)


def first_name(student_id: str) -> str:
    return _rows("SELECT first_name FROM students WHERE student_id=?", student_id)[0]["first_name"]


def courses(student_id: str) -> list:
    return _rows("SELECT c.code, c.title FROM enrolments e JOIN courses c ON c.code=e.course_code "
                 "WHERE e.student_id=? ORDER BY c.code", student_id)


def professors(student_id: str) -> list:
    """The professors who teach the student's own courses."""
    return _rows("SELECT DISTINCT p.first_name, p.last_name FROM enrolments e JOIN courses c ON c.code=e.course_code "
                 "JOIN professors p ON p.id=c.professor_id WHERE e.student_id=? ORDER BY p.last_name, p.first_name", student_id)


def exams(student_id: str) -> list:
    return _rows("SELECT c.code, c.title, c.exam_date, c.exam_room FROM exam_registrations r "
                 "JOIN courses c ON c.code=r.course_code WHERE r.student_id=? ORDER BY c.exam_date", student_id)


def loans(student_id: str) -> list:
    rows = _rows("SELECT book, due_on FROM loans WHERE student_id=? ORDER BY due_on, book", student_id)
    for row in rows:
        row["days_overdue"] = max(0, (today() - date.fromisoformat(row["due_on"])).days)
        row["fee_eur"] = min(FEE_CAP, row["days_overdue"] * FEE_PER_DAY)
    return rows


def tickets(student_id: str) -> list:
    return _rows("SELECT id, room, item, damage, status FROM tickets WHERE student_id=? ORDER BY id", student_id)
