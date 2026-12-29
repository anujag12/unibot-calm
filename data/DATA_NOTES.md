# Data notes (for writing tests)

All data is invented. Rebuild it with `python scripts/build_data.py`; check it with `python scripts/check_data.py`.
The demo's "today" is **Monday 11 January 2027**, which is week 1 of the four-week menu.

## Hard cases
| Case | Detail |
| --- | --- |
| Same surname | Prof. Anna Weber (Computer Science, Thursday 10:00) and Prof. Thomas Weber (Business, Wednesday 09:00) |
| Similar surnames | Prof. Julia Schmidt and Prof. Peter Schmitt |
| No office hours | Prof. Hannah Lorenz (on sabbatical) |
| Cancelled next week | Julia Schmidt (19 and 21 Jan), Markus Wagner (20 and 21 Jan), Anna Weber (21 Jan) |
| Cancelled the week after | Nadia Rahman (25, 26 Jan), Sofia Becker (27, 29 Jan) |
| Similar room numbers | A-101 is the Student Office, B-101 is a group study room |
| Rule with an exception | Three exam attempts, a fourth on application, never for the thesis |
| Overdue loans | Several students; fines are not stored and must be calculated |

## Left out on purpose (the assistant should say it does not know)
Semester fee amount, parking, student housing, scholarships, childcare.

## Tables
`places`, `professors`, `office_hours` (weekday 0 = Monday), `cancellations`, `menu`, `students`,
`courses`, `classes` (weekly lecture and seminar of each course), `enrolments`, `exam_registrations`, `loans`, `tickets` (starts empty).

## Size (enlarged)
About 95 professors (5 departments), 220 places including offices, 48 courses, 150 students, ~480 exam
registrations, ~300 loans and about 40 cancelled office hours. The first 25 professors and the hard cases above are
fixed by hand; the rest are generated with fixed seeds. Another shared surname: Clara Klein (Computer Science)
and Max Klein (Mathematics). Exam dates and rooms are generated, with no room used twice on one day.
