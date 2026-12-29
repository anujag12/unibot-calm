"""Web gateway: serves the chat page and is the only thing that talks to Rasa and the image/voice service.

The browser holds a random session token in an HttpOnly cookie. This server uses the hash of that token as the
Rasa sender ID, so the browser, the chat text and the language model can never change who is asking.
"""

import asyncio
import html
import json
import logging
import os
import re
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from unibot import analytics, auth, campus, compound, confirm, desk, records, rephrase, smalltalk, spell, tickets, urgent, visits
from unibot.cancel import is_cancel
from unibot.db import connect, setting, today
from unibot.limits import Limiter
from unibot.sources import web_links

RASA_URL = os.environ.get("RASA_URL", "http://127.0.0.1:5005/webhooks/rest/webhook")
VISION_URL = os.environ.get("VISION_URL", "http://127.0.0.1:8000")
COOKIE = "unibot_session"
CHATS_COOKIE = "unibot_chats"  # only with UNIBOT_SHARED=1: the IDs of this browser's own chats
STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 4 * 1024 * 1024
PHOTO_MESSAGE = "I want to report the broken item in my photo"
MODEL_DOWN = "I am having trouble with that"  # Rasa's own reply when the language model fails or is too slow
UNAVAILABLE = "The assistant is not available right now. Please try again later."


def delete_old_chats(hours: float) -> None:
    """Chats, reports, Rasa's events and idle sessions older than this."""
    limit = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    with connect() as db:
        db.execute("DELETE FROM messages WHERE sent_at < ?", (limit,))
        db.execute("DELETE FROM tickets WHERE created_at < ?", (limit,))
    analytics.delete_older_than(hours / 24)
    auth.purge_expired()


def forget(conversations) -> None:
    """Remove these chats completely: messages, repair reports, analysis rows and Rasa's events."""
    for chat in {c for c in conversations if c}:
        with connect() as db:
            db.execute("DELETE FROM messages WHERE conversation=?", (chat,))
            db.execute("DELETE FROM tickets WHERE conversation=?", (chat,))
        analytics.delete_conversation(chat)


def delete_finished_chats(now: float = None) -> None:
    """Public demo: a chat goes when its session has ended and nothing was written in it for as long as a session may be idle."""
    before = (time.time() if now is None else now) - auth.IDLE_SECONDS
    auth.purge_expired(now)
    with connect() as db:
        live = {r["token"][:analytics.CONVERSATION_LENGTH] for r in db.execute("SELECT token FROM sessions")}
        rows = db.execute("SELECT conversation, MAX(at) AS last FROM (SELECT conversation, sent_at AS at FROM messages UNION ALL "
                          "SELECT conversation, created_at FROM tickets) WHERE conversation != '' GROUP BY conversation").fetchall()
    limit = datetime.fromtimestamp(before).isoformat(timespec="seconds")
    forget({r["conversation"] for r in rows if r["conversation"] not in live and r["last"] < limit}
           | analytics.finished_conversations(live, before))


@asynccontextmanager
async def lifespan(_):
    """With UNIBOT_DELETE_AFTER_HOURS, old chats are deleted every 5 minutes, a bit early so that the limit is kept."""
    hours = float(os.environ.get("UNIBOT_DELETE_AFTER_HOURS") or 0)

    async def clean():
        while True:
            try:
                await run_in_threadpool(delete_old_chats, max(hours - 0.5, 0.1))
                if os.environ.get("UNIBOT_SHARED") == "1":
                    await run_in_threadpool(delete_finished_chats)
            except Exception:
                logging.getLogger("unibot").exception("could not delete old chats")
            await asyncio.sleep(300)

    task = asyncio.create_task(clean()) if hours else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="UniBot", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


access_log = logging.getLogger("unibot.access")
if not access_log.handlers:
    access_log.addHandler(logging.StreamHandler())
    access_log.setLevel(logging.INFO)
    access_log.propagate = False


@app.middleware("http")
async def log_and_secure(request: Request, call_next):
    """One JSON log line per request (never message text, student IDs or chat IDs) and the security headers."""
    request_id, started, status = uuid.uuid4().hex[:12], time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        access_log.info(json.dumps({"time": datetime.now().isoformat(timespec="milliseconds"), "request_id": request_id,
                                    "method": request.method, "route": route, "status": status,
                                    "ms": round((time.perf_counter() - started) * 1000)}))
    response.headers["X-Request-ID"] = request_id
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    if secure(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.middleware("http")
async def limit_size(request: Request, call_next):
    """Refuse large requests before they are read. Uploads may be 4 MB plus a little form data; other requests 64 KB."""
    if request.method in ("POST", "PUT", "PATCH"):
        size = request.headers.get("content-length", "")
        limit = MAX_UPLOAD + 64 * 1024 if request.url.path in ("/api/photo", "/api/voice") else 64 * 1024
        if not size.isdigit() and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "The request needs a Content-Length"}, 411)
        if size.isdigit() and int(size) > limit:
            return JSONResponse({"detail": "The file must be 4 MB or smaller" if limit > MAX_UPLOAD else "The message is too long"}, 413)
        if request.url.path in ("/api/photo", "/api/voice") and not auth.student_for(request.cookies.get(COOKIE, "")):
            return JSONResponse({"detail": "Please log in"}, 401)
    return await call_next(request)


def secure(request: Request) -> bool:
    """HTTPS-only cookie: always with UNIBOT_HTTPS=1 (behind a proxy), otherwise when the request itself is HTTPS."""
    return os.environ.get("UNIBOT_HTTPS") == "1" or request.url.scheme == "https"


# ---- limits. Failed logins count per address and ID, so nobody can lock a student out from another computer.
FAILED_LOGINS = Limiter(5, 60)
FAILED_ADDRESS = Limiter(30, 60)
MESSAGES = Limiter(int(os.environ.get("UNIBOT_MESSAGES_PER_MINUTE", 20)), 60)


def readable(value):
    """Drop broken characters (half of an emoji, for example), which cannot be stored or sent on."""
    return value.encode("utf-8", "ignore").decode() if isinstance(value, str) else value


class Login(BaseModel):
    student_id: str = Field(max_length=20)
    password: str = Field(max_length=200)
    _readable = field_validator("student_id", "password", mode="before")(readable)


class Chat(BaseModel):
    message: str
    _readable = field_validator("message", mode="before")(readable)


def current_student(request: Request) -> tuple:
    token = request.cookies.get(COOKIE, "")
    student_id = auth.student_for(token)
    if not student_id:
        raise HTTPException(401, "Please log in")
    return token, student_id


def limited_student(request: Request) -> tuple:
    """For the endpoints that use a model."""
    token, student_id = current_student(request)
    wait = MESSAGES.wait(student_id)
    if wait:
        raise HTTPException(429, f"Too many messages. Try again in {wait} seconds.")
    MESSAGES.hit(student_id)
    return token, student_id


def conversation_of(token: str) -> str:
    """A chat is one session token. Its ID is the start of the Rasa sender ID, which is a hash of the token."""
    return auth.sender_id(token)[:analytics.CONVERSATION_LENGTH]


def ensure_schema() -> None:
    with connect() as db:
        if "conversation" not in [r["name"] for r in db.execute("PRAGMA table_info(messages)")]:
            db.execute("ALTER TABLE messages ADD COLUMN conversation TEXT NOT NULL DEFAULT ''")
        if "conversation" not in [r["name"] for r in db.execute("PRAGMA table_info(tickets)")]:
            db.execute("ALTER TABLE tickets ADD COLUMN conversation TEXT NOT NULL DEFAULT ''")


ensure_schema()
auth.purge_expired()


def log(student_id: str, role: str, text: str, token: str) -> None:
    with connect() as db:
        db.execute("INSERT INTO messages(student_id, role, text, sent_at, conversation) VALUES (?,?,?,?,?)",
                   (student_id, role, text, datetime.now().isoformat(timespec="seconds"), conversation_of(token)))


def profile(student_id: str) -> dict:
    with connect() as db:
        row = db.execute("SELECT first_name, last_name, programme, semester FROM students WHERE student_id=?",
                         (student_id,)).fetchone()
    exams = [e for e in records.exams(student_id) if e["exam_date"] >= today().isoformat()]
    loans = records.loans(student_id)
    return {
        "student_id": student_id, "first_name": row["first_name"], "last_name": row["last_name"],
        "programme": row["programme"], "semester": row["semester"],
        "university": setting("university"), "base_url": setting("base_url"), "today": today().isoformat(),
        "courses": len(records.courses(student_id)),
        "next_exam": ({"title": exams[0]["title"], "date": exams[0]["exam_date"], "room": exams[0]["exam_room"]}
                      if exams else None),
        "open_tickets": sum(1 for t in records.tickets(student_id) if t["status"] != "closed"),
        "overdue_loans": sum(1 for loan in loans if loan["days_overdue"]),
    }


def own_chats(request: Request):
    """On a public demo many visitors use the same login (UNIBOT_SHARED=1), so each browser sees only its own chats.
    None means no such limit."""
    if os.environ.get("UNIBOT_SHARED") != "1":
        return None
    return [c for c in request.cookies.get(CHATS_COOKIE, "").split(".") if c][-20:]


def set_cookie(request: Request, response: Response, token: str) -> None:
    mine = own_chats(request)
    if mine is not None:
        response.set_cookie(CHATS_COOKIE, ".".join((mine + [conversation_of(token)])[-20:]), httponly=True,
                            samesite="strict", secure=secure(request), max_age=7 * 24 * 3600, path="/")
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=secure(request),
                        max_age=auth.IDLE_SECONDS * 4, path="/")


@app.get("/api/public")
def public_demo():
    """Is this a public copy with a privacy notice?"""
    return {"privacy": bool(os.environ.get("UNIBOT_OPERATOR") and os.environ.get("UNIBOT_CONTACT"))}


@app.post("/api/login")
def login(body: Login, request: Request, response: Response):
    address = request.client.host if request.client else "unknown"
    key = f"{address}|{body.student_id.strip().upper()}"
    wait = FAILED_LOGINS.wait(key) or FAILED_ADDRESS.wait(address)
    if wait:
        raise HTTPException(429, f"Too many attempts. Try again in {wait} seconds.")
    token = auth.login(body.student_id, body.password)
    if not token:
        FAILED_LOGINS.hit(key)
        FAILED_ADDRESS.hit(address)
        raise HTTPException(401, "Wrong student ID or password")
    FAILED_LOGINS.clear(key)
    set_cookie(request, response, token)
    return profile(auth.student_for(token))


@app.post("/api/logout")
def logout(request: Request, response: Response):
    """On a public demo, logging out also deletes everything this browser wrote."""
    token, mine = request.cookies.get(COOKIE, ""), own_chats(request)
    auth.logout(token)
    if mine is not None:
        forget(mine + ([conversation_of(token)] if token else []))
        response.delete_cookie(CHATS_COOKIE, path="/")
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.post("/api/new-chat")
def new_chat(request: Request, response: Response):
    """Same student, new conversation: the session token changes, so Rasa starts with an empty tracker."""
    token = auth.rotate(request.cookies.get(COOKIE, ""))
    if not token:
        raise HTTPException(401, "Please log in")
    set_cookie(request, response, token)
    return {"ok": True}


@app.get("/api/chats")
def chats(request: Request):
    """The student's earlier chats, newest first. Only chats that have a question in them."""
    token, student_id = current_student(request)
    with connect() as db:
        rows = db.execute(
            "SELECT conversation, MIN(sent_at) AS started, COUNT(*) AS n, "
            "(SELECT text FROM messages m2 WHERE m2.student_id=m.student_id AND m2.conversation=m.conversation "
            " AND m2.role='user' ORDER BY m2.id LIMIT 1) AS title "
            "FROM messages m WHERE student_id=? AND conversation != '' GROUP BY conversation "
            "HAVING title IS NOT NULL ORDER BY MAX(id) DESC LIMIT ?", (student_id, 50 if own_chats(request) is None else 5000)).fetchall()
    mine = own_chats(request)
    if mine is not None:
        rows = [r for r in rows if r["conversation"] in mine]
    return [{"id": r["conversation"], "started": r["started"], "messages": r["n"], "title": r["title"][:60],
             "current": r["conversation"] == conversation_of(token)} for r in rows]


@app.get("/api/chats/{chat_id}")
def chat_messages(chat_id: str, request: Request):
    _, student_id = current_student(request)
    mine = own_chats(request)
    if mine is not None and chat_id not in mine:
        raise HTTPException(404, "Chat not found")
    with connect() as db:
        rows = db.execute("SELECT role, text, sent_at FROM messages WHERE student_id=? AND conversation=? ORDER BY id",
                          (student_id, chat_id)).fetchall()
    if not rows:
        raise HTTPException(404, "Chat not found")
    return [dict(r) for r in rows]


@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: str, request: Request):
    _, student_id = current_student(request)
    allowed = own_chats(request)
    if allowed is not None and chat_id not in allowed:
        return {"ok": True}
    with connect() as db:
        mine = db.execute("DELETE FROM messages WHERE student_id=? AND conversation=?", (student_id, chat_id)).rowcount
    if mine:  # only the owner may remove the analytics rows and Rasa events of a chat
        analytics.delete_conversation(chat_id)
    return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    return profile(current_student(request)[1])


def ask_rasa(token: str, message: str, side: bool = False) -> list:
    """One call to Rasa. Nothing is logged here, because one question may need more than one attempt.
    side=True uses a second conversation, so that a question in between cannot change an open repair report."""
    sender = auth.sender_id(token) + (auth.SIDE if side else "")
    try:
        reply = requests.post(RASA_URL, json={"sender": sender, "message": message}, timeout=120)
        reply.raise_for_status()
        items = reply.json() or [{"text": "I have no answer for that. Please rephrase."}]
    except (requests.RequestException, ValueError):
        items = [{"text": UNAVAILABLE, "error": True}]
    return [{"text": web_links(item.get("text", "")), "error": bool(item.get("error")) or MODEL_DOWN in item.get("text", ""),
             "buttons": [{"title": b["title"], "payload": b["payload"]} for b in item.get("buttons", [])]}
            for item in items]


def record(token: str, student_id: str, channel: str, shown: str, replies: list, started: float) -> list:
    """Save one question with its final answer: once in the chat history and once for analysis."""
    remember_buttons(token, replies)
    log(student_id, "user", shown, token)
    for reply in replies:
        log(student_id, "assistant", reply["text"], token)
    analytics.log_turn(conversation_of(token), student_id, channel, shown, "\n".join(r["text"] for r in replies),
                       int((time.time() - started) * 1000), any(r["error"] for r in replies))
    return replies


FALLBACKS = ("not sure what you mean", "I don't know. I could not find", "unable to understand", "I have no answer")


def is_fallback(replies) -> bool:
    return bool(replies) and any(f in replies[0]["text"] for f in FALLBACKS)


def failed(replies) -> bool:
    return any(r["error"] for r in replies)


# Whole messages that are only social. They are answered at once, without the language model.
SOCIAL = re.compile(r"^\s*((quick question|um|uh|well|please|ok|okay|cool|great|nice|perfect|alright|awesome)[\s,!.:]+)*(hi|hello|hey|hallo|moin|good (morning|afternoon|evening|night)|thanks|thank you|thx|ty|tysm|cheers|"
                    r"bye|goodbye|see you( later)?|see ya)( (there|again))?,?( (a lot|so much|very much|that helps|for your help|"
                    r"that was helpful))?\s*[.!]*\s*$", re.I)
GREETING_PREFIX = re.compile(r"^\s*(hi|hello|hey|hallo|moin)\b[\s,!.]*(and\s+)?", re.I)


class Memory(OrderedDict):
    """The newest 1000 chats: sender -> value (in memory, one web process)."""

    def keep(self, sender: str, value) -> None:
        self[sender] = value
        self.move_to_end(sender)
        while len(self) > 1000:
            self.popitem(last=False)


OFFERED = Memory()  # the last reply of a chat, while it has buttons
REPORT = Memory()   # the question that an open repair report is waiting for
ASIDE = Memory()    # a side question that the assistant answered with a question of its own
SEEN = Memory()     # what a chat was about, for follow-up questions (see unibot/desk.py)


def remember_buttons(token: str, replies: list) -> None:
    sender = auth.sender_id(token)
    OFFERED.pop(sender, None)
    if replies and replies[-1]["buttons"] and not failed(replies):
        OFFERED.keep(sender, replies[-1])


def typed_button(token: str, message: str):
    """A typed yes or no, while Yes and No buttons are shown, means the same as pressing the button.
    So a slow or failing language model cannot lose the student's confirmation."""
    buttons = OFFERED.get(auth.sender_id(token), {}).get("buttons", [])
    word = "no" if confirm.is_no(message) else "yes" if confirm.is_yes(message) else None
    if not word or len(buttons) != 2:
        return None
    return next((b["payload"] for b in buttons if re.match(word + r"\b", b["title"], re.I)), None)


REPORT_QUESTIONS = ("Which item is broken?", "What is wrong with the", "Which room is it in?", "Shall I report this:")
GO_BACK = "Would you like to go back to your repair report?"
SECOND_REPORT = re.compile(r"\b(too|also|another|as well|second)\b", re.I)
SIDE_QUESTION = re.compile(r"^\W*((ok|okay|and|but|also|wait|sorry|please|hey|hi|by the way|btw|one question|quick question)\b\W*)*"
                           r"(who|whos|what|whats|when(?! i\b)|where|wheres|which|how|why|(is|are|am|can|could|may|do|does|did|will|would) "
                           r"(i|you|we|there|the|this|that|my|a|an|any|prof\w*|dr|students?)\b|(show|list|tell) (me|my)|my (next )?"
                           r"(exams?|courses?|class(es)?|timetable|loans?|books?|tickets?))\b|\?\s*$|\boffice hours\b|\b(lunch|menu)\b", re.I)
REPORT_WORDS = re.compile(r"\b(can|could|will|would) you (please )?(report|fix|repair)\b", re.I)  # an answer or a new report, not a question
WITHDRAW = re.compile(r"\b(cancel|withdraw|delete|stop) (that|this|it|(the|this|my) report)\b", re.I)
ROOM_FIX = re.compile(r"^\W*(no|nope|wait|sorry|actually|oh|i mean|i meant|it'?s|its|that'?s|the room is)\b", re.I)
CLICKABLE = re.compile(r"/SetSlots\(\w+=(true|false)\)")  # the only commands that a page button sends
NO_SUBJECT = re.compile(r"^\W*(is|does|doesn'?t|will|won'?t|can'?t|isn'?t|has|keeps|makes)\b", re.I)
CORRECTION = re.compile(r"\b(change|correct|instead|wrong|actually|i meant|not the)\b", re.I)


def open_report(token: str):
    return REPORT.get(auth.sender_id(token))


def waits_for_yes(question) -> bool:
    return bool(question) and any(b["payload"] == confirm.YES_PAYLOAD for b in question["buttons"])


def hold(question: dict) -> list:
    return say("Let's finish this report first. You can report the next one right after it.") + [question]


def ask_report(token: str, message: str) -> list:
    """Send a message to the main conversation and note which question of the report is open afterwards."""
    replies = tidy(ask_rasa(token, message))
    if any(r["text"] == GO_BACK for r in replies):  # Rasa left the report: return to it at once instead of asking
        back = tidy(ask_rasa(token, "/SetSlots(continue_interrupted_flow_confirmation=true)"))
        replies = [r for r in replies if r["text"] != GO_BACK] + back
    if not failed(replies):  # after a failure, the old question is still open
        sender = auth.sender_id(token)
        REPORT.pop(sender, None)
        if replies and replies[-1]["text"].startswith(REPORT_QUESTIONS):
            REPORT.keep(sender, replies[-1])
    return replies


def say(text: str) -> list:
    return [{"text": text, "buttons": [], "error": False}]


def tidy(replies: list) -> list:
    """Remove repeated replies and filler that Rasa adds before the real answer."""
    texts, kept = {r["text"] for r in replies}, []
    for reply in replies:
        reply = {**reply, "text": reply["text"].replace("report_broken_item", "your repair report")}  # Rasa's internal name
        filler = reply["text"] == "Got it." and len(texts) > 1
        asked_twice = reply["text"].startswith("Which professor?") and any(t.startswith("Do you mean") for t in texts)
        go_back = reply["text"].startswith("Would you like to go back to") and reply["text"] != GO_BACK and len(texts) > 1
        if not filler and not asked_twice and not go_back and reply["text"] not in [k["text"] for k in kept]:
            kept.append(reply)
    return kept


def which_professor(student_id: str, week: str) -> list:
    """Ask whose office hours are meant, and offer the professors of the student's own courses."""
    names = [f"{p['first_name']} {p['last_name']}" for p in records.professors(student_id)]
    text = "Which professor? Type a name" + (", or choose one who teaches your courses:" if names else ". A full name helps.")
    return [{"text": text, "error": False,
             "buttons": [{"title": n, "payload": f"office hours of Professor {n} {week or 'this week'}"} for n in names]}]


def answer_part(token: str, student_id: str, text: str, side: bool = False) -> list:
    """One question: an exact answer from the front desk if there is one, otherwise Rasa."""
    seen = SEEN.get(auth.sender_id(token), {})
    asked_week = seen.pop("which professor", None)  # we asked "Which professor?", and this may be the name
    if asked_week is not None:
        text = visits.only_a_name(text, asked_week) or text
    week = visits.names_nobody(text)
    if week is not None:
        SEEN.keep(auth.sender_id(token), {**seen, "which professor": week})
        return which_professor(student_id, week)
    exact = desk.answer(student_id, text, seen)
    worded = rephrase.rephrase(text, seen)
    replies = say(exact) if exact else tidy(ask_rasa(token, worded, side=True)) if side else ask_report(token, worded)
    desk.remember(seen, text, "\n".join(r["text"] for r in replies))
    SEEN.keep(auth.sender_id(token), seen)
    return replies


def answer(token: str, student_id: str, message: str) -> list:
    """The answer to one message. Emergencies come first, then buttons and cancelling, then the question itself:
    as two separate questions, with corrected spelling, with the exact words, and as a plain office-hours question."""
    warning = urgent.warning(message)
    if warning:
        return say(warning)
    payload = typed_button(token, message)
    if payload:
        return ask_report(token, payload)
    if is_cancel(message) or is_cancel(spell.correct(message)):
        replies = ask_report(token, "cancel")
        return say("Okay. Is there anything else I can help you with?") if is_fallback(replies) else replies
    body = GREETING_PREFIX.sub("", message).strip() or message  # "hi, and what if ..." -> the question
    corrected = spell.correct(body)
    question = open_report(token)
    if question:
        sender = auth.sender_id(token)
        if WITHDRAW.search(corrected) and not re.search(r"\bnot\b|n't", corrected):
            return ask_report(token, "cancel")
        if ASIDE.pop(sender, None) and len(body.split()) <= 4 and campus.find_professors(body) and not campus.codes_in(body):
            return beside(token, student_id, message, body, corrected, question)  # "Thomas", after "Do you mean Anna or Thomas?"
        if waits_for_yes(question) and ROOM_FIX.search(body) and not compound.DAMAGE.search(body):
            places = campus.find_places(re.sub(r"\b(no|nope|wait|sorry|actually|oh|i meant?|it'?s|its|that'?s|the room is|in|not)\b|[,.!]", " ", body, flags=re.I).strip())
            if len(places) == 1:
                return ask_report(token, f"no wait, the room is {places[0]['code']}")
        if waits_for_yes(question) and SECOND_REPORT.search(corrected) and compound.DAMAGE.search(corrected):
            return hold(question)
        if SIDE_QUESTION.search(corrected) and not CORRECTION.search(corrected) and not REPORT_WORDS.search(corrected):
            return beside(token, student_id, message, body, corrected, question)
        if NO_SUBJECT.match(corrected):
            if question["text"].startswith("What is wrong") and len(corrected.split()) <= 10 and not campus.codes_in(corrected):
                damage = re.sub(r"[^\w\s'-]", " ", corrected).strip()  # the answer is clear, so the language model is not needed
                return ask_report(token, f"/SetSlots(damage={damage})")
            corrected = "it " + corrected  # easier for the small model than "does not turn on"
        return ask_report(token, corrected)
    replies = questions(token, student_id, message, body, corrected)
    if urgent.doubtful(message) and (is_fallback(replies) or open_report(token)):  # someone may be hurt: no guess, no repair report
        if open_report(token):
            ask_report(token, "cancel")
        return say(urgent.DOUBTFUL_REPLY)
    return replies


def beside(token: str, student_id: str, message: str, body: str, corrected: str, question: dict) -> list:
    """Answer a question in the second conversation, then show the open question of the report again."""
    replies = questions(token, student_id, message, body, corrected, side=True)
    if any(r["text"].startswith(REPORT_QUESTIONS) for r in replies):  # it was about the repair after all
        ask_rasa(token, "cancel", side=True)
        return ask_report(token, corrected)
    if replies and replies[-1]["text"].startswith(("Do you mean", "Which professor?")):
        ASIDE.keep(auth.sender_id(token), True)
    return tidy(replies + [question])


def questions(token: str, student_id: str, message: str, body: str, corrected: str, side: bool = False) -> list:
    """Answer one or two questions."""
    answers = []
    for part in compound.split(body) or []:
        answers.append(answer_part(token, student_id, spell.correct(part), side))
        if failed(answers[-1]):
            return answers[-1]
        if is_fallback(answers[-1]):
            answers = []
            break
    if answers:
        return tidy([reply for one in answers for reply in one])
    replies = answer_part(token, student_id, corrected, side)
    meeting = visits.office_hours_question(corrected) if is_fallback(replies) else None
    for wording in ([message] if corrected.lower() != message.lower() else []) + ([meeting] if meeting else []):
        if is_fallback(replies):
            retry = tidy(ask_rasa(token, wording, side=True)) if side else ask_report(token, wording)
            if not is_fallback(retry) and not failed(retry):
                return retry
    return replies


@app.post("/api/chat")
def chat(body: Chat, request: Request, response: Response):
    message = body.message.strip()
    token, student_id = limited_student(request)
    if not message or len(message) > 2000:
        raise HTTPException(422, "Message must be 1 to 2000 characters")
    set_cookie(request, response, token)  # an active student stays logged in
    started = time.time()
    if message.startswith("/") and not CLICKABLE.fullmatch(message):  # commands to the assistant's inner state are not for typing
        replies, channel = say("Please write your question in normal words, without a / at the start."), "text"
    elif SOCIAL.match(message):
        replies, channel = say(smalltalk.reply(message)), "social"
        if open_report(token):
            replies.append(open_report(token))  # a "thanks" in between is neither a yes nor a no
    else:
        replies, channel = answer(token, student_id, message), "text"
    return {"replies": record(token, student_id, channel, message, replies, started)}


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD + 1)
    if not data or len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The file must be 4 MB or smaller")
    return data


def helper_service(path: str, name: str, data: bytes, content_type: str):
    try:
        reply = requests.post(VISION_URL + path, timeout=180, files={"file": (name, data, content_type)})
        if reply.status_code in (413, 415):
            raise HTTPException(reply.status_code, reply.json().get("detail", "File not accepted"))
        reply.raise_for_status()
        return reply.json()
    except (requests.RequestException, ValueError):
        return None


@app.post("/api/photo")
async def photo(file: UploadFile, request: Request):
    token, student_id = limited_student(request)
    data = await read_upload(file)
    return await run_in_threadpool(photo_report, token, student_id, file.filename, file.content_type, data)


def photo_report(token: str, student_id: str, name: str, content_type: str, data: bytes) -> dict:
    started = time.time()
    question = open_report(token)
    if question and not question["text"].startswith("What is wrong"):  # a photo must never confirm or replace an open report
        return {"recognised": True, "service_available": True,
                "replies": record(token, student_id, "photo", "Report from my photo", hold(question), started)}
    found = helper_service("/analyze", name or "photo", data, content_type or "image/jpeg")
    if question:  # the report asks what is wrong, and the photo shows it
        damage = (found or {}).get("damage")
        replies = ask_report(token, damage) if damage else say("I could not see the damage. Please describe it in a few words.") + [question]
        return {"recognised": bool(damage), "service_available": found is not None,
                "replies": record(token, student_id, "photo", "Report from my photo", replies, started)}
    if found and found.get("item") and found.get("damage"):
        tickets.save_suggestion(auth.sender_id(token), found["item"], found["damage"])
    replies = record(token, student_id, "photo", "Report from my photo", ask_report(token, PHOTO_MESSAGE), started)
    tickets.take_suggestion(auth.sender_id(token))  # if the report did not use it now, it must not appear in a later one
    return {"recognised": bool(found and found.get("item")), "service_available": found is not None,
            "replies": replies}


@app.post("/api/voice")
async def voice(file: UploadFile, request: Request):
    limited_student(request)
    data = await read_upload(file)
    result = await run_in_threadpool(helper_service, "/transcribe", file.filename or "voice", data,
                                     file.content_type or "audio/wav")
    if result is None:
        raise HTTPException(503, "Voice input is not available right now")
    return {"text": result.get("text", "")}


@app.get("/healthz")
def healthz():
    """Is this process running?"""
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    """Can students be served? Photos and voice are optional, so they do not make the service unready."""
    def reachable(url: str) -> bool:
        try:
            return requests.get(url, timeout=2).ok
        except requests.RequestException:
            return False

    try:
        with connect() as db:
            database = bool(db.execute("SELECT 1 FROM students LIMIT 1").fetchone())
    except Exception:
        database = False
    checks = {"database": database, "assistant": reachable(RASA_URL.split("/webhooks/")[0] + "/"),
              "photo_and_voice": reachable(VISION_URL + "/health")}
    ready = checks["database"] and checks["assistant"]
    return JSONResponse({"ready": ready, "checks": checks}, status_code=200 if ready else 503)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/privacy")
def privacy():
    """The privacy notice of a public demo. The name and contact come from the settings, never from the code."""
    name, contact = os.environ.get("UNIBOT_OPERATOR"), os.environ.get("UNIBOT_CONTACT")
    if not name or not contact:
        raise HTTPException(404, "This copy of UniBot has no privacy notice")
    address = os.environ.get("UNIBOT_ADDRESS", "")
    text = (STATIC.parent / "privacy.html").read_text(encoding="utf-8")
    shown = html.escape(contact)
    if contact.startswith("https://"):  # a web page, for example GitHub Issues
        shown = f'<a href="{shown}">{shown}</a><br>This page is public, so please do not write personal details there.'
    for mark, value in (("{{name}}", html.escape(name)), ("{{contact}}", shown),
                        ("{{address}}", html.escape(address) + "<br>" if address else "")):
        text = text.replace(mark, value)
    return HTMLResponse(text)


app.mount("/static", StaticFiles(directory=STATIC), name="static")
