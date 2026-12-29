"""Short replies to greetings, 'how are you', thanks and goodbye. Plain rules, so they are fast and the same every time."""

import difflib
import re

GREETING = re.compile(r"\b(hello|hi|hey|hallo|good (morning|afternoon|evening)|greetings|moin)\b", re.I)
WELLBEING = re.compile(r"\b(how are (you|u)|how('?s| is) it going|how do you do|how are things|what'?s up|how have you been|how r (you|u)|how (are )?ya|how you doing|how is life|how'?s life)\b", re.I)
THANKS = re.compile(r"\b(thanks|thank you|thx|ty|tysm|cheers|much appreciated)\b", re.I)
GOODBYE = re.compile(r"\b(bye|goodbye|see you|see ya|good night|talk later)\b", re.I)
WHO = re.compile(r"\b(who are you|what are you|what is your name|what'?s your name)\b", re.I)


THANKS_WORDS = ["thanks", "thank", "thx", "cheers", "appreciated", "danke"]
GOODBYE_WORDS = ["bye", "goodbye", "later", "goodnight"]


def _close(text: str, words: list) -> bool:
    return any(difflib.get_close_matches(w, words, n=1, cutoff=0.78) for w in re.findall(r"[a-z]{3,}", text.lower()))


GREETING_WORDS = ["hello", "hi", "hey", "hallo", "morning", "afternoon", "evening", "greetings", "moin"]
NOT_SURE = ("I am not sure what you mean. I can help with your classes, professor schedules, rooms, the menu, university rules, "
            "your own records and repairs.")


def sounds_like_greeting(text: str) -> bool:
    """Allows small typing mistakes, such as 'good mroning' or 'helo'."""
    words = re.findall(r"[a-zA-Z]+", text.lower())
    return any(difflib.get_close_matches(word, GREETING_WORDS, n=1, cutoff=0.8) for word in words if len(word) > 2) \
        or any(word in ("hi", "yo") for word in words)


def reply(text: str) -> str:
    text = text or ""
    if GOODBYE.search(text) or (len(text) < 25 and _close(text, GOODBYE_WORDS)):
        return "Goodbye! Come back any time."
    if THANKS.search(text) or (len(text) < 25 and _close(text, THANKS_WORDS)):
        return "You're welcome! If you need anything else, just ask."
    if WHO.search(text):
        return "I'm UniBot, the university's assistant. What can I help you with?"
    greets = bool(GREETING.search(text)) or sounds_like_greeting(text)
    greeting = "Hello! " if greets else ""
    if WELLBEING.search(text):
        return greeting + "I'm doing well, thank you for asking. What can I help you with?"
    if greets or not text.strip():
        return (greeting or "Hi! ") + "What can I help you with?"
    return NOT_SURE
