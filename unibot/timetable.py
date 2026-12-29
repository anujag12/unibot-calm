"""The student's own class timetable: "my classes", "when is my first class on friday", "where is the databases lecture".

Class times come from the database. They are shown only for days inside the lecture period."""

import re
from datetime import date, timedelta

from . import campus
from .compound import DAMAGE
from .db import connect, setting, today

BREAK = (date(2026, 12, 21), date(2027, 1, 1))  # see data/docs/semester_dates.txt
CLASS = re.compile(r"\b(class(es)?(?! (of|in) \d)|lectures?(?! halls?\b)|seminars?(?! rooms?\b)|timetable|time table|schedule)\b", re.I)
MINE = re.compile(r"\b(i|my|me|i'm|i've)\b", re.I)
TIME = re.compile(rf"\b(when|where|what time|which room|hours?|times?|timetable|time table|schedule|next|first|last|this week|today|tonight|tomorrow|{campus.DAY}|"
                  r"weekend|have|got)\b", re.I)
BARE = re.compile(r"\W*(please |can you |could you |i want to |i need |and |ok )*(show|see|tell|give|list|know|check|what are|what is|what's|whats)? ?(me )?"
                  r"(my |the )?(class|lecture|course|weekly|week|study|uni)? ?(classes|class|lectures|hours?|times?|timetable|time table|schedule|plan)"
                  r"( (this|next) week)?( please)?\W*", re.I)
FREE = re.compile(r"\b(am i|i am|i'm|do i have a|when am i) free\b|\bfree day\b", re.I)
OTHER = re.compile(r"\b(exams?|office hours?|consultation|library|cafeteria|semester|period|start of|deadline|bus|train|prof\w*|dr|teach\w*|taught|lecturer|"
                   r"menu|lunch|opening|open|recorded|recordings?|slides|attend\w*|miss(ed)?|skip|mandatory|register|repair\w*|credits?|fees?|cancel\w*)\b", re.I)
DAY_ONLY = re.compile(rf"\W*(ok |and |then |what about |how about |on )*(?P<day>{campus.DAY}|{campus.DATE}|this week|next week)\W*", re.I)


def rows_for(student_id: str = None, course_code: str = None) -> list:
    where, value = ("e.student_id=?", student_id) if student_id else ("c.course_code=?", course_code)
    join = "JOIN enrolments e ON e.course_code=c.course_code " if student_id else ""
    with connect() as db:
        return [dict(r) for r in db.execute(
            'SELECT c.course_code, o.title, c.weekday, c.start, c."end", c.kind, c.room FROM classes c '
            f"JOIN courses o ON o.code=c.course_code {join}WHERE {where} ORDER BY c.weekday, c.start", (value,))]


def lectures_on(day: date) -> bool:
    return date.fromisoformat(setting("semester_start")) <= day <= date.fromisoformat(setting("semester_end")) \
        and not BREAK[0] <= day <= BREAK[1]


def line(row: dict, title: bool = True) -> str:
    return f"- {row['start']} to {row['end']}: " + (f"{row['title']}, " if title else "") + f"{row['kind']}, room {row['room']}"


def one_day(student_id: str, day: date) -> str:
    if not lectures_on(day):
        return f"You have no classes on {day:%A %d %B}. It is outside the lecture period."
    rows = [r for r in rows_for(student_id) if r["weekday"] == day.weekday()]
    if not rows:
        return f"You have no classes on {day:%A %d %B}."
    return f"Your classes on {day:%A %d %B}:\n" + "\n".join(line(r) for r in rows)


def one_week(student_id: str, monday: date) -> str:
    rows, parts = rows_for(student_id), []
    for n in range(5):
        day = monday + timedelta(n)
        lines = [line(r) for r in rows if r["weekday"] == n]
        if lines and lectures_on(day):
            parts.append("\n".join([f"{day:%A %d %B}"] + lines))
    if not parts:
        return f"You have no classes in the week of {monday:%d %B}."
    return f"Your classes in the week of {monday:%d %B}:\n\n" + "\n\n".join(parts)


def next_class(student_id: str) -> str:
    """The next day with classes, today included. The demo knows the date but not the time of day."""
    for n in range(8):
        day = today() + timedelta(n)
        if lectures_on(day) and any(r["weekday"] == day.weekday() for r in rows_for(student_id)):
            return one_day(student_id, day)
    return "You have no classes in the next seven days."


def of_course(course) -> str:
    rows = rows_for(course_code=course["code"])
    days = "\n".join(f"- {campus.WEEKDAYS[r['weekday']].title()} {r['start']} to {r['end']}: {r['kind']}, room {r['room']}" for r in rows)
    return f"{course['title']} takes place every week in the lecture period:\n{days}"


def answer(student_id: str, text: str, seen: dict, course=None):
    """The timetable answer, or None if the message is about something else."""
    text = text.replace("\u2019", "'")
    follow = seen.get("topic") == "classes" and DAY_ONLY.fullmatch(text)
    if not follow:
        if DAMAGE.search(text) or OTHER.search(text):
            return None
        if course and CLASS.search(text) and re.search(r"\b(when|where|what time|which (room|day)|what (room|day)|times?|hours?|next)\b", text, re.I):
            return of_course(course)
        own = CLASS.search(text) and MINE.search(text) and TIME.search(text)
        if not own and not BARE.fullmatch(text) and not (FREE.search(text) and campus.day_in(text)):
            return None
        if course:
            return of_course(course)
        if re.fullmatch(r"\W*(\w+ )?(hours?|times?|plan)\W*", text, re.I) and not CLASS.search(text):
            return None  # "hours" alone could be anything
    monday = today() - timedelta(today().weekday())
    day = campus.day_in(text)
    if day:
        return one_day(student_id, day)
    if re.search(r"\bnext week\b", text, re.I):
        return one_week(student_id, monday + timedelta(7))
    if re.search(r"\bnext (class|lecture|seminar)\b", text, re.I):
        return next_class(student_id)
    return one_week(student_id, monday)
