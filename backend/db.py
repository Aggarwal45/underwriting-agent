"""Save and read past loan applications in a SQLite file."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from backend import config


def connect():
    """Open the database; rows can be read like dicts (row['decision'])."""
    conn = sqlite3.connect(config.DB_PATH)  # path read at call time, so tests can change it
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the applications table if it does not exist yet."""
    with closing(connect()) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at    TEXT,
                business_name TEXT,
                loan_amount   REAL,
                decision      TEXT,
                dscr          REAL,
                result_json   TEXT
            )
        """)
        conn.commit()


def save_application(result):
    """Store one pipeline result and return its new id."""
    with closing(connect()) as conn:
        cursor = conn.execute(
            "INSERT INTO applications "
            "(created_at, business_name, loan_amount, decision, dscr, result_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",  # ? placeholders: values are never pasted into SQL
            (
                datetime.now().isoformat(timespec="seconds"),
                result["business_name"],
                result["loan"]["amount"],
                result["decision"],
                result["metrics"]["dscr"],
                json.dumps(result),  # the full result, so it can be shown again later
            ),
        )
        conn.commit()
        return cursor.lastrowid


def list_applications():
    """Summary of every saved application, newest first."""
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT id, created_at, business_name, loan_amount, decision, dscr "
            "FROM applications ORDER BY id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_application(application_id):
    """Full saved result for one id, or None if there is no such application."""
    with closing(connect()) as conn:
        row = conn.execute(
            "SELECT id, created_at, result_json FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()
    if row is None:
        return None
    return {"id": row["id"], "created_at": row["created_at"], **json.loads(row["result_json"])}
