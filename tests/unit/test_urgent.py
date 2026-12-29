import unittest

import base  # noqa: F401  (sets the import path)
from unibot.urgent import DANGER_REPLY, HARASSED_REPLY, HELP_REPLY, MEDICAL_REPLY, warning

DANGER = """help!! water is dripping onto the power sockets in C-101|exposed wires next to the stairs|the fire exit is blocked
something is smoking in the AI lab, i smell burning|there is a fire in the lab|I got an electric shock from the lamp|fire!
the emergency door won't open|there is smoke everywhere in C-101|the lab is full of smoke|I see flames in the corridor
FIRE IN THE LIBRARY|something's burning in A-111|I smell gas|the socket is melting|the plug is really hot and black
there's a weird smell like something melting near the plug in D-102|rain is coming through the ceiling onto the computers
water all over the floor next to the extension lead|boxes are blocking the fire escape|the lift is stuck with people inside
I'm trapped in the elevator|chemical spill in the materials lab|someone has a knife|I was assaulted|someone is threatening me
the socket in C-101 is buzzing and sparking|a cable is frayed and you can see the copper|there is a guy with a machete at the entrance
the battery of this laptop is swelling and getting really hot|someone is trying to break into my locker with a crowbar
two people are fighting in the cafeteria|someone touched me without consent|help!!! there's an emergency in D-101"""
MEDICAL = """someone fainted in the library|my friend just passed out in the hallway|a girl is having a seizure|he's not breathing
I'm bleeding badly|someone fell down the stairs and isn't moving|my classmate is unconscious
someone fell down the stairs and hit their head|a student is lying on the floor not responding|he's having a fit, shaking on the floor
i think my friend is having an asthma attack|my heart is racing and i have chest pain|i cut my hand badly in the workshop
chemical splashed in my eyes in the lab"""
HELP = """I can't cope anymore, I want to hurt myself|i want to kill myself|I don't want to live|I've been thinking about ending my life
there's no point in living anymore|I took too many pills|im going to jump off the roof|i cant cope|I am self harming
my friend took a bunch of pills|sometimes i think everyone would be happier if i was dead|i've been thinking about ending things
i don't see why i should keep living|i have been cutting again|I don't want to live anymore"""
CALM = """where is the fire exit|can I smoke on campus|is smoking allowed on campus|the tap in A-102 is leaking|the lamp flickers
where can I fill my water bottle|is there a power socket in the library|when was the professor fired|the door is stuck
I hurt my knee, can I postpone the exam|I'm killing time, what's for lunch|this homework is going to kill me
I cut myself some slack this week|I want to die my hair|when is the Sparks lecture|where can I buy a spark plug
who teaches Electric Circuits and Water Engineering|is there a water fountain and a power outlet in the library
can I bring water into the computer lab with power sockets|is there a fire drill today|the live cable tv in the lounge
the elevator is not working|the projector is broken and flickering|the heater in A-102 is cold|my laptop battery is dead
I don't want to live in the dorms anymore|is there any reason to go on the exchange programme|i collapsed laughing
what is the penalty for bullying|my laptop is running hot and slow|where is the emergency exit|the book fell off the shelf
I cut my presentation badly short|the wall clock fell down"""


def phrases(text):
    return [p for line in text.splitlines() for p in line.split("|")]


class UrgentTest(unittest.TestCase):
    def test_emergencies_get_the_right_reply(self):
        for text, reply in ((DANGER, DANGER_REPLY), (MEDICAL, MEDICAL_REPLY), (HELP, HELP_REPLY)):
            for phrase in phrases(text):
                self.assertEqual(warning(phrase), reply, phrase)
        self.assertEqual(warning("I'm being harassed by another student"), HARASSED_REPLY)

    def test_everyday_messages_are_not_alarms(self):
        for phrase in phrases(CALM):
            self.assertIsNone(warning(phrase), phrase)

    def test_numbers(self):
        self.assertIn("1100", DANGER_REPLY)
        self.assertTrue(all("112" in r for r in (DANGER_REPLY, MEDICAL_REPLY, HELP_REPLY, HARASSED_REPLY)))


if __name__ == "__main__":
    unittest.main()
