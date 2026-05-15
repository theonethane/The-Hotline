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
            CREATE TABLE IF NOT EXISTS mission_submissions (
                staff_thread_id INTEGER PRIMARY KEY,
                owner_user_id INTEGER NOT NULL,
                staff_message_id INTEGER NOT NULL DEFAULT 0,
                board_thread_id INTEGER NOT NULL DEFAULT 0,
                board_message_id INTEGER NOT NULL DEFAULT 0,
                mission_name TEXT NOT NULL DEFAULT '',
                mission_description TEXT NOT NULL DEFAULT '',
                requirements_text TEXT NOT NULL DEFAULT '',
                application_deadline TEXT NOT NULL DEFAULT '',
                mission_start TEXT NOT NULL DEFAULT '',
                input_timezone TEXT NOT NULL DEFAULT 'America/New_York',
                application_deadline_input TEXT NOT NULL DEFAULT '',
                mission_start_input TEXT NOT NULL DEFAULT '',
                applicant_count INTEGER NOT NULL DEFAULT 0,
                content_warning TEXT NOT NULL DEFAULT '',
                communication_json TEXT NOT NULL DEFAULT '[]',
                open_to_all INTEGER NOT NULL DEFAULT 1,
                other_notes TEXT NOT NULL DEFAULT '',
                staff_notes TEXT NOT NULL DEFAULT '',
                embed_icon_url TEXT NOT NULL DEFAULT '',
                embed_image_url TEXT NOT NULL DEFAULT '',
                notify_role_ids_json TEXT NOT NULL DEFAULT '[]',
                approval_requested INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'DRAFT',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        existing_columns = {
            str(row[1])
            for row in conn.execute("PRAGMA table_info(mission_submissions)").fetchall()
        }
        if "embed_icon_url" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN embed_icon_url TEXT NOT NULL DEFAULT ''")
        if "embed_image_url" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN embed_image_url TEXT NOT NULL DEFAULT ''")
        if "input_timezone" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN input_timezone TEXT NOT NULL DEFAULT 'America/New_York'")
        if "application_deadline_input" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN application_deadline_input TEXT NOT NULL DEFAULT ''")
        if "mission_start_input" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN mission_start_input TEXT NOT NULL DEFAULT ''")
        if "content_warning" not in existing_columns:
            conn.execute("ALTER TABLE mission_submissions ADD COLUMN content_warning TEXT NOT NULL DEFAULT ''")
        conn.commit()


def _decode_list(raw: str) -> list:
    try:
        value = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


def _row_to_dict(row) -> dict:
    return {
        "staff_thread_id": int(row[0]),
        "owner_user_id": int(row[1]),
        "staff_message_id": int(row[2] or 0),
        "board_thread_id": int(row[3] or 0),
        "board_message_id": int(row[4] or 0),
        "mission_name": str(row[5] or ""),
        "mission_description": str(row[6] or ""),
        "requirements_text": str(row[7] or ""),
        "application_deadline": str(row[8] or ""),
        "mission_start": str(row[9] or ""),
        "input_timezone": str(row[10] or "America/New_York"),
        "application_deadline_input": str(row[11] or ""),
        "mission_start_input": str(row[12] or ""),
        "applicant_count": int(row[13] or 0),
        "content_warning": str(row[14] or ""),
        "communication": [str(item) for item in _decode_list(row[15])],
        "open_to_all": bool(int(row[16] or 0)),
        "other_notes": str(row[17] or ""),
        "staff_notes": str(row[18] or ""),
        "embed_icon_url": str(row[19] or ""),
        "embed_image_url": str(row[20] or ""),
        "notify_role_ids": [int(item) for item in _decode_list(row[21]) if str(item).isdigit()],
        "approval_requested": bool(int(row[22] or 0)),
        "status": str(row[23] or "DRAFT"),
        "updated_at": str(row[24] or ""),
    }


def save_submission(
    *,
    staff_thread_id: int,
    owner_user_id: int,
    staff_message_id: int = 0,
    board_thread_id: int = 0,
    board_message_id: int = 0,
    mission_name: str,
    mission_description: str,
    requirements_text: str,
    application_deadline: str,
    mission_start: str,
    input_timezone: str,
    application_deadline_input: str,
    mission_start_input: str,
    applicant_count: int,
    content_warning: str = "",
    communication: list[str],
    open_to_all: bool,
    other_notes: str,
    staff_notes: str,
    embed_icon_url: str,
    embed_image_url: str,
    notify_role_ids: list[int],
    approval_requested: bool,
    status: str,
):
    init_db()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO mission_submissions (
                staff_thread_id,
                owner_user_id,
                staff_message_id,
                board_thread_id,
                board_message_id,
                mission_name,
                mission_description,
                requirements_text,
                application_deadline,
                mission_start,
                input_timezone,
                application_deadline_input,
                mission_start_input,
                applicant_count,
                content_warning,
                communication_json,
                open_to_all,
                other_notes,
                staff_notes,
                embed_icon_url,
                embed_image_url,
                notify_role_ids_json,
                approval_requested,
                status,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(staff_thread_id) DO UPDATE SET
                owner_user_id = excluded.owner_user_id,
                staff_message_id = excluded.staff_message_id,
                board_thread_id = excluded.board_thread_id,
                board_message_id = excluded.board_message_id,
                mission_name = excluded.mission_name,
                mission_description = excluded.mission_description,
                requirements_text = excluded.requirements_text,
                application_deadline = excluded.application_deadline,
                mission_start = excluded.mission_start,
                input_timezone = excluded.input_timezone,
                application_deadline_input = excluded.application_deadline_input,
                mission_start_input = excluded.mission_start_input,
                applicant_count = excluded.applicant_count,
                content_warning = excluded.content_warning,
                communication_json = excluded.communication_json,
                open_to_all = excluded.open_to_all,
                other_notes = excluded.other_notes,
                staff_notes = excluded.staff_notes,
                embed_icon_url = excluded.embed_icon_url,
                embed_image_url = excluded.embed_image_url,
                notify_role_ids_json = excluded.notify_role_ids_json,
                approval_requested = excluded.approval_requested,
                status = excluded.status,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                int(staff_thread_id),
                int(owner_user_id),
                int(staff_message_id or 0),
                int(board_thread_id or 0),
                int(board_message_id or 0),
                mission_name,
                mission_description,
                requirements_text,
                application_deadline,
                mission_start,
                input_timezone,
                application_deadline_input,
                mission_start_input,
                int(applicant_count or 0),
                content_warning,
                json.dumps(communication or []),
                1 if open_to_all else 0,
                other_notes,
                staff_notes,
                embed_icon_url,
                embed_image_url,
                json.dumps([int(role_id) for role_id in (notify_role_ids or [])]),
                1 if approval_requested else 0,
                status,
            ),
        )
        conn.commit()


def get_submission_by_staff_thread(staff_thread_id: int) -> Optional[dict]:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                staff_thread_id,
                owner_user_id,
                staff_message_id,
                board_thread_id,
                board_message_id,
                mission_name,
                mission_description,
                requirements_text,
                application_deadline,
                mission_start,
                input_timezone,
                application_deadline_input,
                mission_start_input,
                applicant_count,
                content_warning,
                communication_json,
                open_to_all,
                other_notes,
                staff_notes,
                embed_icon_url,
                embed_image_url,
                notify_role_ids_json,
                approval_requested,
                status,
                updated_at
            FROM mission_submissions
            WHERE staff_thread_id = ?
            """,
            (int(staff_thread_id),),
        ).fetchone()
    return _row_to_dict(row) if row else None


def get_submission_by_board_thread(board_thread_id: int) -> Optional[dict]:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                staff_thread_id,
                owner_user_id,
                staff_message_id,
                board_thread_id,
                board_message_id,
                mission_name,
                mission_description,
                requirements_text,
                application_deadline,
                mission_start,
                input_timezone,
                application_deadline_input,
                mission_start_input,
                applicant_count,
                content_warning,
                communication_json,
                open_to_all,
                other_notes,
                staff_notes,
                embed_icon_url,
                embed_image_url,
                notify_role_ids_json,
                approval_requested,
                status,
                updated_at
            FROM mission_submissions
            WHERE board_thread_id = ?
            """,
            (int(board_thread_id),),
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_submissions() -> list[dict]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                staff_thread_id,
                owner_user_id,
                staff_message_id,
                board_thread_id,
                board_message_id,
                mission_name,
                mission_description,
                requirements_text,
                application_deadline,
                mission_start,
                input_timezone,
                application_deadline_input,
                mission_start_input,
                applicant_count,
                content_warning,
                communication_json,
                open_to_all,
                other_notes,
                staff_notes,
                embed_icon_url,
                embed_image_url,
                notify_role_ids_json,
                approval_requested,
                status,
                updated_at
            FROM mission_submissions
            """
        ).fetchall()
    return [_row_to_dict(row) for row in rows]
