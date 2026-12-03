import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash


FACILITIES = [
    (
        "Basketball Court",
        "Court sports",
        24,
        "Full-court play, pickup games, and open recreation.",
        "https://images.unsplash.com/photo-1546519638-68e109498ffc?auto=format&fit=crop&w=1000&q=85",
        1,
    ),
    (
        "Volleyball Court",
        "Court sports",
        18,
        "Indoor court time for practice, pickup, and friendly matches.",
        "https://images.unsplash.com/photo-1592656094267-764a45160876?auto=format&fit=crop&w=1000&q=85",
        1,
    ),
    (
        "Swimming Pool",
        "Aquatics",
        20,
        "Lap swimming and open swim in our 25-yard pool.",
        "https://images.unsplash.com/photo-1530549387789-4c1017266635?auto=format&fit=crop&w=1000&q=85",
        1,
    ),
    (
        "Fitness Center",
        "Strength & cardio",
        40,
        "Strength equipment, cardio machines, and functional training.",
        "https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=1000&q=85",
        1,
    ),
    (
        "Racquetball Court",
        "Court sports",
        4,
        "Book a court for singles, doubles, or a quick lunchtime game.",
        "https://images.unsplash.com/photo-1626224583764-f87db24ac4ea?auto=format&fit=crop&w=1000&q=85",
        0,
    ),
]

CLASS_IMAGES = {
    "Yoga": "https://images.unsplash.com/photo-1544367567-0f2fcb009e0b?auto=format&fit=crop&w=1000&q=85",
    "Pilates": "https://images.unsplash.com/photo-1518611012118-696072aa579a?auto=format&fit=crop&w=1000&q=85",
    "Zumba": "https://images.unsplash.com/photo-1517836357463-d25dfeac3438?auto=format&fit=crop&w=1000&q=85",
    "Strength Training": "https://images.unsplash.com/photo-1583454110551-21f2fa2afe61?auto=format&fit=crop&w=1000&q=85",
    "Cycling": "https://images.unsplash.com/photo-1517838277536-f3d9a1ae6ec1?auto=format&fit=crop&w=1000&q=85",
    "Cardio Fitness": "https://images.unsplash.com/photo-1538805060514-97d9cc17730c?auto=format&fit=crop&w=1000&q=85",
    "Boxing Basics": "https://images.unsplash.com/photo-1549719386-74dfcbf7dbed?auto=format&fit=crop&w=1000&q=85",
}


def init_db(app):
    """Create the schema and add demonstration rows once per database."""
    database_path = Path(app.config["DATABASE"])
    if str(database_path) != ":memory:":
        database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(database_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL CHECK(length(full_name) BETWEEN 2 AND 100),
            student_id TEXT NOT NULL COLLATE NOCASE UNIQUE,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student'
                CHECK(role IN ('student', 'staff', 'admin')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS facilities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            category TEXT NOT NULL,
            capacity INTEGER NOT NULL CHECK(capacity > 0),
            description TEXT NOT NULL,
            image_url TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1))
        );
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            facility_id INTEGER NOT NULL REFERENCES facilities(id),
            reservation_date TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_active_reservation_per_slot
            ON reservations(facility_id, reservation_date, time_slot)
            WHERE status = 'active';
        CREATE TABLE IF NOT EXISTS fitness_classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT NOT NULL,
            instructor TEXT NOT NULL,
            class_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            duration_minutes INTEGER NOT NULL CHECK(duration_minutes BETWEEN 15 AND 180),
            max_capacity INTEGER NOT NULL CHECK(max_capacity > 0),
            image_url TEXT NOT NULL,
            description TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS class_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            class_id INTEGER NOT NULL REFERENCES fitness_classes(id) ON DELETE CASCADE,
            registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, class_id)
        );
        CREATE TABLE IF NOT EXISTS class_waitlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            class_id INTEGER NOT NULL REFERENCES fitness_classes(id) ON DELETE CASCADE,
            joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, class_id)
        );
        CREATE TABLE IF NOT EXISTS gym_checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            checked_in_at TEXT NOT NULL,
            checked_out_at TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_checkin_per_user
            ON gym_checkins(user_id) WHERE checked_out_at IS NULL;
        """
    )
    connection.execute("DROP TABLE IF EXISTS memberships")
    seed_sample_data(connection)
    connection.commit()
    connection.close()


def seed_sample_data(connection):
    connection.executemany(
        "INSERT OR IGNORE INTO facilities "
        "(name, category, capacity, description, image_url, is_active) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        FACILITIES,
    )

    demo_accounts = [
        ("Alex Morgan", "SCSU1001", "alex.morgan@stcloudstate.edu", "student", "student"),
        ("Jordan Lee", "SCSU1002", "jordan.lee@stcloudstate.edu", "student2", "student"),
        ("Taylor Brooks", "SCSU1003", "taylor.brooks@stcloudstate.edu", "student3", "student"),
        ("Morgan Rivera", "SCSU2001", "morgan.rivera@stcloudstate.edu", "staff", "staff"),
        ("Campus Administrator", "SCSU9001", "campus.admin@stcloudstate.edu", "admin", "admin"),
    ]
    password_hash = generate_password_hash("Huskies2026!")
    connection.executemany(
        "INSERT OR IGNORE INTO users "
        "(full_name, student_id, email, username, password_hash, role) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            (name, student_id, email, username, password_hash, role)
            for name, student_id, email, username, role in demo_accounts
        ],
    )
    users = {
        row["username"]: row["id"]
        for row in connection.execute("SELECT id, username FROM users")
    }

    today = date.today()
    connection.execute("CREATE TABLE IF NOT EXISTS sample_data_flags (name TEXT PRIMARY KEY)")
    seed_classes = connection.execute(
        "INSERT OR IGNORE INTO sample_data_flags VALUES ('fitness_classes')"
    ).rowcount

    if seed_classes and connection.execute("SELECT COUNT(*) FROM fitness_classes").fetchone()[0] == 0:
        samples = [
            ("Yoga", "Sam Patel", 1, "09:00 AM", 50, 20, "Find your balance with an all-levels flow."),
            ("Pilates", "Jamie Chen", 1, "12:15 PM", 45, 16, "Build core strength and move with intention."),
            ("Zumba", "Riley Johnson", 2, "04:30 PM", 50, 24, "A high-energy dance workout with global beats."),
            ("Strength Training", "Casey Nguyen", 3, "05:30 PM", 45, 18, "Learn the fundamentals of full-body strength."),
            ("Cycling", "Avery Smith", 4, "07:00 AM", 45, 22, "Ride to the rhythm in this instructor-led class."),
            ("Cardio Fitness", "Drew Wilson", 5, "11:00 AM", 40, 20, "A welcoming circuit to get your heart moving."),
        ]
        connection.executemany(
            "INSERT INTO fitness_classes "
            "(class_name, instructor, class_date, start_time, duration_minutes, "
            "max_capacity, image_url, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    name,
                    instructor,
                    (today + timedelta(days=day_offset)).isoformat(),
                    time,
                    duration,
                    capacity,
                    CLASS_IMAGES[name],
                    description,
                )
                for name, instructor, day_offset, time, duration, capacity, description in samples
            ],
        )

    if connection.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0:
        court = connection.execute(
            "SELECT id FROM facilities WHERE name = 'Basketball Court'"
        ).fetchone()
        connection.execute(
            "INSERT INTO reservations (user_id, facility_id, reservation_date, time_slot) "
            "VALUES (?, ?, ?, '06:00 PM')",
            (
                users["student2"],
                court["id"],
                (today + timedelta(days=1)).isoformat(),
            ),
        )

    if seed_classes and connection.execute("SELECT COUNT(*) FROM class_registrations").fetchone()[0] == 0:
        yoga = connection.execute(
            "SELECT id FROM fitness_classes WHERE class_name = 'Yoga' ORDER BY id LIMIT 1"
        ).fetchone()
        if yoga:
            connection.execute(
                "INSERT OR IGNORE INTO class_registrations (user_id, class_id) VALUES (?, ?)",
                (users["student2"], yoga["id"]),
            )

    # small class that starts out full so the waitlist can be shown in the demo
    if seed_classes and not connection.execute(
        "SELECT 1 FROM fitness_classes WHERE class_name = 'Boxing Basics'"
    ).fetchone():
        cursor = connection.execute(
            "INSERT INTO fitness_classes "
            "(class_name, instructor, class_date, start_time, duration_minutes, "
            "max_capacity, image_url, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "Boxing Basics",
                "Chris Hall",
                (today + timedelta(days=2)).isoformat(),
                "06:00 PM",
                45,
                2,
                CLASS_IMAGES["Boxing Basics"],
                "Small group intro to footwork, jabs, and bag work.",
            ),
        )
        connection.executemany(
            "INSERT OR IGNORE INTO class_registrations (user_id, class_id) VALUES (?, ?)",
            [(users["student2"], cursor.lastrowid), (users["student3"], cursor.lastrowid)],
        )

    if connection.execute("SELECT COUNT(*) FROM gym_checkins").fetchone()[0] == 0:
        for username in ("student2", "student3"):
            connection.execute(
                "INSERT INTO gym_checkins (user_id, checked_in_at) VALUES (?, ?)",
                (users[username], datetime_now()),
            )

    if not connection.execute(
        "SELECT 1 FROM gym_checkins WHERE checked_out_at IS NOT NULL"
    ).fetchone():
        seed_checkin_history(
            connection, [users["student"], users["student2"], users["student3"]]
        )


def seed_checkin_history(connection, user_ids):
    # past week of finished visits so the usage report has something to show
    today = date.today()
    for days_back in range(1, 8):
        day = today - timedelta(days=days_back)
        visits = 6 + (days_back * 5) % 9
        for i in range(visits):
            hour = (7, 11, 12, 16, 17, 18, 19)[(i + days_back) % 7]
            start = datetime(day.year, day.month, day.day, hour, (i * 13) % 60)
            connection.execute(
                "INSERT INTO gym_checkins (user_id, checked_in_at, checked_out_at) "
                "VALUES (?, ?, ?)",
                (
                    user_ids[i % len(user_ids)],
                    start.isoformat(timespec="seconds"),
                    (start + timedelta(minutes=50)).isoformat(timespec="seconds"),
                ),
            )


def datetime_now():
    return datetime.now().isoformat(timespec="seconds")
