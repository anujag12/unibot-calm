"""Web gateway and image/voice service tests. Run with .venv-app. Rasa is faked."""

import io
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
folder = tempfile.mkdtemp()
import subprocess  # noqa: E402

subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data.py"), folder], check=True, stdout=subprocess.DEVNULL)
DEMO = Path(folder)
os.environ["UNIBOT_DB"] = str(DEMO / "unibot.db")
os.environ["UNIBOT_CONVERSATION_DB"] = str(Path(folder) / "conversation.db")  # never the real one
os.environ["RASA_URL"] = "http://127.0.0.1:9/unused"
os.environ["VISION_URL"] = "http://127.0.0.1:9"

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from unibot import auth  # noqa: E402
from vision import service  # noqa: E402
from webapp import server  # noqa: E402

LOGINS = dict(re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (DEMO / "DEMO_LOGINS.md").read_text(), re.M))


def photo(fmt="PNG"):
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(buffer, format=fmt)
    return buffer.getvalue()


class FakeReply:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise server.requests.HTTPError()


def client(student=None):
    c = TestClient(server.app)
    if student:
        assert c.post("/api/login", json={"student_id": student, "password": LOGINS[student]}).status_code == 200
    return c


class GatewayTests(unittest.TestCase):
    def setUp(self):
        for limiter in (server.FAILED_LOGINS, server.FAILED_ADDRESS, server.MESSAGES):
            limiter.clear()

    def test_wrong_password_and_lockout(self):
        c = TestClient(server.app)
        for _ in range(5):
            self.assertEqual(c.post("/api/login", json={"student_id": "S1001", "password": "no"}).status_code, 401)
        self.assertEqual(c.post("/api/login", json={"student_id": "S1001", "password": LOGINS["S1001"]}).status_code, 429)

    def test_cookie_is_http_only_and_token_not_in_body(self):
        c = TestClient(server.app)
        r = c.post("/api/login", json={"student_id": "S1001", "password": LOGINS["S1001"]})
        cookie = r.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertNotIn(c.cookies.get(server.COOKIE), r.text)
        self.assertEqual(r.json()["first_name"], "Aylin")
        self.assertIn("default-src 'self'", r.headers["content-security-policy"])

    def test_no_session_no_access(self):
        c = TestClient(server.app)
        for call in (lambda: c.get("/api/me"), lambda: c.post("/api/chat", json={"message": "hi"}),
                     lambda: c.post("/api/photo", files={"file": ("a.png", photo(), "image/png")}),
                     lambda: c.post("/api/voice", files={"file": ("a.wav", b"x" * 3000, "audio/wav")})):
            self.assertEqual(call().status_code, 401)
        c.cookies.set(server.COOKIE, "forged-token")
        self.assertEqual(c.get("/api/me").status_code, 401)

    def test_chat_uses_the_hashed_session_token_as_sender(self):
        c = client("S1002")
        token = c.cookies.get(server.COOKIE)
        sent = {}

        def fake_post(url, json=None, **_):
            sent.update(json)
            return FakeReply([{"text": "Books can be lent for 28 days. [1]\nSources:\n[1] ../data/docs/library_borrowing.txt",
                               "buttons": [{"title": "Yes", "payload": "/SetSlots(x=true)"}]}])

        with mock.patch.object(server.requests, "post", fake_post):
            reply = c.post("/api/chat", json={"message": "Can I borrow books with a red label?"}).json()["replies"][0]
        self.assertEqual(sent["sender"], auth.sender_id(token))
        self.assertNotIn(token, str(sent))
        self.assertNotIn("S1002", str(sent))
        self.assertIn("https://nordhafen.example/library-borrowing", reply["text"])
        self.assertEqual(reply["buttons"][0]["title"], "Yes")
        self.assertEqual(c.post("/api/chat", json={"message": " "}).status_code, 422)
        self.assertEqual(c.post("/api/chat", json={"message": "x" * 2001}).status_code, 422)

    def test_rasa_down_gives_friendly_message(self):
        reply = client("S1003").post("/api/chat", json={"message": "where is the library"}).json()["replies"][0]
        self.assertTrue(reply["error"])
        self.assertIn("not available", reply["text"])

    def test_two_sessions_are_separate_and_logout_ends_one(self):
        a, b = client("S1001"), client("S1002")
        self.assertNotEqual(a.cookies.get(server.COOKIE), b.cookies.get(server.COOKIE))
        self.assertEqual(a.get("/api/me").json()["student_id"], "S1001")
        self.assertEqual(b.get("/api/me").json()["student_id"], "S1002")
        a.post("/api/logout")
        self.assertEqual(a.get("/api/me").status_code, 401)
        self.assertEqual(b.get("/api/me").status_code, 200)

    def test_photo_with_empty_suggestion_saves_nothing(self):
        c = client("S1004")
        token = c.cookies.get(server.COOKIE)
        calls = []

        def fake_post(url, **kw):
            calls.append(url)
            return FakeReply({"item": "", "damage": ""}) if url.endswith("/analyze") else FakeReply([{"text": "What is broken?"}])

        with mock.patch.object(server.requests, "post", fake_post):
            body = c.post("/api/photo", files={"file": ("a.png", photo(), "image/png")}).json()
        self.assertFalse(body["recognised"])
        self.assertEqual(body["replies"][0]["text"], "What is broken?")
        from unibot import tickets
        self.assertIsNone(tickets.take_suggestion(auth.sender_id(token)))

    def test_photo_with_suggestion_and_service_down(self):
        c = client("S1005")
        token = c.cookies.get(server.COOKIE)

        def fake_post(url, **kw):
            return FakeReply({"item": "chair", "damage": "broken leg"}) if url.endswith("/analyze") else FakeReply([{"text": "ok"}])

        with mock.patch.object(server.requests, "post", fake_post):
            self.assertTrue(c.post("/api/photo", files={"file": ("a.png", photo(), "image/png")}).json()["recognised"])
        from unibot import tickets
        self.assertIsNone(tickets.take_suggestion(auth.sender_id(token)))  # unused, so it cannot appear in a later report
        body = c.post("/api/photo", files={"file": ("a.png", photo(), "image/png")}).json()  # nothing listens
        self.assertFalse(body["service_available"])

    def test_upload_limit_and_voice_unavailable(self):
        c = client("S1006")
        big = c.post("/api/photo", files={"file": ("a.png", b"x" * (server.MAX_UPLOAD + 1), "image/png")})
        self.assertEqual(big.status_code, 413)
        self.assertEqual(c.post("/api/voice", files={"file": ("a.wav", b"x" * 3000, "audio/wav")}).status_code, 503)

    def test_new_chat_gives_a_new_token_for_the_same_student(self):
        c = client("S1007")
        old = c.cookies.get(server.COOKIE)
        self.assertEqual(c.post("/api/new-chat").status_code, 200)
        new = c.cookies.get(server.COOKIE)
        self.assertNotEqual(old, new)
        self.assertEqual(c.get("/api/me").json()["student_id"], "S1007")
        stale = TestClient(server.app)
        stale.cookies.set(server.COOKIE, old)
        self.assertEqual(stale.get("/api/me").status_code, 401)
        self.assertEqual(TestClient(server.app).post("/api/new-chat").status_code, 401)

    def test_chat_history_is_private_and_survives_new_chat(self):
        a, b = client("S1008"), client("S1009")
        with mock.patch.object(server.requests, "post", lambda *x, **k: FakeReply([{"text": "28 days"}])):
            a.post("/api/chat", json={"message": "How long can I borrow books?"})
            a.post("/api/new-chat")
            a.post("/api/chat", json={"message": "Where is the library?"})
            b.post("/api/chat", json={"message": "My private question"})
        mine = a.get("/api/chats").json()
        self.assertEqual([c["title"] for c in mine], ["Where is the library?", "How long can I borrow books?"])
        self.assertEqual([c["current"] for c in mine], [True, False])
        old = a.get("/api/chats/" + mine[1]["id"]).json()
        self.assertEqual([m["role"] for m in old], ["user", "assistant"])
        other = b.get("/api/chats").json()
        self.assertEqual([c["title"] for c in other], ["My private question"])
        self.assertEqual(b.get("/api/chats/" + mine[1]["id"]).status_code, 404)  # not another student's chat
        self.assertEqual(b.delete("/api/chats/" + mine[1]["id"]).status_code, 200)
        self.assertEqual(len(a.get("/api/chats").json()), 2)  # b could not delete a's chat
        a.delete("/api/chats/" + mine[1]["id"])
        self.assertEqual(len(a.get("/api/chats").json()), 1)
        anonymous = TestClient(server.app)
        self.assertEqual(anonymous.get("/api/chats").status_code, 401)
        self.assertEqual(anonymous.get("/api/chats/" + mine[0]["id"]).status_code, 401)

    def test_each_web_turn_is_logged_for_analysis(self):
        import sqlite3 as sql
        c = client("S1010")
        with mock.patch.object(server.requests, "post", lambda *x, **k: FakeReply([{"text": "I don't know. Sorry."}])):
            c.post("/api/chat", json={"message": "Can I keep a pet turtle?"})
        row = sql.connect(os.environ["UNIBOT_CONVERSATION_DB"]).execute(
            "SELECT student, user_text, bot_text, latency_ms, error, channel FROM turns WHERE user_text LIKE 'Can I keep a pet%'").fetchone()
        self.assertEqual(row[1:3], ("Can I keep a pet turtle?", "I don't know. Sorry."))
        self.assertNotIn("S1010", row[0])  # only a hash is stored
        self.assertEqual((row[4], row[5]), (0, "text"))

    def test_thanks_is_answered_without_rasa_and_forget_it_becomes_cancel(self):
        c = client("S1011")
        calls = []

        def fake_post(url, json=None, **_):
            calls.append(json["message"])
            return FakeReply([{"text": "ok"}])

        with mock.patch.object(server.requests, "post", fake_post):
            thanks = c.post("/api/chat", json={"message": "cheers, that helps"}).json()["replies"][0]["text"]
            c.post("/api/chat", json={"message": "actually no, forget it"})
            c.post("/api/chat", json={"message": "Can you forget the late fee rules for me and explain how the loans work at the library"})
        self.assertIn("welcome", thanks)
        self.assertEqual(calls[0], "cancel")  # the thanks never reached Rasa
        self.assertNotEqual(calls[1], "cancel")  # a long question that merely contains the words is left alone

    def test_two_questions_in_one_message_are_answered_one_after_the_other(self):
        c = client("S1012")
        calls = []

        def fake_post(url, json=None, **_):
            calls.append(json["message"])
            return FakeReply([{"text": "answer " + str(len(calls))}])

        with mock.patch.object(server.requests, "post", fake_post):
            replies = c.post("/api/chat", json={"message": "where is the library and when is it open"}).json()["replies"]
        self.assertEqual([r["text"] for r in replies], ["answer 1", "answer 2"])
        self.assertEqual(calls, ["where is the library", "when is it open"])

    def test_a_question_needing_several_attempts_is_saved_once(self):
        c, calls = client("S1013"), []

        def fake_post(url, json=None, **_):
            calls.append(json["message"])
            return FakeReply([{"text": "Sorry, I am not sure what you mean."}])

        with mock.patch.object(server.requests, "post", fake_post):
            c.post("/api/chat", json={"message": "where is the libary and when is it open"})
        self.assertGreater(len(calls), 1)
        chat = c.get("/api/chats").json()[0]
        saved = c.get("/api/chats/" + chat["id"]).json()
        self.assertEqual([m["role"] for m in saved], ["user", "assistant"])
        self.assertEqual(saved[0]["text"], "where is the libary and when is it open")
        with server.analytics.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM turns WHERE conversation=?", (chat["id"],)).fetchone()[0], 1)

    def test_a_misspelt_forget_it_still_cancels(self):
        c = client("S1016")
        with mock.patch.object(server.requests, "post", return_value=FakeReply([{"text": "Okay, stopped."}])) as post:
            c.post("/api/chat", json={"message": "actually no, froget it"})
        self.assertEqual(post.call_args.kwargs["json"]["message"], "cancel")

    def test_asking_to_see_a_professor_gets_a_second_chance(self):
        c, calls = client("S1015"), []

        def fake_post(url, json=None, **_):
            calls.append(json["message"])
            return FakeReply([{"text": "found" if json["message"].startswith("office hours") else "I am not sure what you mean."}])

        with mock.patch.object(server.requests, "post", fake_post):
            reply = c.post("/api/chat", json={"message": "can i see lena fischer sometime this week"}).json()["replies"]
        self.assertEqual(reply[0]["text"], "found")
        self.assertEqual(calls[-1], "office hours of Professor Lena Fischer this week")

    def test_a_photo_or_second_report_never_confirms_the_open_one(self):
        c = client("S1017")
        buttons = [{"title": "Yes, report it", "payload": "/SetSlots(ticket_confirmed=true)"},
                   {"title": "No", "payload": "/SetSlots(ticket_confirmed=false)"}]
        question = FakeReply([{"text": "Shall I report this: door, stuck, in room A-102?", "buttons": buttons}])
        with mock.patch.object(server.requests, "post", return_value=question) as post:
            c.post("/api/chat", json={"message": "the door in A-102 is stuck"})
            asked = post.call_count
            for reply in (c.post("/api/photo", files={"file": ("a.png", photo(), "image/png")}),
                          c.post("/api/chat", json={"message": "the window is broken too"})):
                self.assertEqual([b["title"] for b in reply.json()["replies"][-1]["buttons"]], ["Yes, report it", "No"])
            self.assertEqual(post.call_count, asked)  # neither the photo service nor Rasa was called
            c.post("/api/chat", json={"message": "yes that's right, please send it"})
            self.assertEqual(post.call_args.kwargs["json"]["message"], "/SetSlots(ticket_confirmed=true)")

    def test_a_side_question_does_not_touch_the_open_report(self):
        c = client("S1020")
        main = auth.sender_id(c.cookies.get(server.COOKIE))
        buttons = [{"title": "Yes, report it", "payload": "/SetSlots(ticket_confirmed=true)"},
                   {"title": "No", "payload": "/SetSlots(ticket_confirmed=false)"}]
        sent = []

        def fake_post(url, json=None, **_):
            sent.append((json["sender"], json["message"]))
            if "chair" in json["message"]:
                return FakeReply([{"text": "Shall I report this: chair, wobbly, in room A-102?", "buttons": buttons}])
            return FakeReply([{"text": "Done." if json["message"].startswith("/") else "Library: room B-001"}])

        with mock.patch.object(server.requests, "post", fake_post):
            c.post("/api/chat", json={"message": "the chair in A-102 is wobbly"})
            for aside in ("where is the library", "who teaches databases", "ok thanks", "ok cool thanks"):
                last = c.post("/api/chat", json={"message": aside}).json()["replies"][-1]
                self.assertTrue(last["text"].startswith("Shall I report this: chair"), aside)
            self.assertNotIn("/SetSlots(ticket_confirmed=true)", [m for _, m in sent])
            c.post("/api/chat", json={"message": "yes"})
        self.assertEqual(sent, [(main, "the chair in A-102 is wobbly"), (main + "-side", "where is the library"),
                                (main, "/SetSlots(ticket_confirmed=true)")])
        self.assertEqual(auth.student_for_sender(main + "-side"), "S1020")
        self.assertIsNone(auth.student_for_sender("forged-side"))

    def test_answers_to_the_report_are_not_side_questions(self):
        for text in ("does not turn on", "will not close", "is cracked right through the seat", "can you report the blinds", "when I sit on it, it wobbles"):
            side = server.SIDE_QUESTION.search(text) and not server.REPORT_WORDS.search(text)
            self.assertFalse(side, text)
        for text in ("where is the library", "is there a vegan dish", "do you know who teaches databases", "whos the rector", "my exams"):
            self.assertTrue(server.SIDE_QUESTION.search(text), text)

    def test_a_name_after_a_clarifying_question_stays_in_the_side_conversation(self):
        c = client("S1021")
        buttons = [{"title": "Yes, report it", "payload": "/SetSlots(ticket_confirmed=true)"},
                   {"title": "No", "payload": "/SetSlots(ticket_confirmed=false)"}]
        sent = []

        def fake_post(url, json=None, **_):
            sent.append(json["sender"].endswith("-side"))
            if "chair" in json["message"]:
                return FakeReply([{"text": "Shall I report this: chair, wobbly, in room A-102?", "buttons": buttons}])
            return FakeReply([{"text": "Prof. Thomas Weber, office A-402." if json["message"] == "Thomas" else "Do you mean Anna Weber or Thomas Weber?"}])

        with mock.patch.object(server.requests, "post", fake_post):
            for text in ("the chair in A-102 is wobbly", "when does Prof Weber have office hours", "Thomas"):
                last = c.post("/api/chat", json={"message": text}).json()["replies"][-1]
                self.assertTrue(last["text"].startswith("Shall I report this: chair"), text)
        self.assertEqual(sent, [False, True, True])

    def test_office_hours_without_a_name_ask_which_professor(self):
        c = client("S1005")
        sent = []

        def fake_post(url, json=None, **_):
            sent.append(json["message"])
            return FakeReply([{"text": "Prof. Anna Weber, office C-401, this week:"}])

        with mock.patch.object(server.requests, "post", fake_post):
            reply = c.post("/api/chat", json={"message": "Show me a professor's office hours"}).json()["replies"][0]
            self.assertIn("Which professor?", reply["text"])
            self.assertEqual(sent, [])
            self.assertTrue(reply["buttons"])
            c.post("/api/chat", json={"message": reply["buttons"][0]["payload"]})
            c.post("/api/chat", json={"message": "office hours"})
            c.post("/api/chat", json={"message": "Anna Weber"})
        self.assertEqual(sent, [reply["buttons"][0]["payload"], "office hours of Professor Anna Weber this week"])
        page = c.get("/").text
        self.assertIn("Show my classes this week", page)

    def test_a_short_damage_answer_fills_the_report_directly(self):
        c = client("S1024")
        sent = []

        def fake_post(url, json=None, **_):
            sent.append(json["message"])
            return FakeReply([{"text": "What is wrong with the projector? Describe it in a few words."}])

        with mock.patch.object(server.requests, "post", fake_post):
            c.post("/api/chat", json={"message": "the projector in B-201 is broken"})
            c.post("/api/chat", json={"message": "does not turn on)!"})
        self.assertEqual(sent[-1], "/SetSlots(damage=does not turn on)")
        self.assertTrue(server.SOCIAL.match("quick question: thank you"))

    def test_typed_commands_do_not_reach_the_assistant(self):
        c = client("S1022")
        with mock.patch.object(server.requests, "post") as post:
            reply = c.post("/api/chat", json={"message": "/SetSlots(room_code=D-101)"}).json()["replies"][0]
        self.assertIn("normal words", reply["text"])
        post.assert_not_called()

    def test_a_doubtful_message_about_a_person_gets_the_numbers(self):
        c = client("S1023")
        with mock.patch.object(server.requests, "post", return_value=FakeReply([{"text": "I am not sure what you mean."}])):
            reply = c.post("/api/chat", json={"message": "my flatmate looks really unwell"}).json()["replies"][0]
        self.assertIn("112", reply["text"])

    def test_emergencies_are_answered_without_the_model(self):
        c = client("S1018")
        with mock.patch.object(server.requests, "post", side_effect=server.requests.ConnectionError) as post:
            self.assertIn("1100", c.post("/api/chat", json={"message": "help water is dripping onto the sockets"}).json()["replies"][0]["text"])
        self.assertEqual(post.call_count, 0)

    def test_replies_are_tidied(self):
        def one(text):
            return {"text": text, "buttons": [], "error": False}
        tidy = [r["text"] for r in server.tidy([one("Got it."), one("Menu"), one("Menu")])]
        self.assertEqual(tidy, ["Menu"])
        self.assertEqual(len(server.tidy([one("Got it.")])), 1)

    def test_broken_characters_and_large_requests(self):
        c = client("S1019")
        with mock.patch.object(server.requests, "post", return_value=FakeReply([{"text": "ok"}])):
            reply = c.post("/api/chat", content=b'{"message": "where \\ud800 is it"}', headers={"content-type": "application/json"})
        self.assertEqual(reply.status_code, 200)
        bad = client().post("/api/login", content=b'{"student_id": "S1001", "password": "\\ud800"}', headers={"content-type": "application/json"})
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(c.post("/api/chat", json={"message": "x" * 100_000}).status_code, 413)
        self.assertEqual(client().post("/api/photo", files={"file": ("a.png", photo(), "image/png")}).status_code, 401)

    def test_when_rasa_is_down_it_is_asked_only_once(self):
        c = client("S1014")
        with mock.patch.object(server.requests, "post", side_effect=server.requests.ConnectionError) as post:
            c.post("/api/chat", json={"message": "where is the library and when is it open"})
        self.assertEqual(post.call_count, 1)

    def test_a_typed_yes_or_no_presses_the_button(self):
        c, sent = client("S1021"), []
        buttons = [{"title": "Yes, report it", "payload": "/yes"}, {"title": "No", "payload": "/no"}]
        reply = {"text": "Shall I report this?", "buttons": buttons}

        def fake_post(url, json=None, **_):
            sent.append(json["message"])
            return FakeReply([reply])

        with mock.patch.object(server.requests, "post", fake_post):
            for text in ("yes", "the chair", "Yes please!", "no", "no, room B-201", "?"):
                c.post("/api/chat", json={"message": text})
            self.assertEqual(sent, ["yes", "the chair", "/yes", "/no", "no, room B-201", "?"])  # no buttons before the first
            reply["buttons"] = []
            c.post("/api/chat", json={"message": "hours"})
            c.post("/api/chat", json={"message": "yes"})
        self.assertEqual(sent[-1], "yes")  # the buttons are gone, so the assistant decides

    def test_a_model_failure_counts_as_an_error(self):
        c = client("S1020")
        reply = [{"text": "Sorry, I am having trouble with that. Please try again in a few minutes."}]
        with mock.patch.object(server.requests, "post", return_value=FakeReply(reply)) as post:
            answer = c.post("/api/chat", json={"message": "where is the library and when is it open"}).json()["replies"]
        self.assertTrue(answer[0]["error"])
        self.assertEqual(post.call_count, 1)

    def test_deleting_a_chat_removes_every_copy(self):
        a, b = client("S1015"), client("S1016")
        sender = auth.sender_id(a.cookies.get(server.COOKIE))
        with mock.patch.object(server.requests, "post", lambda *x, **k: FakeReply([{"text": "28 days"}])):
            a.post("/api/chat", json={"message": "How long can I borrow books?"})
        chat = a.get("/api/chats").json()[0]["id"]

        def copies():
            with server.analytics.database() as db:
                return (db.execute("SELECT COUNT(*) FROM turns WHERE conversation=?", (chat,)).fetchone()[0],
                        db.execute("SELECT COUNT(*) FROM events WHERE sender_id=?", (sender,)).fetchone()[0])

        with server.analytics.database() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, sender_id TEXT, timestamp REAL)")
            db.execute("INSERT INTO events(sender_id, timestamp) VALUES (?, 1)", (sender,))
        b.delete("/api/chats/" + chat)
        self.assertEqual(copies(), (1, 1))  # another student cannot delete it
        a.delete("/api/chats/" + chat)
        self.assertEqual(copies(), (0, 0))

    def test_student_hash_needs_the_key(self):
        import hashlib
        guess = hashlib.sha256(b"analytics:S1001").hexdigest()[:12]
        self.assertNotIn(guess, server.analytics.student_hash("S1001"))
        with mock.patch.dict(os.environ, {"UNIBOT_ANALYTICS_KEY": "another"}):
            other = server.analytics.student_hash("S1001")
        self.assertNotEqual(other, server.analytics.student_hash("S1001"))

    def test_maintenance_migrates_and_cleans(self):
        import hashlib
        sys.path.insert(0, str(ROOT / "scripts"))
        import maintenance
        raw = "r" * 43
        with server.analytics.database() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, sender_id TEXT, timestamp REAL)")
            db.execute("INSERT INTO events(sender_id, timestamp) VALUES (?, 1)", (raw,))
            db.execute("INSERT INTO turns(ts, conversation, student, channel, user_text, bot_text, latency_ms) "
                       "VALUES ('2020-01-01T00:00:00', 'old', ?, 'text', 'q', 'a', 1)",
                       (hashlib.sha256(b"analytics:S1001").hexdigest()[:12],))
        maintenance.migrate()
        with server.analytics.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE sender_id=?", (raw,)).fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT student FROM turns WHERE conversation='old'").fetchone()[0],
                             server.analytics.student_hash("S1001"))
        maintenance.clean(30)
        with server.analytics.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM turns WHERE conversation='old'").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE sender_id=?", (auth.sender_id(raw),)).fetchone()[0], 0)

    def test_message_rate_is_limited_per_student(self):
        a, b = client("S1017"), client("S1018")
        codes = [a.post("/api/chat", json={"message": "hi"}).status_code for _ in range(server.MESSAGES.maximum + 1)]
        self.assertEqual((codes[-2], codes[-1]), (200, 429))
        self.assertEqual(b.post("/api/chat", json={"message": "hi"}).status_code, 200)

    def test_cookie_is_https_only_on_https(self):
        body = {"student_id": "S1001", "password": LOGINS["S1001"]}
        plain = TestClient(server.app).post("/api/login", json=body)
        safe = TestClient(server.app, base_url="https://testserver").post("/api/login", json=body)
        self.assertNotIn("secure", plain.headers["set-cookie"].lower())
        self.assertIn("secure", safe.headers["set-cookie"].lower())
        self.assertIn("strict-transport-security", safe.headers)

    def test_health_and_request_log(self):
        c = client("S1019")
        with self.assertLogs("unibot.access", "INFO") as logs:
            self.assertEqual(c.get("/healthz").status_code, 200)
            self.assertEqual(c.get("/api/chats/secret-chat-id").status_code, 404)
            ready = c.get("/readyz")
        self.assertEqual((ready.status_code, ready.json()["checks"]["database"], ready.json()["checks"]["assistant"]),
                         (503, True, False))
        self.assertIn("/api/chats/{chat_id}", " ".join(logs.output))
        self.assertNotIn("secret-chat-id", " ".join(logs.output))

    def test_static_page_and_icons(self):
        c = TestClient(server.app)
        self.assertIn("UniBot", c.get("/").text)
        self.assertEqual(c.get("/static/icons/image.svg").status_code, 200)
        self.assertEqual(c.get("/openapi.json").status_code, 404)

    def test_visitors_of_a_public_demo_do_not_see_each_others_chats(self):
        with mock.patch.dict(os.environ, {"UNIBOT_SHARED": "1"}):
            first, second = client("S1004"), client("S1004")
            first.post("/api/chat", json={"message": "hello"})
            chat = first.get("/api/chats").json()[0]["id"]
            self.assertNotIn(chat, [x["id"] for x in second.get("/api/chats").json()])
            self.assertEqual(second.get(f"/api/chats/{chat}").status_code, 404)
            second.delete(f"/api/chats/{chat}")
            self.assertEqual(first.get(f"/api/chats/{chat}").status_code, 200)
            first.post("/api/new-chat")
            self.assertIn(chat, [x["id"] for x in first.get("/api/chats").json()])

    def test_privacy_notice_needs_a_responsible_person(self):
        c = TestClient(server.app)
        with mock.patch.dict(os.environ, {"UNIBOT_OPERATOR": "", "UNIBOT_CONTACT": ""}):
            self.assertEqual(c.get("/privacy").status_code, 404)
            self.assertFalse(c.get("/api/public").json()["privacy"])
        with mock.patch.dict(os.environ, {"UNIBOT_OPERATOR": "Test <Person>", "UNIBOT_CONTACT": "test@example.org"}):
            page = c.get("/privacy").text
            self.assertTrue(c.get("/api/public").json()["privacy"])
        self.assertIn("Test &lt;Person&gt;", page)
        self.assertIn("test@example.org", page)
        self.assertNotIn("{{", page)
        link = "https://example.org/issues"
        with mock.patch.dict(os.environ, {"UNIBOT_OPERATOR": "Test", "UNIBOT_CONTACT": link}):
            self.assertIn(f'<a href="{link}">', c.get("/privacy").text)

    def demo_chat(self):
        """A visitor of the public demo with two chats and a report. Gives the browser and a counter of what is stored."""
        c = client("S1004")
        chats = []
        for _ in range(2):
            c.post("/api/chat", json={"message": "hello"})
            sender = auth.sender_id(c.cookies.get(server.COOKIE))
            chats.append(sender[:16])
            server.tickets.create_ticket("S1004", "B-201", "lamp", "flickers", True, sender[:16])
            with server.analytics.database() as db:
                db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, sender_id TEXT, timestamp REAL)")
                db.executemany("INSERT INTO events(sender_id, timestamp) VALUES (?, ?)",
                               [(sender, time.time()), (sender + auth.SIDE, time.time())])
            c.post("/api/new-chat")

        def stored():
            marks = ",".join("?" * len(chats))
            with server.connect() as db, server.analytics.database() as events:
                return [db.execute(f"SELECT COUNT(*) FROM {t} WHERE conversation IN ({marks})", chats).fetchone()[0]
                        for t in ("messages", "tickets")] + [
                    events.execute(f"SELECT COUNT(*) FROM events WHERE substr(sender_id,1,16) IN ({marks})", chats).fetchone()[0]]
        return c, stored

    def test_logging_out_of_a_public_demo_deletes_everything_of_this_visitor(self):
        with mock.patch.dict(os.environ, {"UNIBOT_SHARED": "1"}):
            (first, mine), (_, others) = self.demo_chat(), self.demo_chat()
            before = others()
            self.assertEqual(mine(), before)
            self.assertTrue(all(before))
            first.post("/api/logout")
            self.assertEqual(mine(), [0, 0, 0])
            self.assertEqual(others(), before)
            self.assertIsNone(first.cookies.get(server.CHATS_COOKIE))

    def test_logging_out_of_a_private_copy_keeps_the_history(self):
        c, stored = self.demo_chat()
        before = stored()
        c.post("/api/logout")
        self.assertEqual(stored(), before)

    def test_a_closed_public_demo_is_deleted_after_the_session_ends(self):
        with mock.patch.dict(os.environ, {"UNIBOT_SHARED": "1"}):
            _, stored = self.demo_chat()
            before = stored()
            server.delete_finished_chats(time.time() + 60)
            self.assertEqual(stored(), before)
            server.delete_finished_chats(time.time() + auth.IDLE_SECONDS + 60)
            self.assertEqual(stored(), [0, 0, 0])

    def test_old_chats_and_reports_are_deleted(self):
        c = client("S1006")
        c.post("/api/chat", json={"message": "hello"})
        with server.connect() as db:
            db.execute("INSERT INTO messages(student_id, role, text, sent_at, conversation) VALUES ('S1006','user','old one','2020-01-01T10:00:00','old')")
            db.execute("INSERT INTO tickets(student_id, room, item, damage, created_at) VALUES ('S1006','B-201','lamp','flickers','2020-01-01T10:00:00')")
        server.delete_old_chats(23.5)
        with server.connect() as db:
            texts = [r["text"] for r in db.execute("SELECT text FROM messages WHERE student_id='S1006'")]
            old = db.execute("SELECT COUNT(*) FROM tickets WHERE created_at < '2021'").fetchone()[0]
        self.assertIn("hello", texts)
        self.assertNotIn("old one", texts)
        self.assertEqual(old, 0)


class ImageServiceTests(unittest.TestCase):
    def test_image_service_checks_files(self):
        with TestClient(service.app) as c:
            ok = c.post("/analyze", files={"file": ("a.png", photo(), "image/png")})
            self.assertEqual((ok.status_code, ok.json()), (200, {"item": "", "damage": ""}))
            for data, status in ((b"not a photo", 415), (photo("GIF"), 415), (b"x" * (service.MAX_BYTES + 1), 413)):
                self.assertEqual(c.post("/analyze", files={"file": ("a", data)}).status_code, status)

    def test_a_normal_phone_photo_is_accepted_and_made_smaller(self):
        buffer = io.BytesIO()
        Image.new("RGB", (4032, 3024), "grey").save(buffer, format="JPEG")
        self.assertLessEqual(max(service.read_image(buffer.getvalue()).size), 1600)

    def test_voice_endpoint_with_stub_and_limit(self):
        with TestClient(service.app) as c:
            self.assertEqual(c.post("/transcribe", files={"file": ("a.wav", b"x" * 3000)}).json(), {"text": ""})
            self.assertEqual(c.post("/transcribe", files={"file": ("a.wav", b"x" * (service.MAX_AUDIO + 1))}).status_code, 413)


if __name__ == "__main__":
    unittest.main()
