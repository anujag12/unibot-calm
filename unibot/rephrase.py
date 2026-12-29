"""Reword a few messages into wording that the small language model understands. The student's own words stay in the chat."""

import re
from datetime import timedelta

from . import campus
from .db import today
from .desk import named_professors

DAY = campus.DAY
VAGUE_REPORT = re.compile(r"\W*(?:hi |hello |hey )?(?:something|smth|sth|a thing)(?:'s| is| has| got)? (?:broken|damaged|not working|defective)\W*", re.I)
MENU_FOLLOW_UP = re.compile(rf"\W*(?:ok |and |then |what about |how about |what's )*(?P<rest>.*?)\b(?P<day>{DAY})\W*", re.I)
OPEN = re.compile(r"\b(menu|lunch|food|eat|library|exam|loan|book)\b", re.I)


def week_of(day_words: str) -> str:
    """The week name that the office-hours answer knows, for words such as 'tomorrow' or 'next monday'."""
    day = campus.resolve_day(day_words)
    if day is None:
        return "this week"
    monday = today() - timedelta(today().weekday())
    return {0: "this week", 1: "next week"}.get((day - monday).days // 7, "in two weeks")


def rephrase(text: str, seen: dict) -> str:
    if VAGUE_REPORT.fullmatch(text):
        return "I want to report something broken"
    if re.search(r"\b(how (much|expensive|cheap)|price|cost)\b", text, re.I) and re.search(r"\b(lunch|menu|meal|dish|food)\b", text, re.I):
        day = re.search(rf"\b(?:{DAY})\b", text, re.I)  # the menu shows the prices
        return f"what is on the menu {day[0] if day else 'today'}"
    # "Extend my loan" was taken for a request to list the loans, so the library's own wording is used.
    text = re.sub(r"\b(extend|prolong|renew) (my |the |a |this )?(library )?(loans?|books?)\b", "renew a library book", text, flags=re.I)
    if re.search(rf"\b(?:{DAY})\b", text, re.I) and not OPEN.search(text) and named_professors(text):
        return re.sub(rf"\b(?:on )?({DAY})\b", lambda m: week_of(m[1]), text, count=1, flags=re.I)
    if re.search(r"\b(schedule|timetable)\b", text, re.I) and named_professors(text):  # students can only see when to visit a professor
        return re.sub(r"\b(schedule|timetable)\b", "office hours", text, flags=re.I)
    week = re.fullmatch(r"\W*(?:ok |and |then |what about |how about )*(this week|next week|in two weeks)\W*", text, re.I)
    if week and seen.get("professor"):
        return f"office hours of Professor {seen['professor']} {week[1].lower()}"
    follow = MENU_FOLLOW_UP.fullmatch(text)
    about_food = follow and (not follow["rest"].strip() or re.search(
        r"\b(menu|lunch|food|eat|vegan|veg\w*|meat|fish|options?|dish\w*)\b", follow["rest"], re.I))
    if about_food and seen.get("topic") == "menu" and len(text.split()) <= 7:
        diet = campus.diet_from_text(follow["rest"])
        diet = diet if diet != "any" else seen.get("diet", "any")
        return f"what is the {'' if diet == 'any' else diet + ' '}menu {follow['day']}"
    return text
