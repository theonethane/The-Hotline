import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

from database_paths import ALTIMIT_SITE_STORAGE_DB

DB_PATH = ALTIMIT_SITE_STORAGE_DB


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
            CREATE TABLE IF NOT EXISTS site_profiles (
                name TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def get_site_profile(name: str) -> Optional[dict]:
    init_db()
    target = str(name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT payload_json, updated_at
            FROM site_profiles
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(str(row["payload_json"] or "{}"))
    except Exception:
        payload = {}
    result = dict(payload) if isinstance(payload, dict) else {}
    result.setdefault("updated_at", str(row["updated_at"] or "").strip())
    return result


def upsert_site_profile(name: str, payload: dict) -> bool:
    init_db()
    target = str(name or "").strip()
    if not target or not isinstance(payload, dict):
        return False
    serialized = json.dumps(payload, ensure_ascii=False)
    updated_at = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO site_profiles (name, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (target, serialized, updated_at),
        )
        conn.commit()
    return True


def rename_site_profile(old_name: str, new_name: str) -> bool:
    init_db()
    source = str(old_name or "").strip()
    target = str(new_name or "").strip()
    if not source or not target:
        return False
    if source.casefold() == target.casefold():
        return True
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT payload_json
            FROM site_profiles
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (source,),
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            """
            INSERT INTO site_profiles (name, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (target, str(row["payload_json"] or "{}"), _now()),
        )
        conn.execute(
            """
            DELETE FROM site_profiles
            WHERE lower(name) = lower(?)
            """,
            (source,),
        )
        conn.commit()
    return True


def delete_site_profile(name: str) -> bool:
    init_db()
    target = str(name or "").strip()
    if not target:
        return False
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM site_profiles
            WHERE lower(name) = lower(?)
            """,
            (target,),
        )
        conn.commit()
        return cur.rowcount > 0
