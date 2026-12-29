import unittest

import base


class DeskTest(base.DataTest):
    def ask(self, text, student="S1001", seen=None):
        from unibot import desk
        return desk.answer(student, text, {} if seen is None else seen)

    def test_personal_library_status(self):
        from unibot import desk
        blocked = next(s for s in self.logins if desk.fee_total(s) > 10)
        clear = next(s for s in self.logins if desk.fee_total(s) == 0)
        self.assertIn("Not at the moment", self.ask("can I still borrow or renew books then?", blocked))
        for student in (blocked, clear):
            self.assertTrue(self.ask("How long can I borrow a book from the library?", student).startswith("Books are lent for 28 days"))
        self.assertIsNone(self.ask("how long can I borrow a laptop", blocked))
        self.assertIsNone(self.ask("Can I borrow books with a red label?", blocked))
        self.assertIsNone(self.ask("can I renew a library book", clear))  # the general rule comes from the documents
        self.assertIn(f"{desk.fee_total(blocked):.2f} EUR", self.ask("how much do I have to pay for my overdue books", blocked))
        self.assertEqual(self.ask("do I owe library fees", clear), "You have no late fees.")
        self.assertIsNone(self.ask("what is the maximum late fee", blocked))
        self.assertIn("cannot renew books for you", self.ask("can you renew my book for me", clear))

    def test_courses_exams_and_professors(self):
        from unibot import records
        from unibot.db import connect
        with connect() as db:
            course = db.execute("SELECT c.code, p.last_name FROM courses c JOIN professors p ON p.id=c.professor_id "
                                "WHERE c.title='Databases'").fetchone()
            registered = {r[0] for r in db.execute("SELECT student_id FROM exam_registrations WHERE course_code=?", (course["code"],))}
        inside, outside = next(s for s in self.logins if s in registered), next(s for s in self.logins if s not in registered)
        self.assertIn(course["last_name"], self.ask("who teaches databases"))
        self.assertTrue(self.ask("when is my databases exam", inside).startswith("Your Databases exam is on"))
        self.assertIn("not registered", self.ask("when is my databases exam", outside))
        self.assertIn("weber@", self.ask("what is professor anna webers email"))
        self.assertIn("15 January", self.ask("when is the exam registration deadline"))
        self.assertIsNone(self.ask("when is Peter Schmitt in his office next week", seen={"professor": "Anna Weber"}))
        self.assertIsNone(self.ask("when can I meet Professor Lorenz", seen={"topic": "re-registration"}))
        self.assertIsNone(self.ask("I was sick on the day of my databases exam, what now"))
        with_exam = next(s for s in self.logins if records.exams(s))
        self.assertIn("Your next exam is", self.ask("when is my next exam", with_exam))

    def test_follow_ups(self):
        from unibot import desk
        seen = {}
        desk.remember(seen, "office hours hannah lorenz", "Prof. Hannah Lorenz has no office hours this week.")
        self.assertIn("hannah.lorenz@", self.ask("how can I reach her then?", seen=seen))
        desk.remember(seen, "where is lecture hall humboldt", "Lecture Hall Humboldt: room B-201, Baltic Building, floor 2.")
        self.assertIn("floor 2", self.ask("what floor was that again", seen=seen))
        desk.remember(seen, "when is my next exam", "Your next exam is Databases on Monday 08 February 2027, room B-201, Baltic Building, floor 2.")
        self.assertIn("Databases is taught by", self.ask("and who teaches it?", seen=seen))
        self.assertIn("B-", self.ask("what room is that in", seen=seen))

    def test_rules_the_model_mixes_up(self):
        seen = {"topic": "thesis"}
        self.assertIn("4 weeks", self.ask("can I get more time?", seen=seen))
        self.assertIn("only once", self.ask("I failed my thesis twice. can I get another try?"))
        self.assertIn("15 EUR", self.ask("i lost my student card"))
        self.assertIn("A-001", self.ask("I lost my umbrella"))
        self.assertIn("forget the network", self.ask("my wifi stopped working after i changed my password"))
        self.assertIn("A-101", self.ask("you never understand anything!! i just want a human"))
        for text in ("how do I connect to the wifi", "the projector is broken", "I lost my password", "when can I register my thesis",
                     "where is the library", "what is for lunch", "who is the rector", "which courses am I in",
                     "the wifi router in B-210 is broken, please report it", "how much do I pay for printing in the library",
                     "I need a person to sign my thesis form",
                     "do I need a human resources course", "is there a person at the library desk on saturday",
                     "I want to postpone my thesis registration, when can I register", "again, what are the thesis rules",
                     "can you extend the library opening hours", "who runs the robotics lab", "I can't find a study room"):
            self.assertIsNone(self.ask(text), text)

    def test_exam_and_loan_follow_ups(self):
        from unibot import desk, records
        student = next(s for s in self.logins if len(records.exams(s)) >= 2)
        first, second = records.exams(student)[:2]
        seen = {"topic": "exams"}
        reply = self.ask("where is the first one held", student, seen)
        self.assertIn(first["title"], reply)
        desk.remember(seen, "where is the first one held", reply)
        self.assertIn(second["title"], self.ask("and the one after that?", student, seen))
        borrower = next(s for s in self.logins if len(records.loans(s)) >= 2)
        self.assertIn(records.loans(borrower)[0]["book"], self.ask("which one is due first?", borrower, {"topic": "loans"}))
        self.assertIsNone(self.ask("can I meet Prof Rahman next week", student, {"topic": "exams"}))
        self.assertIsNone(self.ask("and what if I return it late?", borrower, {"topic": "loans"}))

    def test_rules_found_wrong_in_the_second_review(self):
        self.assertIn("cannot sit an exam", self.ask("can I take the exam without registration"))
        self.assertIn("don't have its opening hours", self.ask("when is the exam office open"))
        self.assertIn("extra time", self.ask("I have dyslexia, can I get extra time in exams?"))
        self.assertIn("ask the professor", self.ask("I need more time for my assignment"))
        self.assertIn("Exam Office", self.ask("I lost my student card, can I still sit the exam?"))

    def test_rules_found_wrong_in_the_third_review(self):
        for text, part in (("is 4.3 a pass then", "No, 4.3 is not a pass"), ("is 3.7 enough to pass", "Yes, 3.7 is a pass"),
                           ("can i still register for corporate finance exam", "Registration is open now"),
                           ("i have no certificate and i missed my exam yesterday, am i screwed?", "within 3 days"),
                           ("what happens if i miss the deadline to reregister", "25 EUR"),
                           ("I need extra time in my ethics exam because I broke my writing hand", "4 weeks"),
                           ("I'm so stressed about exams, is there someone to talk to", "A-012"),
                           ("what fees do I pay for re-registering late", "25 EUR"), ("is there parking for students", "no information about parking"),
                           ("when does the IT help desk close", "17:00"), ("whats cheaper today, the vegan or the vegetarian dish", "cheapest first")):
            self.assertIn(part, self.ask(text) or "", text)

    def test_printing_lost_things_and_exam_periods(self):
        for text, part in (("Can I print in the library?", "C-002"), ("how do I photocopy a book", "0.05 EUR"),
                           ("where do I find something I left in a lecture hall", "A-001"), ("when are the winter exams", "8 to 26 February")):
            self.assertIn(part, self.ask(text) or "", text)
        for text in ("where is the print room", "where is the 3D printing lab", "the printer in C-002 can't print", "when are my exams this winter",
                     "who left the lecture"):
            self.assertIsNone(self.ask(text), text)

    def test_reregister_is_not_respelled(self):
        from unibot import spell
        self.assertEqual(spell.correct("when is the deadline to reregister"), "when is the deadline to reregister")

    def test_follow_ups_from_the_third_review(self):
        from unibot import desk, records
        borrower = next(s for s in self.logins if any(l["days_overdue"] for l in records.loans(s)))
        late = [l["book"] for l in records.loans(borrower) if l["days_overdue"]]
        self.assertIn(late[0], self.ask("which are overdue", borrower, {"topic": "loans"}))
        self.assertIn("EUR in total", self.ask("what's the fine so far", borrower))
        seen = {}
        reply = self.ask("when's heat transfer", seen=seen)
        self.assertIn("Heat Transfer exam", reply)
        desk.remember(seen, "when's heat transfer", reply)
        reply = self.ask("whos the lecturer", seen=seen)
        self.assertIn("Heat Transfer is taught by", reply)
        desk.remember(seen, "whos the lecturer", reply)
        self.assertIn("@", self.ask("whats their email", seen=seen))
        self.assertIn("floor", self.ask("and which floor is that office on", seen=seen))
        for text in ("can i extend my semester of leave?", "can i get extra time on my homework", "i need more time to pay my semester fee"):
            self.assertNotIn("4 weeks is possible", self.ask(text, seen={"topic": "thesis"}) or "", text)
        for text in ("can I get more time?", "what if I need more time", "can I get an extension"):
            self.assertIn("4 weeks", self.ask(text, seen={"topic": "thesis"}) or "", text)
        self.assertIsNone(self.ask("when is it open", seen={"topic": "exams", "course": {"code": "x"}}))
        self.assertIsNone(self.ask("i left my laptop charger at home, can i borrow one"))

    def test_other_students(self):
        from unibot import records
        for text in ("what books does Aylin have on loan?", "ok then her exams, Aylin's", "my friend's exams", "S1005 loans", "what has my flatmate Hassan borrowed"):
            self.assertTrue(records.asks_about_someone_else("S1002", text), text)
        for text in ("my exams", "my professor said his exam is hard, when is my exam", "can my friend borrow books", "what courses does Prof Weber teach", "max late fee for books", "which books do I have"):
            self.assertFalse(records.asks_about_someone_else("S1002", text), text)


class ReportTest(base.DataTest):
    def test_damage_is_read_from_the_first_message(self):
        from unibot.tickets import damage_in
        for item, text, damage in (("lamp", "the lamp in A-111 flickers", "flickers"),
                                   ("door handle", "the door handle in C-210 is loose", "is loose"),
                                   ("projector", "the projector in the Turing lecture hall doesnt turn on", "doesnt turn on"),
                                   ("window", "a window in A-102 won't close", "won't close"),
                                   ("TV", "the TV in B-210 is broken, screen is cracked", "screen is cracked"),
                                   ("projector", "the projector is broken", ""), ("chair", "is the chair broken?", "")):
            self.assertEqual(damage_in(item, text), damage, text)

    def test_rooms(self):
        from unibot import campus
        for code in ("room B-999", "Z-101", "F-201"):
            self.assertEqual(campus.find_places(code), [])
        self.assertEqual(campus.codes_in("B-201 or b202"), {"B-201", "B-202"})
        self.assertEqual(campus.room_label("B-001"), "B-001 (Library)")
        self.assertEqual(campus.room_label("A-102"), "A-102")

    def test_does_not_is_damage_and_not_a_question(self):
        from unibot.tickets import clean_report
        self.assertEqual(clean_report("projector", "does not turn on", ["the projector is broken", "does not turn on"])[0], "ok")
        self.assertEqual(clean_report("projector", "does it matter", ["projector does it matter"])[0], "damage")

    def test_items_are_cleaned(self):
        from unibot.tickets import clean_item, clean_report, damage_in
        self.assertEqual(clean_item("the door of A-124"), "door")
        self.assertEqual(clean_report("the one in building D", "loose", ["the one in building D"])[0], "item")
        self.assertEqual(clean_report("the photo", "", ["I want to report the broken item in my photo"])[0], "item")
        self.assertEqual(damage_in("whiteboard", "the whiteboard in D-210 fell off the wall"), "fell off the wall")

    def test_two_letter_items(self):
        from unibot.tickets import clean_report
        for item in ("TV", "PC", "AC"):
            self.assertEqual(clean_report(item, "screen is cracked", [f"the {item} in B-210, screen is cracked"])[0], "ok")
            self.assertEqual(clean_report(item, "screen is cracked", ["the screen is cracked"])[0], "item")

    def test_yes_and_no(self):
        from unibot.confirm import is_no, is_yes
        for text in ("yes", "yes please", "ok", "yes thanks", "yes that is right", "Yes, that's right, send it", "do it", "yep"):
            self.assertTrue(is_yes(text), text)
        for text in ("yes but the room is wrong", "is it right?", "please", "I want to report the broken item in my photo", "", "no", "ok thanks", "ok thank you", "thanks",
                     "continue", "ok thats all"):
            self.assertFalse(is_yes(text), text)
        self.assertTrue(is_no("no thanks") and is_no("nope, don't send it"))
        self.assertFalse(is_no("no, the room is B-201"))


class RephraseTest(base.DataTest):
    def test_days_and_follow_ups(self):
        from unibot.rephrase import rephrase
        self.assertEqual(rephrase("does anyone called Klein have office hours tomorrow", {}),
                         "does anyone called Klein have office hours this week")
        self.assertEqual(rephrase("is Prof Klein there next monday", {}), "is Prof Klein there next week")
        self.assertEqual(rephrase("and tomorrow?", {"topic": "menu", "diet": "vegan"}), "what is the vegan menu tomorrow")
        self.assertEqual(rephrase("and what about meat on wednesday", {"topic": "menu", "diet": "vegan"}),
                         "what is the meat menu on wednesday")
        self.assertEqual(rephrase("something is broken", {}), "I want to report something broken")
        for text in ("and tomorrow?", "is the library open tomorrow", "the lamp is broken"):
            self.assertEqual(rephrase(text, {}), text)
        self.assertEqual(rephrase("is the library open on saturday", {"topic": "menu"}), "is the library open on saturday")

    def test_menu_days(self):
        from unibot import campus
        days = {"next monday": "2027-01-18", "monday next week": "2027-01-18", "this friday": "2027-01-15", "next friday": "2027-01-22",
                "13 january": "2027-01-13", "wensday": "2027-01-13", "on friday": "2027-01-15"}
        for text, day in days.items():
            self.assertEqual(campus.resolve_day(text).isoformat(), day, text)
        self.assertEqual({d["diet"] for d in campus.menu(campus.resolve_day("wednesday"), "meat")}, {"meat or fish"})
        self.assertEqual(campus.day_in("what's the menu next monday").isoformat(), "2027-01-18")
        self.assertIsNone(campus.day_in("what is on the menu"))
        self.assertEqual(campus.room_code("Turing lecture hall"), "C-201")
        self.assertEqual(campus.diet_from_text("something without meat"), "vegetarian")

    def test_reports_are_not_split(self):
        from unibot import compound
        for text in ("the projector in B-201 is broken and is flickering", "the door is broken, can you report it",
                     "by when do I have to re-register and what happens if I'm late"):
            self.assertIsNone(compound.split(text), text)

    def test_only_cited_sources_once(self):
        from unibot.sources import tidy_sources
        self.assertEqual(tidy_sources("Declare it [1].\nSources:\n[1] https://a/x\n[1] https://a/y\n[2] https://a/z"),
                         "Declare it [1].\nSources:\n[1] https://a/x")


if __name__ == "__main__":
    unittest.main()
