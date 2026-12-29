"""Fix likely typing mistakes using words the university actually uses (places, professors, topics).
Every message is corrected before it reaches Rasa; if that fails, the gateway retries with the exact words."""

import difflib
import functools
import re

from .db import ROOT, connect

TOPICS = """lunch menu cafeteria canteen library exam exams office hours professor consultation print printing wifi thesis
mensa vegan vegetarian tomorrow today borrow renew fine fee loan loans tickets ticket repair broken projector laptop chair room
building student campus register registration deadline deadlines schedule semester course courses tuition certificate
illness resit grade grades appeal counselling counseling international leave absence student card account password
timetable schedule classes class lecture lectures seminar seminars sprechstunde sprechzeiten helpdesk broken damaged working weekend saturday sunday monday tuesday wednesday thursday friday opening closed open""".split()


COMMON = """where there which would could should about after again also another because before being between both
cannot does doing during each either every first found from give going have having here into just know later
like made make many more most much must never next none only other over please really same since some still such
take tell than that their them then these they this those through today tomorrow under until upon very want were
what when whether while whom whose will with within without work write your yours three four five hello thanks
rector president marker whiteboard return again please ticket vending beamer beamers blind blinds touchpad faucet dispenser
escalator copier adapter flipchart lectern socket sockets forget cancel extend renew working wrong window windows light lights lamp lamps heater heating
radiator door doors handle keyboard mouse screen monitor cable table desk elevator lift toilet water leaking flickering
cracked loose stuck report somewhere please happened people office floor reregister reregistration""".split()


@functools.lru_cache(maxsize=1)
def english() -> frozenset:
    """Real English words (from the Whisper tokenizer, MIT licence), so that a correct word such as 'parking' or
    'rector' is never changed into a look-alike."""
    words = set(COMMON) | set((ROOT / "unibot" / "english_words.txt").read_text(encoding="utf-8").split())
    return frozenset(words)


@functools.lru_cache(maxsize=1)
def vocabulary() -> frozenset:
    words = set(TOPICS) | set(COMMON)
    for page in (ROOT / "data" / "docs").glob("*.txt"):
        words |= set(re.findall(r"[a-z]{4,}", page.read_text(encoding="utf-8").lower()))
    with connect() as db:
        for (name,) in db.execute("SELECT name FROM places"):
            words |= set(re.findall(r"[a-z]{4,}", name.lower()))
        for first, last in db.execute("SELECT first_name, last_name FROM professors"):
            words |= {first.lower(), last.lower()}
    return frozenset(words)


@functools.lru_cache(maxsize=1)
def student_names() -> frozenset:
    """Names are never respelled. They are not used as corrections either, so no student's name is suggested."""
    with connect() as db:
        rows = db.execute("SELECT first_name, last_name FROM students").fetchall()
    return frozenset(w for row in rows for name in row for w in re.findall(r"[a-z]+", name.lower()))


def distance(a: str, b: str) -> int:
    """Edit distance where swapping two neighbouring letters (a typical typing mistake) counts as one edit."""
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        rows[i][0] = i
    for j in range(len(b) + 1):
        rows[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


@functools.lru_cache(maxsize=2048)
def best_match(word: str):
    """The closest university word within one edit (two for long words), or None. Other English words are never used as
    a correction: that would turn an unusual but correct word into a different one ("tutors" became "tumors")."""
    limit = 1 if len(word) < 8 else 2
    best = None
    for candidate in vocabulary():
        if abs(len(candidate) - len(word)) > limit or candidate[0] != word[0] and candidate[:2] != word[1::-1][:2][::-1] \
                and candidate[1:2] != word[:1]:
            continue
        d = distance(word, candidate)
        if d > limit:
            continue
        rank = (d, len(candidate) != len(word), candidate)
        if best is None or rank < best[0]:
            best = (rank, candidate)
    return best[1] if best else None


def correct(text: str) -> str:
    """Replace unknown words that are one typing mistake away from a known word. Short and real words are left alone."""
    known = vocabulary()

    def fix(match):
        word = match.group(0)
        low = word.lower()
        if len(word) < 4 or low in known or low in english() or low in student_names():
            return word
        if low.endswith("s") and (low[:-1] in known or low[:-1] in english()):
            return word  # a plural or verb form of a known word
        if len(word) == 4:  # so short that only two swapped letters are safe to repair: "ltae" is "late"
            swaps = [low[:i] + low[i + 1] + low[i] + low[i + 2:] for i in range(3)]
            return next((w for w in swaps if w in known), word)
        return best_match(low) or word

    return re.sub(r"[A-Za-z]+", fix, text or "")
