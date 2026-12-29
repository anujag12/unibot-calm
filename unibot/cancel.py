"""Recognise "never mind" and "forget it". Only a message that says nothing else counts, so that a real question
such as "can I abort my thesis?" is never taken for a cancellation."""

import re

PHRASE = re.compile(r"\b(forget (it|that|about it|about that)|never ?mind|(stop|cancel|abort)( (that|this|it))?|"
                    r"drop it|scrap that|leave it)\b", re.I)
FILLER = set("""a actually ah all and but changed for hey hi i just let lets mind moment my nah no nope now oh ok okay
please question quick sorry thank thanks the then um uh us well yeah you""".split())


def is_cancel(message: str) -> bool:
    rest, found = PHRASE.subn(" ", message.lower().replace("'", ""))
    return found > 0 and "?" not in message and all(w in FILLER for w in re.findall(r"\w+", rest))
