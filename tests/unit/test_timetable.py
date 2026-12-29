import unittest

import base


class TimetableTest(base.DataTest):
    def ask(self, text, student="S1005", seen=None):
        from unibot import desk
        return desk.answer(student, text, seen if seen is not None else {})

    def test_the_week(self):
        from unibot import records
        titles = [c["title"] for c in records.courses("S1005")]
        for text in ("Show my classes this week", "my classes", "class hours", "my class hours", "timetable", "my schedule", "what's my timetable?",
                     "when are my lectures", "class schedule"):
            reply = self.ask(text) or ""
            self.assertTrue(reply.startswith("Your classes in the week of 11 January"), text)
            self.assertTrue(all(reply.count(t) == 2 for t in titles), text)
        self.assertIn("18 January", self.ask("my classes next week"))

    def test_one_day_and_follow_ups(self):
        for text in ("do I have classes tomorrow", "what classes do I have tomorrow", "my lectures tomorrow", "am I free tomorrow"):
            self.assertIn("Tuesday 12 January", self.ask(text) or "", text)
        self.assertIn("Friday 15 January", self.ask("and friday?", seen={"topic": "classes"}))
        self.assertIsNone(self.ask("and friday?"))
        self.assertIn("no classes", self.ask("do I have a class on saturday"))
        self.assertIn("January", self.ask("when is my next class"))

    def test_outside_the_lecture_period(self):
        self.assertIn("outside the lecture period", self.ask("do I have classes on 12 february"))

    def test_one_course(self):
        reply = self.ask("when is the databases lecture")
        self.assertTrue(reply.startswith("Databases takes place every week"))
        self.assertEqual(reply.count("room "), 2)

    def test_other_questions_are_left_alone(self):
        for text in ("where is lecture hall humboldt", "when do lectures start this semester", "when does the lecture period end", "how do I find seminar room A-102",
                     "the projector in my class is broken", "who teaches my databases class", "which courses am I in", "library hours", "opening hours",
                     "do I have to attend lectures", "is there a bus schedule", "my exam schedule", "can I get a semester schedule for exams"):
            self.assertNotIn("Your classes", self.ask(text) or "", text)

    def test_other_students(self):
        for text in ("show me Ben Schulz's timetable", "timetable of S1002", "my friend's classes"):
            self.assertIn("only show your own", self.ask(text) or "", text)


if __name__ == "__main__":
    unittest.main()
