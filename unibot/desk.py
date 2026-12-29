"""The front desk: answers that must be exact or must not wait for the language model.

Personal library fees, exam dates, who teaches a course, a professor's email and a few rules that the small model mixes up.
Every fact comes from the database or from a policy page, which is named as the source. `answer` returns None for
everything else, and then the message goes to Rasa as usual."""

import re
from datetime import date

from . import campus, records, timetable
from .compound import DAMAGE
from .db import connect, setting, today

FEE_LIMIT = 10.0  # unpaid fees above this block borrowing and renewal, see data/docs/library_borrowing.txt

LOST = re.compile(r"\b(?:i(?:'ve| have)? (?:just )?(?:lost|misplaced|left)|(?:i )?(?:can'?t|cannot) find|lost|missing) my (?:\w+ )?"
                  r"(student card|id card|student id|card|id|keys?|wallet|purse|phone|laptop|tablet|bag|backpack|umbrella|jacket|coat|"
                  r"scarf|hat|gloves|bottle|headphones|earphones|airpods|glasses|charger|usb stick|calculator|watch|ring|bike)\b(?! (at home|in my|charger|reader|payment|to success|number|cable))", re.I)
LEFT_BEHIND = re.compile(r"\bsomething (that )?i(?:'ve| have)? (left|lost|forgot)\b|\bi(?:'ve| have)? (left|lost|forgot) something\b|\blost (and found|property)\b", re.I)
PRINTING = re.compile(r"\b(can|could|may|how do) i\b.*\b(print|photocopy)\b", re.I)
EXAM_PERIOD = re.compile(r"\bwhen (are|is|do|does)\b.*\b(winter|summer|semester)\b.*\bexams?\b|\bexam periods?\b", re.I)
FOUND = re.compile(r"\bi(?:'ve| have)? (?:just )?found (?:a|an|some|someone'?s) (?:\w+ )?"
                   r"(card|id|keys?|wallet|purse|phone|laptop|bag|backpack|umbrella|jacket|glasses|headphones)\b", re.I)
WIFI = re.compile(r"\b(wi-?fi|wlan|eduroam|internet)\b", re.I)
WIFI_HARDWARE = re.compile(r"\b(router|access point|cable|socket|port|antenna|report|repair|ticket)\b", re.I)
WIFI_TROUBLE = re.compile(r"\b(not work\w*|stopped|(doesn'?t|does not|won'?t|can'?t|cannot|isn'?t) \w+|fail\w*|broken|down|problem|trouble|dead)\b", re.I)
HUMAN = re.compile(r"\b(talk|speak|chat) (to|with) (a |an |the |some )?(real |actual |live )?(human|person|agent|operator|someone|somebody|staff)\b(?! (from|in|at|about))|"
                   r"\b(want|need|get me|give me|connect me (to|with)) (a |an )?(real |actual |live )?(human( being)?|person|agent|operator)"
                   r"( (please|now|here|instead))*\W*$", re.I)
ANGRY = re.compile(r"\b(this|you|it|bot|unibot)('?s| is| are|'re)? (\w+ )?(useless|stupid|terrible|awful|rubbish|garbage|annoying|dumb|crap)\b|"
                   r"\byou (never|don'?t|do not|can'?t) (understand|help|listen|get)\b|\b(useless|stupid|dumb) (bot|chatbot|thing|assistant)\b", re.I)
TEACHES = re.compile(r"\b(who|which professor|what professor)\b.*\b(teach(es|ing)?|taught|lecturer|professor|gives|runs|holds|instructor)\b", re.I)
THE_LECTURER = re.compile(r"\W*(and |ok |so )*(who'?s|who is|who are|whos) (the|its|that) (lecturer|professor|prof|teacher|instructor)\W*|"
                          r"\W*(and |ok |so )*who (teaches|gives|runs|holds) (it|that|this|that one)\W*", re.I)
STRESS = re.compile(r"\b(some(one|body)|any(one|body)) (i can |to )(talk|speak) (to|with)\b|\b(stressed|overwhelmed|burn(ed|t) out|burnout|lonely|depress\w*|"
                    r"anxious|anxiety|homesick|panicking|haven'?t slept)\b", re.I)
NO_DATA = re.compile(r"\b(parking|dorms?|dormitor(y|ies)|student (housing|residence)|halls of residence|accommodation|flats? to rent)\b", re.I)
THESIS_MORE = re.compile(r"\W*(and |but |ok |so |what if )*(can|could|may|do|is|i need|i want|there)?\b ?(i|there)? ?(get|have|need|ask for|extend)? ?"
                         r"(an? |any |some )?(more time|extension|extra time|longer|it|the deadline)( be extended)?( for (it|that))?\W*", re.I)
PASS_MARK = re.compile(r"(?<![\d.,])([1-5])[.,](\d)(?!\d)")
FEE_IF = re.compile(r"\b(owe|pay|fees?|fines?|cost)\b.*\bif i (return|bring|give|hand)\b", re.I)
WHAT_TEACHES = re.compile(r"\b(what|which)\b.*\b(courses?|class(es)?|subjects?)\b.*\bteach(es|ing)?\b|\bwhat does\b.*\bteach\b", re.I)
CONTACT = re.compile(r"\b(e-?mails?|mail address|contact|reach|write to)\b", re.I)
PERSONAL_PRONOUN = re.compile(r"\b(him|her|them|his|their|she|he)\b", re.I)
OTHER_FEES = re.compile(r"\b(print\w*|cop(y|ies)|card|regist\w*|re-?regist\w*|semester|tuition|replac\w*|course|exam|lunch|menu)\b", re.I)
FEES = re.compile(r"\b(how much|what)\b.*\b(i|my)\b.*\b(owe|pay|fees?|fines?)\b|\b(fees?|fines?) so far\b|\bdo i (owe|have (any )?(late |library |unpaid )?(fees?|fines?))\b|"
                  r"\bmy (total |late |library |unpaid |overdue )*(fees?|fines?)\b", re.I)
LIBRARY = re.compile(r"\b(books?|loans?|library|overdue|late fees?|fines?)\b", re.I)
DUE = re.compile(r"\bdue (first|next|soonest)\b|\bwhich (one|book)\b.*\b(due|back)\b|\bwhen (is|are) (it|they|the first one) due\b", re.I)
BORROW_MORE = re.compile(r"\bcan i\b.*\bborrow (another|more|again|one more)\b", re.I)
LOAN_TIME = re.compile(r"\bhow (long|many (days|weeks))\b.*\b(borrow|keep|lend|lent|loan)\b", re.I)
BORROW = re.compile(r"\b(can|could|may|am) i\b.*\b(borrow|renew|extend|allowed to borrow)\b", re.I)
RENEW_FOR_ME = re.compile(r"\b(can|could|will|would) you (please )?(renew|extend|prolong)\b.*\b(books?|loans?)\b|\b(renew|extend) (my|the) (books?|loans?).*\bfor me\b", re.I)
MORE_TIME = re.compile(r"\b(more time|extension|extend|extra (time|weeks?)|longer|postpone)\b", re.I)
AGAIN = re.compile(r"\b(fail(ed)?|repeat|resit|retake|another (try|attempt|chance)|(second|third|fourth) (try|attempt|time|chance)|twice)\b", re.I)
EXAM = re.compile(r"\bexams?\b|\b(written|sit|sitting)\b", re.I)
LATER = re.compile(r"\b(first|second|third|last|next)( (one|exam)\b|\W*$)|\b(one )?after (that|it)\b", re.I)
NO_HOURS = {"exam office": "A-110", "student office": "A-101", "career service": "A-013", "finance office": "A-113", "registrar": "A-114",
            "admissions office": "A-112", "reception": "A-001", "sports office": "S-102", "health service": "A-014"}
EXAM_RULE = re.compile(r"\b(regist\w*|sign up|deadline|ill|sick|illness|withdraw|resit|retake|fail\w*|pass|grades?|appeal|review|periods?|cheat\w*|"
                       r"office|rules?|results?|material)\b", re.I)
WHEN_WHERE = re.compile(r"\b(when|where|what (time|day|date|room)|which (room|day)|date|room|how about|what about)\b", re.I)


def page(name: str) -> str:
    return f"\nSources:\n[1] {setting('base_url')}/{name}"


def day_text(iso: str) -> str:
    return f"{date.fromisoformat(iso):%A %d %B %Y}"


def find_course(message: str):
    """The one course that the message names, by its title or by a word that only its title has."""
    text = " ".join(re.findall(r"[a-z]+", message.lower()))
    with connect() as db:
        rows = db.execute("SELECT c.code, c.title, c.exam_date, c.exam_room, p.first_name, p.last_name, p.email, p.office "
                          "FROM courses c JOIN professors p ON p.id=c.professor_id").fetchall()
    titles = {r["code"]: " ".join(re.findall(r"[a-z]+", r["title"].lower())) for r in rows}
    full = [r for r in rows if re.search(rf"\b{re.escape(titles[r['code']])}\b", text)]
    if full:
        return max(full, key=lambda r: len(r["title"]))
    every = [w for title in titles.values() for w in set(title.split())]
    known = set(text.split())
    hits = [r for r in rows if any(len(w) >= 7 and every.count(w) == 1 and (w in known or w.rstrip("s") in known)
                                   for w in titles[r["code"]].split())]
    return hits[0] if len(hits) == 1 else None


def named_professors(message: str) -> list:
    """Professors whose surname is written in the message."""
    words = set(re.findall(r"[^\W\d_]+", re.sub(r"['\u2019]s\b", "", message.lower())))
    people = [p for p in campus.find_professors(re.sub(r"['\u2019]s\b", "", message)) if p["last_name"].lower() in words]
    if people:
        return people
    spelled = {w[:-1] for w in words if w.endswith("s")}  # "webers email"
    with connect() as db:
        rows = db.execute("SELECT * FROM professors ORDER BY last_name, first_name").fetchall()
    people = [p for p in rows if p["last_name"].lower() in spelled]
    exact = [p for p in people if p["first_name"].lower() in words]
    return exact or people


def place_text(code: str) -> str:
    with connect() as db:
        row = db.execute("SELECT * FROM places WHERE code=?", (code,)).fetchone()
    return f"room {row['code']}, {row['building']}, floor {row['floor']}" if row else f"room {code}"


def contact(people: list) -> str:
    return "\n".join(f"Prof. {p['first_name']} {p['last_name']} ({p['department']}): {p['email']}, office {p['office']}." for p in people)


def fee_total(student_id: str) -> float:
    return sum(loan["fee_eur"] for loan in records.loans(student_id))


def fee_note(student_id: str) -> str:
    total = fee_total(student_id)
    if not total:
        return "You have no late fees."
    blocked = total > FEE_LIMIT
    return f"Your late fees so far: {total:.2f} EUR in total." + (
        f" This is above {FEE_LIMIT:.0f} EUR, so borrowing and renewal are blocked until you pay." if blocked else "")


def exam_answer(student_id: str, message: str, course) -> str:
    registered = {e["code"] for e in records.exams(student_id)}
    when = f"{day_text(course['exam_date'])}, {place_text(course['exam_room'])}"
    if course["code"] in registered:
        return f"Your {course['title']} exam is on {when}."
    return f"You are not registered for the {course['title']} exam. It is on {when}."


def days(count: int) -> str:
    return f"{count} day" + ("" if count == 1 else "s")


def exam_rule(text: str, seen: dict):
    """Pass mark, exam registration, illness and re-registration: the small model mixed up these rules."""
    mark = PASS_MARK.search(text)
    if mark and re.search(r"\b(pass\w*|fail\w*|grades?|enough|good|ok|okay)\b", text, re.I):
        grade = float(f"{mark[1]}.{mark[2]}")
        if 1 <= grade <= 5:
            return (f"{'Yes' if grade <= 4 else 'No'}, {grade:.1f} is {'a pass' if grade <= 4 else 'not a pass'}. Grades run from 1.0 (very good) "
                    "to 5.0 (fail), and the lowest passing grade is 4.0.") + page("grading")
    again = re.search(r"\bre-?\s?regist\w*", text, re.I)
    bare = re.fullmatch(r"\W*(and |ok |so |but )*(what (happens )?if i('m| am)? (miss|missed|forget|late)( (it|that|the deadline|this))?|(until|till|by) when|"
                        r"what does (it|that) cost|when is (it|the deadline))\W*", text, re.I)
    if (again and re.search(r"\b(miss\w*|late|later|forg\w+|happens|deadline|when|until|cost|fees?)\b", text, re.I)) \
            or (bare and seen.get("topic") == "re-registration"):
        return ("Re-register for the summer semester 2027 by 15 February 2027. A late re-registration costs an extra 25 EUR. Students who do "
                "not re-register by 15 March 2027 are removed from the register.") + page("re-registration")
    if re.search(r"\bexams?\b", text, re.I) and not again:
        if re.search(r"\bmissed\b", text, re.I) or (re.search(r"\bcertificate\b", text, re.I) and re.search(r"\b(ill|sick|miss\w*|no|without|late)\b", text, re.I)):
            return ("If you were ill, send a medical certificate to the Exam Office, room A-110, within 3 days of the exam. The exam then does not "
                    "count as an attempt. Without a certificate, a missed registered exam is graded 5.0.") + page("exam-illness")
        if MORE_TIME.search(text) and re.search(r"\bextra time|more time|longer\b", text, re.I) and not re.search(r"\b(dyslexi\w*|adhd|disab\w*|impair\w*|chronic\w*)\b", text, re.I):
            return ("Extra time is possible for students with a disability or long-term illness. They apply to the examination committee at least "
                    "4 weeks before the exam. The pages say nothing about a short injury, so please ask the Exam Office, room A-110, soon.") \
                + page("disadvantage-compensation")
    asks_register = re.search(r"\bregist\w*|\bsign up\b", text, re.I) and re.search(r"\bexams?\b", text, re.I) and not again \
        and re.search(r"\b(still|deadline|until|by when|too late|when (can|do|should|must|is))\b", text, re.I) \
        and not re.search(r"\b(withdraw|deregister|without|am i|my)\b", text, re.I)
    if asks_register or (seen.get("topic") == "exam registration" and re.fullmatch(r"\W*(and )?(until|till|by) when\W*|\W*(and )?when is the deadline\W*", text, re.I)):
        first, last = date(2027, 1, 4), date(2027, 1, 15)
        state = "Registration is open now. " if first <= today() <= last else "Registration is closed now. " if today() > last else ""
        return state + "Register for winter semester exams between 4 and 15 January 2027." + page("exam-registration")
    return None


def later_exam(student_id: str, which: str, seen: dict) -> str:
    """'the first one', 'the last one' or 'the one after that' among the exams that are still to come."""
    coming = [e for e in records.exams(student_id) if e["exam_date"] >= today().isoformat()]
    at = {"first": 0, "second": 1, "third": 2, "last": len(coming) - 1}.get(which.split()[0])
    if at is None:  # after the exam we just talked about, or simply the next one
        known = [i for i, e in enumerate(coming) if seen.get("course") and e["code"] == seen["course"]["code"]]
        at = known[0] + 1 if known else 0
    if not 0 <= at < len(coming):
        return "You have no exam after that." if coming else "You have no exam coming up."
    exam = coming[at]
    return f"Your {exam['title']} exam is on {day_text(exam['exam_date'])}, {place_text(exam['exam_room'])}."


def answer(student_id: str, message: str, seen: dict):
    """The exact answer, or None. `seen` remembers the last course, professor, room and topic of this chat for follow-ups."""
    text = message.replace("\u2019", "'")
    if records.asks_about_someone_else(student_id, text) \
            and re.search(r"\b(exams?|courses?|loans?|books?|tickets?|grades?|records?|borrowed|registered|enrolled|class(es)?|lectures?|timetable|schedule)\b", text, re.I):
        return "I can only show your own records, not those of other students."

    classes = timetable.answer(student_id, text, seen, find_course(text))
    if classes:
        return classes

    if LOST.search(text):
        item = LOST.search(text)[1].lower()
        if "card" in item or item in ("id", "student id"):
            return ("Report the lost card to the Student Office, room A-101, so that it can be blocked. A replacement costs 15 EUR. "
                    "You can also ask at the reception, room A-001, where lost items are collected."
                    + (" I don't know whether you can sit an exam without it. Please ask the Exam Office, room A-110."
                       if EXAM.search(text) else "")) + page("student-card")
        return "Lost items are collected at the reception, room A-001. Unclaimed items are kept for three months." + page("lost-property")
    if LEFT_BEHIND.search(text):
        return "Lost items are collected at the reception, room A-001. Unclaimed items are kept for three months." + page("lost-property")
    if PRINTING.search(text) and not DAMAGE.search(text) and not re.search(r"\b(rooms?|shop|3d|lab|report)\b", text, re.I):
        return ("Printers are in the library and in room C-002. A black and white page costs 0.05 EUR and a colour page 0.15 EUR, "
                "paid with the student card.") + page("printing")
    if EXAM_PERIOD.search(text) and not re.search(r"\b(my|i|regist\w*|library|open|results?)\b", text, re.I):
        return ("Winter semester 2026/27 exams take place from 8 to 26 February 2027, summer semester 2027 exams from 26 July to "
                "13 August 2027.") + page("exam-periods")
    if FOUND.search(text):
        return "Thank you. Please bring it to the reception, room A-001. Lost items are collected there." + page("lost-property")

    if WIFI.search(text) and WIFI_TROUBLE.search(text) and not WIFI_HARDWARE.search(text):
        return ("Connect to the network NH-Campus and sign in with your university account. If it fails after a password change, "
                "forget the network and connect again. If that does not help, go to the IT Help Desk, room C-001, "
                "Monday to Friday 09:00 to 17:00.") + page("wifi")

    if STRESS.search(text) and not DAMAGE.search(text):
        return ("I'm sorry, that sounds hard. The student counselling service offers free and confidential talks about study stress and "
                "personal problems. It is in room A-012. Visit on Wednesday between 13:00 and 15:00, or book by email. In an emergency, "
                "call 112.") + page("counselling")
    if NO_DATA.search(text) and not DAMAGE.search(text) and not re.search(r"\bfees?\b", text, re.I):
        return f"I don't know. I have no information about {NO_DATA.search(text)[1].lower()}. The Student Office, room A-101, may be able to help."
    angry = ANGRY.search(text) and not re.search(r"[,.;!]\s*(but )?(when|where|what|how|who|can|show|is|are)\b", text, re.I)
    if (HUMAN.search(text) or angry) and not DAMAGE.search(text):
        return ("I'm sorry I could not help. The Student Office in room A-101 can help you in person, and the IT Help Desk in "
                "room C-001 helps with computer problems.\nIf you want to try again, ask about one thing at a time, "
                "for example \"office hours Anna Weber\" or \"when can I renew a book\".")

    if re.search(r"\bthesis\b", text, re.I) or seen.get("topic") == "thesis":
        if re.search(r"\bthesis\b", text, re.I) and AGAIN.search(text):
            return ("The final thesis may be repeated only once, so there are two attempts in total. The extra attempt after "
                    "three failed exams does not apply to the thesis. The Exam Office, room A-110, can explain what this "
                    "means for you.") + page("exam-resits")
        about_it = re.search(r"\bthesis\b", text, re.I) or THESIS_MORE.fullmatch(text)
        if about_it and MORE_TIME.search(text) and not re.search(r"\bregist", text, re.I) and not LIBRARY.search(text) and not EXAM.search(text):
            return "One extension of up to 4 weeks is possible if you ask for it before the deadline and give a reason." + page("thesis")

    if MORE_TIME.search(text) and re.search(r"\b(assignment|homework|essay|coursework|term paper|project|lab report)\b", text, re.I):
        return "I don't know of a general rule for that in the university pages. Please ask the professor who set the work. " \
               "I can give you their office hours or email."
    if re.search(r"\b(dyslexi\w*|adhd|disab\w*|impair\w*|chronic\w*)\b", text, re.I) and EXAM.search(text):
        return ("Yes, students with a disability or long-term illness can apply for changes such as extra time or a separate room. "
                "Apply to the examination committee with supporting evidence at least 4 weeks before the exam.") + page("disadvantage-compensation")
    rule = exam_rule(text, seen)
    if rule:
        return rule
    if re.search(r"\bexams?\b", text, re.I) and re.search(r"\b(without (being )?regist\w*|(not|never|forgot to|didn'?t) regist\w*|unregistered)\b", text, re.I):
        return ("Without registration you cannot sit an exam, even if you attended the course. For the winter semester, register "
                "between 4 and 15 January 2027.") + page("exam-registration")
    if re.search(r"\b(overdue|late fees?|library fees?|fines?)\b", text, re.I) and re.search(r"\bexams?\b", text, re.I):
        return ("The university pages only say that library fees above 10 EUR block borrowing and renewal. They name no effect on "
                "exams. For an exam you must be registered in time.") + page("library-borrowing")
    office = next((n for n in NO_HOURS if n in text.lower()), None)
    if re.search(r"\bhelp ?desk\b", text, re.I) and re.search(r"\b(open|opens|close|closes|opening|hours)\b", text, re.I):
        return "The IT Help Desk, room C-001, is open Monday to Friday 09:00 to 17:00." + page("it-account")
    if office and re.search(r"\b(open|opens|close|closes|closing|opening|hours)\b", text, re.I):
        return f"The {office.title()} is in {place_text(NO_HOURS[office])}. I don't have its opening hours."

    if BORROW_MORE.search(text) and (LIBRARY.search(text) or seen.get("topic") == "loans") and fee_total(student_id) <= FEE_LIMIT:
        return "Yes, nothing blocks you at the moment. " + fee_note(student_id) + " Books are lent for 28 days." + page("library-borrowing")
    rows = records.loans(student_id)
    if re.search(r"\boverdue\b", text, re.I) and (seen.get("topic") == "loans" or LIBRARY.search(text)) \
            and re.search(r"\b(which|what|any|are|show|list)\b", text, re.I) and re.search(r"\b(i|my|which (ones? )?(are|is))\b", text, re.I) \
            and not re.search(r"\b(happens|if|fees?|fines?|pay)\b", text, re.I):
        late = [f"- {r['book']}, due {r['due_on']} ({days(r['days_overdue'])} late, {r['fee_eur']:.2f} EUR)" for r in rows if r["days_overdue"]]
        return "\n".join(["Your overdue books:"] + late + [fee_note(student_id)]) if late else "None of your books is overdue."
    if FEE_IF.search(text) and campus.day_in(text):
        words = set(re.findall(r"[a-z]{5,}", text.lower()))
        chosen = [r for r in rows if words & set(re.findall(r"[a-z]{5,}", r["book"].lower()))] or (rows if len(rows) == 1 else [])
        if len(chosen) == 1:
            back = campus.day_in(text)
            late = max(0, (back - date.fromisoformat(chosen[0]["due_on"])).days)
            return (f"{chosen[0]['book']} is due on {day_text(chosen[0]['due_on'])}. If you return it on {day_text(back.isoformat())}, the late fee "
                    f"is {min(records.FEE_CAP, late * records.FEE_PER_DAY):.2f} EUR ({days(late)} late).") + page("library-borrowing")
    if seen.get("topic") == "loans" and fee_total(student_id) <= FEE_LIMIT and re.fullmatch(
            r"\W*(and |ok |so )*can i (renew|extend) (it|this|that|them|(the )?[\w ]{1,30} (one|book))\W*", text, re.I):
        return "A loan can be renewed twice unless another person has reserved the book. Please ask at the library, room B-001." + page("library-borrowing")
    if DUE.search(text) and seen.get("topic") == "loans" or re.search(r"\bmy (next|first) (book|loan) .*due\b", text, re.I):
        return (f"{rows[0]['book']} is due first, on {day_text(rows[0]['due_on'])}"
                + (f". It is {days(rows[0]['days_overdue'])} overdue." if rows[0]["days_overdue"] else ".")) if rows else "You have no books on loan."
    if RENEW_FOR_ME.search(text) and (LIBRARY.search(text)):
        blocked = " " + fee_note(student_id) if fee_total(student_id) > FEE_LIMIT else ""
        return "I cannot renew books for you. Please ask at the library, room B-001. A loan can be renewed twice unless another person has " \
               "reserved the book." + blocked + page("library-borrowing")
    if LOAN_TIME.search(text) and re.search(r"\bbooks?\b", text, re.I) and not re.search(r"\b(overdue|late)\b", text, re.I):
        blocked = " " + fee_note(student_id) if fee_total(student_id) > FEE_LIMIT else ""
        return ("Books are lent for 28 days. A loan can be renewed twice unless another person has reserved the book."
                + blocked + page("library-borrowing"))
    if BORROW.search(text) and not re.search(r"\b(thesis|reference|red label)\b", text, re.I) and fee_total(student_id) > FEE_LIMIT \
            and (LIBRARY.search(text) or seen.get("topic") == "loans"):
        return ("Not at the moment. " + fee_note(student_id) + " After that, a loan can be renewed twice unless another person has "
                "reserved the book.") + page("library-borrowing")
    if FEES.search(text) and (re.search(r"\b(overdue|late|fines?|library|owe)\b", text, re.I) or LIBRARY.search(text)) \
            and not re.search(r"\b(if|per day|maximum|max)\b", text, re.I) and not OTHER_FEES.search(text):
        lines = [f"- {loan['book']}: {loan['fee_eur']:.2f} EUR ({days(loan['days_overdue'])} late)"
                 for loan in records.loans(student_id) if loan["fee_eur"]]
        return "\n".join([fee_note(student_id)] + lines)

    if re.search(r"\bcheap(er|est)?\b", text, re.I) and (seen.get("topic") == "menu" or re.search(r"\b(menu|lunch|dish\w*|meal|food|vegan|vegetarian)\b", text, re.I)):
        day = campus.day_in(text) or today()
        dishes = sorted(campus.menu(day), key=lambda d: d["price_eur"])
        if dishes:
            return f"On {day:%A %d %B}, cheapest first:\n" + "\n".join(f"- {d['dish']} ({d['diet']}), {d['price_eur']:.2f} EUR" for d in dishes)
    if seen.get("menu") and re.fullmatch(r"\W*(and )?(how much|how expensive|what)('s| is| are| does| do)? ?(it|that|they|the price|the prices)?( cost)?\W*", text, re.I) \
            and re.search(r"\b(much|expensive|price|cost)", text, re.I):
        return "The prices are in the menu.\n" + seen["menu"]
    if seen.get("professor") and re.search(r"\bcancel(led|lations?|s|ed)\b", text, re.I) and len(text.split()) <= 8:
        people = named_professors(seen["professor"])
        if len(people) == 1:
            with connect() as db:
                gone = db.execute("SELECT day, reason FROM cancellations WHERE professor_id=? AND day>=? ORDER BY day",
                                  (people[0]["id"], today().isoformat())).fetchall()
            name = f"Prof. {people[0]['first_name']} {people[0]['last_name']}"
            return f"Cancelled office hours of {name}:\n" + "\n".join(f"- {day_text(g['day'])} ({g['reason']})" for g in gone) \
                if gone else f"I know of no cancelled office hours of {name}."

    course = find_course(text)
    it = re.search(r"\b(it|that|this)\b", text, re.I) and len(text.split()) <= 8
    if THE_LECTURER.fullmatch(text) and seen.get("course"):
        text, it = "who teaches it", True
    if TEACHES.search(text) and not re.search(r"\b(lab|library|office|cafeteria|service|committee)\b", text, re.I):
        chosen = course or (seen.get("course") if it else None)
        if chosen:
            return (f"{chosen['title']} is taught by Prof. {chosen['first_name']} {chosen['last_name']} "
                    f"(office {chosen['office']}, {chosen['email']}).")
    if WHAT_TEACHES.search(text):
        people = named_professors(text)
        if len(people) == 1:
            with connect() as db:
                rows = db.execute("SELECT title FROM courses WHERE professor_id=? ORDER BY title", (people[0]["id"],)).fetchall()
            name = f"Prof. {people[0]['first_name']} {people[0]['last_name']}"
            return f"{name} teaches:\n" + "\n".join(f"- {r['title']}" for r in rows) if rows else f"I have no course listed for {name}."

    if CONTACT.search(text) and not EXAM_RULE.search(text):
        people = named_professors(text)
        if not people and PERSONAL_PRONOUN.search(text) and seen.get("professor"):
            people = named_professors(seen["professor"])
        if 0 < len(people) <= 3:
            return contact(people)
    if re.search(r"\b(his|her|their) office\b(?! hours)|\b(which|what) floor\b.*\b(that|the|it|office)\b", text, re.I) and not campus.codes_in(text) \
            and not campus.find_professors(text) and seen.get("professor"):
        people = named_professors(seen["professor"])
        if len(people) == 1:
            return f"Prof. {people[0]['first_name']} {people[0]['last_name']}: {place_text(people[0]['office'])}."

    if not EXAM_RULE.search(text):
        if course and re.match(r"\W*(and |ok |so )*when('?s| is)\b", text, re.I) and not EXAM.search(text) \
                and not re.search(r"\b(office|lecture|class|semester|professor|prof)\b", text, re.I) and len(text.split()) <= 7:
            return exam_answer(student_id, text, course) + "\n\n" + timetable.of_course(course)
        if course and WHEN_WHERE.search(text) and (EXAM.search(text) or seen.get("topic") == "exams"):
            return exam_answer(student_id, text, course)
        if re.search(r"\bmy (next|first|upcoming) exam\b", text, re.I):
            coming = [e for e in records.exams(student_id) if e["exam_date"] >= today().isoformat()]
            if not coming:
                return "You have no exam coming up."
            first = coming[0]
            return f"Your next exam is {first['title']} on {day_text(first['exam_date'])}, {place_text(first['exam_room'])}."
        if seen.get("topic") == "exams" and LATER.search(text) and len(text.split()) <= 8:
            return later_exam(student_id, LATER.search(text)[0].lower(), seen)
        if it and seen.get("course") and not re.search(r"\b(open|close|closed|due)\b", text, re.I) and re.search(r"\b(what|which) (room|day|date|time)\b|\b(when|where) is (it|that)\b", text, re.I):
            return exam_answer(student_id, text, seen["course"])

    if seen.get("place") and re.search(r"\b(what|which) (floor|building|room) (was|is) (that|it)\b|\bwhere('s| was| is) (that|it)\b", text, re.I):
        return seen["place"]
    return None


def remember(seen: dict, message: str, reply: str) -> None:
    """Keep what the last exchange was about. The newest topic replaces the older one."""
    course = find_course(reply) if EXAM.search(reply) and reply.count("\n- ") == 0 else None
    course = course or (find_course(message) if EXAM.search(message) or TEACHES.search(message) or timetable.CLASS.search(message)
                        or "takes place every week" in reply else None)
    person = re.search(r"Prof\. (\w[\w'-]+ \w[\w'-]+)", reply)
    place = re.search(r"^.{2,60}: room [A-Z]-\d{3}, .+, floor \d\.$", reply) if "\n" not in reply else None
    topics = [("re-registration", r"\bre-?\s?regist\w*"), ("exam registration", r"\bregist\w* .*\bexams?\b|\bexams? regist\w*"), ("thesis", r"\bthesis\b"), ("exams", r"\bexams?\b"), ("loans", r"\b(loans?|books?|late fees?)\b"), ("menu", r"^Menu for\b")]
    topic = next((name for name, pattern in topics if re.search(pattern, message if name != "menu" else reply, re.I)), None)
    topic = topic or ("exams" if re.match(r"Your .*\bexam\b", reply) else "loans" if reply.startswith("Your library loans")
                      else "classes" if reply.startswith(("Your classes", "You have no classes")) else None)
    if course or person or place or topic:
        seen.clear()
        seen.update({k: v for k, v in (("course", course), ("professor", person and person[1]), ("place", place and place[0]),
                                       ("topic", topic)) if v})
        if topic == "menu":
            seen["diet"] = campus.diet_from_text(message)
            seen["menu"] = reply
