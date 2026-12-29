"""Answers about the logged-in student. The ID comes from the session token, never from a slot or a message."""

from rasa_sdk import Action

from unibot import auth, desk, records

LOGIN_FIRST = "Please log in again to see your own records."


class _OwnRecords:  # not an Action itself: Rasa registers every Action subclass
    def run(self, dispatcher, tracker, domain):
        student_id = auth.student_for_sender(tracker.sender_id)
        text = (tracker.latest_message or {}).get("text", "")
        if student_id and records.asks_about_someone_else(student_id, text):
            dispatcher.utter_message(text="I can only show your own records, not those of other students.")
        else:
            dispatcher.utter_message(text=self.answer(student_id) if student_id else LOGIN_FIRST)
        return []


class ActionMyCourses(_OwnRecords, Action):
    def name(self) -> str:
        return "action_my_courses"

    def answer(self, student_id):
        rows = records.courses(student_id)
        return "Your courses:\n" + "\n".join(f"- {r['code']} {r['title']}" for r in rows) if rows \
            else "You are not enrolled in any course."


class ActionMyExams(_OwnRecords, Action):
    def name(self) -> str:
        return "action_my_exams"

    def answer(self, student_id):
        rows = records.exams(student_id)
        return "Your exam registrations:\n" + "\n".join(
            f"- {r['title']}: {r['exam_date']}, room {r['exam_room']}" for r in rows) if rows \
            else "You have no exam registrations."


class ActionMyLoans(_OwnRecords, Action):
    def name(self) -> str:
        return "action_my_loans"

    def answer(self, student_id):
        rows = records.loans(student_id)
        if not rows:
            return "You have no books on loan."
        lines = [f"- {r['book']}, due {r['due_on']}"
                 + (f" (overdue {desk.days(r['days_overdue'])}, fee {r['fee_eur']:.2f} EUR)" if r["days_overdue"] else "")
                 for r in rows]
        note = desk.fee_note(student_id) if any(r["fee_eur"] for r in rows) else ""
        return "Your library loans:\n" + "\n".join(lines + [note] if note else lines)


class ActionMyTickets(_OwnRecords, Action):
    def name(self) -> str:
        return "action_my_tickets"

    def answer(self, student_id):
        rows = records.tickets(student_id)
        return "Your repair tickets:\n" + "\n".join(
            f"- #{r['id']} {r['item']} in {r['room']}: {r['damage']} ({r['status']})" for r in rows) if rows \
            else "You have no repair tickets."
