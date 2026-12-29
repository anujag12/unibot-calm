import unittest

from unibot import compound


class CompoundTest(unittest.TestCase):
    def test_two_questions_are_split(self):
        self.assertEqual(compound.split("where is the library and when is it open"),
                         ["where is the library", "when is it open"])
        self.assertEqual(compound.split("tell me where the library is and its hours"),
                         ["tell me where the library is", "what are the opening hours of the library"])
        self.assertEqual(compound.split("what is for lunch today? and where is the cafeteria"),
                         ["what is for lunch today", "where is the cafeteria"])

    def test_single_questions_and_names_are_not_split(self):
        for text in ("office hours of Anna and Thomas Weber", "what is for lunch", "where is the library",
                     "books and journals", "can I renew and extend my loan", "report a broken chair and projector"):
            self.assertIsNone(compound.split(text), text)


if __name__ == "__main__":
    unittest.main()
