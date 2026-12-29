"""Public campus facts: professors, office hours, places and the menu."""

import difflib
import re
from datetime import date, timedelta

from .db import connect, setting, today

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKS = {"this": 0, "next": 1, "after_next": 2}


def find_professors(name: str) -> list:
    """Exact word matches only, so Schmidt never matches Schmitt. Other words are ignored."""
    with connect() as db:
        rows = db.execute("SELECT * FROM professors ORDER BY last_name, first_name").fetchall()
    known = {part.lower() for r in rows for part in (r["first_name"], r["last_name"])}
    typed = [w for w in re.findall(r"[^\W\d_]+", (name or "").lower()) if len(w) > 2]
    words = [w for w in typed if w in known]
    if not words:  # a small typing mistake, such as "Loernz": only when nothing matches exactly
        words = [m[0] for w in typed if len(w) > 4 and (m := difflib.get_close_matches(w, known, n=1, cutoff=0.8))]
    if not words:
        return []
    return [r for r in rows if set(words) <= {r["first_name"].lower(), r["last_name"].lower()}]


def office_hours(professor_id: int, week: str = "this") -> list:
    """Office hours in the chosen week, with any cancellation reason. Past days are left out."""
    now = today()
    monday = now - timedelta(days=now.weekday()) + timedelta(weeks=WEEKS.get(week, 0))
    with connect() as db:
        slots = db.execute('SELECT weekday, start, "end" FROM office_hours WHERE professor_id=? '
                           "ORDER BY weekday, start", (professor_id,)).fetchall()
        cancelled = {r["day"]: r["reason"] for r in db.execute(
            "SELECT day, reason FROM cancellations WHERE professor_id=?", (professor_id,))}
    days = [(monday + timedelta(s["weekday"]), s) for s in slots]
    return [{"day": d, "start": s["start"], "end": s["end"], "cancelled": cancelled.get(d.isoformat())}
            for d, s in days if d >= now]


def _clean(query: str) -> str:
    return re.sub(r"^(the|a|an)\s+", "", (query or "").strip(), flags=re.I)


# Other words students use for the same place.
SYNONYMS = {"eat": "cafeteria", "gym": "fitness room", "fitness": "fitness room", "canteen": "cafeteria", "mensa": "cafeteria",
            "dining hall": "cafeteria", "printer": "print room", "printing": "print room", "copy": "print room",
            "computer help": "it help desk", "it support": "it help desk", "helpdesk": "it help desk", "computer problems": "it help desk", "tech support": "it help desk", "technical help": "it help desk",
            "student services": "student office", "wc": "toilet", "swimming": "sports hall", "sport": "sports hall",
            "sports": "sports hall", "study room": "group study room", "reading room": "silent reading room",
            "lost property": "reception and lost property", "lost and found": "reception and lost property"}
FILLER = re.compile(r"\b(the|a|an|room|office of|please|is|where|find|me|to|for|of)\b", re.I)


def find_places(query: str) -> list:
    query = _clean(query)
    if not query:
        return []
    with connect() as db:
        exact = db.execute("SELECT * FROM places WHERE upper(code)=upper(?)", (query,)).fetchall()
        if exact:
            return exact
        like = lambda text: db.execute("SELECT * FROM places WHERE instr(lower(name), lower(?)) > 0 "
                                       "ORDER BY code LIMIT 5", (text,)).fetchall()
        found = like(query)
        if found:
            return found
        lowered = query.lower()
        words = set(re.findall(r"[a-z0-9]+", FILLER.sub(" ", lowered)))
        if len(words) > 1:  # the same words in another order: "Turing lecture hall"
            rows = db.execute("SELECT * FROM places WHERE kind != 'office' ORDER BY code").fetchall()
            found = [r for r in rows if words <= set(re.findall(r"[a-z0-9]+", r["name"].lower()))]
            if found:
                return found[:5]
        code = re.search(r"\b([A-Za-z])[\s-]*((?:\d[\s-]*){3})\b", query)  # "b 201", "b201", "A2-11"
        if code:
            found = db.execute("SELECT * FROM places WHERE upper(code)=upper(?)",
                               (f"{code[1]}-{re.sub(r'[^0-9]', '', code[2])}",)).fetchall()
            return found  # a room code that does not exist must not turn into a guess
        for word, target in SYNONYMS.items():
            if re.search(rf"\b{re.escape(word)}\b", lowered):
                found = like(target)
                if found:
                    return found
        # "Prof. Fischer's office" or "where does Weber sit": the professor's office
        professors = find_professors(re.sub(r"['\u2019]s\b", "", query))
        if professors and len(professors) <= 3:
            return [r for p in professors for r in db.execute("SELECT * FROM places WHERE code=?", (p["office"],))]
        rest = FILLER.sub(" ", lowered).strip()
        found = like(rest) if len(rest) > 2 else []
        if found:
            return found
        # a small typing mistake, such as "lirbary": compare with the words in place names
        words = {w for (name,) in db.execute("SELECT name FROM places WHERE kind != 'office'") for w in re.findall(r"[a-z]{4,}", name.lower())}
        fixed = []
        for word in re.findall(r"[a-z]+", rest):
            close = difflib.get_close_matches(word, words, n=1, cutoff=0.8) if len(word) >= 6 and word not in words else []
            fixed.append(close[0] if close else word)
        corrected = " ".join(fixed)
        if corrected != rest:
            found = like(corrected)
            if found:
                return found
        # one word of the question may be the place ("whree library"): try the words one by one, longest first
        for word in sorted(set(fixed), key=len, reverse=True):
            if len(word) >= 4:
                found = like(word)
                if found:
                    return found
        return []


def room_code(query: str):
    """The exact room code for a code or a place name, or None if unknown or not unique."""
    rows = find_places(query)
    exact = [r for r in rows if _clean(query).lower() in (r["code"].lower(), r["name"].lower())]
    chosen = exact or rows
    return chosen[0]["code"] if len(chosen) == 1 else None


def codes_in(text: str) -> set:
    """All room codes written in a text."""
    return {f"{a.upper()}-{b}" for a, b in re.findall(r"\b([A-Za-z])[\s-]?(\d{3})\b", text or "")}


def room_label(code: str) -> str:
    """'A-102' or 'B-001 (Library)', so that the student can see a wrong room before confirming."""
    with connect() as db:
        row = db.execute("SELECT name FROM places WHERE code=?", (code,)).fetchone()
    return code if not row or code in row["name"] else f"{code} ({row['name']})"


def resolve_day(text: str):
    """'today', 'tomorrow' or a weekday name (the next such day, today included)."""
    text = (text or "today").strip().lower()
    now = today()
    if text in ("", "today"):
        return now
    if text == "tomorrow":
        return now + timedelta(1)
    if text in ("weekend", "the weekend", "this weekend", "on the weekend", "at the weekend"):
        return now + timedelta((5 - now.weekday()) % 7)  # the coming Saturday
    if text in ("day after tomorrow", "the day after tomorrow"):
        return now + timedelta(2)
    short = {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}
    text = re.sub(r"^(on|the|for)\s+", "", text)
    dated = re.search(r"\b(\d{1,2})(?:st|nd|rd|th|\.)?\s*(?:of\s+)?([a-z]{3})", text) or None
    months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    if dated and dated[2] in months:  # "13 january": the next such date
        try:
            day = date(now.year, months.index(dated[2]) + 1, int(dated[1]))
        except ValueError:
            return None
        return day if day >= now else day.replace(year=now.year + 1)
    next_week = bool(re.search(r"\bnext\b", text))
    text = re.sub(r"\b(this|next|coming|week)\b", " ", text).strip()
    index = WEEKDAYS.index(text) if text in WEEKDAYS else short.get(text.rstrip("."))
    if index is None:
        close = difflib.get_close_matches(text, WEEKDAYS, n=1, cutoff=0.8)  # "wensday", "firday"
        index = WEEKDAYS.index(close[0]) if close else None
    if index is not None and next_week:  # "next friday" is the Friday of next week
        return now - timedelta(now.weekday()) + timedelta(7 + index)
    return now + timedelta((index - now.weekday()) % 7) if index is not None else None


DAY = r"(?:the )?day after tomorrow|tomorrow|today|(?:(?:this|next|on|coming) )*(?:mon|tues|wednes|thurs|fri|satur|sun)day(?: next week)?"
DATE = r"\d{1,2}(?:st|nd|rd|th|\.)? (?:of )?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"


def day_in(text: str):
    """The day that the student wrote, or None. The language model shortens "next monday" to "monday"."""
    found = re.search(rf"\b({DAY}|{DATE})\b", (text or "").lower())
    return resolve_day(found[1]) if found else None


def diet_from_text(text: str) -> str:
    """vegan, vegetarian, meat or any, allowing typing mistakes such as 'vegige'. A vegan wish wins over a vegetarian one."""
    words = re.findall(r"[a-z]+", (text or "").lower())
    if any(w == "vegan" or difflib.get_close_matches(w, ["vegan"], n=1, cutoff=0.8) for w in words if len(w) > 3):
        return "vegan"
    if any(w in ("veg", "veggie", "veggies") or difflib.get_close_matches(w, ["vegetarian", "veggie"], n=1, cutoff=0.75)
           for w in words if len(w) > 2):
        return "vegetarian"
    if re.search(r"\b(no|without|don'?t eat|not eat)\s+(any\s+)?(meat|fish)\b|\bmeat[- ]?(free|less)\b", (text or "").lower()):
        return "vegetarian"
    return "meat" if {"meat", "fish", "chicken", "beef", "pork"} & set(words) else "any"


def menu(day: date, diet: str = "any") -> list:
    """Dishes for a day. The menu repeats every four weeks. Weekends have no menu."""
    anchor = date.fromisoformat(setting("menu_week_1_monday"))
    week = ((day - timedelta(day.weekday()) - anchor).days // 7) % 4 + 1
    allowed = {"vegan": ("vegan",), "vegetarian": ("vegetarian", "vegan"),
               "meat": ("meat or fish",)}.get((diet or "any").lower())
    with connect() as db:
        rows = db.execute("SELECT dish, diet, price_eur FROM menu WHERE week=? AND weekday=?",
                          (week, day.weekday())).fetchall()
    return [r for r in rows if not allowed or r["diet"] in allowed]
