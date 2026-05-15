from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

from database_paths import LOCAL_SHEETS_DB, POST_STORAGE_DB


DB_PATH = POST_STORAGE_DB
KEEPALIVES_TAB = "Keepalives"
PENDING_THREAD_CLAIMS_TAB = "Pending Thread Claims"


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS keepalive_entries (
                thread_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL DEFAULT 0,
                guild_id INTEGER NOT NULL DEFAULT 0,
                action TEXT NOT NULL DEFAULT 'enable',
                action_timestamp TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_thread_claims (
                message_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL DEFAULT 0,
                requester_id INTEGER NOT NULL DEFAULT 0,
                claim_thread_id INTEGER NOT NULL DEFAULT 0,
                character_names_json TEXT NOT NULL DEFAULT '[]',
                story_arc TEXT NOT NULL DEFAULT '',
                total_words INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'PENDING',
                reviewer_id TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()
    _migrate_legacy_dynamic_rows_if_needed()


def _load_legacy_dynamic_sheet_rows(title: str) -> tuple[list[str], list[list[str]]]:
    try:
        conn = sqlite3.connect(LOCAL_SHEETS_DB)
        row = conn.execute(
            "SELECT headers_json, rows_json FROM local_worksheets WHERE title = ? LIMIT 1",
            (str(title or "").strip(),),
        ).fetchone()
        conn.close()
    except Exception:
        return [], []
    if row is None:
        return [], []
    try:
        headers = json.loads(str(row[0] or "[]"))
    except Exception:
        headers = []
    try:
        rows = json.loads(str(row[1] or "[]"))
    except Exception:
        rows = []
    if not isinstance(headers, list):
        headers = []
    if not isinstance(rows, list):
        rows = []
    normalized_headers = [str(value or "").strip() for value in headers]
    normalized_rows = [
        [str(value or "").strip() for value in list(entry or [])]
        for entry in rows
        if isinstance(entry, list)
    ]
    return normalized_headers, normalized_rows


def _migrate_legacy_dynamic_rows_if_needed() -> None:
    with get_connection() as conn:
        keepalive_count = int(conn.execute("SELECT COUNT(*) FROM keepalive_entries").fetchone()[0] or 0)
        pending_count = int(conn.execute("SELECT COUNT(*) FROM pending_thread_claims").fetchone()[0] or 0)
        if keepalive_count <= 0:
            headers, rows = _load_legacy_dynamic_sheet_rows(KEEPALIVES_TAB)
            header_lookup = {str(header or "").strip(): index for index, header in enumerate(headers)}
            for row in rows:
                try:
                    thread_id = int(str(row[header_lookup.get("Thread ID", 0)] or "0").strip() or "0")
                except Exception:
                    thread_id = 0
                if thread_id <= 0:
                    continue
                user_id = int(str(row[header_lookup.get("User ID", 1)] or "0").strip() or "0")
                guild_id = int(str(row[header_lookup.get("Guild ID", 2)] or "0").strip() or "0")
                timestamp = str(row[header_lookup.get("Timestamp", 3)] or "").strip()
                action = str(row[header_lookup.get("Action", 4)] or "enable").strip() or "enable"
                conn.execute(
                    """
                    INSERT OR REPLACE INTO keepalive_entries (
                        thread_id, user_id, guild_id, action, action_timestamp, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (thread_id, user_id, guild_id, action, timestamp, _now()),
                )
        if pending_count <= 0:
            headers, rows = _load_legacy_dynamic_sheet_rows(PENDING_THREAD_CLAIMS_TAB)
            header_lookup = {str(header or "").strip(): index for index, header in enumerate(headers)}
            for row in rows:
                try:
                    message_id = int(str(row[header_lookup.get("Message ID", 0)] or "0").strip() or "0")
                except Exception:
                    message_id = 0
                if message_id <= 0:
                    continue
                guild_id = int(str(row[header_lookup.get("Guild ID", 1)] or "0").strip() or "0")
                requester_id = int(str(row[header_lookup.get("Requester ID", 2)] or "0").strip() or "0")
                claim_thread_id = int(str(row[header_lookup.get("Claim Thread ID", 3)] or "0").strip() or "0")
                raw_names = str(row[header_lookup.get("Character Names JSON", 4)] or "[]").strip() or "[]"
                try:
                    character_names = json.loads(raw_names)
                except Exception:
                    character_names = []
                if not isinstance(character_names, list):
                    character_names = []
                story_arc = str(row[header_lookup.get("Story Arc", 5)] or "").strip()
                total_words = int(str(row[header_lookup.get("Total Words", 6)] or "0").strip() or "0")
                status = str(row[header_lookup.get("Status", 7)] or "PENDING").strip() or "PENDING"
                reviewer_id = str(row[header_lookup.get("Reviewer ID", 8)] or "").strip()
                conn.execute(
                    """
                    INSERT OR REPLACE INTO pending_thread_claims (
                        message_id, guild_id, requester_id, claim_thread_id, character_names_json,
                        story_arc, total_words, status, reviewer_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        message_id,
                        guild_id,
                        requester_id,
                        claim_thread_id,
                        json.dumps(character_names, ensure_ascii=False),
                        story_arc,
                        total_words,
                        status,
                        reviewer_id,
                        _now(),
                    ),
                )
        conn.commit()


def list_keepalive_entries() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT thread_id, user_id, guild_id, action, action_timestamp, updated_at
            FROM keepalive_entries
            ORDER BY thread_id
            """
        ).fetchall()
    return [
        {
            "Thread ID": int(row["thread_id"] or 0),
            "User ID": int(row["user_id"] or 0),
            "Guild ID": int(row["guild_id"] or 0),
            "Timestamp": str(row["action_timestamp"] or "").strip(),
            "Action": str(row["action"] or "").strip() or "enable",
            "updated_at": str(row["updated_at"] or "").strip(),
        }
        for row in rows
    ]


def upsert_keepalive_entry(
    thread_id: int,
    *,
    user_id: int,
    guild_id: int,
    action: str,
    action_timestamp: Optional[str] = None,
) -> bool:
    init_db()
    try:
        target_thread_id = int(thread_id or 0)
        target_user_id = int(user_id or 0)
        target_guild_id = int(guild_id or 0)
    except Exception:
        return False
    if target_thread_id <= 0:
        return False
    normalized_action = str(action or "enable").strip().lower() or "enable"
    timestamp = str(action_timestamp or _now()).strip() or _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO keepalive_entries (
                thread_id, user_id, guild_id, action, action_timestamp, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(thread_id) DO UPDATE SET
                user_id = excluded.user_id,
                guild_id = excluded.guild_id,
                action = excluded.action,
                action_timestamp = excluded.action_timestamp,
                updated_at = excluded.updated_at
            """,
            (
                target_thread_id,
                target_user_id,
                target_guild_id,
                normalized_action,
                timestamp,
                _now(),
            ),
        )
        conn.commit()
    return True


def delete_keepalive_entry(thread_id: int) -> bool:
    init_db()
    try:
        target_thread_id = int(thread_id or 0)
    except Exception:
        return False
    if target_thread_id <= 0:
        return False
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM keepalive_entries WHERE thread_id = ?", (target_thread_id,))
        conn.commit()
        return cur.rowcount > 0


def get_pending_thread_claim(message_id: int) -> Optional[dict]:
    init_db()
    try:
        target_message_id = int(message_id or 0)
    except Exception:
        return None
    if target_message_id <= 0:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM pending_thread_claims
            WHERE message_id = ?
            LIMIT 1
            """,
            (target_message_id,),
        ).fetchone()
    if row is None:
        return None
    try:
        character_names = json.loads(str(row["character_names_json"] or "[]"))
    except Exception:
        character_names = []
    if not isinstance(character_names, list):
        character_names = []
    return {
        "Message ID": int(row["message_id"] or 0),
        "Guild ID": int(row["guild_id"] or 0),
        "Requester ID": int(row["requester_id"] or 0),
        "Claim Thread ID": int(row["claim_thread_id"] or 0),
        "Character Names JSON": list(character_names),
        "Story Arc": str(row["story_arc"] or "").strip(),
        "Total Words": int(row["total_words"] or 0),
        "Status": str(row["status"] or "").strip() or "PENDING",
        "Reviewer ID": str(row["reviewer_id"] or "").strip(),
        "updated_at": str(row["updated_at"] or "").strip(),
    }


def list_pending_thread_claims() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT message_id
            FROM pending_thread_claims
            ORDER BY updated_at DESC, message_id DESC
            """
        ).fetchall()
    results: list[dict] = []
    for row in rows:
        record = get_pending_thread_claim(int(row["message_id"] or 0))
        if record is not None:
            results.append(record)
    return results


def upsert_pending_thread_claim(
    *,
    message_id: int,
    guild_id: int,
    requester_id: int,
    claim_thread_id: int,
    character_names: list[str],
    story_arc: str,
    total_words: int,
    status: str = "PENDING",
    reviewer_id: int | str = "",
) -> bool:
    init_db()
    try:
        target_message_id = int(message_id or 0)
        target_guild_id = int(guild_id or 0)
        target_requester_id = int(requester_id or 0)
        target_claim_thread_id = int(claim_thread_id or 0)
        target_total_words = max(0, int(total_words or 0))
    except Exception:
        return False
    if target_message_id <= 0:
        return False
    cleaned_names = [
        str(value or "").strip()
        for value in list(character_names or [])
        if str(value or "").strip()
    ]
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO pending_thread_claims (
                message_id, guild_id, requester_id, claim_thread_id, character_names_json,
                story_arc, total_words, status, reviewer_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET
                guild_id = excluded.guild_id,
                requester_id = excluded.requester_id,
                claim_thread_id = excluded.claim_thread_id,
                character_names_json = excluded.character_names_json,
                story_arc = excluded.story_arc,
                total_words = excluded.total_words,
                status = excluded.status,
                reviewer_id = excluded.reviewer_id,
                updated_at = excluded.updated_at
            """,
            (
                target_message_id,
                target_guild_id,
                target_requester_id,
                target_claim_thread_id,
                json.dumps(cleaned_names, ensure_ascii=False),
                str(story_arc or "").strip(),
                target_total_words,
                str(status or "PENDING").strip() or "PENDING",
                str(reviewer_id or "").strip(),
                _now(),
            ),
        )
        conn.commit()
    return True


def set_pending_thread_claim_status(message_id: int, status: str, reviewer_id: int | str = "") -> bool:
    init_db()
    try:
        target_message_id = int(message_id or 0)
    except Exception:
        return False
    if target_message_id <= 0:
        return False
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE pending_thread_claims
            SET status = ?, reviewer_id = ?, updated_at = ?
            WHERE message_id = ?
            """,
            (
                str(status or "PENDING").strip() or "PENDING",
                str(reviewer_id or "").strip(),
                _now(),
                target_message_id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0
