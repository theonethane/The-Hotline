import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional
import openpyxl

from database_paths import BASE_DIR, STORY_ARC_STORAGE_DB


DB_PATH = STORY_ARC_STORAGE_DB
WORKSHEET_NAME = "Story Arcs"
WORKBOOK_PATH = os.path.join(str(BASE_DIR), "CONTROL Master Sheet.xlsx")
STORY_ARC_HEADERS = [
    "Name",
    "Creator",
    "Alert User IDs",
    "Dev Thread ID",
    "Thread ID",
    "Description",
    "Arc Status",
    "Progress Text",
    "Thread Topics",
    "Icon",
    "Embed Color",
    "Current Progress",
    "Max Progress",
    "Current Goalpost",
    "Progress Scaling",
    "Mission Value",
    "Thread Value",
    "Voice Value",
    "Max Goalpost",
    "Goalpost 1 Name",
    "Goalpost 1 Description",
    "Goalpost 1 Active",
    "Goalpost 1 Progress",
    "Goalpost 1 Complete",
    "Goalpost 2 Name",
    "Goalpost 2 Description",
    "Goalpost 2 Active",
    "Goalpost 2 Progress",
    "Goalpost 2 Complete",
    "Goalpost 3 Name",
    "Goalpost 3 Description",
    "Goalpost 3 Active",
    "Goalpost 3 Progress",
    "Goalpost 3 Complete",
    "Goalpost 4 Name",
    "Goalpost 4 Description",
    "Goalpost 4 Active",
    "Goalpost 4 Progress",
    "Goalpost 4 Complete",
    "Goalpost 5 Name",
    "Goalpost 5 Description",
    "Goalpost 5 Active",
    "Goalpost 5 Progress",
    "Goalpost 5 Complete",
    "Goalpost 6 Name",
    "Goalpost 6 Description",
    "Goalpost 6 Active",
    "Goalpost 6 Progress",
    "Goalpost 6 Complete",
    "Goalpost 7 Name",
    "Goalpost 7 Description",
    "Goalpost 7 Active",
    "Goalpost 7 Progress",
    "Goalpost 7 Complete",
    "Ending Name",
    "Ending Message",
    "Dev Thread Message ID",
    "Thread Message ID",
    "Pending Goalpost Announcement",
    "Pending Goalpost Alert Message ID",
]
BASE_STORY_ARC_HEADERS = [header for header in STORY_ARC_HEADERS if header not in {"Creator", "Alert User IDs"}]
LEGACY_STORY_ARC_HEADER_COUNT = len(BASE_STORY_ARC_HEADERS) - 2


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


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS story_arcs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                dev_thread_id TEXT NOT NULL DEFAULT '',
                arc_status TEXT NOT NULL DEFAULT '',
                row_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def normalize_story_arc_row_values(row_values: list[str]) -> list[str]:
    values = list(row_values)

    current_without_message_ids = LEGACY_STORY_ARC_HEADER_COUNT - 2
    legacy_without_dev_and_progression = current_without_message_ids - 3
    legacy_without_dev_only = current_without_message_ids - 1
    legacy_without_progression_only = current_without_message_ids - 2

    if len(values) == legacy_without_dev_and_progression:
        values.insert(BASE_STORY_ARC_HEADERS.index("Dev Thread ID"), "")
        insert_at = BASE_STORY_ARC_HEADERS.index("Mission Value")
        values[insert_at:insert_at] = ["1", "1", "1"]
    elif len(values) == legacy_without_dev_only:
        values.insert(BASE_STORY_ARC_HEADERS.index("Dev Thread ID"), "")
    elif len(values) == legacy_without_progression_only:
        insert_at = BASE_STORY_ARC_HEADERS.index("Mission Value")
        values[insert_at:insert_at] = ["1", "1", "1"]

    if len(values) == LEGACY_STORY_ARC_HEADER_COUNT:
        values += ["", ""]

    if len(values) == len(BASE_STORY_ARC_HEADERS):
        values[1:1] = ["", ""]

    if len(values) < len(STORY_ARC_HEADERS):
        values += [""] * (len(STORY_ARC_HEADERS) - len(values))
    else:
        values = values[:len(STORY_ARC_HEADERS)]

    return [str(value or "") for value in values]


def row_values_to_map(row_values: list[str]) -> dict:
    normalized = normalize_story_arc_row_values(row_values)
    return dict(zip(STORY_ARC_HEADERS, normalized))


def row_map_to_values(row_map: dict) -> list[str]:
    return [str(row_map.get(header, "") or "") for header in STORY_ARC_HEADERS]


def _row_to_record(row: sqlite3.Row) -> dict:
    try:
        row_map = json.loads(str(row["row_json"] or "{}"))
    except json.JSONDecodeError:
        row_map = {}
    normalized = row_values_to_map(row_map_to_values(row_map))
    normalized["__row_id"] = int(row["id"])
    return normalized


def import_story_arcs_from_sheet():
    init_db()
    if not os.path.exists(WORKBOOK_PATH):
        return
    workbook = openpyxl.load_workbook(WORKBOOK_PATH, read_only=True, data_only=True)
    try:
        worksheet = workbook[WORKSHEET_NAME]
        values = [
            ["" if value is None else str(value) for value in list(row or [])]
            for row in worksheet.iter_rows(values_only=True)
        ]
    finally:
        workbook.close()
    rows = values[1:] if values else []
    now = _now()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM story_arcs")
        for row_values in rows:
            row_map = row_values_to_map(row_values)
            name = str(row_map.get("Name", "")).strip()
            if not name:
                continue
            cur.execute(
                """
                INSERT INTO story_arcs (name, dev_thread_id, arc_status, row_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    name,
                    str(row_map.get("Dev Thread ID", "")).strip(),
                    str(row_map.get("Arc Status", "")).strip().upper(),
                    json.dumps(row_map),
                    now,
                ),
            )
        conn.commit()


def bootstrap_story_arc_data():
    init_db()
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS count FROM story_arcs").fetchone()
        count = int(row["count"]) if row else 0
    if count == 0:
        import_story_arcs_from_sheet()


def list_story_arc_records() -> list[dict]:
    bootstrap_story_arc_data()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM story_arcs ORDER BY lower(name), id"
        ).fetchall()
    return [_row_to_record(row) for row in rows]


def list_story_arc_choices() -> list[tuple[str, str, int]]:
    return [
        (
            str(record.get("Name", "")).strip(),
            str(record.get("Arc Status", "")).strip().upper(),
            int(record.get("__row_id", 0)),
        )
        for record in list_story_arc_records()
        if str(record.get("Name", "")).strip()
    ]


def get_story_arc_record_by_name(name: str) -> Optional[dict]:
    bootstrap_story_arc_data()
    target = str(name or "").strip().lower()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM story_arcs WHERE lower(name) = ? LIMIT 1",
            (target,),
        ).fetchone()
    return _row_to_record(row) if row else None


def get_story_arc_record_by_id(row_id: int) -> Optional[dict]:
    bootstrap_story_arc_data()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM story_arcs WHERE id = ? LIMIT 1",
            (int(row_id),),
        ).fetchone()
    return _row_to_record(row) if row else None


def get_story_arc_record_by_dev_thread_id(dev_thread_id: str) -> Optional[dict]:
    bootstrap_story_arc_data()
    target = str(dev_thread_id or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM story_arcs WHERE dev_thread_id = ? LIMIT 1",
            (target,),
        ).fetchone()
    return _row_to_record(row) if row else None


def save_story_arc_record(row_map: dict, row_id: Optional[int] = None) -> int:
    init_db()
    normalized = row_values_to_map(row_map_to_values(row_map))
    name = str(normalized.get("Name", "")).strip()
    if not name:
        raise ValueError("Story arc name is required.")

    existing = get_story_arc_record_by_name(name)
    existing_id = int(existing.get("__row_id", 0)) if existing else 0
    target_id = int(row_id or 0) or existing_id

    with get_connection() as conn:
        cur = conn.cursor()
        if target_id:
            cur.execute(
                """
                UPDATE story_arcs
                SET name = ?, dev_thread_id = ?, arc_status = ?, row_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    str(normalized.get("Dev Thread ID", "")).strip(),
                    str(normalized.get("Arc Status", "")).strip().upper(),
                    json.dumps(normalized),
                    _now(),
                    target_id,
                ),
            )
            if cur.rowcount == 0:
                cur.execute(
                    """
                    INSERT INTO story_arcs (name, dev_thread_id, arc_status, row_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        name,
                        str(normalized.get("Dev Thread ID", "")).strip(),
                        str(normalized.get("Arc Status", "")).strip().upper(),
                        json.dumps(normalized),
                        _now(),
                    ),
                )
                target_id = int(cur.lastrowid)
        else:
            cur.execute(
                """
                INSERT INTO story_arcs (name, dev_thread_id, arc_status, row_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    name,
                    str(normalized.get("Dev Thread ID", "")).strip(),
                    str(normalized.get("Arc Status", "")).strip().upper(),
                    json.dumps(normalized),
                    _now(),
                ),
            )
            target_id = int(cur.lastrowid)
        conn.commit()

    return target_id


def delete_story_arc_record(row_id: int) -> bool:
    init_db()
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM story_arcs WHERE id = ?", (int(row_id),))
        conn.commit()
    return bool(cur.rowcount)
