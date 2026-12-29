import unittest

from base import ROOT  # noqa: F401  (sets the import path)

from unibot.smalltalk import reply


class SmallTalkTest(unittest.TestCase):
    def test_hello_and_how_are_you(self):
        self.assertEqual(reply("hello and how are you"), "Hello! I'm doing well, thank you for asking. What can I help you with?")
        self.assertIn("doing well", reply("How are you?"))
        self.assertIn("doing well", reply("hey, how's it going"))
        self.assertIn("doing well", reply("hey how r u"))

    def test_plain_greetings_thanks_goodbye(self):
        self.assertEqual(reply("hi"), "Hello! What can I help you with?")
        self.assertEqual(reply("Good morning"), "Hello! What can I help you with?")
        self.assertIn("welcome", reply("thanks a lot"))
        self.assertIn("welcome", reply("tahnk you"))
        self.assertIn("Goodbye", reply("goodbey"))
        self.assertIn("Goodbye", reply("ok bye"))
        self.assertIn("UniBot", reply("who are you?"))

    def test_typos_still_greet_and_nonsense_does_not(self):
        self.assertEqual(reply("good mroning"), "Hello! What can I help you with?")
        self.assertEqual(reply("helo"), "Hello! What can I help you with?")
        for nonsense in ("lkjhg", "?", "asdf qwer zxcv", "\U0001f44d", "blah blah"):
            self.assertIn("not sure what you mean", reply(nonsense))

    def test_no_greeting_text_gives_the_default(self):
        self.assertEqual(reply(""), "Hi! What can I help you with?")
        self.assertEqual(reply(None), "Hi! What can I help you with?")

    def test_a_question_that_only_contains_hi_inside_a_word_is_not_a_greeting(self):
        self.assertIn("not sure what you mean", reply("this"))


class ShortThanksTest(unittest.TestCase):
    def test_ty(self):
        self.assertIn("welcome", reply("ty"))


if __name__ == "__main__":
    unittest.main()
