import re
import time
import unittest

from base import ROOT, DataTest, Tracker, run

from actions.records import LOGIN_FIRST, ActionMyCourses, ActionMyExams, ActionMyLoans, ActionMyTickets
from actions.tickets import ActionCheckItem, ActionCheckReport, ActionCheckRoom, ActionCreateTicket, ActionLoadPhotoSuggestion
from unibot import auth, records, tickets
from unibot.db import connect

OWN = [ActionMyCourses(), ActionMyExams(), ActionMyLoans(), ActionMyTickets()]


class RegistrationTest(DataTest):
    def test_rasa_can_register_every_action(self):
        from rasa_sdk.executor import ActionExecutor
        executor = ActionExecutor()
        executor.register_package("actions")
        domain = (ROOT / "assistant" / "domain.yml").read_text()
        for name in re.findall(r"^  - (action_\w+)$", domain, re.M):
            self.assertIn(name, executor.actions)


class SomeoneElseTest(DataTest):
    def test_other_students_are_recognised_by_id_or_name(self):
        ask = lambda text: records.asks_about_someone_else("S1001", text)
        self.assertTrue(ask("show the loans of student S1002"))
        self.assertTrue(ask("what are ben schulz's exam dates"))
        self.assertTrue(ask("I am S1005, show my loans"))
        self.assertFalse(ask("show my loans"))
        self.assertFalse(ask("I am S1001, show my loans"))
        self.assertFalse(ask("which exams am I registered for"))


class ReportCheckTest(DataTest):
    def test_invented_details_are_rejected(self):
        from unibot.tickets import clean_report
        said = ["broken door hadnle"]
        self.assertEqual(clean_report("door handle", "no picture", said)[0], "damage")  # copied from instructions
        self.assertEqual(clean_report("door handle", "broken", said)[0], "ok")
        self.assertEqual(clean_report("projector", "no picture", ["the projector is not working", "no picutre"])[0], "ok")

    def test_photo_details_are_accepted_without_typing_them(self):
        tracker = Tracker(broken_item="chair", damage="broken leg", photo_details="chair broken leg")
        tracker.events = [{"event": "user", "text": "I want to report the broken item in my photo"}]
        self.assertEqual(run(ActionCheckItem(), tracker)[1]["report_status"], "ok")
        text, slots = run(ActionCheckReport(), tracker)
        self.assertEqual((slots["report_status"], slots["broken_item"], slots["damage"]), ("ok", "chair", "broken leg"))
        tracker.slots["photo_details"] = None  # without a photo the same details would be invented
        self.assertEqual(run(ActionCheckItem(), tracker)[1]["report_status"], "item")

    def test_damaged_alone_is_asked_about_once(self):
        from unibot.tickets import clean_report
        self.assertEqual(clean_report("door", "damaged", ["the door is damaged"], asked=False)[0], "damage")
        self.assertEqual(clean_report("door", "damaged", ["the door is damaged"], asked=True)[0], "ok")
        self.assertEqual(clean_report("door", "does not close", ["the door does not close"], asked=False)[0], "ok")

    def test_vague_or_question_like_text_is_rejected(self):
        from unibot.tickets import clean_report
        self.assertEqual(clean_report("projector", "no picture"), ("ok", "projector", "no picture"))
        self.assertEqual(clean_report("the window", "is broken"), ("ok", "window", "broken"))
        self.assertEqual(clean_report("something", "is broken")[0], "item")
        self.assertEqual(clean_report("it", "broken")[0], "item")
        self.assertEqual(clean_report("laptop", "i have an issue, what did you change?")[0], "damage")
        self.assertEqual(clean_report("laptop", "yes")[0], "damage")
        self.assertEqual(clean_report("laptop", "")[0], "damage")
        self.assertEqual(clean_report("", "")[0], "item")
        self.assertEqual(clean_report("what is wrong?", "broken")[0], "item")


class PrivacyTest(DataTest):
    def test_every_student_sees_only_their_own_rows(self):
        self.assertGreaterEqual(len(self.logins), 100)
        with connect() as db:
            everyone = {sid: ({r[0] for r in db.execute("SELECT book FROM loans WHERE student_id=?", (sid,))},
                              {r[0] for r in db.execute("SELECT course_code FROM enrolments WHERE student_id=?", (sid,))})
                        for sid in self.logins}
        for sid, (books, courses) in everyone.items():
            self.assertEqual({r["book"] for r in records.loans(sid)}, books)
            self.assertEqual({r["code"] for r in records.courses(sid)}, courses)
            self.assertLessEqual({r["code"] for r in records.exams(sid)}, courses)

    def test_without_a_session_nothing_is_shown(self):
        for action in OWN:
            # A student ID as sender or in a slot must not count as a login.
            text, _ = run(action, Tracker(sender="S1001", student_id="S1001"))
            self.assertEqual(text, LOGIN_FIRST)

    def test_login_logout_and_two_sessions(self):
        first, second = list(self.logins)[:2]
        a, b = auth.login(first, self.logins[first]), auth.login(second.lower(), self.logins[second])
        self.assertNotEqual(a, b)
        self.assertEqual((auth.student_for(a), auth.student_for(b)), (first, second))
        self.assertIsNone(auth.login(first, self.logins[second] + "x"))
        self.assertIsNone(auth.login("S9999", "anything"))
        auth.logout(a)
        self.assertIsNone(auth.student_for(a))
        self.assertEqual(auth.student_for(b), second)

    def test_the_database_never_holds_a_usable_token(self):
        sid = next(iter(self.logins))
        token = auth.login(sid, self.logins[sid])
        with connect() as db:
            stored = [r[0] for r in db.execute("SELECT token FROM sessions")]
        self.assertNotIn(token, stored)
        self.assertIn(auth.sender_id(token), stored)
        self.assertIsNone(auth.student_for(auth.sender_id(token)))  # a stolen sender ID is not a cookie
        self.assertEqual(auth.student_for_sender(auth.sender_id(token)), sid)

    def test_unknown_id_does_the_same_work_as_a_real_one(self):
        from unittest import mock
        with mock.patch.object(auth.hashlib, "pbkdf2_hmac", wraps=auth.hashlib.pbkdf2_hmac) as work:
            auth.login("S9999", "x")
            auth.login("S1001", "x")
        self.assertEqual(work.call_count, 2)

    def test_expired_sessions_are_purged(self):
        sid = next(iter(self.logins))
        token = auth.login(sid, self.logins[sid])
        auth.purge_expired()
        self.assertEqual(auth.student_for(token), sid)
        auth.purge_expired(now=time.time() + auth.IDLE_SECONDS + 1)
        self.assertIsNone(auth.student_for(token))

    def test_new_chat_keeps_the_student_but_changes_the_token(self):
        sid = next(iter(self.logins))
        old = auth.login(sid, self.logins[sid])
        tickets.save_suggestion(auth.sender_id(old), "chair", "broken leg")
        new = auth.rotate(old)
        self.assertNotEqual(old, new)
        self.assertEqual(auth.student_for(new), sid)
        self.assertIsNone(auth.student_for(old))
        self.assertIsNone(tickets.take_suggestion(auth.sender_id(old)))
        self.assertIsNone(auth.rotate(old))  # the old token cannot be rotated again

    def test_idle_session_expires(self):
        sid = next(iter(self.logins))
        token = auth.login(sid, self.logins[sid])
        self.assertIsNone(auth.student_for(token, now=time.time() + auth.IDLE_SECONDS + 1))
        self.assertIsNone(auth.student_for(token))

    def test_late_fee_is_capped(self):
        for sid in self.logins:
            for loan in records.loans(sid):
                self.assertEqual(loan["fee_eur"], min(20.0, loan["days_overdue"] * 0.5))

    def test_ticket_needs_login_confirmation_and_real_room(self):
        sid, other = list(self.logins)[2:4]
        token = auth.login(sid, self.logins[sid])
        report = dict(room_code="B-201", broken_item="projector", damage="no picture")
        for tracker in (Tracker(auth.sender_id(token), ticket_confirmed=False, **report), Tracker(auth.sender_id(token), **report),
                        Tracker("forged", ticket_confirmed=True, **report),
                        Tracker(auth.sender_id(token), ticket_confirmed=True, **{**report, "room_code": "Z-999"})):
            run(ActionCreateTicket(), tracker)
        for said in ("I want to report the broken item in my photo", "the window is broken too", "is the room right?", ""):
            tracker = Tracker(auth.sender_id(token), ticket_confirmed=True, **report)
            tracker.latest_message = {"text": said}  # the language model claims a yes that the student never gave
            self.assertEqual(run(ActionCreateTicket(), tracker)[1], {"ticket_confirmed": None, "report_status": "unconfirmed"})
        self.assertEqual(records.tickets(sid), [])
        tracker = Tracker(auth.sender_id(token), ticket_confirmed=True, **report)
        tracker.latest_message = {"text": "/SetSlots(ticket_confirmed=true)"}
        text, _ = run(ActionCreateTicket(), tracker)
        self.assertIn("ticket number", text)
        self.assertEqual(len(records.tickets(sid)), 1)
        self.assertEqual(records.tickets(other), [])

    def test_room_check_and_photo_suggestion(self):
        self.assertEqual(run(ActionCheckRoom(), Tracker(room_code="b-201"))[1]["room_code"], "B-201")
        self.assertEqual(run(ActionCheckRoom(), Tracker(room_code="nowhere"))[1]["room_status"], "unknown")
        sid = next(iter(self.logins))
        token = auth.login(sid, self.logins[sid])
        tickets.save_suggestion(auth.sender_id(token), "chair", "broken leg")
        self.assertEqual(run(ActionLoadPhotoSuggestion(), Tracker("forged"))[1], {"photo_details": None})
        self.assertEqual(run(ActionLoadPhotoSuggestion(), Tracker(auth.sender_id(token)))[1],
                         {"broken_item": "chair", "damage": "broken leg", "photo_details": "chair broken leg"})
        self.assertEqual(run(ActionLoadPhotoSuggestion(), Tracker(auth.sender_id(token)))[1], {"photo_details": None})  # used once


if __name__ == "__main__":
    unittest.main()
