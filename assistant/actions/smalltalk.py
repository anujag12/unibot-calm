from rasa_sdk import Action

from unibot.smalltalk import reply


class ActionSmallTalk(Action):
    def name(self) -> str:
        return "action_small_talk"

    def run(self, dispatcher, tracker, domain):
        dispatcher.utter_message(text=reply((tracker.latest_message or {}).get("text", "")))
        return []
