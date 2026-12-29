"""Public policy pages for the invented university. Keys become file names."""

UNIVERSITY = "Nordhafen University"
BASE_URL = "https://nordhafen.example"

PAGES = {
    "library_opening_hours": ("Library opening hours", """
The library is in room B-001 of the Baltic Building.
Opening hours: Monday to Friday 08:00 to 22:00, Saturday 10:00 to 18:00, closed on Sunday.
During exam periods the library stays open until 24:00 from Monday to Friday.
The information desk is staffed Monday to Friday 10:00 to 16:00."""),
    "library_borrowing": ("Borrowing and returning books", """
Books are lent for 28 days. A loan can be renewed twice unless another person has reserved the book.
The late fee is 0.50 EUR per book for each day after the due date, up to 20 EUR per book.
If unpaid fees are above 10 EUR, borrowing and renewal are blocked until they are paid.
Return books at the desk or in the return box outside room B-001.
Reference books marked with a red label cannot be borrowed."""),
    "exam_periods": ("Exam periods", """
Winter semester 2026/27 exams take place from 8 to 26 February 2027.
Summer semester 2027 exams take place from 26 July to 13 August 2027.
The date and room of each exam are shown in your exam registration."""),
    "exam_registration": ("Registering for and withdrawing from exams", """
Register for winter semester exams between 4 and 15 January 2027.
Without registration you cannot sit an exam, even if you attended the course.
You may withdraw without giving a reason up to 7 days before the exam date.
The Exam Office is in room A-110."""),
    "exam_resits": ("Resitting a failed exam", """
A failed exam may be repeated twice, so there are three attempts in total.
Exception: after three failed attempts, a student may apply to the examination committee for one
additional attempt. The application must arrive within four weeks of the third result.
This exception does not apply to the final thesis, which may be repeated only once.
A passed exam cannot be repeated to improve the grade."""),
    "exam_illness": ("Missing an exam because of illness", """
If you are ill on an exam day, send a medical certificate to the Exam Office within 3 days.
The missed exam then does not count as an attempt.
Without a certificate, a missed registered exam is graded 5.0.
If you start an exam, you cannot later withdraw for an illness you already knew about."""),
    "grading": ("Grading scale and results", """
Grades run from 1.0 (very good) to 5.0 (fail). The lowest passing grade is 4.0.
Results are published within six weeks of the exam date."""),
    "grade_appeals": ("Appealing a grade", """
You may look at your marked exam during the review appointment announced by the department.
A written appeal must reach the examination committee within four weeks of the result being published.
The appeal must say which part of the marking you dispute and why."""),
    "thesis": ("Final thesis", """
Bachelor students may register a thesis after earning 150 credits.
The writing time is 12 weeks for a bachelor thesis and 6 months for a master thesis.
One extension of up to 4 weeks is possible if requested before the deadline with a reason."""),
    "academic_integrity": ("Academic integrity", """
All submitted work must be your own. Sources, including text produced by AI tools, must be declared.
A proven case of cheating gives a grade of 5.0 for that exam.
Repeated or serious cases can lead to removal from the university."""),
    "semester_dates": ("Semester dates", """
Winter semester 2026/27: lectures from 12 October 2026 to 5 February 2027.
Summer semester 2027: lectures from 12 April to 23 July 2027.
There are no lectures from 21 December 2026 to 1 January 2027."""),
    "re_registration": ("Re-registration for the next semester", """
Re-register for the summer semester 2027 by 15 February 2027.
A late re-registration costs an extra 25 EUR.
Students who do not re-register by 15 March 2027 are removed from the register."""),
    "leave_of_absence": ("Taking a semester of leave", """
You can apply for a leave semester for illness, parenthood, caring duties or an internship abroad.
Apply at the Student Office, room A-101, before lectures begin.
During a leave semester you cannot take exams for the first time."""),
    "student_card": ("Student ID card", """
Your student card opens the library and is used to pay in the cafeteria.
Report a lost card to the Student Office, room A-101, so that it can be blocked.
A replacement card costs 15 EUR."""),
    "it_account": ("University account and password", """
Your account gives access to email, Wi-Fi and the learning platform.
Reset a forgotten password on the self-service page or at the IT Help Desk, room C-001.
The IT Help Desk is open Monday to Friday 09:00 to 17:00.
IT staff never ask for your password."""),
    "wifi": ("Campus Wi-Fi", """
Connect to the network named NH-Campus and sign in with your university account.
Guests can use NH-Guest, which is limited to web browsing.
If the connection fails after a password change, forget the network and connect again."""),
    "printing": ("Printing and copying", """
Printers are in the library and in room C-002.
A black and white page costs 0.05 EUR and a colour page 0.15 EUR, paid with the student card."""),
    "repairs": ("Reporting broken equipment", """
Report broken furniture, projectors, lights, doors or computers to the facility team.
Give the room number, the item and what is wrong. You receive a ticket number.
For an immediate danger, such as exposed wires, water near electricity or a blocked fire exit,
do not wait for a ticket: call campus security on extension 1100."""),
    "lost_property": ("Lost and found", """
Lost items are collected at the reception in room A-001.
Unclaimed items are kept for three months.
Student cards and ID documents are passed to the Student Office."""),
    "disadvantage_compensation": ("Support for disabled and chronically ill students", """
Students with a disability or long-term illness can apply for changes to exam conditions,
such as extra time or a separate room.
Apply to the examination committee with supporting evidence at least 4 weeks before the exam."""),
    "international_office": ("International Office", """
The International Office in room A-011 helps with exchange programmes and questions about studying abroad.
Open consultation: Tuesday and Thursday 10:00 to 12:00.
Applications for exchange places for the winter semester close on 1 March."""),
    "counselling": ("Student counselling", """
The counselling service offers free and confidential talks about study stress and personal problems.
It is in room A-012. Book by email or visit on Wednesday between 13:00 and 15:00.
In an emergency, call the emergency number 112."""),
    "cafeteria": ("Cafeteria", """
The cafeteria is in room A-201 and serves lunch Monday to Friday from 11:30 to 14:30.
The menu repeats every four weeks and always includes a vegetarian and a vegan dish.
Ask the staff about allergens before ordering."""),
}
