from rasa_sdk import Action
from rasa_sdk.events import SlotSet

from unibot import auth, campus, confirm, tickets
from unibot.analytics import CONVERSATION_LENGTH


class ActionLoadPhotoSuggestion(Action):
    def name(self) -> str:
        return "action_load_photo_suggestion"

    def run(self, dispatcher, tracker, domain):
        found = auth.student_for_sender(tracker.sender_id) and tickets.take_suggestion(tracker.sender_id)
        if not found:
            return [SlotSet("photo_details", None)]  # nothing left over from an earlier photo
        item, damage = found
        dispatcher.utter_message(text=f"From your photo: {item}, {damage}. You can correct this.")
        return [SlotSet("broken_item", item), SlotSet("damage", damage), SlotSet("photo_details", f"{item} {damage}")]


def sources(tracker) -> list:
    """What a report may be based on: the student's own words, and a photo suggestion that was shown to them."""
    words = [e.get("text") or "" for e in tracker.events if e.get("event") == "user"]
    return words + [tracker.get_slot("photo_details")] if words and tracker.get_slot("photo_details") else words


class ActionCheckItem(Action):
    """Asks again right away if the item is vague, such as 'something' or 'unknown'."""

    def name(self) -> str:
        return "action_check_item"

    def run(self, dispatcher, tracker, domain):
        words = sources(tracker)
        item = tracker.get_slot("broken_item")
        if tickets.clean_report(item, item, words)[0] == "item":
            return [SlotSet("broken_item", None), SlotSet("report_status", "item")]
        if not tracker.get_slot("damage"):  # the model often misses damage that the message already describes
            damage = tickets.damage_in(item, (tracker.latest_message or {}).get("text", ""))
            if damage and tickets.clean_report(item, damage, words)[0] == "ok":
                return [SlotSet("broken_item", tickets.clean_item(item)), SlotSet("damage", damage), SlotSet("report_status", "ok")]
        return [SlotSet("broken_item", tickets.clean_item(item)), SlotSet("report_status", "ok")]


def was_asked(tracker) -> bool:
    """Did the assistant already ask what is wrong, right before the student's last message?"""
    seen_user = False
    for event in reversed(tracker.events):
        if event.get("event") == "user":
            if seen_user:
                return False
            seen_user = True
        elif event.get("event") == "bot" and seen_user and "What is wrong with the" in (event.get("text") or ""):
            return True
    return False


class ActionCheckReport(Action):
    """Rejects vague or nonsensical item/damage text from the language model and asks again."""

    def name(self) -> str:
        return "action_check_report"

    def run(self, dispatcher, tracker, domain):
        words = sources(tracker)
        status, item, damage = tickets.clean_report(tracker.get_slot("broken_item"), tracker.get_slot("damage"), words,
                                                    asked=was_asked(tracker))
        if status == "item":
            return [SlotSet("broken_item", None), SlotSet("report_status", "item")]
        if status == "damage":
            return [SlotSet("broken_item", item), SlotSet("damage", None), SlotSet("report_status", "damage")]
        dispatcher.utter_message(text=f"Noted: {item}, {damage}.")
        return [SlotSet("broken_item", item), SlotSet("damage", damage), SlotSet("report_status", "ok")]


class ActionCheckRoom(Action):
    def name(self) -> str:
        return "action_check_room"

    def run(self, dispatcher, tracker, domain):
        asked = tracker.get_slot("room_code")
        named = campus.codes_in((tracker.latest_message or {}).get("text", ""))
        if len(named) > 1:
            dispatcher.utter_message(text=f"You named {len(named)} rooms: {', '.join(sorted(named))}. I can report one at a time.")
            return [SlotSet("room_code", None), SlotSet("room_status", "unknown")]
        code = campus.room_code(asked)
        if code:
            return [SlotSet("room_code", code), SlotSet("room_label", campus.room_label(code)), SlotSet("room_status", "found")]
        dispatcher.utter_message(text="I could not match that to one room.")
        return [SlotSet("room_code", None), SlotSet("room_status", "unknown")]


class ActionCreateTicket(Action):
    def name(self) -> str:
        return "action_create_ticket"

    def run(self, dispatcher, tracker, domain):
        student_id = auth.student_for_sender(tracker.sender_id)
        if not student_id:
            dispatcher.utter_message(text="Please log in again to report an item.")
            return []
        said = (tracker.latest_message or {}).get("text", "")
        if said.strip() != confirm.YES_PAYLOAD and not confirm.is_yes(said):
            # The language model filled the confirmation by itself. Only the student may confirm, so ask again.
            return [SlotSet("ticket_confirmed", None), SlotSet("report_status", "unconfirmed")]
        try:
            number = tickets.create_ticket(student_id, tracker.get_slot("room_code"), tracker.get_slot("broken_item"),
                                           tracker.get_slot("damage"), tracker.get_slot("ticket_confirmed"),
                                           tracker.sender_id[:CONVERSATION_LENGTH])
        except ValueError:
            dispatcher.utter_message(text="I could not create the ticket because details are missing or unconfirmed.")
            return []
        dispatcher.utter_message(text=f"Done. Your ticket number is #{number}.")
        return [SlotSet("report_status", "sent")]
