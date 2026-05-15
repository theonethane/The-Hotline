import json
import os
import sqlite3
from typing import Optional

from database_paths import POST_STORAGE_DB

DB_PATH = POST_STORAGE_DB


def get_conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mission_review_state (
                thread_id INTEGER PRIMARY KEY,
                review_message_id INTEGER,
                accepted_applicants TEXT NOT NULL DEFAULT '[]',
                current_page INTEGER NOT NULL DEFAULT 0,
                pending_report_time TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def load_review_state(thread_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT thread_id, review_message_id, accepted_applicants, current_page, pending_report_time
            FROM mission_review_state
            WHERE thread_id = ?
            """,
            (thread_id,),
        ).fetchone()
    if row is None:
        return None
    try:
        accepted_applicants = json.loads(row[2] or "[]")
    except json.JSONDecodeError:
        accepted_applicants = []
    return {
        "thread_id": row[0],
        "review_message_id": row[1],
        "accepted_applicants": accepted_applicants if isinstance(accepted_applicants, list) else [],
        "current_page": row[3] or 0,
        "pending_report_time": row[4] or "",
    }


def save_review_state(
    thread_id: int,
    *,
    review_message_id: Optional[int],
    accepted_applicants: list[str],
    current_page: int,
    pending_report_time: str,
):
    payload = json.dumps(accepted_applicants or [])
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO mission_review_state (
                thread_id, review_message_id, accepted_applicants, current_page, pending_report_time
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(thread_id) DO UPDATE SET
                review_message_id = excluded.review_message_id,
                accepted_applicants = excluded.accepted_applicants,
                current_page = excluded.current_page,
                pending_report_time = excluded.pending_report_time
            """,
            (thread_id, review_message_id, payload, current_page, pending_report_time or ""),
        )
        conn.commit()


def clear_review_message(thread_id: int):
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE mission_review_state
            SET review_message_id = NULL
            WHERE thread_id = ?
            """,
            (thread_id,),
        )
        conn.commit()


def list_review_states() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT thread_id, review_message_id, accepted_applicants, current_page, pending_report_time
            FROM mission_review_state
            WHERE review_message_id IS NOT NULL
            """
        ).fetchall()
    out = []
    for row in rows:
        try:
            accepted_applicants = json.loads(row[2] or "[]")
        except json.JSONDecodeError:
            accepted_applicants = []
        out.append(
            {
                "thread_id": row[0],
                "review_message_id": row[1],
                "accepted_applicants": accepted_applicants if isinstance(accepted_applicants, list) else [],
                "current_page": row[3] or 0,
                "pending_report_time": row[4] or "",
            }
        )
    return out
