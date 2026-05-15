import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from database_paths import POST_STORAGE_DB

DB_PATH = POST_STORAGE_DB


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


def _normalize_tags(tags) -> list[str]:
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = [tags]
    if not isinstance(tags, (list, tuple)):
        tags = []

    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        value = str(tag or "").strip()
        if not value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(value)
    return cleaned


def _tags_json(tags) -> str:
    return json.dumps(_normalize_tags(tags), ensure_ascii=True)


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bond_records (
                source_name TEXT NOT NULL,
                target_name TEXT NOT NULL,
                bond_value INTEGER NOT NULL DEFAULT 0,
                quick_bond INTEGER NOT NULL DEFAULT 0,
                tags_json TEXT NOT NULL DEFAULT '[]',
                notes_text TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (source_name, target_name)
            )
            """
        )
        columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(bond_records)").fetchall()
        }
        if "tags_json" not in columns:
            conn.execute("ALTER TABLE bond_records ADD COLUMN tags_json TEXT NOT NULL DEFAULT '[]'")
        if "notes_text" not in columns:
            conn.execute("ALTER TABLE bond_records ADD COLUMN notes_text TEXT NOT NULL DEFAULT ''")
        if "quick_bond" not in columns:
            conn.execute("ALTER TABLE bond_records ADD COLUMN quick_bond INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            """
            UPDATE bond_records
            SET tags_json = '[]'
            WHERE tags_json IS NULL OR trim(tags_json) = ''
            """
        )
        conn.execute(
            """
            UPDATE bond_records
            SET notes_text = ''
            WHERE notes_text IS NULL
            """
        )
        conn.execute(
            """
            UPDATE bond_records
            SET quick_bond = 0
            WHERE quick_bond IS NULL
            """
        )
        conn.commit()


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "source_name": str(row["source_name"]),
        "target_name": str(row["target_name"]),
        "bond_value": int(row["bond_value"] or 0),
        "is_quick": bool(int(row["quick_bond"] or 0)),
        "tags": _normalize_tags(row["tags_json"]),
        "notes": str(row["notes_text"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def get_bond_record(source_name: str, target_name: str) -> dict | None:
    init_db()
    source = str(source_name or "").strip()
    target = str(target_name or "").strip()
    if not source or not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT source_name, target_name, bond_value, quick_bond, tags_json, notes_text, updated_at
            FROM bond_records
            WHERE lower(source_name) = lower(?)
              AND lower(target_name) = lower(?)
            LIMIT 1
            """,
            (source, target),
        ).fetchone()
    return _row_to_dict(row) if row else None


def get_bond_value(source_name: str, target_name: str) -> int:
    record = get_bond_record(source_name, target_name)
    return int(record["bond_value"]) if record else 0


def upsert_bond_record(source_name: str, target_name: str, value: int, tags=None, notes=None, quick_bond=None):
    init_db()
    source = str(source_name or "").strip()
    target = str(target_name or "").strip()
    if not source or not target:
        return

    existing = get_bond_record(source, target)
    tag_values = _normalize_tags(tags if tags is not None else (existing or {}).get("tags", []))
    notes_value = str(notes if notes is not None else (existing or {}).get("notes", "") or "")
    bond_value = max(0, min(3, int(value)))
    quick_value = 1 if bool((existing or {}).get("is_quick")) else 0
    if quick_bond is not None:
        quick_value = 1 if bool(quick_bond) else 0

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO bond_records (source_name, target_name, bond_value, quick_bond, tags_json, notes_text, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_name, target_name) DO UPDATE SET
                bond_value = excluded.bond_value,
                quick_bond = excluded.quick_bond,
                tags_json = excluded.tags_json,
                notes_text = excluded.notes_text,
                updated_at = excluded.updated_at
            """,
            (source, target, bond_value, quick_value, _tags_json(tag_values), notes_value, _now()),
        )
        conn.commit()


def set_bond_value(source_name: str, target_name: str, value: int):
    upsert_bond_record(source_name, target_name, value)


def set_bond_tags(source_name: str, target_name: str, tags):
    existing = get_bond_record(source_name, target_name)
    bond_value = int((existing or {}).get("bond_value", 0))
    upsert_bond_record(source_name, target_name, bond_value, tags, (existing or {}).get("notes", ""))


def set_bond_notes(source_name: str, target_name: str, notes: str):
    existing = get_bond_record(source_name, target_name)
    bond_value = int((existing or {}).get("bond_value", 0))
    upsert_bond_record(source_name, target_name, bond_value, (existing or {}).get("tags", []), notes)


def set_bond_quick(source_name: str, target_name: str, is_quick: bool):
    existing = get_bond_record(source_name, target_name)
    bond_value = int((existing or {}).get("bond_value", 0))
    upsert_bond_record(
        source_name,
        target_name,
        bond_value,
        (existing or {}).get("tags", []),
        (existing or {}).get("notes", ""),
        quick_bond=bool(is_quick),
    )


def delete_bond_record(source_name: str, target_name: str) -> bool:
    init_db()
    source = str(source_name or "").strip()
    target = str(target_name or "").strip()
    if not source or not target:
        return False
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM bond_records
            WHERE lower(source_name) = lower(?)
              AND lower(target_name) = lower(?)
            """,
            (source, target),
        )
        conn.commit()
        return cur.rowcount > 0


def rename_character_bonds(old_name: str, new_name: str) -> int:
    init_db()
    source = str(old_name or "").strip()
    target = str(new_name or "").strip()
    if not source or not target:
        return 0
    if source.casefold() == target.casefold():
        return 0
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT source_name, target_name, bond_value, quick_bond, tags_json, notes_text
            FROM bond_records
            WHERE lower(source_name) = lower(?)
               OR lower(target_name) = lower(?)
            """,
            (source, source),
        ).fetchall()
        if not rows:
            return 0
        conn.execute(
            """
            DELETE FROM bond_records
            WHERE lower(source_name) = lower(?)
               OR lower(target_name) = lower(?)
            """,
            (source, source),
        )
        for row in rows:
            next_source = target if str(row["source_name"] or "").strip().casefold() == source.casefold() else str(row["source_name"] or "").strip()
            next_target = target if str(row["target_name"] or "").strip().casefold() == source.casefold() else str(row["target_name"] or "").strip()
            conn.execute(
                """
                INSERT INTO bond_records (source_name, target_name, bond_value, quick_bond, tags_json, notes_text, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_name, target_name) DO UPDATE SET
                    bond_value = excluded.bond_value,
                    quick_bond = excluded.quick_bond,
                    tags_json = excluded.tags_json,
                    notes_text = excluded.notes_text,
                    updated_at = excluded.updated_at
                """,
                (
                    next_source,
                    next_target,
                    int(row["bond_value"] or 0),
                    int(row["quick_bond"] or 0),
                    str(row["tags_json"] or "[]"),
                    str(row["notes_text"] or ""),
                    _now(),
                ),
            )
        conn.commit()
    return len(rows)


def delete_character_bonds(name: str) -> int:
    init_db()
    target = str(name or "").strip()
    if not target:
        return 0
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM bond_records
            WHERE lower(source_name) = lower(?)
               OR lower(target_name) = lower(?)
            """,
            (target, target),
        )
        conn.commit()
        return cur.rowcount


def list_bonds(source_name: str, include_zero: bool = True) -> list[dict]:
    init_db()
    source = str(source_name or "").strip()
    if not source:
        return []
    query = """
        SELECT source_name, target_name, bond_value, quick_bond, tags_json, notes_text, updated_at
        FROM bond_records
        WHERE lower(source_name) = lower(?)
    """
    params = [source]
    if not include_zero:
        query += " AND bond_value > 0"
    query += " ORDER BY lower(target_name)"
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(row) for row in rows]


def list_active_bonds(source_name: str) -> list[dict]:
    return list_bonds(source_name, include_zero=False)
