import unittest

import base


class VisitsTest(base.DataTest):
    def test_asking_to_meet_a_professor_becomes_an_office_hours_question(self):
        from unibot.visits import office_hours_question as ask
        self.assertEqual(ask("can i see lena fischer sometime this week"), "office hours of Professor Lena Fischer this week")
        self.assertEqual(ask("could I talk to Prof Rahman next week?"), "office hours of Professor Nadia Rahman next week")
        self.assertEqual(ask("can I meet Weber"), "office hours of Professor Weber this week")

    def test_other_questions_are_left_alone(self):
        from unibot.visits import office_hours_question as ask
        for text in ("can I see Lena Fischer's exams", "can I see the loans of Fischer", "where can I find Lena Fischer",
                     "can I see my grades", "can I meet Prof Hawking", "Lena Fischer", ""):
            self.assertIsNone(ask(text), text)


class WhichProfessorTest(unittest.TestCase):
    def test_office_hours_without_a_name(self):
        from unibot.visits import names_nobody
        for text in ("Show me a professor's office hours", "office hours", "Office hours?", "show me office hours please", "office hours of my professor",
                     "professor schedule", "show me a professor's schedule"):
            self.assertEqual(names_nobody(text), "", text)
        self.assertEqual(names_nobody("office hours next week"), "next week")
        for text in ("office hours Weber", "when are Prof. Schmidt's office hours next week?", "library hours", "what are office hours"):
            self.assertIsNone(names_nobody(text), text)

    def test_a_professors_schedule_means_office_hours(self):
        from unibot.rephrase import rephrase
        self.assertEqual(rephrase("show me Prof Rahman's schedule", {}), "show me Prof Rahman's office hours")

    def test_next_week_as_a_follow_up(self):
        from unibot.rephrase import rephrase
        self.assertEqual(rephrase("and next week", {"professor": "Anna Weber"}), "office hours of Professor Anna Weber next week")
        self.assertEqual(rephrase("and next week", {}), "and next week")

    def test_a_name_as_the_answer(self):
        from unibot.visits import only_a_name
        self.assertEqual(only_a_name("Anna Weber"), "office hours of Professor Anna Weber this week")
        self.assertEqual(only_a_name("prof rahman", "next week"), "office hours of Professor Rahman next week")
        self.assertEqual(only_a_name("Weber next week"), "office hours of Professor Weber next week")
        for text in ("weber's email", "my exams", "where is the library", "lunch today", "never mind"):
            self.assertIsNone(only_a_name(text), text)


if __name__ == "__main__":
    unittest.main()
