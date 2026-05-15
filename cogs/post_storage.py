import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from database_paths import POST_STORAGE_DB

DB_PATH = POST_STORAGE_DB
DEFAULT_PROFILE_KEY = "__default__"
REVERT_RETENTION_DAYS = 7


@dataclass
class CharacterPostRecord:
    root_message_id: int
    channel_id: int
    owner_user_id: int
    source_character_name: str
    profile_name: str
    character_name: str
    avatar_url: str
    bottom_image_url: str
    embed_color: str
    header_title: str
    continuation_message_ids: list[int]
    webhook_message_ids: list[int]
    created_at: str
    updated_at: str


@dataclass
class CharacterPostProfile:
    owner_user_id: int | str
    source_character_name: str
    profile_name: str
    character_name: str
    avatar_url: str
    bottom_image_url: str
    embed_color: str
    header_title: str
    post_tag: str
    is_active: bool
    updated_at: str


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cutoff_iso(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _table_columns(cur, table_name: str) -> set[str]:
    cur.execute(f"PRAGMA table_info({table_name})")
    return {str(row[1]) for row in cur.fetchall()}


def _table_info(cur, table_name: str):
    cur.execute(f"PRAGMA table_info({table_name})")
    return cur.fetchall()


def _primary_key_columns(cur, table_name: str) -> list[str]:
    info = _table_info(cur, table_name)
    keyed = sorted((int(row[5]), str(row[1])) for row in info if int(row[5] or 0) > 0)
    return [name for _, name in keyed]


def _row_to_post(row) -> CharacterPostRecord:
    return CharacterPostRecord(
        root_message_id=int(row[0]),
        channel_id=int(row[1]),
        owner_user_id=int(row[2]),
        source_character_name=str(row[3]),
        profile_name=str(row[4]),
        character_name=str(row[5]),
        avatar_url=str(row[6]),
        bottom_image_url=str(row[7]),
        embed_color=str(row[8]),
        header_title=str(row[9]),
        continuation_message_ids=[int(x) for x in json.loads(row[10] or "[]")],
        webhook_message_ids=[int(x) for x in json.loads(row[11] or "[]")],
        created_at=str(row[12]),
        updated_at=str(row[13]),
    )


def _row_to_profile(row) -> CharacterPostProfile:
    owner_raw = row[0]
    owner_user_id: int | str
    try:
        owner_user_id = int(owner_raw)
    except (TypeError, ValueError):
        owner_user_id = str(owner_raw)
    return CharacterPostProfile(
        owner_user_id=owner_user_id,
        source_character_name=str(row[1]),
        profile_name=str(row[2]),
        character_name=str(row[3]),
        avatar_url=str(row[4]),
        bottom_image_url=str(row[5]),
        embed_color=str(row[6]),
        header_title=str(row[7]),
        post_tag=str(row[8] or ""),
        is_active=bool(int(row[9] or 0)),
        updated_at=str(row[10]),
    )


def init_db():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS character_posts (
                root_message_id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                owner_user_id TEXT NOT NULL,
                source_character_name TEXT NOT NULL DEFAULT '',
                profile_name TEXT NOT NULL DEFAULT '__default__',
                character_name TEXT NOT NULL,
                avatar_url TEXT NOT NULL,
                bottom_image_url TEXT NOT NULL DEFAULT '',
                embed_color TEXT NOT NULL,
                header_title TEXT NOT NULL DEFAULT '',
                continuation_message_ids_json TEXT NOT NULL DEFAULT '[]',
                webhook_message_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS character_post_profiles (
                owner_user_id TEXT NOT NULL,
                source_character_name TEXT NOT NULL,
                profile_name TEXT NOT NULL DEFAULT '__default__',
                character_name TEXT NOT NULL,
                avatar_url TEXT NOT NULL,
                bottom_image_url TEXT NOT NULL DEFAULT '',
                embed_color TEXT NOT NULL,
                header_title TEXT NOT NULL DEFAULT '',
                post_tag TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (owner_user_id, source_character_name, profile_name)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS character_post_user_state (
                owner_user_id TEXT PRIMARY KEY,
                last_source_character_name TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS character_post_thread_state (
                owner_user_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                source_character_name TEXT NOT NULL,
                active_profile_name TEXT NOT NULL DEFAULT '__default__',
                PRIMARY KEY (owner_user_id, channel_id, source_character_name)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS character_post_reverts (
                owner_user_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                source_character_name TEXT NOT NULL,
                previous_text TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (owner_user_id, channel_id, source_character_name)
            )
            """
        )
        post_columns = _table_columns(cur, "character_posts")
        if "profile_name" not in post_columns:
            cur.execute("ALTER TABLE character_posts ADD COLUMN profile_name TEXT NOT NULL DEFAULT '__default__'")
        profile_columns = _table_columns(cur, "character_post_profiles")
        if "profile_name" not in profile_columns:
            cur.execute("ALTER TABLE character_post_profiles ADD COLUMN profile_name TEXT NOT NULL DEFAULT '__default__'")
        if "bottom_image_url" not in profile_columns:
            cur.execute("ALTER TABLE character_post_profiles ADD COLUMN bottom_image_url TEXT NOT NULL DEFAULT ''")
        if "header_title" not in profile_columns:
            cur.execute("ALTER TABLE character_post_profiles ADD COLUMN header_title TEXT NOT NULL DEFAULT ''")
        if "is_active" not in profile_columns:
            cur.execute("ALTER TABLE character_post_profiles ADD COLUMN is_active INTEGER NOT NULL DEFAULT 0")
        if "post_tag" not in profile_columns:
            cur.execute("ALTER TABLE character_post_profiles ADD COLUMN post_tag TEXT NOT NULL DEFAULT ''")
        profile_pk = _primary_key_columns(cur, "character_post_profiles")
        if profile_pk != ["owner_user_id", "source_character_name", "profile_name"]:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS character_post_profiles_v2 (
                    owner_user_id TEXT NOT NULL,
                    source_character_name TEXT NOT NULL,
                    profile_name TEXT NOT NULL DEFAULT '__default__',
                    character_name TEXT NOT NULL,
                    avatar_url TEXT NOT NULL,
                    bottom_image_url TEXT NOT NULL DEFAULT '',
                    embed_color TEXT NOT NULL,
                    header_title TEXT NOT NULL DEFAULT '',
                    post_tag TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (owner_user_id, source_character_name, profile_name)
                )
                """
            )
            cur.execute(
                """
                INSERT OR REPLACE INTO character_post_profiles_v2 (
                    owner_user_id,
                    source_character_name,
                    profile_name,
                    character_name,
                    avatar_url,
                    bottom_image_url,
                    embed_color,
                    header_title,
                    post_tag,
                    is_active,
                    updated_at
                )
                SELECT
                    owner_user_id,
                    source_character_name,
                    COALESCE(NULLIF(profile_name, ''), '__default__'),
                    character_name,
                    avatar_url,
                    COALESCE(bottom_image_url, ''),
                    embed_color,
                    COALESCE(header_title, ''),
                    COALESCE(post_tag, ''),
                    COALESCE(is_active, 0),
                    updated_at
                FROM character_post_profiles
                """
            )
            cur.execute("DROP TABLE character_post_profiles")
            cur.execute("ALTER TABLE character_post_profiles_v2 RENAME TO character_post_profiles")
        cur.execute(
            """
            DELETE FROM character_post_reverts
            WHERE updated_at < ?
            """,
            (_cutoff_iso(REVERT_RETENTION_DAYS),),
        )
        conn.commit()


def save_post(
    *,
    root_message_id: int,
    channel_id: int,
    owner_user_id: int,
    source_character_name: str,
    profile_name: str,
    character_name: str,
    avatar_url: str,
    bottom_image_url: str,
    embed_color: str,
    header_title: str,
    continuation_message_ids: list[int],
    webhook_message_ids: list[int],
):
    init_db()
    now = _now()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO character_posts (
                root_message_id,
                channel_id,
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                continuation_message_ids_json,
                webhook_message_ids_json,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM character_posts WHERE root_message_id = ?), ?), ?)
            """,
            (
                str(root_message_id),
                str(channel_id),
                str(owner_user_id),
                source_character_name,
                profile_name or DEFAULT_PROFILE_KEY,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                json.dumps([int(x) for x in continuation_message_ids]),
                json.dumps([int(x) for x in webhook_message_ids]),
                str(root_message_id),
                now,
                now,
            ),
        )
        conn.commit()


def save_profile(
    *,
    owner_user_id: int | str,
    source_character_name: str,
    profile_name: str,
    character_name: str,
    avatar_url: str,
    bottom_image_url: str,
    embed_color: str,
    header_title: str,
    post_tag: str = "",
    is_active: bool = False,
):
    init_db()
    now = _now()
    profile_key = profile_name or DEFAULT_PROFILE_KEY
    with get_connection() as conn:
        cur = conn.cursor()
        if is_active:
            cur.execute(
                """
                UPDATE character_post_profiles
                SET is_active = 0
                WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
                """,
                (str(owner_user_id), source_character_name),
            )
        cur.execute(
            """
            INSERT OR REPLACE INTO character_post_profiles (
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(owner_user_id),
                source_character_name,
                profile_key,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                1 if is_active else 0,
                now,
            ),
        )
        conn.commit()


def list_profiles(owner_user_id: int | str, source_character_name: str) -> list[CharacterPostProfile]:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            ORDER BY lower(profile_name)
            """,
            (str(owner_user_id), source_character_name),
        )
        rows = cur.fetchall()
    return [_row_to_profile(row) for row in rows]


def get_profile(owner_user_id: int | str, source_character_name: str, profile_name: str) -> Optional[CharacterPostProfile]:
    init_db()
    profile_key = profile_name or DEFAULT_PROFILE_KEY
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?) AND lower(profile_name) = lower(?)
            """,
            (str(owner_user_id), source_character_name, profile_key),
        )
        row = cur.fetchone()
    return _row_to_profile(row) if row else None


def delete_profile(owner_user_id: int | str, source_character_name: str, profile_name: str):
    init_db()
    profile_key = profile_name or DEFAULT_PROFILE_KEY
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?) AND lower(profile_name) = lower(?)
            """,
            (str(owner_user_id), source_character_name, profile_key),
        )
        conn.commit()


def delete_profile_case_variants(owner_user_id: int | str, source_character_name: str, canonical_profile_name: str):
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM character_post_profiles
            WHERE owner_user_id = ?
              AND lower(source_character_name) = lower(?)
              AND lower(profile_name) = lower(?)
              AND profile_name <> ?
            """,
            (str(owner_user_id), source_character_name, canonical_profile_name, canonical_profile_name),
        )
        conn.commit()


def get_active_profile(owner_user_id: int, source_character_name: str) -> Optional[CharacterPostProfile]:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?) AND is_active = 1
            LIMIT 1
            """,
            (str(owner_user_id), source_character_name),
        )
        row = cur.fetchone()
    return _row_to_profile(row) if row else None


def set_active_profile(owner_user_id: int | str, source_character_name: str, profile_name: str):
    init_db()
    profile_key = profile_name or DEFAULT_PROFILE_KEY
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE character_post_profiles
            SET is_active = 0
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (str(owner_user_id), source_character_name),
        )
        cur.execute(
            """
            UPDATE character_post_profiles
            SET is_active = 1
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?) AND lower(profile_name) = lower(?)
            """,
            (str(owner_user_id), source_character_name, profile_key),
        )
        conn.commit()


def get_profile_by_tag(owner_user_id: int | str, source_character_name: str, post_tag: str) -> Optional[CharacterPostProfile]:
    init_db()
    tag_key = str(post_tag or "").strip()
    if not tag_key:
        return None
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?) AND lower(post_tag) = lower(?)
            LIMIT 1
            """,
            (str(owner_user_id), source_character_name, tag_key),
        )
        row = cur.fetchone()
    return _row_to_profile(row) if row else None


def list_all_posts() -> list[CharacterPostRecord]:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                root_message_id,
                channel_id,
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                continuation_message_ids_json,
                webhook_message_ids_json,
                created_at,
                updated_at
            FROM character_posts
            """
        )
        rows = cur.fetchall()
    return [_row_to_post(row) for row in rows]


def list_all_profiles() -> list[CharacterPostProfile]:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            """
        )
        rows = cur.fetchall()
    return [_row_to_profile(row) for row in rows]


def get_post(root_message_id: int) -> Optional[CharacterPostRecord]:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                root_message_id,
                channel_id,
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                continuation_message_ids_json,
                webhook_message_ids_json,
                created_at,
                updated_at
            FROM character_posts
            WHERE root_message_id = ?
            """,
            (str(root_message_id),),
        )
        row = cur.fetchone()
    return _row_to_post(row) if row else None


def get_post_by_message_id(message_id: int) -> Optional[CharacterPostRecord]:
    target = int(message_id)
    for record in list_all_posts():
        if target in record.webhook_message_ids:
            return record
    return None


def delete_post(root_message_id: int):
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM character_posts WHERE root_message_id = ?", (str(root_message_id),))
        conn.commit()


def list_all_root_message_ids() -> list[int]:
    return [record.root_message_id for record in list_all_posts()]


def set_last_character(owner_user_id: int, source_character_name: str):
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO character_post_user_state (
                owner_user_id,
                last_source_character_name
            ) VALUES (?, ?)
            """,
            (str(owner_user_id), source_character_name),
        )
        conn.commit()


def get_last_character(owner_user_id: int) -> str:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT last_source_character_name
            FROM character_post_user_state
            WHERE owner_user_id = ?
            """,
            (str(owner_user_id),),
        )
        row = cur.fetchone()
    return str(row[0]) if row and row[0] is not None else ""


def set_thread_profile(owner_user_id: int, channel_id: int, source_character_name: str, profile_name: str):
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO character_post_thread_state (
                owner_user_id,
                channel_id,
                source_character_name,
                active_profile_name
            ) VALUES (?, ?, ?, ?)
            """,
            (str(owner_user_id), str(channel_id), source_character_name, profile_name or DEFAULT_PROFILE_KEY),
        )
        conn.commit()


def get_thread_profile(owner_user_id: int, channel_id: int, source_character_name: str) -> str:
    init_db()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT active_profile_name
            FROM character_post_thread_state
            WHERE owner_user_id = ? AND channel_id = ? AND lower(source_character_name) = lower(?)
            """,
            (str(owner_user_id), str(channel_id), source_character_name),
        )
        row = cur.fetchone()
    return str(row[0]) if row and row[0] is not None else ""


def save_revert_text(owner_user_id: int, channel_id: int, source_character_name: str, previous_text: str):
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO character_post_reverts (
                owner_user_id,
                channel_id,
                source_character_name,
                previous_text,
                updated_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(owner_user_id),
                str(channel_id),
                source_character_name,
                previous_text,
                _now(),
            ),
        )
        conn.commit()


def get_revert_text(owner_user_id: int, channel_id: int, source_character_name: str) -> str:
    init_db()
    cutoff = _cutoff_iso(REVERT_RETENTION_DAYS)
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM character_post_reverts
            WHERE owner_user_id = ? AND channel_id = ? AND lower(source_character_name) = lower(?) AND updated_at < ?
            """,
            (str(owner_user_id), str(channel_id), source_character_name, cutoff),
        )
        cur.execute(
            """
            SELECT previous_text
            FROM character_post_reverts
            WHERE owner_user_id = ? AND channel_id = ? AND lower(source_character_name) = lower(?)
            """,
            (str(owner_user_id), str(channel_id), source_character_name),
        )
        row = cur.fetchone()
        conn.commit()
    return str(row[0]) if row and row[0] is not None else ""


def delete_revert_text(owner_user_id: int, channel_id: int, source_character_name: str):
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM character_post_reverts
            WHERE owner_user_id = ? AND channel_id = ? AND lower(source_character_name) = lower(?)
            """,
            (str(owner_user_id), str(channel_id), source_character_name),
        )
        conn.commit()


def rename_source_character(owner_user_id: int, old_source_character_name: str, new_source_character_name: str):
    init_db()
    old_name = str(old_source_character_name or "").strip()
    new_name = str(new_source_character_name or "").strip()
    if not old_name or not new_name or old_name.lower() == new_name.lower():
        return

    owner = str(owner_user_id)
    with get_connection() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            UPDATE character_posts
            SET source_character_name = ?
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (new_name, owner, old_name),
        )

        cur.execute(
            """
            INSERT OR REPLACE INTO character_post_profiles (
                owner_user_id,
                source_character_name,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            )
            SELECT
                owner_user_id,
                ?,
                profile_name,
                character_name,
                avatar_url,
                bottom_image_url,
                embed_color,
                header_title,
                post_tag,
                is_active,
                updated_at
            FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (new_name, owner, old_name),
        )
        cur.execute(
            """
            DELETE FROM character_post_profiles
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (owner, old_name),
        )

        cur.execute(
            """
            INSERT OR REPLACE INTO character_post_thread_state (
                owner_user_id,
                channel_id,
                source_character_name,
                active_profile_name
            )
            SELECT
                owner_user_id,
                channel_id,
                ?,
                active_profile_name
            FROM character_post_thread_state
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (new_name, owner, old_name),
        )
        cur.execute(
            """
            DELETE FROM character_post_thread_state
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (owner, old_name),
        )

        cur.execute(
            """
            INSERT OR REPLACE INTO character_post_reverts (
                owner_user_id,
                channel_id,
                source_character_name,
                previous_text,
                updated_at
            )
            SELECT
                owner_user_id,
                channel_id,
                ?,
                previous_text,
                updated_at
            FROM character_post_reverts
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (new_name, owner, old_name),
        )
        cur.execute(
            """
            DELETE FROM character_post_reverts
            WHERE owner_user_id = ? AND lower(source_character_name) = lower(?)
            """,
            (owner, old_name),
        )

        cur.execute(
            """
            UPDATE character_post_user_state
            SET last_source_character_name = ?
            WHERE owner_user_id = ? AND lower(last_source_character_name) = lower(?)
            """,
            (new_name, owner, old_name),
        )

        conn.commit()
