"""
SQLite schema. Raw sqlite3 again, same reasoning as last project - the
schema's small enough that an ORM would just be ceremony, and it's
easier for anyone reading this to see exactly what's stored.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "attendance.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS schools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    district TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_id INTEGER NOT NULL REFERENCES schools(id),
    name TEXT NOT NULL,              -- e.g. "Class 8B"
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,             -- e.g. STU-001, TCH-014, GOV-002
    role TEXT NOT NULL,              -- 'student' | 'teacher' | 'govt'
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    school_id INTEGER REFERENCES schools(id),   -- NULL for govt (sees all schools)
    class_id INTEGER REFERENCES classes(id),    -- students: their class. teachers: class they run. NULL for govt
    face_enrolled INTEGER NOT NULL DEFAULT 0,   -- 0/1, has this student enrolled face samples
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL REFERENCES users(id),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    date TEXT NOT NULL,              -- YYYY-MM-DD
    status TEXT NOT NULL,            -- 'present' | 'absent'
    method TEXT NOT NULL,            -- 'face' | 'qr' | 'manual'
    match_confidence REAL,           -- LBPH distance if method='face', NULL otherwise
    marked_by TEXT,                  -- teacher id if manually marked, NULL otherwise
    marked_at TEXT NOT NULL,
    UNIQUE(student_id, date)         -- one attendance record per student per day
);

CREATE INDEX IF NOT EXISTS idx_attendance_class_date ON attendance(class_id, date);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _seed_demo_data(conn) -> None:
    """Seeds one school, one class, one teacher, a handful of students,
    and one govt account - enough to click through the whole flow
    without manually creating accounts first. Clearly demo data, not
    meant to survive into a real deployment."""
    existing = conn.execute("SELECT COUNT(*) as c FROM schools").fetchone()["c"]
    if existing > 0:
        return

    from auth import hash_password

    now = datetime.utcnow().isoformat()

    cur = conn.execute(
        "INSERT INTO schools (name, district, created_at) VALUES (?, ?, ?)",
        ("Govt. Senior Secondary School, Dhani", "Amritsar", now),
    )
    school_id = cur.lastrowid

    cur = conn.execute(
        "INSERT INTO classes (school_id, name, created_at) VALUES (?, ?, ?)",
        (school_id, "Class 8B", now),
    )
    class_id = cur.lastrowid

    demo_password = "ChangeMe123!"
    accounts = [
        ("TCH-001", "teacher", "Anjali Verma", school_id, class_id),
        ("STU-001", "student", "Rahul Kumar", school_id, class_id),
        ("STU-002", "student", "Priya Singh", school_id, class_id),
        ("STU-003", "student", "Amit Sharma", school_id, class_id),
        ("GOV-001", "govt", "District Education Office", None, None),
    ]
    for user_id, role, name, sid, cid in accounts:
        conn.execute(
            """INSERT INTO users (id, role, name, password_hash, school_id, class_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, role, name, hash_password(demo_password), sid, cid, now),
        )

    print(
        f"[seed] Demo accounts created, password '{demo_password}' for all: "
        f"TCH-001 (teacher), STU-001/002/003 (students), GOV-001 (govt). "
        f"Change these before any real deployment."
    )


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _seed_demo_data(conn)
