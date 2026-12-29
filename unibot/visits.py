"""Turn "can I see Lena Fischer this week" into a plain office-hours question. Used only after Rasa did not understand."""

import re

from . import campus

VISIT = re.compile(r"\b(see|meet|visit|catch|reach|find|talk (to|with)|speak (to|with))\b", re.I)
OTHER_TOPIC = re.compile(r"'s\b|\b(exams?|courses?|classes|loans?|books?|tickets?|grades?|records?|office|room|where|email)\b", re.I)


# "office hours", without saying whose
NO_NAME = re.compile(r"\W*(please |can you |i want to |i would like to )*(show|see|find|give|tell|check|get|know)? ?(me )?(the |a |my |any )?"
                     r"((prof(essor)?'?s'? )?(office|consultation|visiting) hours?|prof(essor)?('?s'?)? (schedule|timetable)s?)"
                     r"( (of|for))?( (a|my|the) (prof(essor)?s?|teacher))?(?P<week> (this|next) week)?( please)?\W*", re.I)
SMALL_WORDS = set("prof professor dr mr ms mrs this next week in two weeks please for of the office hours and".split())
NOT_A_NAME = re.compile(r"\b(e-?mail|exams?|courses?|teach\w*|room|where|who|contact|loans?|books?|menu|library)\b", re.I)


def names_nobody(message: str):
    """The week words ("next week" or "") when a student asks for office hours without a name, otherwise None."""
    found = NO_NAME.fullmatch(message.replace("\u2019", "'"))
    return (found["week"] or "").strip().lower() if found else None


def only_a_name(message: str, week: str = ""):
    """The full question when the message is just a professor's name, as the answer to "Which professor?"."""
    words = [w for w in re.findall(r"[^\W\d_]+", message.lower()) if w not in SMALL_WORDS]
    if not 1 <= len(words) <= 2 or NOT_A_NAME.search(message) or not campus.find_professors(message):
        return None
    if re.search(r"\bweeks?\b", message, re.I):
        week = "in two weeks" if re.search(r"\btwo weeks\b", message, re.I) else "next week" if re.search(r"\bnext\b", message, re.I) else "this week"
    return f"office hours of Professor {' '.join(words).title()} {week or 'this week'}"


def office_hours_question(message: str):
    """The plain question, or None when the message does not ask to meet a professor by surname."""
    if not VISIT.search(message) or OTHER_TOPIC.search(message):
        return None
    words = set(re.findall(r"[^\W\d_]+", message.lower()))
    people = [p for p in campus.find_professors(message) if p["last_name"].lower() in words]
    if not people:
        return None
    # With a shared surname, only the surname is passed on, so that Rasa asks which person is meant.
    name = f"{people[0]['first_name']} {people[0]['last_name']}" if len(people) == 1 else people[0]["last_name"]
    if re.search(r"\b(two weeks|week after next)\b", message, re.I):
        return f"office hours of Professor {name} in two weeks"
    return f"office hours of Professor {name} {'next' if re.search(r'next week', message, re.I) else 'this'} week"
