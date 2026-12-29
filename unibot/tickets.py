"""Repair tickets and the suggestion that a photo leaves for the chat to pick up."""

import difflib
import re
import time
from datetime import datetime

from .db import connect


VAGUE_ITEMS = {"something", "someting", "it", "thing", "things", "stuff", "equipment", "item", "issue", "problem",
               "i", "this", "that", "everything", "anything", "one", "unknown", "none", "n/a", "yes", "no",
               "photo", "picture", "image", "broken item", "item in photo", "item in my photo", "broken item in my photo"}
VAGUE_DAMAGE = {"", "it", "is", "yes", "no", "ok", "okay", "unknown", "none", "n/a", "issue", "problem", "an issue", "a problem"}
QUESTION_START = re.compile(r"^(what|why|how|who|where|when|which|can|could|do|does|did|is it|are you)\b(?! not\b)", re.I)


def supported(value: str, texts: list) -> bool:
    """True if some word of the value appears (allowing a small typing mistake) in what the student wrote.
    Stops the language model from inventing details, such as copying an example from its instructions."""
    if not texts:
        return True
    short = {"tv", "pc", "ac"}  # the only two-letter items, matched exactly
    typed = {w for t in texts for w in re.findall(r"[a-z]{3,}", t.lower())}
    if short & set(re.findall(r"[a-z]+", value.lower())) & {w for t in texts for w in re.findall(r"[a-z]+", t.lower())}:
        return True
    return any(w in typed or difflib.get_close_matches(w, typed, n=1, cutoff=0.8) for w in re.findall(r"[a-z]{3,}", value.lower()))


def clean_item(item: str) -> str:
    """'the door of A-124' -> 'door'"""
    item = re.sub(r"^(the|a|an|my|our)\s+", "", (item or "").strip(), flags=re.I)
    return re.sub(r"\s+(of|in|at|from)\s+(room\s+)?[A-Z]-?\d{3}$", "", item, flags=re.I).strip(" .,!")


def clean_report(item: str, damage: str, texts: list = None, asked: bool = True) -> tuple:
    """Check what the language model extracted. Returns (status, item, damage); status is ok, item or damage.
    Vague or question-like text is rejected so the assistant asks again instead of filing nonsense.
    asked=False: the student was not asked for details yet, so "broken" or "damaged" alone is not enough."""
    item = clean_item(item)
    damage = re.sub(r"^(it'?s|it is|is|are|was|has been|got)\s+", "", (damage or "").strip(), flags=re.I).strip(" .,!") or ""
    if item.lower() in VAGUE_ITEMS or len(item) < 2 or item.endswith("?") or QUESTION_START.match(item) \
            or re.match(r"one\b", item, re.I) \
            or not supported(item, texts):
        return "item", "", damage
    if damage.lower() in VAGUE_DAMAGE or damage.endswith("?") or QUESTION_START.match(damage) or len(damage) < 3 \
            or not supported(damage, texts) or (not asked and TOO_GENERAL.fullmatch(damage)):
        return "damage", item, ""
    return "ok", item, damage


DAMAGE = re.compile(
    r"\b((?:won'?t|will not|doesn'?t|does not|isn'?t|is not|can'?t|cannot|keeps?|has no|has a|makes?)\s+[^,.;!?]+|"
    r"(?:is|are|was|looks|has)\s+(?!in\b|at\b|on the\b)[^,.;!?]+|"
    r"(?:flickers?|leaks?|drips?|rattles?|squeaks?|wobbles?|overheats?|sticks|crackles|beeps|buzzes|fell (?:off|down|apart|over)|came (?:off|loose)|snapped|tore|jams|stinks|shakes)\b[^,.;!?]*)", re.I)
TOO_GENERAL = re.compile(r"(is|are|was|has been|looks)?\s*(completely |really |totally )?(broken|damaged|defective|not working|isn'?t working|"
                         r"doesn'?t work|does not work|is not working)( again| too| here)?", re.I)


def damage_in(item: str, text: str) -> str:
    """What the message itself already says about the damage ("the lamp in A-111 flickers" gives "flickers"), or "".
    "Broken" and "not working" alone are too general for the repair team, so they give ""."""
    text = (text or "").replace("\u2019", "'")
    words = re.findall(r"[a-z]+", (item or "").lower())
    if not words or "?" in text:
        return ""
    at = [m.end() for m in re.finditer(rf"\b{re.escape(words[-1])}\b", text, re.I)]
    found = DAMAGE.search(text, at[-1]) if at else None
    if not found:
        return ""
    if TOO_GENERAL.fullmatch(found[1].strip()):  # "is broken, screen is cracked": the detail comes after it
        rest = re.split(r"[.;!?]", text[found.end():].lstrip(" ,.;-"))[0]
        return rest.strip() if DAMAGE.search(rest) and not TOO_GENERAL.fullmatch(rest) else ""
    damage = re.sub(r"\s+(in|at)\s+(the\s+)?(room\s+)?([A-Z]-?\d{3}|\w+ (lab|hall|room)\b).*$", "", found[1], flags=re.I)
    damage = re.sub(r"\s+(and|so) (can|could|please|i)\b.*$|\s+(please|can you|could you)\b.*$", "", damage, flags=re.I).strip()
    return "" if TOO_GENERAL.fullmatch(damage) else damage


def create_ticket(student_id: str, room: str, item: str, damage: str, confirmed: bool, conversation: str = "") -> int:
    """Checks everything itself; it does not rely on the order of the conversation."""
    if confirmed is not True:
        raise ValueError("The student has not confirmed the report")
    item, damage = (item or "").strip()[:80], (damage or "").strip()[:200]
    if not (student_id and item and damage):
        raise ValueError("Student, item and damage are required")
    with connect() as db:
        if not db.execute("SELECT 1 FROM places WHERE code=?", (room,)).fetchone():
            raise ValueError("Unknown room")
        cursor = db.execute("INSERT INTO tickets(student_id, room, item, damage, created_at, conversation) VALUES (?,?,?,?,?,?)",
                            (student_id, room, item, damage, datetime.now().isoformat(timespec="seconds"), conversation))
        return cursor.lastrowid


def save_suggestion(sender: str, item: str, damage: str) -> None:
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO photo_suggestions VALUES (?,?,?,?)", (sender, item, damage, time.time()))


def take_suggestion(sender: str, max_age: float = 600):
    """Return and remove the latest suggestion for this session, if it is recent."""
    with connect() as db:
        row = db.execute("SELECT item, damage, created_at FROM photo_suggestions WHERE token=?",
                         (sender,)).fetchone()
        db.execute("DELETE FROM photo_suggestions WHERE token=?", (sender,))
    return (row["item"], row["damage"]) if row and time.time() - row["created_at"] <= max_age else None
