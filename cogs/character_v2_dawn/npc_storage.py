from __future__ import annotations

import json
import os
import sqlite3
import openpyxl
from contextlib import contextmanager
from datetime import datetime, timezone

from database_paths import BASE_DIR, CHARACTER_V2_DAWN_NPCS_DB
from .reference_data import REFERENCE_ANTAGONIST_EDGES, REFERENCE_NPC_MODIFIERS, REFERENCE_NPC_TYPES


NPC_DB_PATH = CHARACTER_V2_DAWN_NPCS_DB
MASTER_WORKBOOK_PATH = os.path.join(str(BASE_DIR), "CONTROL Master Sheet.xlsx")
MASTER_SHEET_SYNC_TTL_SECONDS = 300
_MASTER_SHEET_SYNC_AT = 0.0


@contextmanager
def get_connection():
    conn = sqlite3.connect(NPC_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_dump(value) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _json_load_list(raw_value: str) -> list:
    try:
        loaded = json.loads(str(raw_value or "[]"))
    except Exception:
        return []
    return loaded if isinstance(loaded, list) else []


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_antagonist_edges (
        edge_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '',
        source_page INTEGER NOT NULL DEFAULT 0,
        defense_reaction_name TEXT NOT NULL DEFAULT '',
        defense_reaction_description TEXT NOT NULL DEFAULT '',
        start_of_turn_name TEXT NOT NULL DEFAULT '',
        start_of_turn_description TEXT NOT NULL DEFAULT '',
        phase_change_name TEXT NOT NULL DEFAULT '',
        phase_change_description TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_npc_types (
        type_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        role_group TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '',
        source_page INTEGER NOT NULL DEFAULT 0,
        base_health TEXT NOT NULL DEFAULT '',
        health_multiplier TEXT NOT NULL DEFAULT '',
        base_speed TEXT NOT NULL DEFAULT '',
        speed_tier TEXT NOT NULL DEFAULT '',
        base_armor TEXT NOT NULL DEFAULT '',
        armor_multiplier TEXT NOT NULL DEFAULT '',
        passive_text TEXT NOT NULL DEFAULT '',
        action_name TEXT NOT NULL DEFAULT '',
        action_description TEXT NOT NULL DEFAULT '',
        attack_name TEXT NOT NULL DEFAULT '',
        attack_description TEXT NOT NULL DEFAULT '',
        attack_reward TEXT NOT NULL DEFAULT '',
        ace_name TEXT NOT NULL DEFAULT '',
        ace_tier TEXT NOT NULL DEFAULT '',
        ace_description TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_npc_modifiers (
        modifier_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        modifier_kind TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '',
        source_page INTEGER NOT NULL DEFAULT 0,
        modifier_type TEXT NOT NULL DEFAULT '',
        passive_text TEXT NOT NULL DEFAULT '',
        npc_effect TEXT NOT NULL DEFAULT '',
        base_speed TEXT NOT NULL DEFAULT '',
        speed_multiplier TEXT NOT NULL DEFAULT '',
        base_armor TEXT NOT NULL DEFAULT '',
        armor_multiplier TEXT NOT NULL DEFAULT '',
        passive_effect TEXT NOT NULL DEFAULT '',
        attack_description TEXT NOT NULL DEFAULT '',
        attack_reward TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_npcs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL DEFAULT '',
        tier INTEGER NOT NULL DEFAULT 1,
        npc_type_key TEXT NOT NULL DEFAULT '',
        antagonist_edge_key TEXT NOT NULL DEFAULT '',
        modifier_keys_json TEXT NOT NULL DEFAULT '[]',
        is_antagonist INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(name)
    )
    """,
]

EXTRA_COLUMNS = {
    "dawn_reference_antagonist_edges": [
        ("defense_reaction_name", "TEXT NOT NULL DEFAULT ''"),
        ("defense_reaction_description", "TEXT NOT NULL DEFAULT ''"),
        ("start_of_turn_name", "TEXT NOT NULL DEFAULT ''"),
        ("start_of_turn_description", "TEXT NOT NULL DEFAULT ''"),
        ("phase_change_name", "TEXT NOT NULL DEFAULT ''"),
        ("phase_change_description", "TEXT NOT NULL DEFAULT ''"),
    ],
    "dawn_reference_npc_types": [
        ("base_health", "TEXT NOT NULL DEFAULT ''"),
        ("health_multiplier", "TEXT NOT NULL DEFAULT ''"),
        ("base_speed", "TEXT NOT NULL DEFAULT ''"),
        ("speed_tier", "TEXT NOT NULL DEFAULT ''"),
        ("base_armor", "TEXT NOT NULL DEFAULT ''"),
        ("armor_multiplier", "TEXT NOT NULL DEFAULT ''"),
        ("passive_text", "TEXT NOT NULL DEFAULT ''"),
        ("action_name", "TEXT NOT NULL DEFAULT ''"),
        ("action_description", "TEXT NOT NULL DEFAULT ''"),
        ("attack_name", "TEXT NOT NULL DEFAULT ''"),
        ("attack_description", "TEXT NOT NULL DEFAULT ''"),
        ("attack_reward", "TEXT NOT NULL DEFAULT ''"),
        ("ace_name", "TEXT NOT NULL DEFAULT ''"),
        ("ace_tier", "TEXT NOT NULL DEFAULT ''"),
        ("ace_description", "TEXT NOT NULL DEFAULT ''"),
    ],
    "dawn_reference_npc_modifiers": [
        ("modifier_type", "TEXT NOT NULL DEFAULT ''"),
        ("passive_text", "TEXT NOT NULL DEFAULT ''"),
        ("npc_effect", "TEXT NOT NULL DEFAULT ''"),
        ("base_speed", "TEXT NOT NULL DEFAULT ''"),
        ("speed_multiplier", "TEXT NOT NULL DEFAULT ''"),
        ("base_armor", "TEXT NOT NULL DEFAULT ''"),
        ("armor_multiplier", "TEXT NOT NULL DEFAULT ''"),
        ("passive_effect", "TEXT NOT NULL DEFAULT ''"),
        ("attack_description", "TEXT NOT NULL DEFAULT ''"),
        ("attack_reward", "TEXT NOT NULL DEFAULT ''"),
    ],
}


def _normalize_key(value: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in str(value or "").strip()).strip("_")


def _clean_text(value: object) -> str:
    return str(value or "").strip()


def _ensure_extra_columns(conn: sqlite3.Connection) -> None:
    for table_name, columns in EXTRA_COLUMNS.items():
        existing_columns = {
            str(row["name"]).strip().casefold()
            for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        for column_name, column_spec in columns:
            if column_name.casefold() in existing_columns:
                continue
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_spec}")


def init_db() -> None:
    with get_connection() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        _ensure_extra_columns(conn)
        _seed_reference_data(conn)
        conn.commit()


def _seed_reference_data(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ANTAGONIST_EDGES:
        conn.execute(
            """
            INSERT INTO dawn_reference_antagonist_edges (
                edge_key, display_name, summary, source_page,
                defense_reaction_name, defense_reaction_description,
                start_of_turn_name, start_of_turn_description,
                phase_change_name, phase_change_description,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(edge_key) DO UPDATE SET
                display_name = excluded.display_name,
                summary = excluded.summary,
                source_page = excluded.source_page,
                defense_reaction_name = CASE WHEN excluded.defense_reaction_name <> '' THEN excluded.defense_reaction_name ELSE dawn_reference_antagonist_edges.defense_reaction_name END,
                defense_reaction_description = CASE WHEN excluded.defense_reaction_description <> '' THEN excluded.defense_reaction_description ELSE dawn_reference_antagonist_edges.defense_reaction_description END,
                start_of_turn_name = CASE WHEN excluded.start_of_turn_name <> '' THEN excluded.start_of_turn_name ELSE dawn_reference_antagonist_edges.start_of_turn_name END,
                start_of_turn_description = CASE WHEN excluded.start_of_turn_description <> '' THEN excluded.start_of_turn_description ELSE dawn_reference_antagonist_edges.start_of_turn_description END,
                phase_change_name = CASE WHEN excluded.phase_change_name <> '' THEN excluded.phase_change_name ELSE dawn_reference_antagonist_edges.phase_change_name END,
                phase_change_description = CASE WHEN excluded.phase_change_description <> '' THEN excluded.phase_change_description ELSE dawn_reference_antagonist_edges.phase_change_description END,
                updated_at = excluded.updated_at
            """,
            (
                row["edge_key"],
                row["display_name"],
                row.get("summary", ""),
                int(row.get("source_page", 0) or 0),
                "",
                "",
                "",
                "",
                "",
                "",
                now,
            ),
        )
    for row in REFERENCE_NPC_TYPES:
        conn.execute(
            """
            INSERT INTO dawn_reference_npc_types (
                type_key, display_name, role_group, summary, source_page,
                base_health, health_multiplier, base_speed, speed_tier, base_armor, armor_multiplier,
                passive_text, action_name, action_description,
                attack_name, attack_description, attack_reward,
                ace_name, ace_tier, ace_description,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(type_key) DO UPDATE SET
                display_name = excluded.display_name,
                role_group = excluded.role_group,
                summary = excluded.summary,
                source_page = excluded.source_page,
                base_health = CASE WHEN excluded.base_health <> '' THEN excluded.base_health ELSE dawn_reference_npc_types.base_health END,
                health_multiplier = CASE WHEN excluded.health_multiplier <> '' THEN excluded.health_multiplier ELSE dawn_reference_npc_types.health_multiplier END,
                base_speed = CASE WHEN excluded.base_speed <> '' THEN excluded.base_speed ELSE dawn_reference_npc_types.base_speed END,
                speed_tier = CASE WHEN excluded.speed_tier <> '' THEN excluded.speed_tier ELSE dawn_reference_npc_types.speed_tier END,
                base_armor = CASE WHEN excluded.base_armor <> '' THEN excluded.base_armor ELSE dawn_reference_npc_types.base_armor END,
                armor_multiplier = CASE WHEN excluded.armor_multiplier <> '' THEN excluded.armor_multiplier ELSE dawn_reference_npc_types.armor_multiplier END,
                passive_text = CASE WHEN excluded.passive_text <> '' THEN excluded.passive_text ELSE dawn_reference_npc_types.passive_text END,
                action_name = CASE WHEN excluded.action_name <> '' THEN excluded.action_name ELSE dawn_reference_npc_types.action_name END,
                action_description = CASE WHEN excluded.action_description <> '' THEN excluded.action_description ELSE dawn_reference_npc_types.action_description END,
                attack_name = CASE WHEN excluded.attack_name <> '' THEN excluded.attack_name ELSE dawn_reference_npc_types.attack_name END,
                attack_description = CASE WHEN excluded.attack_description <> '' THEN excluded.attack_description ELSE dawn_reference_npc_types.attack_description END,
                attack_reward = CASE WHEN excluded.attack_reward <> '' THEN excluded.attack_reward ELSE dawn_reference_npc_types.attack_reward END,
                ace_name = CASE WHEN excluded.ace_name <> '' THEN excluded.ace_name ELSE dawn_reference_npc_types.ace_name END,
                ace_tier = CASE WHEN excluded.ace_tier <> '' THEN excluded.ace_tier ELSE dawn_reference_npc_types.ace_tier END,
                ace_description = CASE WHEN excluded.ace_description <> '' THEN excluded.ace_description ELSE dawn_reference_npc_types.ace_description END,
                updated_at = excluded.updated_at
            """,
            (
                row["type_key"],
                row["display_name"],
                row.get("role_group", ""),
                row.get("summary", ""),
                int(row.get("source_page", 0) or 0),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                now,
            ),
        )
    for row in REFERENCE_NPC_MODIFIERS:
        conn.execute(
            """
            INSERT INTO dawn_reference_npc_modifiers (
                modifier_key, display_name, modifier_kind, summary, source_page,
                modifier_type, passive_text, npc_effect,
                base_speed, speed_multiplier, base_armor, armor_multiplier,
                passive_effect, attack_description, attack_reward,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(modifier_key) DO UPDATE SET
                display_name = excluded.display_name,
                modifier_kind = excluded.modifier_kind,
                summary = excluded.summary,
                source_page = excluded.source_page,
                modifier_type = CASE WHEN excluded.modifier_type <> '' THEN excluded.modifier_type ELSE dawn_reference_npc_modifiers.modifier_type END,
                passive_text = CASE WHEN excluded.passive_text <> '' THEN excluded.passive_text ELSE dawn_reference_npc_modifiers.passive_text END,
                npc_effect = CASE WHEN excluded.npc_effect <> '' THEN excluded.npc_effect ELSE dawn_reference_npc_modifiers.npc_effect END,
                base_speed = CASE WHEN excluded.base_speed <> '' THEN excluded.base_speed ELSE dawn_reference_npc_modifiers.base_speed END,
                speed_multiplier = CASE WHEN excluded.speed_multiplier <> '' THEN excluded.speed_multiplier ELSE dawn_reference_npc_modifiers.speed_multiplier END,
                base_armor = CASE WHEN excluded.base_armor <> '' THEN excluded.base_armor ELSE dawn_reference_npc_modifiers.base_armor END,
                armor_multiplier = CASE WHEN excluded.armor_multiplier <> '' THEN excluded.armor_multiplier ELSE dawn_reference_npc_modifiers.armor_multiplier END,
                passive_effect = CASE WHEN excluded.passive_effect <> '' THEN excluded.passive_effect ELSE dawn_reference_npc_modifiers.passive_effect END,
                attack_description = CASE WHEN excluded.attack_description <> '' THEN excluded.attack_description ELSE dawn_reference_npc_modifiers.attack_description END,
                attack_reward = CASE WHEN excluded.attack_reward <> '' THEN excluded.attack_reward ELSE dawn_reference_npc_modifiers.attack_reward END,
                updated_at = excluded.updated_at
            """,
            (
                row["modifier_key"],
                row["display_name"],
                row.get("modifier_kind", ""),
                row.get("summary", ""),
                int(row.get("source_page", 0) or 0),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                now,
            ),
        )
    _seed_sheet_reference_details(conn)


def _seed_sheet_reference_details(conn: sqlite3.Connection) -> None:
    global _MASTER_SHEET_SYNC_AT
    now_ts = datetime.now(timezone.utc).timestamp()
    if _MASTER_SHEET_SYNC_AT and (now_ts - _MASTER_SHEET_SYNC_AT) < MASTER_SHEET_SYNC_TTL_SECONDS:
        return

    def _worksheet_records(title: str) -> list[dict]:
        if not os.path.exists(MASTER_WORKBOOK_PATH):
            return []
        workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=True, data_only=True)
        try:
            worksheet = workbook[title]
            values = list(worksheet.iter_rows(values_only=True))
        except Exception:
            workbook.close()
            return []
        finally:
            try:
                workbook.close()
            except Exception:
                pass
        if not values:
            return []
        headers = [str(value or "").strip() for value in list(values[0] or [])]
        records: list[dict] = []
        for row in values[1:]:
            entry = {}
            for index, header in enumerate(headers):
                if not header:
                    continue
                entry[header] = "" if index >= len(row) or row[index] is None else str(row[index]).strip()
            records.append(entry)
        return records

    now = _now()

    for row in _worksheet_records("NPC"):
        display_name = _clean_text(row.get("Name", ""))
        if not display_name:
            continue
        role_group = _clean_text(row.get("NPC Type", ""))
        type_key = _normalize_key(display_name)
        passive_text = _clean_text(row.get("Passive", ""))
        action_name = _clean_text(row.get("Action Name", ""))
        action_description = _clean_text(row.get("Action Description", ""))
        attack_name = _clean_text(row.get("Attack Name", ""))
        attack_description = _clean_text(row.get("Attack Description", ""))
        attack_reward = _clean_text(row.get("Attack Reward", ""))
        ace_name = _clean_text(row.get("Ace Name", ""))
        ace_tier = _clean_text(row.get("Ace Tier", ""))
        ace_description = _clean_text(row.get("Ace Description", ""))
        summary = passive_text or attack_description or action_description
        conn.execute(
            """
            INSERT INTO dawn_reference_npc_types (
                type_key, display_name, role_group, summary, source_page,
                base_health, health_multiplier, base_speed, speed_tier, base_armor, armor_multiplier,
                passive_text, action_name, action_description,
                attack_name, attack_description, attack_reward,
                ace_name, ace_tier, ace_description,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(type_key) DO UPDATE SET
                display_name = excluded.display_name,
                role_group = excluded.role_group,
                summary = excluded.summary,
                base_health = excluded.base_health,
                health_multiplier = excluded.health_multiplier,
                base_speed = excluded.base_speed,
                speed_tier = excluded.speed_tier,
                base_armor = excluded.base_armor,
                armor_multiplier = excluded.armor_multiplier,
                passive_text = excluded.passive_text,
                action_name = excluded.action_name,
                action_description = excluded.action_description,
                attack_name = excluded.attack_name,
                attack_description = excluded.attack_description,
                attack_reward = excluded.attack_reward,
                ace_name = excluded.ace_name,
                ace_tier = excluded.ace_tier,
                ace_description = excluded.ace_description,
                updated_at = excluded.updated_at
            """,
            (
                type_key,
                display_name,
                role_group,
                summary,
                0,
                _clean_text(row.get("Base Health", "")),
                _clean_text(row.get("Health Multiplier", "")),
                _clean_text(row.get("Speed", "")),
                _clean_text(row.get("Speed Tier", "")),
                _clean_text(row.get("Base Armor", "")),
                _clean_text(row.get("Armor Multiplier", "")),
                passive_text,
                action_name,
                action_description,
                attack_name,
                attack_description,
                attack_reward,
                ace_name,
                ace_tier,
                ace_description,
                now,
            ),
        )

    for row in _worksheet_records("Antagonist"):
        display_name = _clean_text(row.get("Antagonist Name", ""))
        if not display_name:
            continue
        edge_key = _normalize_key(display_name)
        defense_reaction_name = _clean_text(row.get("Defense Reaction Name", ""))
        defense_reaction_description = _clean_text(row.get("Defense reaction description", ""))
        start_of_turn_name = _clean_text(row.get("Start of Turn Name", ""))
        start_of_turn_description = _clean_text(row.get("Start of turn description", ""))
        phase_change_name = _clean_text(row.get("Phase Change", ""))
        phase_change_description = _clean_text(row.get("Phase change description", ""))
        summary = defense_reaction_description or start_of_turn_description or phase_change_description
        conn.execute(
            """
            INSERT INTO dawn_reference_antagonist_edges (
                edge_key, display_name, summary, source_page,
                defense_reaction_name, defense_reaction_description,
                start_of_turn_name, start_of_turn_description,
                phase_change_name, phase_change_description,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(edge_key) DO UPDATE SET
                display_name = excluded.display_name,
                summary = excluded.summary,
                defense_reaction_name = excluded.defense_reaction_name,
                defense_reaction_description = excluded.defense_reaction_description,
                start_of_turn_name = excluded.start_of_turn_name,
                start_of_turn_description = excluded.start_of_turn_description,
                phase_change_name = excluded.phase_change_name,
                phase_change_description = excluded.phase_change_description,
                updated_at = excluded.updated_at
            """,
            (
                edge_key,
                display_name,
                summary,
                0,
                defense_reaction_name,
                defense_reaction_description,
                start_of_turn_name,
                start_of_turn_description,
                phase_change_name,
                phase_change_description,
                now,
            ),
        )

    for row in _worksheet_records("Modifiers"):
        display_name = _clean_text(row.get("Modifier Name", ""))
        if not display_name:
            continue
        modifier_key = _normalize_key(display_name)
        modifier_type = _clean_text(row.get("Modifier Type", ""))
        passive_text = _clean_text(row.get("Passive", ""))
        npc_effect = _clean_text(row.get("NPC Effect", ""))
        passive_effect = _clean_text(row.get("Passive Effect", ""))
        attack_description = _clean_text(row.get("Attack Description", ""))
        attack_reward = _clean_text(row.get("Attack Reward", ""))
        summary = passive_text or npc_effect or passive_effect or attack_description
        conn.execute(
            """
            INSERT INTO dawn_reference_npc_modifiers (
                modifier_key, display_name, modifier_kind, summary, source_page,
                modifier_type, passive_text, npc_effect,
                base_speed, speed_multiplier, base_armor, armor_multiplier,
                passive_effect, attack_description, attack_reward,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(modifier_key) DO UPDATE SET
                display_name = excluded.display_name,
                modifier_kind = excluded.modifier_kind,
                summary = excluded.summary,
                modifier_type = excluded.modifier_type,
                passive_text = excluded.passive_text,
                npc_effect = excluded.npc_effect,
                base_speed = excluded.base_speed,
                speed_multiplier = excluded.speed_multiplier,
                base_armor = excluded.base_armor,
                armor_multiplier = excluded.armor_multiplier,
                passive_effect = excluded.passive_effect,
                attack_description = excluded.attack_description,
                attack_reward = excluded.attack_reward,
                updated_at = excluded.updated_at
            """,
            (
                modifier_key,
                display_name,
                _clean_text(row.get("Modifier Type", "")),
                summary,
                0,
                modifier_type,
                passive_text,
                npc_effect,
                _clean_text(row.get("Base Speed", "")),
                _clean_text(row.get("Speed Multiplier", "")),
                _clean_text(row.get("Base Armor", "")),
                _clean_text(row.get("Armor Multiplier", "")),
                passive_effect,
                attack_description,
                attack_reward,
                now,
            ),
        )

    _MASTER_SHEET_SYNC_AT = now_ts


def list_npc_types() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM dawn_reference_npc_types ORDER BY role_group, display_name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def list_npc_modifiers() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM dawn_reference_npc_modifiers ORDER BY modifier_kind, display_name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def list_antagonist_edges() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM dawn_reference_antagonist_edges ORDER BY display_name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def _lookup_reference_row(table_name: str, key_column: str, display_column: str, search_value: str) -> dict | None:
    init_db()
    target = str(search_value or "").strip()
    if not target:
        return None
    query = f"""
        SELECT * FROM {table_name}
        WHERE lower({key_column}) = lower(?) OR lower({display_column}) = lower(?)
        LIMIT 1
    """
    with get_connection() as conn:
        row = conn.execute(query, (target, target)).fetchone()
    return dict(row) if row else None


def get_npc_type(search_value: str) -> dict | None:
    return _lookup_reference_row("dawn_reference_npc_types", "type_key", "display_name", search_value)


def get_npc_modifier(search_value: str) -> dict | None:
    return _lookup_reference_row("dawn_reference_npc_modifiers", "modifier_key", "display_name", search_value)


def get_antagonist_edge(search_value: str) -> dict | None:
    return _lookup_reference_row("dawn_reference_antagonist_edges", "edge_key", "display_name", search_value)


def _update_reference_row(
    *,
    table_name: str,
    key_column: str,
    display_column: str,
    original_value: str,
    next_display_name: str,
    field_names: list[str],
    data: dict,
) -> tuple[bool, str, str]:
    init_db()
    existing = _lookup_reference_row(table_name, key_column, display_column, original_value)
    if not existing:
        return False, "", ""
    original_key = _clean_text(existing.get(key_column, ""))
    original_display_name = _clean_text(existing.get(display_column, ""))
    resolved_display_name = _clean_text(next_display_name) or original_display_name
    resolved_key = _normalize_key(resolved_display_name) or original_key
    duplicate = _lookup_reference_row(table_name, key_column, display_column, resolved_display_name)
    if duplicate and _clean_text(duplicate.get(key_column, "")).casefold() != original_key.casefold():
        return False, "", ""
    values = [resolved_key, resolved_display_name]
    for field_name in field_names:
        if field_name == display_column:
            continue
        if field_name == key_column:
            continue
        values.append(_clean_text(data.get(field_name, existing.get(field_name, ""))))
    values.extend([_now(), original_key])
    set_clause = ", ".join(
        [f"{key_column} = ?", f"{display_column} = ?"]
        + [f"{field_name} = ?" for field_name in field_names if field_name not in {key_column, display_column}]
        + ["updated_at = ?"]
    )
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            UPDATE {table_name}
            SET {set_clause}
            WHERE lower({key_column}) = lower(?)
            """,
            values,
        )
        conn.commit()
        updated = cur.rowcount > 0
    return updated, original_key, resolved_key


def update_npc_type(original_value: str, data: dict) -> bool:
    updated, original_key, resolved_key = _update_reference_row(
        table_name="dawn_reference_npc_types",
        key_column="type_key",
        display_column="display_name",
        original_value=original_value,
        next_display_name=str(data.get("display_name", "") or ""),
        field_names=[
            "display_name",
            "role_group",
            "summary",
            "source_page",
            "base_health",
            "health_multiplier",
            "base_speed",
            "speed_tier",
            "base_armor",
            "armor_multiplier",
            "passive_text",
            "action_name",
            "action_description",
            "attack_name",
            "attack_description",
            "attack_reward",
            "ace_name",
            "ace_tier",
            "ace_description",
        ],
        data=data,
    )
    if not updated:
        return False
    if original_key and resolved_key and original_key.casefold() != resolved_key.casefold():
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE dawn_npcs
                SET npc_type_key = ?, updated_at = ?
                WHERE lower(npc_type_key) = lower(?)
                """,
                (resolved_key, _now(), original_key),
            )
            conn.commit()
    return True


def update_npc_modifier(original_value: str, data: dict) -> bool:
    updated, original_key, resolved_key = _update_reference_row(
        table_name="dawn_reference_npc_modifiers",
        key_column="modifier_key",
        display_column="display_name",
        original_value=original_value,
        next_display_name=str(data.get("display_name", "") or ""),
        field_names=[
            "display_name",
            "modifier_kind",
            "summary",
            "source_page",
            "modifier_type",
            "passive_text",
            "npc_effect",
            "base_speed",
            "speed_multiplier",
            "base_armor",
            "armor_multiplier",
            "passive_effect",
            "attack_description",
            "attack_reward",
        ],
        data=data,
    )
    if not updated:
        return False
    if original_key and resolved_key and original_key.casefold() != resolved_key.casefold():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT id, modifier_keys_json FROM dawn_npcs"
            ).fetchall()
            timestamp = _now()
            for row in rows:
                modifier_keys = _json_load_list(row["modifier_keys_json"])
                if not modifier_keys:
                    continue
                changed = False
                next_modifier_keys: list[str] = []
                for key in modifier_keys:
                    clean_key = str(key or "").strip().lower()
                    if clean_key == original_key.casefold():
                        next_modifier_keys.append(resolved_key)
                        changed = True
                    else:
                        next_modifier_keys.append(str(key or "").strip())
                if not changed:
                    continue
                conn.execute(
                    """
                    UPDATE dawn_npcs
                    SET modifier_keys_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (_json_dump(next_modifier_keys), timestamp, int(row["id"])),
                )
            conn.commit()
    return True


def update_antagonist_edge(original_value: str, data: dict) -> bool:
    updated, original_key, resolved_key = _update_reference_row(
        table_name="dawn_reference_antagonist_edges",
        key_column="edge_key",
        display_column="display_name",
        original_value=original_value,
        next_display_name=str(data.get("display_name", "") or ""),
        field_names=[
            "display_name",
            "summary",
            "source_page",
            "defense_reaction_name",
            "defense_reaction_description",
            "start_of_turn_name",
            "start_of_turn_description",
            "phase_change_name",
            "phase_change_description",
        ],
        data=data,
    )
    if not updated:
        return False
    if original_key and resolved_key and original_key.casefold() != resolved_key.casefold():
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE dawn_npcs
                SET antagonist_edge_key = ?, updated_at = ?
                WHERE lower(antagonist_edge_key) = lower(?)
                """,
                (resolved_key, _now(), original_key),
            )
            conn.commit()
    return True


def upsert_npc(
    *,
    name: str,
    tier: int = 1,
    npc_type_key: str = "",
    antagonist_edge_key: str = "",
    modifier_keys: list[str] | None = None,
    is_antagonist: bool = False,
    notes: str = "",
) -> int:
    init_db()
    npc_name = str(name or "").strip()
    if not npc_name:
        raise ValueError("NPC name is required.")
    modifier_keys = [str(value).strip().lower() for value in list(modifier_keys or []) if str(value).strip()]
    now = _now()
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM dawn_npcs WHERE lower(name) = lower(?) LIMIT 1",
            (npc_name,),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE dawn_npcs
                SET tier = ?, npc_type_key = ?, antagonist_edge_key = ?, modifier_keys_json = ?,
                    is_antagonist = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    int(tier or 1),
                    str(npc_type_key or "").strip().lower(),
                    str(antagonist_edge_key or "").strip().lower(),
                    _json_dump(modifier_keys),
                    1 if is_antagonist else 0,
                    str(notes or "").strip(),
                    now,
                    int(existing["id"]),
                ),
            )
            conn.commit()
            return int(existing["id"])
        cursor = conn.execute(
            """
            INSERT INTO dawn_npcs (
                name, tier, npc_type_key, antagonist_edge_key, modifier_keys_json,
                is_antagonist, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                npc_name,
                int(tier or 1),
                str(npc_type_key or "").strip().lower(),
                str(antagonist_edge_key or "").strip().lower(),
                _json_dump(modifier_keys),
                1 if is_antagonist else 0,
                str(notes or "").strip(),
                now,
                now,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_npc_by_name(name: str) -> dict | None:
    init_db()
    target = str(name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM dawn_npcs WHERE lower(name) = lower(?) LIMIT 1",
            (target,),
        ).fetchone()
    return _inflate_npc_row(row) if row else None


def list_npcs() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM dawn_npcs ORDER BY name COLLATE NOCASE").fetchall()
    return [_inflate_npc_row(row) for row in rows]


def _inflate_npc_row(row: sqlite3.Row | dict | None) -> dict | None:
    if not row:
        return None
    base = dict(row)
    modifier_keys = _json_load_list(base.get("modifier_keys_json", "[]"))
    npc_type = get_npc_type(base.get("npc_type_key", "")) if base.get("npc_type_key") else None
    edge = get_antagonist_edge(base.get("antagonist_edge_key", "")) if base.get("antagonist_edge_key") else None
    modifiers = [row for key in modifier_keys if (row := get_npc_modifier(str(key)))]
    return {
        **base,
        "modifier_keys": modifier_keys,
        "npc_type": npc_type,
        "antagonist_edge": edge,
        "modifiers": modifiers,
    }
