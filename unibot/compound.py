"""Split a message that holds two questions ("where is the library and when is it open") into two messages.
Only a clear pattern is split: the second part must start with a question word or with "its" / "their".
Names such as "Anna and Thomas Weber" are never split."""

import re

QUESTION_WORDS = r"(?:where|when|what|whats|what's|how|who|which|is|are|can|could|do|does|show|list|tell)"
SPLIT = re.compile(
    rf"^(?P<first>.*?\b{QUESTION_WORDS}\b.*?)\s*(?:\?|,|;|\band\b|\balso\b|\bthen\b)\s*(?:and\s+|also\s+)?"
    rf"(?P<second>(?:{QUESTION_WORDS}\b|its\b|their\b).*)$", re.I)
DAMAGE = re.compile(r"\b(broken|damaged|not working|(isn'?t|doesn'?t|stopped|won'?t) (work\w*|turn\w*|open\w*|close\w*|start\w*)|cracked|"
                    r"flicker\w*|leak\w*|repair|dead)\b", re.I)
LEAD = re.compile(r"^\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:tell me\s+|show me\s+)?(?:where(?:\s+(?:is|are))?\s+|where's\s+)?(?:the\s+)?", re.I)


def subject_of(first: str) -> str:
    """'tell me where the library is' -> 'the library'"""
    text = re.sub(r"[?.!]+$", "", first.strip())
    text = re.sub(r"\s+(is|are)$", "", text, flags=re.I)
    return LEAD.sub("", text).strip()


def split(message: str):
    """Return [first, second] or None."""
    found = SPLIT.match(message.strip())
    if not found:
        return None
    first, second = found["first"].strip(" ,;?"), found["second"].strip(" ,;?")
    if len(first.split()) < 2 or len(second.split()) < 2:
        return None
    if DAMAGE.search(message):
        return None  # a repair report is one message: "is broken and is flickering", "is broken, can you report it"
    if re.match(r"(is|are|can|could|do|does)\b(?! (i|it|there|the|this|that|my|we|you|they|prof\w*|a|an|any)\b)", second, re.I) \
            or re.match(r"what (happens|if)\b", second, re.I):
        return None  # the second part has no subject of its own, or depends on the first
    if re.fullmatch(QUESTION_WORDS, first.split()[-1], re.I) and not re.search(r"\b(is|are|can|do|does)$", first, re.I):
        return None  # "library: where and when open" is one question
    possessive = re.match(r"(?:its|their)\s+(.*)", second, re.I)
    if possessive:  # "its opening hours" needs the subject of the first part
        subject = subject_of(first)
        if not subject:
            return None
        topic = possessive[1]
        if re.fullmatch(r"(?:opening\s+)?(?:hours|times)", topic, re.I):
            topic = "opening hours"  # plain "hours" would mean a professor's office hours
        second = f"what are the {topic} of the {subject}" if topic.lower() == "opening hours" else f"{topic} of the {subject}"
    return [first, second]
