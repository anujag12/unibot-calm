from rasa_sdk import Action
from rasa_sdk.events import SlotSet

from unibot import campus


class ActionOfficeHours(Action):
    def name(self) -> str:
        return "action_office_hours"

    def run(self, dispatcher, tracker, domain):
        query, week = tracker.get_slot("professor_name"), tracker.get_slot("week") or "this"
        matches = campus.find_professors(query)
        if len(matches) != 1:
            if matches:
                names = " or ".join(f"{p['first_name']} {p['last_name']} ({p['department']})" for p in matches)
                dispatcher.utter_message(text=f"Do you mean {names}?")
            elif (query or "unknown").lower() not in ("unknown", "none", "professor", "null"):  # the model writes these for a missing name
                dispatcher.utter_message(text=f"I have no professor called '{query}'.")
            return [SlotSet("professor_name", None), SlotSet("professor_status", "unresolved")]

        professor = matches[0]
        name = f"Prof. {professor['first_name']} {professor['last_name']}"
        hours = campus.office_hours(professor["id"], week)
        label = {"this": "this week", "next": "next week", "after_next": "the week after next"}.get(week, "this week")
        if hours:
            lines = [f"- {h['day']:%A %d %B}, {h['start']} to {h['end']}"
                     + (f" (cancelled: {h['cancelled']})" if h["cancelled"] else "") for h in hours]
            text = f"{name}, office {professor['office']}, {label}:\n" + "\n".join(lines)
        else:
            text = f"{name} has no office hours {label}. You can write to {professor['email']}."
        dispatcher.utter_message(text=text)
        return [SlotSet("professor_status", "found")]


class ActionFindPlace(Action):
    def name(self) -> str:
        return "action_find_place"

    def run(self, dispatcher, tracker, domain):
        query = tracker.get_slot("place_query")
        rows = campus.find_places(query)
        if not rows:  # the model may have taken a misspelt question word as the place: try the whole message
            rows = campus.find_places((tracker.latest_message or {}).get("text", ""))
        text = "\n".join(f"{r['name']}: room {r['code']}, {r['building']}, floor {r['floor']}." for r in rows)
        dispatcher.utter_message(text=text or f"I could not find a room or service called '{query}'. I only know campus rooms, offices and services.")
        return []


class ActionMenu(Action):
    def name(self) -> str:
        return "action_menu"

    def run(self, dispatcher, tracker, domain):
        asked, diet = tracker.get_slot("menu_day") or "today", tracker.get_slot("diet") or "any"
        wish = campus.diet_from_text((tracker.latest_message or {}).get("text", ""))  # the model can miss typos
        diet = wish if wish != "any" else diet
        day = campus.day_in((tracker.latest_message or {}).get("text", "")) or campus.resolve_day(asked)
        if day is None:
            dispatcher.utter_message(text="I can show the menu for today, tomorrow, a weekday or a date such as 13 January.")
            return []
        dishes = campus.menu(day, diet)
        if not dishes:
            dispatcher.utter_message(text=f"There is no menu for {day:%A %d %B}. The cafeteria serves Monday to Friday.")
            return []
        lines = [f"- {d['dish']} ({d['diet']}), {d['price_eur']:.2f} EUR" for d in dishes]
        dispatcher.utter_message(text=f"Menu for {day:%A %d %B}:\n" + "\n".join(lines))
        return []
