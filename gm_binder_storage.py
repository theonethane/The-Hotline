import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from database_paths import GM_BINDER_DB

DB_PATH = GM_BINDER_DB
DEFAULT_SECTION_NAMES = ["SUMMARY", "NOTES"]
DEFAULT_PLACEHOLDER_TEXT = "Placeholder text"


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


def _normalize_subject_key(subject_key: str) -> str:
    return str(subject_key or "").strip().casefold()


def _normalize_tags(tags: list[str] | tuple[str, ...] | None) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in tags or []:
        text = str(raw or "").strip()
        if not text:
            continue
        lowered = text.casefold()
        if lowered in seen:
            continue
        seen.add(lowered)
        normalized.append(text)
    normalized.sort(key=str.casefold)
    return normalized


def _row_to_entry(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    try:
        tags = json.loads(str(row["tags_json"] or "[]"))
    except json.JSONDecodeError:
        tags = []
    return {
        "id": int(row["id"]),
        "category": str(row["category"]),
        "subject_key": str(row["subject_key"]),
        "display_name": str(row["display_name"]),
        "tags": _normalize_tags(tags),
        "created_at": str(row["created_at"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def _row_to_section(row: sqlite3.Row) -> dict:
    return {
        "id": int(row["id"]),
        "entry_id": int(row["entry_id"]),
        "name": str(row["name"]),
        "content": str(row["content"] or ""),
        "sort_order": int(row["sort_order"] or 0),
        "is_default": bool(row["is_default"]),
        "created_at": str(row["created_at"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS binder_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                subject_key TEXT NOT NULL,
                display_name TEXT NOT NULL DEFAULT '',
                tags_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(category, subject_key)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS binder_sections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_default INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(entry_id, name),
                FOREIGN KEY(entry_id) REFERENCES binder_entries(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS binder_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                tag_name TEXT NOT NULL,
                tag_key TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(category, tag_key)
            )
            """
        )
        conn.commit()
    _backfill_tag_catalog()


def _backfill_tag_catalog():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT category, tags_json
            FROM binder_entries
            """
        ).fetchall()
        now = _now()
        for row in rows:
            category_text = str(row["category"] or "").strip().lower()
            try:
                tags = _normalize_tags(json.loads(str(row["tags_json"] or "[]")))
            except json.JSONDecodeError:
                tags = []
            for tag in tags:
                conn.execute(
                    """
                    INSERT INTO binder_tags (
                        category, tag_name, tag_key, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(category, tag_key) DO UPDATE SET
                        tag_name = excluded.tag_name,
                        updated_at = excluded.updated_at
                    """,
                    (category_text, tag, tag.casefold(), now, now),
                )
        conn.commit()


def ensure_entry(category: str, subject_key: str, display_name: str = "") -> dict:
    init_db()
    category_text = str(category or "").strip().lower()
    key_text = _normalize_subject_key(subject_key)
    display_text = str(display_name or subject_key or "").strip()
    if not category_text or not key_text:
        raise ValueError("Category and subject key are required.")

    now = _now()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM binder_entries
            WHERE category = ? AND subject_key = ?
            LIMIT 1
            """,
            (category_text, key_text),
        ).fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO binder_entries (
                    category, subject_key, display_name, tags_json, created_at, updated_at
                ) VALUES (?, ?, ?, '[]', ?, ?)
                """,
                (category_text, key_text, display_text, now, now),
            )
        elif display_text and str(row["display_name"] or "").strip() != display_text:
            conn.execute(
                """
                UPDATE binder_entries
                SET display_name = ?, updated_at = ?
                WHERE id = ?
                """,
                (display_text, now, int(row["id"])),
            )
        conn.commit()

    entry = get_entry(category_text, key_text)
    if entry is None:
        raise RuntimeError("Failed to create binder entry.")
    ensure_default_sections(category_text, key_text)
    return get_entry(category_text, key_text) or entry


def get_entry(category: str, subject_key: str) -> dict | None:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM binder_entries
            WHERE category = ? AND subject_key = ?
            LIMIT 1
            """,
            (str(category or "").strip().lower(), _normalize_subject_key(subject_key)),
        ).fetchone()
    return _row_to_entry(row)


def ensure_default_sections(category: str, subject_key: str):
    entry = get_entry(category, subject_key)
    if entry is None:
        entry = ensure_entry(category, subject_key, subject_key)
    now = _now()
    with get_connection() as conn:
        existing_names = {
            str(row["name"]).strip().casefold()
            for row in conn.execute(
                "SELECT name FROM binder_sections WHERE entry_id = ?",
                (int(entry["id"]),),
            ).fetchall()
        }
        for index, name in enumerate(DEFAULT_SECTION_NAMES):
            if name.casefold() in existing_names:
                continue
            conn.execute(
                """
                INSERT INTO binder_sections (
                    entry_id, name, content, sort_order, is_default, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (int(entry["id"]), name, DEFAULT_PLACEHOLDER_TEXT, index, now, now),
            )
        conn.commit()


def list_sections(category: str, subject_key: str) -> list[dict]:
    entry = ensure_entry(category, subject_key, subject_key)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM binder_sections
            WHERE entry_id = ?
            ORDER BY sort_order ASC, id ASC
            """,
            (int(entry["id"]),),
        ).fetchall()
    return [_row_to_section(row) for row in rows]


def get_section(category: str, subject_key: str, section_name: str) -> dict | None:
    entry = ensure_entry(category, subject_key, subject_key)
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM binder_sections
            WHERE entry_id = ? AND lower(name) = lower(?)
            LIMIT 1
            """,
            (int(entry["id"]), str(section_name or "").strip()),
        ).fetchone()
    return _row_to_section(row) if row else None


def upsert_section(
    category: str,
    subject_key: str,
    section_name: str,
    content: str,
    *,
    original_name: str | None = None,
) -> dict:
    entry = ensure_entry(category, subject_key, subject_key)
    target_name = str(section_name or "").strip()
    if not target_name:
        raise ValueError("Section name is required.")
    prior_name = str(original_name or target_name).strip()
    now = _now()
    existing = get_section(category, subject_key, prior_name)
    with get_connection() as conn:
        if existing is None:
            row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 1) AS max_sort FROM binder_sections WHERE entry_id = ?",
                (int(entry["id"]),),
            ).fetchone()
            next_order = int(row["max_sort"] or 1) + 1
            conn.execute(
                """
                INSERT INTO binder_sections (
                    entry_id, name, content, sort_order, is_default, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (int(entry["id"]), target_name, str(content or ""), next_order, now, now),
            )
        else:
            new_name = existing["name"] if existing["is_default"] else target_name
            conn.execute(
                """
                UPDATE binder_sections
                SET name = ?, content = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_name, str(content or ""), now, int(existing["id"])),
            )
        conn.execute(
            "UPDATE binder_entries SET updated_at = ? WHERE id = ?",
            (now, int(entry["id"])),
        )
        conn.commit()
    return get_section(category, subject_key, target_name if existing is None or not existing["is_default"] else existing["name"]) or {}


def remove_section(category: str, subject_key: str, section_name: str) -> bool:
    entry = ensure_entry(category, subject_key, subject_key)
    section = get_section(category, subject_key, section_name)
    if section is None or section["is_default"]:
        return False
    now = _now()
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM binder_sections WHERE id = ?",
            (int(section["id"]),),
        )
        conn.execute(
            "UPDATE binder_entries SET updated_at = ? WHERE id = ?",
            (now, int(entry["id"])),
        )
        conn.commit()
    return True


def set_entry_tags(category: str, subject_key: str, tags: list[str] | tuple[str, ...]) -> list[str]:
    entry = ensure_entry(category, subject_key, subject_key)
    normalized = _normalize_tags(list(tags))
    now = _now()
    with get_connection() as conn:
        for tag in normalized:
            conn.execute(
                """
                INSERT INTO binder_tags (
                    category, tag_name, tag_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(category, tag_key) DO UPDATE SET
                    tag_name = excluded.tag_name,
                    updated_at = excluded.updated_at
                """,
                (str(category or "").strip().lower(), tag, tag.casefold(), now, now),
            )
        conn.execute(
            """
            UPDATE binder_entries
            SET tags_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (json.dumps(normalized), now, int(entry["id"])),
        )
        conn.commit()
    return normalized


def get_entry_tags(category: str, subject_key: str) -> list[str]:
    entry = ensure_entry(category, subject_key, subject_key)
    return list(entry.get("tags") or [])


def get_tags_map(category: str, subject_keys: list[str] | tuple[str, ...]) -> dict[str, list[str]]:
    init_db()
    category_text = str(category or "").strip().lower()
    normalized_keys = [_normalize_subject_key(key) for key in subject_keys if str(key or "").strip()]
    if not normalized_keys:
        return {}
    placeholders = ",".join("?" for _ in normalized_keys)
    params: list[str] = [category_text, *normalized_keys]
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT subject_key, tags_json
            FROM binder_entries
            WHERE category = ? AND subject_key IN ({placeholders})
            """,
            params,
        ).fetchall()
    result: dict[str, list[str]] = {}
    for row in rows:
        try:
            result[str(row["subject_key"])] = _normalize_tags(json.loads(str(row["tags_json"] or "[]")))
        except json.JSONDecodeError:
            result[str(row["subject_key"])] = []
    return result


def list_distinct_tags(category: str) -> list[str]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT tag_name
            FROM binder_tags
            WHERE category = ?
            ORDER BY lower(tag_name) ASC, tag_name ASC
            """,
            (str(category or "").strip().lower(),),
        ).fetchall()
    return _normalize_tags([str(row["tag_name"] or "").strip() for row in rows])


def ensure_binder_tags(category: str, tags: list[str] | tuple[str, ...]) -> list[str]:
    init_db()
    normalized = _normalize_tags(list(tags))
    category_text = str(category or "").strip().lower()
    if not normalized:
        return []
    now = _now()
    with get_connection() as conn:
        for tag in normalized:
            conn.execute(
                """
                INSERT INTO binder_tags (
                    category, tag_name, tag_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(category, tag_key) DO UPDATE SET
                    tag_name = excluded.tag_name,
                    updated_at = excluded.updated_at
                """,
                (category_text, tag, tag.casefold(), now, now),
            )
        conn.commit()
    return normalized


def remove_binder_tag(category: str, tag_name: str) -> bool:
    init_db()
    category_text = str(category or "").strip().lower()
    cleaned = str(tag_name or "").strip()
    if not cleaned:
        return False
    tag_key = cleaned.casefold()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id
            FROM binder_tags
            WHERE category = ? AND tag_key = ?
            LIMIT 1
            """,
            (category_text, tag_key),
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            "DELETE FROM binder_tags WHERE id = ?",
            (int(row["id"]),),
        )
        entry_rows = conn.execute(
            """
            SELECT id, tags_json
            FROM binder_entries
            WHERE category = ?
            """,
            (category_text,),
        ).fetchall()
        now = _now()
        for entry_row in entry_rows:
            try:
                tags = _normalize_tags(json.loads(str(entry_row["tags_json"] or "[]")))
            except json.JSONDecodeError:
                tags = []
            filtered = [tag for tag in tags if tag.casefold() != tag_key]
            if filtered == tags:
                continue
            conn.execute(
                """
                UPDATE binder_entries
                SET tags_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(filtered), now, int(entry_row["id"])),
            )
        conn.commit()
    return True
