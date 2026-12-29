import unittest
from datetime import date

from base import DataTest, Tracker, run

from actions.campus import ActionMenu, ActionOfficeHours
from unibot import campus
from unibot.sources import web_links


class CampusTest(DataTest):
    def test_shared_surname_asks_which_one(self):
        text, slots = run(ActionOfficeHours(), Tracker(professor_name="Professor Weber"))
        self.assertIn("Anna Weber", text)
        self.assertIn("Thomas Weber", text)
        self.assertEqual(slots["professor_status"], "unresolved")
        self.assertEqual(len(campus.find_professors("Dr. Anna Weber")), 1)

    def test_similar_surnames_stay_apart(self):
        self.assertEqual([p["last_name"] for p in campus.find_professors("Schmidt")], ["Schmidt"])
        self.assertEqual([p["last_name"] for p in campus.find_professors("Schmitt")], ["Schmitt"])
        self.assertEqual(campus.find_professors("Einstein"), [])
        self.assertEqual(campus.find_professors(""), [])

    def test_names_inside_ordinary_wording(self):
        last_names = lambda text: [p["last_name"] for p in campus.find_professors(text)]
        self.assertEqual(last_names("Professor Weber's"), ["Weber", "Weber"])
        self.assertEqual(last_names("Weber from Business"), ["Weber", "Weber"])
        self.assertEqual(last_names("Schmidt's office"), ["Schmidt"])
        self.assertEqual(last_names("Professor Einstein"), [])

    def test_sabbatical_has_no_hours(self):
        text, _ = run(ActionOfficeHours(), Tracker(professor_name="Lorenz"))
        self.assertIn("no office hours", text)

    def test_next_week_shows_cancellation(self):
        text, _ = run(ActionOfficeHours(), Tracker(professor_name="Anna Weber", week="next"))
        self.assertIn("21 January", text)
        self.assertIn("cancelled: conference", text)
        this_week, _ = run(ActionOfficeHours(), Tracker(professor_name="Anna Weber"))
        self.assertIn("14 January", this_week)
        self.assertNotIn("cancelled", this_week)

    def test_menu_diet_weekend_and_rotation(self):
        day = campus.resolve_day("today")
        self.assertEqual(day, date(2027, 1, 11))
        self.assertEqual(len(campus.menu(day)), 3)
        self.assertEqual([d["diet"] for d in campus.menu(day, "vegan")], ["vegan"])
        self.assertEqual({d["diet"] for d in campus.menu(day, "vegetarian")}, {"vegan", "vegetarian"})
        self.assertEqual(campus.menu(campus.resolve_day("saturday")), [])
        self.assertEqual([d["dish"] for d in campus.menu(day)], [d["dish"] for d in campus.menu(date(2027, 2, 8))])
        self.assertIn("can show the menu", run(ActionMenu(), Tracker(menu_day="someday"))[0])

    def test_rooms(self):
        self.assertEqual(campus.room_code("a-101"), "A-101")
        self.assertEqual(campus.room_code("Library"), "B-001")
        self.assertEqual(campus.room_code("the library"), "B-001")
        self.assertIsNone(campus.room_code("Seminar Room"))
        self.assertIsNone(campus.room_code("Z-999"))

    def test_other_words_for_the_same_place(self):
        code = lambda q: [r["code"] for r in campus.find_places(q)]
        self.assertEqual(code("gym"), ["S-002"])
        self.assertEqual(code("the canteen"), ["A-201"])
        self.assertEqual(code("computer help"), ["C-001"])
        self.assertEqual(code("Prof. Fischer's office"), ["C-405"])
        self.assertEqual(len(code("Weber's office")), 2)
        self.assertEqual(code("nonsense place"), [])

    def test_small_typing_mistakes(self):
        code = lambda q: [r["code"] for r in campus.find_places(q)]
        self.assertEqual(code("lirbary"), ["B-001", "B-010", "B-011"][:len(code("lirbary"))] or ["B-001"])
        self.assertIn("B-001", code("lirbary"))
        self.assertEqual(code("sprots hall"), ["S-001"])
        self.assertIn("B-001", code("whree library"))
        self.assertEqual(code("b 201"), ["B-201"])
        self.assertEqual(code("b201"), ["B-201"])
        self.assertEqual(code("computer problems"), ["C-001"])
        last = lambda q: sorted({p["last_name"] for p in campus.find_professors(q)})
        self.assertEqual(last("Loernz"), ["Lorenz"])
        self.assertEqual(last("Professor Hawking"), [])
        self.assertEqual(last("Schmitt"), ["Schmitt"])  # exact match is never replaced by a near one
        self.assertEqual(last("Dr. Nobody"), [])

    def test_spelling_second_chance(self):
        from unibot import spell
        self.assertEqual(spell.correct("lnuch today?"), "lunch today?")
        self.assertEqual(spell.correct("the wniter exams"), "the winter exams")
        self.assertEqual(spell.correct("what is for lunch"), "what is for lunch")  # already fine
        self.assertEqual(spell.correct("where is the library"), "where is the library")
        self.assertEqual(spell.correct("ok"), "ok")
        self.assertEqual(spell.correct("it helpedsk room"), "it helpdesk room")
        self.assertEqual(spell.correct("what if I rteurn it ltae"), "what if I return it late")
        self.assertEqual(spell.correct("moin"), "moin")
        self.assertEqual(spell.correct("can I exetnd my loan"), "can I extend my loan")
        self.assertEqual(spell.correct("actually no, froget it"), "actually no, forget it")
        for right in "tutors drips flickers flicker overheats rattles stapler heaters somebody".split():
            self.assertEqual(spell.correct(right), right)  # correct words are never turned into other words
        self.assertEqual(spell.correct("can I extend my thesis deadline"), "can I extend my thesis deadline")

    def test_names_are_never_respelled(self):
        from unibot import spell
        from unibot.db import connect
        with connect() as db:
            for table in ("professors", "students"):
                for row in db.execute(f"SELECT first_name, last_name FROM {table}"):
                    for name in row:
                        self.assertEqual(spell.correct(name), name)
        self.assertEqual(campus.resolve_day("wed").weekday(), 2)
        self.assertEqual(campus.resolve_day("Thurs").weekday(), 3)
        self.assertEqual(campus.resolve_day("wensday").weekday(), 2)
        self.assertEqual(campus.resolve_day("day after tomorrow").day, 13)
        self.assertEqual(campus.resolve_day("the weekend").weekday(), 5)
        self.assertIsNone(campus.resolve_day("someday"))
        self.assertEqual([r["code"] for r in campus.find_places("A2-11")], ["A-211"])

    def test_diet_words_with_typos(self):
        self.assertEqual(campus.diet_from_text("vegige optinos on wed"), "vegetarian")
        self.assertEqual(campus.diet_from_text("any vegan food tomorrow?"), "vegan")
        self.assertEqual(campus.diet_from_text("I am vegetarian and vegan friendly"), "vegan")
        self.assertEqual(campus.diet_from_text("what is for lunch"), "any")
        self.assertEqual(campus.diet_from_text("is there a vegetables soup"), "any")

    def test_search_paths_become_web_addresses(self):
        text = web_links("[1] ../data/docs/library_borrowing.txt\n[2] ../data/docs/wifi.txt")
        self.assertIn("[1] https://nordhafen.example/library-borrowing", text)
        self.assertIn("[2] https://nordhafen.example/wifi", text)


if __name__ == "__main__":
    unittest.main()
