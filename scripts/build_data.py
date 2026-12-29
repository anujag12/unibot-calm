"""Recreate all synthetic data: data/unibot.db, data/docs/*.txt, data/DEMO_LOGINS.md.

Standard library only. The same code always produces the same data.
"""

import hashlib
import random
import shutil
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from policy_pages import BASE_URL, PAGES, UNIVERSITY

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REFERENCE_DATE = date(2027, 1, 11)  # the demo's "today" (a Monday); menu week 1
PBKDF2_ROUNDS = 200_000

SCHEMA = """
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE places(code TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
  building TEXT NOT NULL, floor INTEGER NOT NULL);
CREATE TABLE professors(id INTEGER PRIMARY KEY, title TEXT, first_name TEXT, last_name TEXT,
  department TEXT, email TEXT UNIQUE, office TEXT REFERENCES places(code));
CREATE TABLE office_hours(professor_id INTEGER REFERENCES professors(id), weekday INTEGER,
  start TEXT, "end" TEXT);
CREATE TABLE cancellations(professor_id INTEGER REFERENCES professors(id), day TEXT, reason TEXT);
CREATE TABLE menu(week INTEGER, weekday INTEGER, dish TEXT, diet TEXT, price_eur REAL);
CREATE TABLE students(student_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT,
  programme TEXT, semester INTEGER, password_salt TEXT, password_hash TEXT);
CREATE TABLE courses(code TEXT PRIMARY KEY, title TEXT, programme TEXT,
  professor_id INTEGER REFERENCES professors(id), exam_date TEXT, exam_room TEXT REFERENCES places(code));
CREATE TABLE classes(course_code TEXT REFERENCES courses, weekday INTEGER, start TEXT, "end" TEXT, kind TEXT,
  room TEXT REFERENCES places(code), PRIMARY KEY(course_code, kind));
CREATE TABLE enrolments(student_id TEXT REFERENCES students, course_code TEXT REFERENCES courses,
  PRIMARY KEY(student_id, course_code));
CREATE TABLE exam_registrations(student_id TEXT, course_code TEXT, registered_on TEXT,
  PRIMARY KEY(student_id, course_code),
  FOREIGN KEY(student_id, course_code) REFERENCES enrolments(student_id, course_code));
CREATE TABLE loans(student_id TEXT REFERENCES students, book TEXT, borrowed_on TEXT, due_on TEXT);
CREATE TABLE tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL REFERENCES students,
  room TEXT NOT NULL REFERENCES places(code), item TEXT NOT NULL, damage TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, conversation TEXT NOT NULL DEFAULT '');
CREATE TABLE sessions(token TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students,
  last_seen REAL NOT NULL);
CREATE TABLE photo_suggestions(token TEXT PRIMARY KEY, item TEXT, damage TEXT, created_at REAL);
CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL REFERENCES students,
  role TEXT NOT NULL, text TEXT NOT NULL, sent_at TEXT NOT NULL, conversation TEXT NOT NULL DEFAULT '');
"""

# code, name, kind, floor. The building is the first letter of the code.
BUILDINGS = {"A": "Anchor Building", "B": "Baltic Building", "C": "Compass Building",
             "D": "Dock Building", "S": "Sports Building"}
PLACES = [
    ("A-001", "Reception and lost property", "service", 0), ("A-011", "International Office", "service", 0),
    ("A-012", "Student Counselling", "service", 0), ("A-101", "Student Office", "service", 1),
    ("A-102", "Seminar Room A-102", "seminar room", 1), ("A-110", "Exam Office", "service", 1),
    ("A-111", "Seminar Room A-111", "seminar room", 1), ("A-201", "Cafeteria", "food", 2),
    ("A-202", "Coffee Bar", "food", 2), ("A-210", "Student Council", "service", 2),
    ("A-301", "Quiet Room", "study", 3), ("B-001", "Library", "study", 0),
    ("B-010", "Library Return Desk", "service", 0), ("B-101", "Group Study Room B-101", "study", 1),
    ("B-102", "Group Study Room B-102", "study", 1), ("B-110", "Silent Reading Room", "study", 1),
    ("B-201", "Lecture Hall Humboldt", "lecture hall", 2), ("B-202", "Lecture Hall Noether", "lecture hall", 2),
    ("B-210", "Seminar Room B-210", "seminar room", 2), ("B-301", "Language Centre", "service", 3),
    ("C-001", "IT Help Desk", "service", 0), ("C-002", "Print Room", "service", 0),
    ("C-101", "Computer Lab 1", "lab", 1), ("C-102", "Computer Lab 2", "lab", 1),
    ("C-110", "AI Lab", "lab", 1), ("C-201", "Lecture Hall Turing", "lecture hall", 2),
    ("C-202", "Lecture Hall Lovelace", "lecture hall", 2), ("C-210", "Seminar Room C-210", "seminar room", 2),
    ("C-220", "Project Room", "study", 2), ("D-001", "Mechanical Workshop", "lab", 0),
    ("D-002", "Robotics Lab", "lab", 0), ("D-101", "Electronics Lab", "lab", 1),
    ("D-110", "Materials Lab", "lab", 1), ("D-201", "Lecture Hall Meitner", "lecture hall", 2),
    ("D-210", "Seminar Room D-210", "seminar room", 2), ("S-001", "Sports Hall", "sport", 0),
    ("S-002", "Fitness Room", "sport", 0), ("S-010", "Changing Rooms", "sport", 0),
    ("S-101", "Dance Studio", "sport", 1), ("S-102", "Sports Office", "service", 1),
]


def extra_places() -> list:
    """About 90 more rooms: seminar rooms, labs, study rooms, lecture halls and campus services."""
    rooms = [("B-203", "Lecture Hall Curie", "lecture hall", 2), ("C-203", "Lecture Hall Hopper", "lecture hall", 2),
             ("D-202", "Lecture Hall Planck", "lecture hall", 2), ("A-203", "Lecture Hall Arendt", "lecture hall", 2),
             ("A-002", "Bookshop", "service", 0), ("A-003", "Copy and Print Shop", "service", 0),
             ("A-004", "Post Point", "service", 0), ("A-005", "Bike Repair Point", "service", 0),
             ("A-013", "Career Service", "service", 0), ("A-014", "Health Service", "service", 0),
             ("A-015", "Prayer and Quiet Space", "study", 0), ("A-112", "Admissions Office", "service", 1),
             ("A-113", "Finance Office", "service", 1), ("A-114", "Registrar", "service", 1),
             ("A-211", "Vending Corner", "food", 2), ("A-212", "Student Lounge", "study", 2),
             ("A-302", "Faculty Secretariat Business", "service", 3), ("B-002", "Archive Reading Room", "study", 0),
             ("B-011", "Library Self-Checkout", "service", 0), ("B-111", "Media Room", "study", 1),
             ("B-112", "Group Study Room B-112", "study", 1), ("B-113", "Group Study Room B-113", "study", 1),
             ("B-302", "Writing Centre", "service", 3), ("B-303", "Faculty Secretariat Mathematics", "service", 3),
             ("C-003", "Server Room Entrance", "service", 0), ("C-103", "Computer Lab 3", "lab", 1),
             ("C-104", "Data Science Lab", "lab", 1), ("C-111", "GPU Cluster Room", "lab", 1),
             ("C-301", "Faculty Secretariat Computer Science", "service", 3),
             ("D-003", "Welding Workshop", "lab", 0), ("D-004", "3D Printing Lab", "lab", 0),
             ("D-102", "Circuits Lab", "lab", 1), ("D-111", "Fluid Mechanics Lab", "lab", 1),
             ("D-301", "Faculty Secretariat Engineering", "service", 3),
             ("S-003", "Climbing Wall", "sport", 0), ("S-004", "Outdoor Courts", "sport", 0),
             ("S-103", "Yoga Room", "sport", 1)]
    for building, floors in (("A", (1, 2, 3)), ("B", (1, 2, 3)), ("C", (1, 2, 3)), ("D", (1, 2))):
        for floor in floors:
            for n, number in enumerate((20, 21, 22, 23, 24) if building != "D" else (20, 21, 22)):
                code = f"{building}-{floor}{number}"
                if not any(r[0] == code for r in rooms) and not any(r[0] == code for r in PLACES):
                    kind, name = (("seminar room", f"Seminar Room {code}") if n % 3 else ("study", f"Group Study Room {code}"))
                    rooms.append((code, name, kind, floor))
    return rooms


# Two professors share the surname Weber; Schmidt and Schmitt look alike.
PROFESSORS = [
    ("Anna", "Weber", "Computer Science"), ("Thomas", "Weber", "Business"),
    ("Julia", "Schmidt", "Computer Science"), ("Peter", "Schmitt", "Mechanical Engineering"),
    ("Lena", "Fischer", "Computer Science"), ("Markus", "Wagner", "Mechanical Engineering"),
    ("Sofia", "Becker", "Business"), ("David", "Hoffmann", "Computer Science"),
    ("Miriam", "Koch", "Business"), ("Jonas", "Richter", "Mechanical Engineering"),
    ("Clara", "Klein", "Computer Science"), ("Felix", "Wolf", "Computer Science"),
    ("Nadia", "Rahman", "Computer Science"), ("Erik", "Lindqvist", "Mechanical Engineering"),
    ("Paula", "Neumann", "Business"), ("Stefan", "Braun", "Mechanical Engineering"),
    ("Irene", "Costa", "Business"), ("Omar", "Haddad", "Computer Science"),
    ("Katrin", "Vogel", "Business"), ("Lukas", "Frank", "Computer Science"),
    ("Mei", "Tanaka", "Mechanical Engineering"), ("Robert", "Keller", "Business"),
    ("Hannah", "Lorenz", "Computer Science"), ("Victor", "Nowak", "Mechanical Engineering"),
    ("Greta", "Sommer", "Business"),
]
DEPARTMENTS = ["Computer Science", "Mechanical Engineering", "Business", "Mathematics", "Electrical Engineering"]
DEPARTMENT_BUILDING = {"Computer Science": "C", "Mechanical Engineering": "D", "Business": "A",
                       "Mathematics": "B", "Electrical Engineering": "D"}
FIRST_NAMES = ["Alina", "Bastian", "Cem", "Dana", "Emil", "Farah", "Georg", "Helena", "Ivan", "Jana", "Kaan", "Laura",
               "Milan", "Nora", "Oskar", "Petra", "Quirin", "Rita", "Sven", "Tilda", "Uwe", "Vanessa", "Walter",
               "Xenia", "Yara", "Zeno", "Anselm", "Birte", "Cornelia", "Dieter", "Esra", "Fabian", "Greta", "Henrik",
               "Ilse", "Jorge", "Karim", "Leonie", "Matteo", "Nils", "Olga", "Pavel", "Renate", "Simon", "Tarek",
               "Ulla", "Viktor", "Wanda", "Yannick", "Zora"]
LAST_NAMES = ["Albrecht", "Bauer", "Conrad", "Dietrich", "Engel", "Friedrich", "Graf", "Hartmann", "Ibrahim",
              "Jung", "Kaiser", "Lang", "Maurer", "Nagel", "Ott", "Pfeiffer", "Quast", "Roth", "Seidel", "Thiel",
              "Ulrich", "Voigt", "Winter", "Yilmaz", "Ziegler", "Adler", "Brandt", "Cramer", "Dorn", "Ehrlich",
              "Fuchs", "Gruber", "Haas", "Jansen", "Kraus", "Lehner", "Marx", "Noll", "Opitz", "Pohl", "Reuter",
              "Sander", "Thomsen", "Unger", "Vetter", "Wendt", "Zimmer", "Berger", "Dahl", "Eberle"]


def extra_professors(rng, existing: set) -> list:
    """About 70 more professors with unique full names. Max Klein shares a surname with Clara Klein."""
    people = [("Max", "Klein", "Mathematics")]
    names = {f"{f} {l}" for f, l, _ in PROFESSORS} | existing
    while len(people) < 70:
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        if f"{first} {last}" not in names and last not in ("Weber", "Schmidt", "Schmitt", "Lorenz"):
            names.add(f"{first} {last}")
            people.append((first, last, rng.choice(DEPARTMENTS)))
    return people


ON_SABBATICAL = {"Lorenz"}  # listed, but has no office hours this semester

COURSES = [
    ("CS101", "Programming Fundamentals", "BSc Computer Science", "Fischer"),
    ("CS102", "Algorithms and Data Structures", "BSc Computer Science", "Hoffmann"),
    ("CS201", "Databases", "BSc Computer Science", "Klein"),
    ("CS202", "Software Engineering", "BSc Computer Science", "Wolf"),
    ("AI501", "Machine Learning", "MSc Artificial Intelligence", "Schmidt"),
    ("AI502", "Natural Language Processing", "MSc Artificial Intelligence", "Rahman"),
    ("AI503", "Computer Vision", "MSc Artificial Intelligence", "Haddad"),
    ("AI504", "AI Ethics", "MSc Artificial Intelligence", "Weber:Anna"),
    ("ME101", "Engineering Mechanics", "BSc Mechanical Engineering", "Schmitt"),
    ("ME102", "Thermodynamics", "BSc Mechanical Engineering", "Wagner"),
    ("ME201", "Materials Science", "BSc Mechanical Engineering", "Richter"),
    ("ME202", "Control Engineering", "BSc Mechanical Engineering", "Tanaka"),
    ("BA101", "Accounting", "BA Business Administration", "Becker"),
    ("BA102", "Marketing", "BA Business Administration", "Koch"),
    ("BA201", "Corporate Finance", "BA Business Administration", "Weber:Thomas"),
    ("BA202", "Organisational Behaviour", "BA Business Administration", "Neumann"),
    # More courses; each is taught by a professor of the matching department (see build_database).
    ("CS103", "Discrete Mathematics", "BSc Computer Science", None), ("CS203", "Operating Systems", "BSc Computer Science", None),
    ("CS204", "Computer Networks", "BSc Computer Science", None), ("CS301", "Distributed Systems", "BSc Computer Science", None),
    ("CS302", "Information Security", "BSc Computer Science", None), ("CS303", "Human-Computer Interaction", "BSc Computer Science", None),
    ("CS304", "Compiler Construction", "BSc Computer Science", None), ("CS305", "Cloud Computing", "BSc Computer Science", None),
    ("AI505", "Reinforcement Learning", "MSc Artificial Intelligence", None), ("AI506", "Knowledge Graphs", "MSc Artificial Intelligence", None),
    ("AI507", "Speech Processing", "MSc Artificial Intelligence", None), ("AI508", "Robotics and Perception", "MSc Artificial Intelligence", None),
    ("AI509", "Generative Models", "MSc Artificial Intelligence", None), ("AI510", "Responsible AI Lab", "MSc Artificial Intelligence", None),
    ("AI511", "Probabilistic Methods", "MSc Artificial Intelligence", None), ("AI512", "Data Engineering for AI", "MSc Artificial Intelligence", None),
    ("ME103", "Technical Drawing", "BSc Mechanical Engineering", None), ("ME203", "Fluid Mechanics", "BSc Mechanical Engineering", None),
    ("ME204", "Machine Elements", "BSc Mechanical Engineering", None), ("ME301", "Heat Transfer", "BSc Mechanical Engineering", None),
    ("ME302", "Manufacturing Processes", "BSc Mechanical Engineering", None), ("ME303", "Mechatronics", "BSc Mechanical Engineering", None),
    ("ME304", "Finite Element Methods", "BSc Mechanical Engineering", None), ("ME305", "Energy Systems", "BSc Mechanical Engineering", None),
    ("BA103", "Business Statistics", "BA Business Administration", None), ("BA203", "Operations Management", "BA Business Administration", None),
    ("BA204", "International Trade", "BA Business Administration", None), ("BA301", "Business Law", "BA Business Administration", None),
    ("BA302", "Strategic Management", "BA Business Administration", None), ("BA303", "Entrepreneurship", "BA Business Administration", None),
    ("BA304", "Human Resource Management", "BA Business Administration", None), ("BA305", "Sustainable Business", "BA Business Administration", None),
]
PROGRAMME_DEPARTMENT = {"BSc Computer Science": "Computer Science", "MSc Artificial Intelligence": "Computer Science",
                        "BSc Mechanical Engineering": "Mechanical Engineering", "BA Business Administration": "Business"}

STUDENTS = [
    "Aylin Demir", "Ben Schulz", "Carla Rossi", "Daniel Meyer", "Elif Kaya", "Finn Peters",
    "Gina Lehmann", "Hassan Ali", "Ida Johansson", "Jakub Zielinski", "Kira Maas", "Leon Fischer",
    "Mara Jansen", "Nikhil Rao", "Olivia Brandt", "Pablo Garcia", "Qiu Ling", "Rosa Winter",
    "Samuel Okafor", "Tara Novak", "Umar Farooq", "Vera Sokolova", "Willem de Vries", "Ximena Flores",
    "Yusuf Arslan", "Zoe Martin", "Amir Nazari", "Bianca Popescu", "Chen Wei", "Dora Horvat",
]
EXTRA_STUDENTS = 120


def extra_students(rng, taken: set) -> list:
    people = []
    while len(people) < EXTRA_STUDENTS:
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        if name not in taken:
            taken.add(name)
            people.append(name)
    return people

DISHES = {
    "vegan": [("Lentil and coconut curry", 3.40), ("Vegetable stir-fry with tofu", 3.60),
              ("Tomato and white bean stew", 3.20), ("Chickpea couscous bowl", 3.40),
              ("Mushroom barley risotto", 3.60), ("Sweet potato and black bean chili", 3.50),
              ("Falafel plate with hummus", 3.80)],
    "vegetarian": [("Spinach and ricotta lasagne", 3.90), ("Cheese spaetzle with onions", 3.70),
                   ("Margherita flatbread", 3.50), ("Potato and leek gratin", 3.60),
                   ("Pumpkin ravioli in sage butter", 4.10), ("Greek salad with feta", 3.30),
                   ("Vegetable omelette", 3.40)],
    "meat or fish": [("Chicken schnitzel with potato salad", 4.80), ("Baked salmon with rice", 5.20),
                     ("Beef bolognese", 4.30), ("Turkey meatballs in tomato sauce", 4.40),
                     ("Fish and chips", 4.90), ("Chicken tikka with naan", 4.70),
                     ("Pork goulash with dumplings", 4.60)],
}
BOOKS = ["Deep Learning", "Clean Code", "Introduction to Algorithms", "Database System Concepts",
         "Speech and Language Processing", "Engineering Thermodynamics", "Materials Science and Engineering",
         "Principles of Marketing", "Corporate Finance", "Pattern Recognition", "Modern Control Engineering",
         "Organizational Behavior", "Software Engineering", "Financial Accounting"]


CLASS_TIMES = [("08:15", "09:45"), ("10:00", "11:30"), ("12:00", "13:30"), ("14:00", "15:30"), ("16:00", "17:30")]
CLASS_ROOMS = {"BSc Computer Science": ("C-201", "C-210"), "MSc Artificial Intelligence": ("C-202", "C-110"),
               "BSc Mechanical Engineering": ("D-201", "D-210"), "BA Business Administration": ("A-203", "A-102")}


def add_classes(db) -> None:
    """One lecture and one seminar a week for every course. A programme never has two classes at once, so no student has
    a clash, and no professor teaches twice at the same time or during their office hours."""
    courses = db.execute("SELECT code, programme, professor_id FROM courses ORDER BY code").fetchall()
    office = db.execute('SELECT professor_id, weekday, start, "end" FROM office_hours').fetchall()
    slots = [(day, *times) for day in range(5) for times in CLASS_TIMES]
    meetings = [(c, programme, professor, kind) for c, programme, professor in courses for kind in ("lecture", "seminar")]
    free = {m: [s for s in slots if not any(p == m[2] and d == s[0] and start < s[2] and end > s[1] for p, d, start, end in office)]
            for m in meetings}
    for attempt in range(5000):
        rng = random.Random(attempt)
        plan, ok = {}, True
        for m in sorted(meetings, key=lambda m: (len(free[m]), rng.random())):
            options = [s for s in free[m] if not any(s == t and (o[1] == m[1] or o[2] == m[2]) for o, t in plan.items())
                       and not any(o[0] == m[0] and t[0] == s[0] for o, t in plan.items())]
            if not options:
                ok = False
                break
            plan[m] = rng.choice(options)
        if ok:
            break
    else:
        raise RuntimeError("No timetable without clashes was found")
    for (code, programme, _, kind), (day, start, end) in sorted(plan.items()):
        db.execute("INSERT INTO classes VALUES (?,?,?,?,?,?)", (code, day, start, end, kind, CLASS_ROOMS[programme][kind == "seminar"]))


def hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS).hex()


def write_docs(out: Path) -> None:
    docs = out / "docs"
    shutil.rmtree(docs, ignore_errors=True)
    docs.mkdir(parents=True)
    for name, (title, body) in PAGES.items():
        text = f"{title} - {UNIVERSITY}\nWeb page: {BASE_URL}/{name.replace('_', '-')}\n\n{body.strip()}\n"
        (docs / f"{name}.txt").write_text(text, encoding="utf-8")


def build_database(path: Path) -> list:
    rng = random.Random(2027)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO settings VALUES (?,?)", [
        ("university", UNIVERSITY), ("base_url", BASE_URL), ("reference_date", REFERENCE_DATE.isoformat()),
        ("menu_week_1_monday", REFERENCE_DATE.isoformat()),
        ("semester_start", "2026-10-12"), ("semester_end", "2027-02-05")])

    for code, name, kind, floor in PLACES + extra_places():
        db.execute("INSERT INTO places VALUES (?,?,?,?,?)", (code, name, kind, BUILDINGS[code[0]], floor))

    ids = {}
    extra = random.Random(4242)  # separate stream, so the first 25 professors keep their hours
    slots = [("10:00", "11:00"), ("13:00", "14:00"), ("14:00", "16:00"), ("09:00", "10:30"),
             ("11:00", "12:00"), ("15:00", "16:00"), ("16:00", "17:00"), ("12:30", "13:30")]
    everyone = PROFESSORS + extra_professors(extra, set())
    for i, (first, last, department) in enumerate(everyone, start=1):
        building = DEPARTMENT_BUILDING[department]
        office = f"{building}-{400 + i}"
        db.execute("INSERT INTO places VALUES (?,?,?,?,?)",
                   (office, f"Office of Prof. {first} {last}", "office", BUILDINGS[building], 4))
        email = f"{first}.{last}@nordhafen.example".lower()
        db.execute("INSERT INTO professors VALUES (?,?,?,?,?,?,?)",
                   (i, "Prof.", first, last, department, email, office))
        ids.setdefault(last, i)
        ids[f"{last}:{first}"] = i
        if last in ON_SABBATICAL:
            continue
        stream = rng if i <= len(PROFESSORS) else extra
        for weekday in sorted(stream.sample(range(5), stream.choice([1, 1, 2] if i <= len(PROFESSORS) else [1, 2, 2, 3]))):
            db.execute("INSERT INTO office_hours VALUES (?,?,?,?)", (i, weekday, *stream.choice(slots[:4] if i <= len(PROFESSORS) else slots)))

    # Cancel some office hours in the week after the reference date and one week later.
    reasons = ["conference", "illness", "faculty meeting", "research visit"]
    for key, week, reason in [("Weber:Anna", 1, 0), ("Schmidt", 1, 1), ("Wagner", 1, 2),
                              ("Rahman", 2, 3), ("Becker", 2, 0)]:
        for (weekday,) in db.execute("SELECT weekday FROM office_hours WHERE professor_id=?", (ids[key],)).fetchall():
            day = REFERENCE_DATE + timedelta(weeks=week, days=weekday)
            db.execute("INSERT INTO cancellations VALUES (?,?,?)", (ids[key], day.isoformat(), reasons[reason]))

    for professor_id in extra.sample(range(len(PROFESSORS) + 1, len(everyone) + 1), 14):
        week, reason = extra.choice([1, 2]), extra.choice(reasons)
        for (weekday,) in db.execute("SELECT weekday FROM office_hours WHERE professor_id=?", (professor_id,)).fetchall():
            day = REFERENCE_DATE + timedelta(weeks=week, days=weekday)
            db.execute("INSERT INTO cancellations VALUES (?,?,?)", (professor_id, day.isoformat(), reason))

    for week in range(1, 5):
        for weekday in range(5):
            for diet, dishes in DISHES.items():
                dish, price = dishes[((week - 1) * 5 + weekday) % len(dishes)]
                db.execute("INSERT INTO menu VALUES (?,?,?,?,?)", (week, weekday, dish, diet, price))

    exam_rooms = ["B-201", "B-202", "B-203", "C-201", "C-202", "C-203", "D-201", "D-202"]
    exam_days = [d for d in (date(2027, 2, 8) + timedelta(n) for n in range(19)) if d.weekday() < 5]
    by_department = {}
    for i, (first, last, department) in enumerate(everyone, start=1):
        if last not in ON_SABBATICAL:
            by_department.setdefault(department, []).append(i)
    for i, (code, title, programme, professor) in enumerate(COURSES):
        owner = ids[professor] if professor else extra.choice(by_department[PROGRAMME_DEPARTMENT[programme]])
        # Each (day, room) pair is used once, so two exams never share a room on the same day.
        db.execute("INSERT INTO courses VALUES (?,?,?,?,?,?)",
                   (code, title, programme, owner, exam_days[i % len(exam_days)].isoformat(),
                    exam_rooms[(i // len(exam_days)) % len(exam_rooms)]))

    add_classes(db)

    programmes = sorted({c[2] for c in COURSES})
    logins = []
    taken = set(STUDENTS) | {f'{f} {l}' for f, l, _ in everyone}
    for i, full_name in enumerate(STUDENTS + extra_students(extra, taken)):
        first, last = full_name.split(" ", 1)
        student_id = f"S{1001 + i}"
        programme = programmes[i % len(programmes)]
        password = f"harbour-{rng.randrange(1000, 10000)}"
        # Fixed salts keep the demo data reproducible. A real system must use random salts.
        salt = hashlib.sha256(f"demo-salt:{student_id}".encode()).digest()[:16]
        db.execute("INSERT INTO students VALUES (?,?,?,?,?,?,?)",
                   (student_id, first, last, programme, rng.choice([1, 3, 5]),
                    salt.hex(), hash_password(password, salt)))
        logins.append((student_id, full_name, password))

        own = [c[0] for c in COURSES if c[2] == programme]
        chosen = sorted(rng.sample(own, rng.choice([3, 4, 5, 6])))
        db.executemany("INSERT INTO enrolments VALUES (?,?)", [(student_id, c) for c in chosen])
        for code in chosen:
            if rng.random() < 0.7:
                day = date(2027, 1, 4) + timedelta(rng.randrange(0, 7))
                db.execute("INSERT INTO exam_registrations VALUES (?,?,?)", (student_id, code, day.isoformat()))
        for book in rng.sample(BOOKS, rng.choice([0, 1, 2, 3, 4])):
            borrowed = REFERENCE_DATE - timedelta(rng.randrange(3, 50))  # some are overdue
            db.execute("INSERT INTO loans VALUES (?,?,?,?)",
                       (student_id, book, borrowed.isoformat(), (borrowed + timedelta(28)).isoformat()))
    db.commit()
    db.close()
    return logins


def main() -> None:
    """Build into data/, or into the folder given as the first argument. Replaces the database there."""
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA
    out.mkdir(parents=True, exist_ok=True)
    write_docs(out)
    logins = build_database(out / "unibot.db")
    lines = ["# Demo logins", "", "All students are invented. These passwords protect nothing real.", "",
             "| Student ID | Name | Password |", "| --- | --- | --- |"]
    lines += [f"| {sid} | {name} | {pw} |" for sid, name, pw in logins]
    (out / "DEMO_LOGINS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Built {len(PAGES)} pages and {len(logins)} student accounts in {out}")


if __name__ == "__main__":
    main()
