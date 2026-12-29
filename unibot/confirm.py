"""Recognise a plain yes or no. Used by the web gateway and again by the action that files a ticket, so a repair ticket
is only created after the student's own yes, never because the language model decided so."""

import re

YES_PAYLOAD = "/SetSlots(ticket_confirmed=true)"
YES_WORDS = set("yes yeah yep yup sure ok okay correct exactly confirm confirmed ja".split())
YES_FILLER = set("""please report it do that go ahead send submit thats that's is right this the looks good fine
file now and one ticket create""".split())
THANKS = {"thanks", "thank", "you"}
NO_WORDS = {"no", "nope", "nah", "nein"}
NO_FILLER = set("thanks thank you don't dont do not report it that please send".split())


def _words(text: str) -> list:
    return re.findall(r"[a-z']+", (text or "").lower().replace("\u2019", "'"))


def is_yes(text: str) -> bool:
    words = _words(text)
    if "?" in (text or "") or not words:
        return False
    if {"thanks", "thank"} & set(words):  # "ok thanks" ends a talk; only "yes thanks" agrees to something
        if not {"yes", "yeah", "yep", "yup", "sure", "ja"} & set(words):
            return False
        words = [w for w in words if w not in THANKS]
    return (bool(YES_WORDS & set(words)) or " ".join(words) in ("do it", "go ahead", "send it", "report it", "please do")) \
        and all(w in YES_WORDS or w in YES_FILLER for w in words)


def is_no(text: str) -> bool:
    words = _words(text)
    return bool(NO_WORDS & set(words)) and all(w in NO_WORDS or w in NO_FILLER for w in words)
