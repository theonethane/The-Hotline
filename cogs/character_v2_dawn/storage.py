from __future__ import annotations

import json
import os
import sqlite3
import math
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

from database_paths import CHARACTER_V2_DAWN_CHARACTERS_DB
from .calculators import (
    aggregate_roll_modifiers,
    calculate_character_rank_budget,
    calculate_combat_stats,
    calculate_technique_level_budget,
    calculate_total_attributes,
)
from .reference_data import REFERENCE_OUTLOOKS, REFERENCE_SKILLS, REFERENCE_STATUS_EFFECTS
from .rules import ATTRIBUTE_KEYS, DEFAULT_HOUSE_RULES, DawnHouseRules
from .schema import SCHEMA_STATEMENTS
from .technique_storage import (
    TECHNIQUE_DB_PATH,
    build_action_options_for_character_techniques,
    get_alt_resource_for_technique,
    get_passive_modifier_rows,
    init_db as init_technique_db,
    list_technique_definitions,
    list_action_flags_for_character_techniques,
    list_resource_systems,
)


CHARACTER_DB_PATH = CHARACTER_V2_DAWN_CHARACTERS_DB
DB_PATH = CHARACTER_DB_PATH
RESOURCE_CHOICE_SCENE_KEY = "resource_choice"
_DB_READY = False
STANCE_STATE_DEFINITIONS = [
    {
        "stance_key": "draw_stance",
        "display_name": "Draw Stance",
        "technique_key": "blade_master",
        "state_field": "draw_stance_active",
        "source_name": "Blade Master 1: Draw Stance",
    },
    {
        "stance_key": "flight_stance",
        "display_name": "Flight Stance",
        "technique_key": "aerial_master",
        "state_field": "flight_stance_active",
        "source_name": "Aerial Master 1: Flight Stance",
    },
    {
        "stance_key": "tactician_stance",
        "display_name": "Tactician Stance",
        "technique_key": "tactical_master",
        "state_field": "tactician_stance_active",
        "source_name": "Tactical Master 1: Stop And Think",
    },
]


@contextmanager
def get_connection():
    conn = sqlite3.connect(CHARACTER_DB_PATH)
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


def _json_load_dict(raw_value: str) -> dict:
    try:
        loaded = json.loads(str(raw_value or "{}"))
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def get_character_external_snapshot(character_name: str, snapshot_key: str) -> Optional[dict]:
    init_db()
    target_name = str(character_name or "").strip()
    target_key = str(snapshot_key or "").strip().lower()
    if not target_name or not target_key:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_character_external_snapshots
            WHERE lower(character_name) = lower(?) AND lower(snapshot_key) = lower(?)
            LIMIT 1
            """,
            (target_name, target_key),
        ).fetchone()
    if not row:
        return None
    payload = _json_load_dict(row["payload_json"])
    return {
        **dict(row),
        "payload_json": payload if isinstance(payload, dict) else {},
    }


def set_character_external_snapshot(
    character_name: str,
    snapshot_key: str,
    payload: dict,
    *,
    source_sheet_url: str = "",
) -> Optional[dict]:
    init_db()
    target_name = str(character_name or "").strip()
    target_key = str(snapshot_key or "").strip().lower()
    if not target_name or not target_key:
        return None
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_external_snapshots (
                character_name, snapshot_key, source_sheet_url, payload_json, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(character_name, snapshot_key) DO UPDATE SET
                source_sheet_url = excluded.source_sheet_url,
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (
                target_name,
                target_key,
                str(source_sheet_url or "").strip(),
                _json_dump(payload or {}),
                _now(),
            ),
        )
        conn.commit()
    return get_character_external_snapshot(target_name, target_key)


def rename_character_external_snapshots(old_name: str, new_name: str) -> int:
    init_db()
    old_target = str(old_name or "").strip()
    new_target = str(new_name or "").strip()
    if not old_target or not new_target:
        return 0
    if old_target.casefold() == new_target.casefold():
        return 0
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT snapshot_key
            FROM dawn_character_external_snapshots
            WHERE lower(character_name) = lower(?)
            """,
            (old_target,),
        ).fetchall()
        if not rows:
            return 0
        conn.execute(
            """
            DELETE FROM dawn_character_external_snapshots
            WHERE lower(character_name) = lower(?)
            """,
            (new_target,),
        )
        conn.execute(
            """
            UPDATE dawn_character_external_snapshots
            SET character_name = ?, updated_at = ?
            WHERE lower(character_name) = lower(?)
            """,
            (new_target, _now(), old_target),
        )
        conn.commit()
    return len(rows)


def delete_character_external_snapshots(character_name: str) -> int:
    init_db()
    target = str(character_name or "").strip()
    if not target:
        return 0
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM dawn_character_external_snapshots
            WHERE lower(character_name) = lower(?)
            """,
            (target,),
        )
        conn.commit()
        return cur.rowcount


def _choice_resource_state_key(technique_key: str, resource_key: str) -> str:
    return f"{str(technique_key or '').strip().lower()}:{str(resource_key or '').strip().lower()}"


def init_db(*, rules: DawnHouseRules = DEFAULT_HOUSE_RULES) -> None:
    global _DB_READY
    if _DB_READY:
        return
    init_technique_db()
    with get_connection() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        _ensure_character_schema_upgrades(conn)
        conn.execute(
            """
            INSERT INTO dawn_rulesets (ruleset_key, title, rules_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(ruleset_key) DO UPDATE SET
                title = excluded.title,
                rules_json = excluded.rules_json,
                updated_at = excluded.updated_at
            """,
            (rules.key, rules.title, _json_dump(rules.to_dict()), _now()),
        )
        _seed_reference_data(conn)
        conn.commit()
    _DB_READY = True


def _seed_reference_data(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_SKILLS:
        conn.execute(
            """
            INSERT INTO dawn_reference_skills (skill_key, attribute_key, display_name, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(skill_key) DO UPDATE SET
                attribute_key = excluded.attribute_key,
                display_name = excluded.display_name,
                updated_at = excluded.updated_at
            """,
            (row["skill_key"], row["attribute_key"], row["display_name"], now),
        )
    for row in REFERENCE_OUTLOOKS:
        conn.execute(
            """
            INSERT INTO dawn_reference_outlooks (outlook_key, display_name, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(outlook_key) DO UPDATE SET
                display_name = excluded.display_name,
                updated_at = excluded.updated_at
            """,
            (row["outlook_key"], row["display_name"], now),
        )
    for row in REFERENCE_STATUS_EFFECTS:
        conn.execute(
            """
            INSERT INTO dawn_reference_status_effects (
                status_key, display_name, status_group, rules_text,
                apply_text, remove_text, payload_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(status_key) DO UPDATE SET
                display_name = excluded.display_name,
                status_group = excluded.status_group,
                rules_text = excluded.rules_text,
                apply_text = excluded.apply_text,
                remove_text = excluded.remove_text,
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (
                row["status_key"],
                row["display_name"],
                row["status_group"],
                row.get("rules_text", ""),
                row.get("apply_text", ""),
                row.get("remove_text", ""),
                _json_dump(row.get("payload_json", {}) or {}),
                now,
            ),
        )


def _ensure_character_schema_upgrades(conn: sqlite3.Connection) -> None:
    character_columns = {
        str(row["name"]).strip().lower()
        for row in conn.execute("PRAGMA table_info(dawn_characters)").fetchall()
    }
    character_upgrades = {
        "legacy_character_id": "ALTER TABLE dawn_characters ADD COLUMN legacy_character_id TEXT NOT NULL DEFAULT ''",
        "codename": "ALTER TABLE dawn_characters ADD COLUMN codename TEXT NOT NULL DEFAULT ''",
        "age_text": "ALTER TABLE dawn_characters ADD COLUMN age_text TEXT NOT NULL DEFAULT ''",
        "classification": "ALTER TABLE dawn_characters ADD COLUMN classification TEXT NOT NULL DEFAULT ''",
        "status_text": "ALTER TABLE dawn_characters ADD COLUMN status_text TEXT NOT NULL DEFAULT ''",
        "influence": "ALTER TABLE dawn_characters ADD COLUMN influence INTEGER NOT NULL DEFAULT 1",
        "group_value": "ALTER TABLE dawn_characters ADD COLUMN group_value TEXT NOT NULL DEFAULT ''",
        "primary_portrait_url": "ALTER TABLE dawn_characters ADD COLUMN primary_portrait_url TEXT NOT NULL DEFAULT ''",
        "chat_portrait_url": "ALTER TABLE dawn_characters ADD COLUMN chat_portrait_url TEXT NOT NULL DEFAULT ''",
        "approval_state": "ALTER TABLE dawn_characters ADD COLUMN approval_state TEXT NOT NULL DEFAULT 'approved'",
        "source_name_aliases_json": "ALTER TABLE dawn_characters ADD COLUMN source_name_aliases_json TEXT NOT NULL DEFAULT '[]'",
    }
    for column_name, statement in character_upgrades.items():
        if column_name not in character_columns:
            conn.execute(statement)
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_dawn_characters_legacy_character_id
        ON dawn_characters(legacy_character_id)
        WHERE trim(legacy_character_id) <> ''
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_dawn_characters_owner_id
        ON dawn_characters(owner_id)
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_dawn_characters_group_value
        ON dawn_characters(group_value)
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_dawn_characters_name_nocase
        ON dawn_characters(name COLLATE NOCASE)
        """
    )
    stat_columns = {
        str(row["name"]).strip().lower()
        for row in conn.execute("PRAGMA table_info(dawn_character_stats)").fetchall()
    }
    if "is_active" not in stat_columns:
        conn.execute("ALTER TABLE dawn_character_stats ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
    tracker_columns = {
        str(row["name"]).strip().lower()
        for row in conn.execute("PRAGMA table_info(dawn_character_trackers)").fetchall()
    }
    if "is_active" not in tracker_columns:
        conn.execute("ALTER TABLE dawn_character_trackers ADD COLUMN is_active INTEGER NOT NULL DEFAULT 0")


def create_character(
    *,
    name: str,
    allocations: dict[str, str],
    owner_id: int = 0,
    player_name: str = "",
    pronouns: str = "",
    tier: int | None = None,
    rules: DawnHouseRules = DEFAULT_HOUSE_RULES,
) -> int:
    init_db(rules=rules)
    character_name = str(name or "").strip()
    if not character_name:
        raise ValueError("Character name is required.")
    if set(allocations.keys()) != set(ATTRIBUTE_KEYS):
        raise ValueError("Allocations must define body, talent, spirit, and mind.")
    now = _now()
    applied_tier = int(tier or rules.starting_tier)
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO dawn_characters (
                ruleset_key, name, owner_id, player_name, pronouns, tier, notes_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rules.key,
                character_name,
                int(owner_id or 0),
                str(player_name or "").strip(),
                str(pronouns or "").strip(),
                applied_tier,
                "{}",
                now,
                now,
            ),
        )
        character_id = int(cursor.lastrowid)
        for rank_order, attribute_key in enumerate(ATTRIBUTE_KEYS, start=1):
            conn.execute(
                """
                INSERT INTO dawn_character_attributes (
                    character_id, attribute_key, allocation_key, rank_order, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    character_id,
                    attribute_key,
                    str(allocations.get(attribute_key, "")).strip().lower(),
                    rank_order,
                    "",
                    now,
                ),
            )
        conn.commit()
    refresh_character_stats(character_id, rules=rules)
    return character_id


def upsert_stat(character_id: int, stat: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_stats (
                character_id, stat_key, stat_group, display_name, base_value, starting_value,
                current_value, maximum_value, misc_modifier, temporary_modifier, is_active,
                formula_text, source_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_id, stat_key) DO UPDATE SET
                stat_group = excluded.stat_group,
                display_name = excluded.display_name,
                base_value = excluded.base_value,
                starting_value = excluded.starting_value,
                current_value = excluded.current_value,
                maximum_value = excluded.maximum_value,
                misc_modifier = excluded.misc_modifier,
                temporary_modifier = excluded.temporary_modifier,
                is_active = excluded.is_active,
                formula_text = excluded.formula_text,
                source_json = excluded.source_json,
                updated_at = excluded.updated_at
            """,
            (
                character_id,
                str(stat.get("stat_key", "")).strip().lower(),
                str(stat.get("stat_group", "meta")).strip().lower(),
                str(stat.get("display_name", "")).strip(),
                int(stat.get("base_value", 0) or 0),
                int(stat.get("starting_value", 0) or 0),
                int(stat.get("current_value", 0) or 0),
                stat.get("maximum_value"),
                int(stat.get("misc_modifier", 0) or 0),
                int(stat.get("temporary_modifier", 0) or 0),
                int(stat.get("is_active", 1) or 0),
                str(stat.get("formula_text", "") or "").strip(),
                _json_dump(stat.get("source_json", {}) or {}),
                now,
            ),
        )
        conn.commit()


def upsert_skill(character_id: int, skill: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_skills (
                character_id, skill_key, attribute_key, rank, misc_modifier, temporary_modifier, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_id, skill_key) DO UPDATE SET
                attribute_key = excluded.attribute_key,
                rank = excluded.rank,
                misc_modifier = excluded.misc_modifier,
                temporary_modifier = excluded.temporary_modifier,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                character_id,
                str(skill.get("skill_key", "")).strip().lower(),
                str(skill.get("attribute_key", "")).strip().lower(),
                int(skill.get("rank", 0) or 0),
                int(skill.get("misc_modifier", 0) or 0),
                int(skill.get("temporary_modifier", 0) or 0),
                str(skill.get("notes", "") or "").strip(),
                now,
            ),
        )
        conn.commit()


def upsert_outlook(character_id: int, outlook: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_outlooks (
                character_id, outlook_key, display_name, is_primary, slot_index,
                misc_modifier, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_id, outlook_key) DO UPDATE SET
                display_name = excluded.display_name,
                is_primary = excluded.is_primary,
                slot_index = excluded.slot_index,
                misc_modifier = excluded.misc_modifier,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                character_id,
                str(outlook.get("outlook_key", "")).strip().lower(),
                str(outlook.get("display_name", "")).strip(),
                1 if outlook.get("is_primary") else 0,
                int(outlook.get("slot_index", 0) or 0),
                int(outlook.get("misc_modifier", 0) or 0),
                str(outlook.get("notes", "") or "").strip(),
                now,
            ),
        )
        conn.commit()


def upsert_boon(character_id: int, boon: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_boons (
                character_id, outlook_key, boon_name, is_inherent, rank_bonus, misc_modifier, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_id, outlook_key, boon_name) DO UPDATE SET
                is_inherent = excluded.is_inherent,
                rank_bonus = excluded.rank_bonus,
                misc_modifier = excluded.misc_modifier,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                character_id,
                str(boon.get("outlook_key", "")).strip().lower(),
                str(boon.get("boon_name", "")).strip(),
                1 if boon.get("is_inherent") else 0,
                int(boon.get("rank_bonus", 0) or 0),
                int(boon.get("misc_modifier", 0) or 0),
                str(boon.get("notes", "") or "").strip(),
                now,
            ),
        )
        conn.commit()


def upsert_bond(character_id: int, bond: dict) -> None:
    init_db()
    now = _now()
    target_name = str(bond.get("target_name", "")).strip()
    tags = list(bond.get("tags") or [])
    with get_connection() as conn:
        existing = conn.execute(
            """
            SELECT id FROM dawn_character_bonds
            WHERE character_id = ? AND lower(target_name) = lower(?)
            LIMIT 1
            """,
            (character_id, target_name),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE dawn_character_bonds
                SET rank = ?, target_character_id = ?, tags_json = ?, is_quick = ?, can_generate_influence = ?,
                    misc_modifier = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    int(bond.get("rank", 1) or 1),
                    bond.get("target_character_id"),
                    _json_dump(tags),
                    1 if bond.get("is_quick") else 0,
                    1 if bond.get("can_generate_influence", True) else 0,
                    int(bond.get("misc_modifier", 0) or 0),
                    str(bond.get("notes", "") or "").strip(),
                    now,
                    int(existing["id"]),
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO dawn_character_bonds (
                    character_id, target_name, target_character_id, rank, tags_json, is_quick,
                    can_generate_influence, misc_modifier, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    character_id,
                    target_name,
                    bond.get("target_character_id"),
                    int(bond.get("rank", 1) or 1),
                    _json_dump(tags),
                    1 if bond.get("is_quick") else 0,
                    1 if bond.get("can_generate_influence", True) else 0,
                    int(bond.get("misc_modifier", 0) or 0),
                    str(bond.get("notes", "") or "").strip(),
                    now,
                ),
            )
        conn.commit()


def upsert_technique(character_id: int, technique: dict, *, refresh: bool = True) -> None:
    init_db()
    now = _now()
    technique_key = str(technique.get("technique_key", "")).strip().lower()
    alt_resource = get_alt_resource_for_technique(technique_key)
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_techniques (
                character_id, technique_key, technique_name, archetype, level, alt_resource_name,
                misc_modifier, source_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_id, technique_key) DO UPDATE SET
                technique_name = excluded.technique_name,
                archetype = excluded.archetype,
                level = excluded.level,
                alt_resource_name = excluded.alt_resource_name,
                misc_modifier = excluded.misc_modifier,
                source_json = excluded.source_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                character_id,
                technique_key,
                str(technique.get("technique_name", "")).strip(),
                str(technique.get("archetype", "")).strip(),
                int(technique.get("level", 1) or 1),
                str(alt_resource.get("display_name", technique.get("alt_resource_name", ""))).strip(),
                int(technique.get("misc_modifier", 0) or 0),
                _json_dump(technique.get("source_json", {}) or {}),
                str(technique.get("notes", "") or "").strip(),
                now,
            ),
        )
        conn.commit()
    if refresh:
        refresh_character_stats(character_id)


def upsert_advancement_choice(character_id: int, advancement: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_advancements (
                character_id, advancement_index, category, target_key, amount, choice_json,
                misc_modifier, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                character_id,
                int(advancement.get("advancement_index", 0) or 0),
                str(advancement.get("category", "")).strip().lower(),
                str(advancement.get("target_key", "")).strip().lower(),
                int(advancement.get("amount", 0) or 0),
                _json_dump(advancement.get("choice_json", {}) or {}),
                int(advancement.get("misc_modifier", 0) or 0),
                str(advancement.get("notes", "") or "").strip(),
                now,
                now,
            ),
        )
        conn.commit()
    refresh_character_stats(character_id)


def upsert_modifier(character_id: int, modifier: dict) -> None:
    init_db()
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_modifiers (
                character_id, source_type, source_key, source_name, action_key, roll_attribute,
                toggle_key, stat_key, modifier_mode, value, formula_text, condition_json,
                misc_modifier, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                character_id,
                str(modifier.get("source_type", "")).strip().lower(),
                str(modifier.get("source_key", "")).strip().lower(),
                str(modifier.get("source_name", "")).strip(),
                str(modifier.get("action_key", "")).strip().lower(),
                str(modifier.get("roll_attribute", "")).strip().lower(),
                str(modifier.get("toggle_key", "")).strip().lower(),
                str(modifier.get("stat_key", "")).strip().lower(),
                str(modifier.get("modifier_mode", "flat")).strip().lower(),
                modifier.get("value"),
                str(modifier.get("formula_text", "") or "").strip(),
                _json_dump(modifier.get("condition_json", {}) or {}),
                int(modifier.get("misc_modifier", 0) or 0),
                str(modifier.get("notes", "") or "").strip(),
                now,
            ),
        )
        conn.commit()


def _technique_level_map(techniques: list[dict]) -> dict[str, int]:
    return {
        str(row.get("technique_key", "")).strip().lower(): int(row.get("level", 0) or 0)
        for row in techniques or []
        if str(row.get("technique_key", "")).strip()
    }


def _technique_name_map(techniques: list[dict]) -> dict[str, str]:
    return {
        str(row.get("technique_key", "")).strip().lower(): str(
            row.get("technique_name", row.get("display_name", row.get("technique_key", "")))
        ).strip()
        for row in techniques or []
        if str(row.get("technique_key", "")).strip()
    }


def _existing_stat(existing_stats: list[dict], stat_key: str) -> Optional[dict]:
    target_key = str(stat_key or "").strip().lower()
    for row in existing_stats:
        if str(row.get("stat_key", "")).strip().lower() == target_key:
            return dict(row)
    return None


def _existing_is_active(existing_stats: list[dict], stat_key: str, fallback: int = 1) -> int:
    row = _existing_stat(existing_stats, stat_key)
    if not row:
        return int(fallback or 0)
    return int(row.get("is_active", fallback) or 0)


def _character_owns_resource_system(system: dict, technique_levels: dict[str, int]) -> bool:
    technique_key = str(system.get("technique_key", "")).strip().lower()
    required_level = int(system.get("level", 1) or 1)
    return int(technique_levels.get(technique_key, 0) or 0) >= required_level


def refresh_character_stats(character_id: int, *, rules: DawnHouseRules = DEFAULT_HOUSE_RULES) -> None:
    init_db(rules=rules)
    bundle = get_character_bundle(character_id)
    character_row = bundle["character"]
    if not character_row:
        return
    allocations = {
        str(row["attribute_key"]).strip().lower(): str(row["allocation_key"]).strip().lower()
        for row in bundle["attributes"]
    }
    advancement_rows = bundle["advancements"]
    existing_stats = bundle["stats"]
    technique_levels = _technique_level_map(bundle["techniques"])
    technique_names = _technique_name_map(bundle["techniques"])
    resource_systems = list_resource_systems()
    attribute_totals = calculate_total_attributes(allocations, advancement_rows=advancement_rows, misc_stat_rows=existing_stats)
    combat_stats = calculate_combat_stats(attribute_totals, tier=int(character_row["tier"] or 1), rules=rules)
    now = _now()
    stat_rows = [
        {
            "stat_key": "tier",
            "stat_group": "progression",
            "display_name": "Tier",
            "base_value": int(character_row["tier"] or 1),
            "starting_value": int(character_row["tier"] or 1),
            "current_value": int(character_row["tier"] or 1),
            "maximum_value": rules.max_tier,
            "formula_text": "",
            "source_json": {"source": "character"},
        },
        {
            "stat_key": "character_ranks_total",
            "stat_group": "progression",
            "display_name": "Character Ranks",
            "base_value": rules.starting_character_ranks,
            "starting_value": rules.starting_character_ranks,
            "current_value": calculate_character_rank_budget(advancement_rows, bundle["boons"], rules=rules),
            "maximum_value": None,
            "formula_text": "starting ranks + source rows",
            "source_json": {"source": "rules+advancements+boons"},
        },
        {
            "stat_key": "technique_levels_total",
            "stat_group": "progression",
            "display_name": "Technique Levels",
            "base_value": rules.starting_technique_levels,
            "starting_value": rules.starting_technique_levels,
            "current_value": calculate_technique_level_budget(advancement_rows, rules=rules),
            "maximum_value": None,
            "formula_text": "starting technique levels + source rows",
            "source_json": {"source": "rules+advancements"},
        },
        {
            "stat_key": "crit_range_min",
            "stat_group": "roll",
            "display_name": "Crit Range Minimum",
            "base_value": rules.default_crit_range_min,
            "starting_value": rules.default_crit_range_min,
            "current_value": rules.default_crit_range_min,
            "maximum_value": rules.default_crit_range_min,
            "formula_text": "base crits on 6 unless modified by techniques",
            "source_json": {"source": "rules"},
        },
    ]
    for attribute_key in ATTRIBUTE_KEYS:
        total_value = int(attribute_totals.get(attribute_key, 0) or 0)
        stat_rows.append(
            {
                "stat_key": attribute_key,
                "stat_group": "attribute",
                "display_name": attribute_key.title(),
                "base_value": total_value,
                "starting_value": total_value,
                "current_value": total_value,
                "maximum_value": None,
                "formula_text": "allocation + advancement rows + misc modifiers",
                "source_json": {"allocation": allocations.get(attribute_key, "")},
            }
        )
    stat_rows.extend(
        [
            {
                "stat_key": "health",
                "stat_group": "combat",
                "display_name": "Health",
                "base_value": combat_stats.health_start,
                "starting_value": combat_stats.health_start,
                "current_value": _existing_current(existing_stats, "health", combat_stats.health_start),
                "maximum_value": combat_stats.health_start,
                "formula_text": "10 + Body + (Tier * 2)",
                "source_json": {"source": "handbook"},
            },
            {
                "stat_key": "focus",
                "stat_group": "combat",
                "display_name": "Focus",
                "base_value": combat_stats.focus_start,
                "starting_value": combat_stats.focus_start,
                "current_value": _existing_current(existing_stats, "focus", combat_stats.focus_start),
                "maximum_value": None,
                "is_active": _existing_is_active(existing_stats, "focus", 1),
                "formula_text": "1 + ceil(Spirit / 2)",
                "source_json": {"source": "handbook"},
            },
            {
                "stat_key": "speed",
                "stat_group": "combat",
                "display_name": "Speed",
                "base_value": combat_stats.speed_start,
                "starting_value": combat_stats.speed_start,
                "current_value": combat_stats.speed_start,
                "maximum_value": None,
                "formula_text": "2 + ceil(Talent / 2)",
                "source_json": {"source": "handbook"},
            },
            {
                "stat_key": "armor",
                "stat_group": "combat",
                "display_name": "Armor",
                "base_value": 0,
                "starting_value": 0,
                "current_value": _existing_current(existing_stats, "armor", 0),
                "maximum_value": None,
                "formula_text": "Usually 0 unless granted by techniques or effects",
                "source_json": {"source": "derived"},
            },
            {
                "stat_key": "evasion",
                "stat_group": "combat",
                "display_name": "Evasion",
                "base_value": 0,
                "starting_value": 0,
                "current_value": _existing_current(existing_stats, "evasion", 0),
                "maximum_value": None,
                "formula_text": "Usually 0 unless granted by techniques or effects",
                "source_json": {"source": "derived"},
            },
            {
                "stat_key": "influence",
                "stat_group": "economy",
                "display_name": "Influence",
                "base_value": rules.default_influence_start,
                "starting_value": rules.default_influence_start,
                "current_value": _existing_current(existing_stats, "influence", rules.default_influence_start),
                "maximum_value": None,
                "formula_text": "No hard max",
                "source_json": {"source": "rules"},
            },
            {
                "stat_key": "tension",
                "stat_group": "economy",
                "display_name": "Tension",
                "base_value": 0,
                "starting_value": 0,
                "current_value": _existing_current(existing_stats, "tension", 0),
                "maximum_value": None,
                "formula_text": "Shared scene resource; stored here for convenience",
                "source_json": {"source": "scene"},
            },
        ]
    )
    if rules.use_strain:
        stat_rows.append(
            {
                "stat_key": "strain",
                "stat_group": "resilience",
                "display_name": "Strain",
                "base_value": 0,
                "starting_value": 0,
                "current_value": _existing_current(existing_stats, "strain", 0),
                "maximum_value": rules.strain_max,
                "formula_text": "Primary resilience tracker under the DAWN house rules",
                "source_json": {"source": "house_rules"},
            }
        )
    for system in resource_systems:
        if str(system.get("resource_type", "")).strip().lower() != "alt_resource":
            continue
        if str(system.get("storage_kind", "")).strip().lower() != "stat":
            continue
        resource_key = str(system.get("resource_key", "")).strip().lower()
        if not resource_key:
            continue
        starting_value = _resolve_resource_value(
            raw_value=system.get("starting_value"),
            formula_key=str(system.get("starting_value_formula", "")).strip(),
            attribute_totals=attribute_totals,
        )
        maximum_value = _resolve_resource_value(
            raw_value=system.get("maximum_value"),
            formula_key=str(system.get("maximum_value_formula", "")).strip(),
            attribute_totals=attribute_totals,
        )
        stat_rows.append(
            {
                "stat_key": resource_key,
                "stat_group": "combat",
                "display_name": str(system.get("display_name", resource_key.title())).strip(),
                "base_value": starting_value,
                "starting_value": starting_value,
                "current_value": _existing_current(existing_stats, resource_key, starting_value),
                "maximum_value": maximum_value,
                "is_active": 1 if _character_owns_resource_system(system, technique_levels) else 0,
                "formula_text": _resource_formula_text(
                    system,
                    fallback=f"Alternative resource from {technique_names.get(str(system.get('technique_key', '')).strip().lower(), system.get('technique_key'))}",
                ),
                "source_json": {
                    "source": "resource_systems",
                    "technique_key": system.get("technique_key"),
                    "technique_name": technique_names.get(str(system.get("technique_key", "")).strip().lower(), ""),
                    "required_level": int(system.get("level", 1) or 1),
                    "replaces_resource_key": system.get("replaces_resource_key", ""),
                    "resource_type": system.get("resource_type", ""),
                    "scope": system.get("scope", ""),
                    "reset_timing": system.get("reset_timing", ""),
                    "technique_owned": _character_owns_resource_system(system, technique_levels),
                },
            }
        )
    for stat in stat_rows:
        if "is_active" not in stat:
            stat["is_active"] = _existing_is_active(existing_stats, stat["stat_key"], 1)
    with get_connection() as conn:
        for stat in stat_rows:
            conn.execute(
                """
                INSERT INTO dawn_character_stats (
                    character_id, stat_key, stat_group, display_name, base_value, starting_value,
                    current_value, maximum_value, misc_modifier, temporary_modifier, is_active,
                    formula_text, source_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(character_id, stat_key) DO UPDATE SET
                    stat_group = excluded.stat_group,
                    display_name = excluded.display_name,
                    base_value = excluded.base_value,
                    starting_value = excluded.starting_value,
                    current_value = excluded.current_value,
                    maximum_value = excluded.maximum_value,
                    is_active = excluded.is_active,
                    formula_text = excluded.formula_text,
                    source_json = excluded.source_json,
                    updated_at = excluded.updated_at
                """,
                (
                    character_id,
                    stat["stat_key"],
                    stat["stat_group"],
                    stat["display_name"],
                    stat["base_value"],
                    stat["starting_value"],
                    stat["current_value"],
                    stat["maximum_value"],
                    int(stat.get("misc_modifier", 0) or 0),
                    int(stat.get("temporary_modifier", 0) or 0),
                    int(stat.get("is_active", 1) or 0),
                    stat["formula_text"],
                    _json_dump(stat["source_json"]),
                    now,
                ),
            )
        conn.execute(
            """
            DELETE FROM dawn_character_stats
            WHERE character_id = ? AND lower(stat_group) = 'resilience' AND lower(stat_key) <> 'strain'
            """,
            (character_id,),
        )
        conn.execute(
            "UPDATE dawn_characters SET updated_at = ? WHERE id = ?",
            (now, character_id),
        )
        conn.commit()
    _sync_focus_activity(character_id)
    _sync_character_trackers(character_id, existing_trackers=bundle["trackers"], resource_systems=resource_systems, attribute_totals=attribute_totals)
    _sync_character_statuses(character_id, existing_statuses=bundle.get("statuses") or [])


def _existing_current(existing_stats: list[dict], stat_key: str, fallback: int) -> int:
    for row in existing_stats:
        if str(row.get("stat_key", "")).strip().lower() == stat_key.lower():
            return int(row.get("current_value", fallback) or fallback)
    return fallback


def _existing_tracker(existing_trackers: list[dict], tracker_key: str) -> Optional[dict]:
    for row in existing_trackers:
        if str(row.get("tracker_key", "")).strip().lower() == str(tracker_key).strip().lower():
            return dict(row)
    return None


def _existing_status(existing_statuses: list[dict], status_key: str) -> Optional[dict]:
    target_key = str(status_key or "").strip().lower()
    for row in existing_statuses:
        if str(row.get("status_key", "")).strip().lower() == target_key:
            return dict(row)
    return None


def _resolve_resource_value(*, raw_value, formula_key: str, attribute_totals: dict[str, int]) -> Optional[int]:
    formula = str(formula_key or "").strip().lower()
    if formula:
        if formula == "spirit":
            return int(attribute_totals.get("spirit", 0) or 0)
        if formula == "mind":
            return int(attribute_totals.get("mind", 0) or 0)
        if formula == "body":
            return int(attribute_totals.get("body", 0) or 0)
        if formula == "talent":
            return int(attribute_totals.get("talent", 0) or 0)
        if formula == "2_plus_half_body":
            body = int(attribute_totals.get("body", 0) or 0)
            return 2 + math.ceil(body / 2)
        return None
    if raw_value is None:
        return None
    return int(raw_value or 0)


def _resource_formula_text(system: dict, *, fallback: str = "") -> str:
    formula_bits = []
    starting_formula = str(system.get("starting_value_formula", "")).strip()
    maximum_formula = str(system.get("maximum_value_formula", "")).strip()
    if starting_formula:
        formula_bits.append(f"start={starting_formula}")
    if maximum_formula:
        formula_bits.append(f"max={maximum_formula}")
    if formula_bits:
        return ", ".join(formula_bits)
    return fallback


def _sync_focus_activity(character_id: int) -> None:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT stat_key, is_active, source_json
            FROM dawn_character_stats
            WHERE character_id = ?
            """,
            (int(character_id),),
        ).fetchall()
        active_alt_resources = 0
        for row in rows:
            source_json = json.loads(str(row["source_json"] or "{}"))
            if not isinstance(source_json, dict):
                source_json = {}
            if str(source_json.get("source", "")).strip().lower() != "resource_systems":
                continue
            if str(source_json.get("resource_type", "")).strip().lower() != "alt_resource":
                continue
            if int(row["is_active"] or 0):
                active_alt_resources += 1
        focus_active = 0 if active_alt_resources else 1
        conn.execute(
            """
            UPDATE dawn_character_stats
            SET is_active = ?, updated_at = ?
            WHERE character_id = ? AND lower(stat_key) = 'focus'
            """,
            (focus_active, _now(), int(character_id)),
        )
        conn.commit()


def _sync_character_trackers(
    character_id: int,
    *,
    existing_trackers: list[dict],
    resource_systems: list[dict],
    attribute_totals: dict[str, int],
) -> None:
    now = _now()
    bundle = get_character_bundle(character_id)
    technique_levels = _technique_level_map(bundle.get("techniques") or [])
    technique_names = _technique_name_map(bundle.get("techniques") or [])
    tracker_rows = []
    for system in resource_systems:
        if str(system.get("resource_type", "")).strip().lower() != "tracker":
            continue
        if str(system.get("storage_kind", "")).strip().lower() != "tracker":
            continue
        tracker_key = str(system.get("resource_key", "")).strip().lower()
        if not tracker_key:
            continue
        existing = _existing_tracker(existing_trackers, tracker_key)
        technique_key = str(system.get("technique_key", "")).strip().lower()
        owned = _character_owns_resource_system(system, technique_levels)
        system_payload = dict(system.get("payload_json", {}) or {})
        disabled_at_level = int(system_payload.get("disabled_at_level", 0) or 0)
        is_enabled = owned and not (disabled_at_level and int(technique_levels.get(technique_key, 0) or 0) >= disabled_at_level)
        starting_value = _resolve_resource_value(
            raw_value=system.get("starting_value"),
            formula_key=str(system.get("starting_value_formula", "")).strip(),
            attribute_totals=attribute_totals,
        ) or 0
        maximum_value = _resolve_resource_value(
            raw_value=system.get("maximum_value"),
            formula_key=str(system.get("maximum_value_formula", "")).strip(),
            attribute_totals=attribute_totals,
        ) or 0
        tracker_rows.append(
            {
                "tracker_key": tracker_key,
                "display_name": str(system.get("display_name", tracker_key.title())).strip(),
                "scope": str(system.get("scope", "scene") or "scene").strip().lower(),
                "current_value": int(existing.get("current_value", starting_value) if existing else starting_value),
                "maximum_value": maximum_value,
                "is_active": int(1 if is_enabled else 0),
                "source_name": f"{technique_names.get(technique_key, technique_key)} {int(system.get('level', 1) or 1)}",
                "resets_on": str(system.get("reset_timing", "") or "").strip(),
                "payload_json": {
                    "source": "resource_systems",
                    "technique_key": technique_key,
                    "technique_name": technique_names.get(technique_key, ""),
                    "required_level": int(system.get("level", 1) or 1),
                    "technique_owned": owned,
                    "resource_enabled": is_enabled,
                    "resource_type": system.get("resource_type"),
                    "tracker_style": (system.get("payload_json") or {}).get("tracker_style", ""),
                    "starting_value": starting_value,
                    "maximum_value": maximum_value,
                    "gain_rules": system.get("gain_rules", ""),
                    "spend_rules": system.get("spend_rules", ""),
                    "spend_timing": system.get("spend_timing", ""),
                    "choice_rules": system.get("choice_rules", ""),
                    "notes": system.get("notes", ""),
                },
            }
        )
    if not tracker_rows:
        return
    with get_connection() as conn:
        for tracker in tracker_rows:
            conn.execute(
                """
                INSERT INTO dawn_character_trackers (
                    character_id, tracker_key, display_name, scope, current_value,
                    maximum_value, is_active, misc_modifier, source_name, resets_on, payload_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(character_id, tracker_key) DO UPDATE SET
                    display_name = excluded.display_name,
                    scope = excluded.scope,
                    maximum_value = excluded.maximum_value,
                    is_active = excluded.is_active,
                    source_name = excluded.source_name,
                    resets_on = excluded.resets_on,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    character_id,
                    tracker["tracker_key"],
                    tracker["display_name"],
                    tracker["scope"],
                    tracker["current_value"],
                    tracker["maximum_value"],
                    int(tracker.get("is_active", 0) or 0),
                    0,
                    tracker["source_name"],
                    tracker["resets_on"],
                    _json_dump(tracker["payload_json"]),
                    now,
                ),
            )
        conn.commit()


def _sync_character_statuses(character_id: int, *, existing_statuses: list[dict]) -> None:
    now = _now()
    with get_connection() as conn:
        for status in REFERENCE_STATUS_EFFECTS:
            status_key = str(status.get("status_key", "")).strip().lower()
            if not status_key:
                continue
            existing = _existing_status(existing_statuses, status_key)
            conn.execute(
                """
                INSERT INTO dawn_character_statuses (
                    character_id, status_key, display_name, status_group, is_active,
                    misc_modifier, source_name, rules_text, apply_text, remove_text,
                    notes, payload_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(character_id, status_key) DO UPDATE SET
                    display_name = excluded.display_name,
                    status_group = excluded.status_group,
                    is_active = excluded.is_active,
                    misc_modifier = excluded.misc_modifier,
                    source_name = excluded.source_name,
                    rules_text = excluded.rules_text,
                    apply_text = excluded.apply_text,
                    remove_text = excluded.remove_text,
                    notes = excluded.notes,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    int(character_id),
                    status_key,
                    str(status.get("display_name", status_key.title())).strip(),
                    str(status.get("status_group", "")).strip().lower(),
                    int(existing.get("is_active", 0) if existing else 0),
                    int(existing.get("misc_modifier", 0) if existing else 0),
                    "Handbook",
                    str(status.get("rules_text", "") or "").strip(),
                    str(status.get("apply_text", "") or "").strip(),
                    str(status.get("remove_text", "") or "").strip(),
                    str(existing.get("notes", "") if existing else "").strip(),
                    _json_dump(status.get("payload_json", {}) or {}),
                    now,
                ),
            )
        conn.commit()


def get_character_bundle(character_id: int) -> dict:
    init_db()
    with get_connection() as conn:
        character = conn.execute(
            "SELECT * FROM dawn_characters WHERE id = ? LIMIT 1",
            (character_id,),
        ).fetchone()
        attributes = conn.execute(
            "SELECT * FROM dawn_character_attributes WHERE character_id = ? ORDER BY rank_order ASC",
            (character_id,),
        ).fetchall()
        stats = conn.execute(
            "SELECT * FROM dawn_character_stats WHERE character_id = ? ORDER BY stat_group, stat_key",
            (character_id,),
        ).fetchall()
        skills = conn.execute(
            "SELECT * FROM dawn_character_skills WHERE character_id = ? ORDER BY skill_key",
            (character_id,),
        ).fetchall()
        boons = conn.execute(
            "SELECT * FROM dawn_character_boons WHERE character_id = ? ORDER BY outlook_key, boon_name",
            (character_id,),
        ).fetchall()
        techniques = conn.execute(
            "SELECT * FROM dawn_character_techniques WHERE character_id = ? ORDER BY technique_name",
            (character_id,),
        ).fetchall()
        advancements = conn.execute(
            "SELECT * FROM dawn_character_advancements WHERE character_id = ? ORDER BY advancement_index, id",
            (character_id,),
        ).fetchall()
        modifiers = conn.execute(
            "SELECT * FROM dawn_character_modifiers WHERE character_id = ? ORDER BY id",
            (character_id,),
        ).fetchall()
        roll_state = conn.execute(
            "SELECT * FROM dawn_character_roll_state WHERE character_id = ? ORDER BY scene_key, state_key",
            (character_id,),
        ).fetchall()
        trackers = conn.execute(
            "SELECT * FROM dawn_character_trackers WHERE character_id = ? ORDER BY tracker_key",
            (character_id,),
        ).fetchall()
        markers = conn.execute(
            "SELECT * FROM dawn_character_markers WHERE character_id = ? ORDER BY scene_key, marker_key, id",
            (character_id,),
        ).fetchall()
        statuses = conn.execute(
            "SELECT * FROM dawn_character_statuses WHERE character_id = ? ORDER BY status_group, display_name, status_key",
            (character_id,),
        ).fetchall()
        bonds = conn.execute(
            "SELECT * FROM dawn_character_bonds WHERE character_id = ? ORDER BY target_name",
            (character_id,),
        ).fetchall()
        outlooks = conn.execute(
            "SELECT * FROM dawn_character_outlooks WHERE character_id = ? ORDER BY slot_index, display_name",
            (character_id,),
        ).fetchall()
    return {
        "character": dict(character) if character else None,
        "attributes": [dict(row) for row in attributes],
        "stats": [dict(row) for row in stats],
        "skills": [dict(row) for row in skills],
        "boons": [dict(row) for row in boons],
        "techniques": [dict(row) for row in techniques],
        "advancements": [dict(row) for row in advancements],
        "modifiers": [dict(row) for row in modifiers],
        "roll_state": [dict(row) for row in roll_state],
        "trackers": [
            {
                **dict(row),
                "payload_json": json.loads(str(row["payload_json"] or "{}")) if str(row["payload_json"] or "").strip() else {},
            }
            for row in trackers
        ],
        "markers": [
            {
                **dict(row),
                "payload_json": json.loads(str(row["payload_json"] or "{}")) if str(row["payload_json"] or "").strip() else {},
            }
            for row in markers
        ],
        "statuses": [
            {
                **dict(row),
                "payload_json": json.loads(str(row["payload_json"] or "{}")) if str(row["payload_json"] or "").strip() else {},
            }
            for row in statuses
        ],
        "bonds": [
            {
                **dict(row),
                "tags": _json_load_list(row["tags_json"]),
            }
            for row in bonds
        ],
        "outlooks": [dict(row) for row in outlooks],
    }


def _build_character_resource_systems(bundle: dict, *, stats_by_key: dict[str, dict], trackers_by_key: dict[str, dict]) -> list[dict]:
    technique_levels = _technique_level_map(bundle.get("techniques") or [])
    technique_names = _technique_name_map(bundle.get("techniques") or [])
    technique_definitions = list_technique_definitions()
    technique_definition_map = {
        str(row.get("technique_key", "")).strip().lower(): dict(row)
        for row in technique_definitions
        if str(row.get("technique_key", "")).strip()
    }
    choice_state_map: dict[str, dict] = {}
    for row in bundle.get("roll_state", []) or []:
        scene_key = str(row.get("scene_key", "")).strip().lower()
        state_key = str(row.get("state_key", "")).strip().lower()
        if scene_key != RESOURCE_CHOICE_SCENE_KEY or not state_key:
            continue
        choice_state_map[state_key] = _json_load_dict(row.get("state_json", "{}"))
    weapon_technique_choices = [
        {
            "technique_key": str(row.get("technique_key", "")).strip().lower(),
            "display_name": str(row.get("display_name", "")).strip(),
            "tags": list(row.get("tags") or []),
        }
        for row in technique_definitions
        if any(str(tag).strip().lower() == "weapon" for tag in list(row.get("tags") or []))
    ]
    spellcrafter_augment_rows = [
        {"augment_key": "dire", "display_name": "Dire Augment"},
        {"augment_key": "focused", "display_name": "Focused Augment"},
        {"augment_key": "wild", "display_name": "Wild Augment"},
        {"augment_key": "salient", "display_name": "Salient Augment"},
    ]
    owned_weapon_rows = [
        dict(row)
        for row in list(bundle.get("techniques") or [])
        if any(
            str(tag).strip().lower() == "weapon"
            for tag in list((technique_definition_map.get(str(row.get("technique_key", "")).strip().lower(), {}) or {}).get("tags", []) or [])
        )
    ]
    resource_rows = []
    for system in list_resource_systems():
        technique_key = str(system.get("technique_key", "")).strip().lower()
        resource_key = str(system.get("resource_key", "")).strip().lower()
        storage_kind = str(system.get("storage_kind", "")).strip().lower()
        owned_level = int(technique_levels.get(technique_key, 0) or 0)
        required_level = int(system.get("level", 1) or 1)
        owned = owned_level >= required_level
        character_row = {}
        if storage_kind == "stat":
            character_row = dict(stats_by_key.get(resource_key, {}) or {})
        elif storage_kind == "tracker":
            character_row = dict(trackers_by_key.get(resource_key, {}) or {})
        elif storage_kind == "choice":
            if technique_key == "blade_smith" and resource_key in {"arsenal", "forged_techniques"} and owned:
                available_rows = [
                    {
                        "technique_key": str(row.get("technique_key", "")).strip().lower(),
                        "display_name": str(row.get("display_name", "")).strip(),
                    }
                    for row in weapon_technique_choices
                    if str(row.get("technique_key", "")).strip() and str(row.get("display_name", "")).strip()
                ]
                choice_keys = [str(row.get("technique_key", "")).strip().lower() for row in available_rows]
                choice_names = [str(row.get("display_name", "")).strip() for row in available_rows]
                available_name_map = {
                    str(row.get("technique_key", "")).strip().lower(): str(row.get("display_name", "")).strip()
                    for row in available_rows
                }
                counts_by_key: dict[str, int] = {}
                if resource_key == "arsenal":
                    counts_by_key = {key: 1 for key in choice_keys}
                else:
                    stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                    raw_counts = stored_state.get("counts_by_key", {})
                    if isinstance(raw_counts, dict):
                        for raw_key, raw_value in raw_counts.items():
                            target_key = str(raw_key or "").strip().lower()
                            if target_key not in available_name_map:
                                continue
                            count_value = max(0, int(raw_value or 0))
                            if count_value:
                                counts_by_key[target_key] = count_value
                selected_names = [available_name_map[key] for key in choice_keys if counts_by_key.get(key, 0) > 0]
                counted_names = [
                    f"{available_name_map[key]} x{int(counts_by_key.get(key, 0) or 0)}"
                    for key in choice_keys
                    if counts_by_key.get(key, 0) > 0
                ]
                character_row = {
                    "choice_count": sum(int(value or 0) for value in counts_by_key.values()) if resource_key == "forged_techniques" else len(choice_names),
                    "selected_keys": choice_keys,
                    "selected_names": selected_names if resource_key == "forged_techniques" else choice_names,
                    "display_name": str(system.get("display_name", resource_key)).strip(),
                    "is_active": 1,
                    "payload_json": {
                        "choice_mode": "hardcoded_weapon_tag",
                        "available_keys": choice_keys,
                        "available_names": choice_names,
                        "selected_keys": choice_keys,
                        "selected_names": selected_names if resource_key == "forged_techniques" else choice_names,
                        "counts_by_key": counts_by_key,
                        "counted_names": counted_names,
                        "notes": "Temporary DAWN testbed behavior: all Weapon-tagged techniques are treated as chosen.",
                    },
                }
            elif technique_key == "warring_ascendant" and resource_key == "transformed_weapon_technique" and owned:
                stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                selected_key = str(stored_state.get("selected_key", "")).strip().lower()
                if not selected_key:
                    selected_key = next(
                        (
                            str(row.get("technique_key", "")).strip().lower()
                            for row in weapon_technique_choices
                            if str(row.get("technique_key", "")).strip().lower() != "warring_ascendant"
                        ),
                        "",
                    )
                selected_name = next((str(row.get("display_name", "")).strip() for row in weapon_technique_choices if str(row.get("technique_key", "")).strip().lower() == selected_key), "")
                if selected_key:
                    character_row = {
                        "choice_count": 1,
                        "selected_keys": [selected_key],
                        "selected_names": [selected_name] if selected_name else [],
                        "display_name": str(system.get("display_name", resource_key)).strip(),
                        "is_active": 1,
                        "payload_json": {
                            "selected_key": selected_key,
                            "selected_name": selected_name,
                            "available_keys": [str(row.get("technique_key", "")).strip().lower() for row in weapon_technique_choices if str(row.get("technique_key", "")).strip()],
                            "available_names": [str(row.get("display_name", "")).strip() for row in weapon_technique_choices if str(row.get("display_name", "")).strip()],
                        },
                    }
            elif technique_key == "warring_ascendant" and resource_key == "transformed_bonus_technique" and owned:
                stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                selected_key = str(stored_state.get("selected_key", "")).strip().lower()
                if not selected_key:
                    selected_key = next(
                        (
                            str(row.get("technique_key", "")).strip().lower()
                            for row in list(bundle.get("techniques") or [])
                            if str(row.get("technique_key", "")).strip().lower() not in {"warring_ascendant"}
                        ),
                        "",
                    )
                selected_name = technique_names.get(selected_key, "")
                if selected_key:
                    character_row = {
                        "choice_count": 1,
                        "selected_keys": [selected_key],
                        "selected_names": [selected_name] if selected_name else [],
                        "display_name": str(system.get("display_name", resource_key)).strip(),
                        "is_active": 1,
                        "payload_json": {
                            "selected_key": selected_key,
                            "selected_name": selected_name,
                        },
                    }
            elif technique_key == "weaponsmith" and resource_key == "primary_form" and owned:
                stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                selected_key = str(stored_state.get("selected_key", "")).strip().lower()
                if not selected_key:
                    selected_key = next(
                        (
                            str(row.get("technique_key", "")).strip().lower()
                            for row in owned_weapon_rows
                            if str(row.get("technique_key", "")).strip().lower() != "weaponsmith"
                        ),
                        "",
                    )
                selected_name = technique_names.get(selected_key, "") or next((str(row.get("display_name", "")).strip() for row in weapon_technique_choices if str(row.get("technique_key", "")).strip().lower() == selected_key), "")
                if selected_key:
                    character_row = {
                        "choice_count": 1,
                        "selected_keys": [selected_key],
                        "selected_names": [selected_name] if selected_name else [],
                        "display_name": str(system.get("display_name", resource_key)).strip(),
                        "is_active": 1,
                        "payload_json": {
                            "selected_key": selected_key,
                            "selected_name": selected_name,
                        },
                    }
            elif technique_key == "weaponsmith" and resource_key == "secondary_form" and owned:
                stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                primary_state = choice_state_map.get(_choice_resource_state_key(technique_key, "primary_form"), {})
                primary_selected_key = str(primary_state.get("selected_key", "")).strip().lower()
                if not primary_selected_key:
                    primary_selected_key = next((str(row.get("technique_key", "")).strip().lower() for row in owned_weapon_rows if str(row.get("technique_key", "")).strip()), "")
                selected_key = str(stored_state.get("selected_key", "")).strip().lower()
                if not selected_key:
                    selected_key = next(
                        (
                            str(row.get("technique_key", "")).strip().lower()
                            for row in weapon_technique_choices
                            if str(row.get("technique_key", "")).strip().lower() not in {primary_selected_key, "weaponsmith"}
                        ),
                        "",
                    )
                selected_name = next((str(row.get("display_name", "")).strip() for row in weapon_technique_choices if str(row.get("technique_key", "")).strip().lower() == selected_key), "")
                if selected_key:
                    character_row = {
                        "choice_count": 1,
                        "selected_keys": [selected_key],
                        "selected_names": [selected_name] if selected_name else [],
                        "display_name": str(system.get("display_name", resource_key)).strip(),
                        "is_active": 1,
                        "payload_json": {
                            "selected_key": selected_key,
                            "selected_name": selected_name,
                        },
                    }
            elif technique_key == "spellcrafter" and resource_key == "augments_known" and owned:
                known_count = min(max(int(owned_level or 0), 0), len(spellcrafter_augment_rows))
                selected_rows = spellcrafter_augment_rows[:known_count]
                character_row = {
                    "choice_count": len(selected_rows),
                    "selected_keys": [str(row.get("augment_key", "")).strip().lower() for row in selected_rows if str(row.get("augment_key", "")).strip()],
                    "selected_names": [str(row.get("display_name", "")).strip() for row in selected_rows if str(row.get("display_name", "")).strip()],
                    "display_name": str(system.get("display_name", resource_key)).strip(),
                    "is_active": 1,
                    "payload_json": {
                        "available_keys": [str(row.get("augment_key", "")).strip().lower() for row in spellcrafter_augment_rows],
                        "available_names": [str(row.get("display_name", "")).strip() for row in spellcrafter_augment_rows],
                        "selected_keys": [str(row.get("augment_key", "")).strip().lower() for row in selected_rows if str(row.get("augment_key", "")).strip()],
                        "selected_names": [str(row.get("display_name", "")).strip() for row in selected_rows if str(row.get("display_name", "")).strip()],
                    },
                }
            elif technique_key == "dual_wielder" and resource_key == "varied_blades_features" and owned:
                stored_state = choice_state_map.get(_choice_resource_state_key(technique_key, resource_key), {})
                raw_selected_keys = list(stored_state.get("selected_keys", []) or [])
                raw_selected_names = list(stored_state.get("selected_names", []) or [])
                selected_keys: list[str] = []
                selected_names: list[str] = []
                for index, raw_key in enumerate(raw_selected_keys):
                    normalized_key = str(raw_key or "").strip().lower()
                    if not normalized_key:
                        continue
                    selected_keys.append(normalized_key)
                    raw_name = str(raw_selected_names[index] if index < len(raw_selected_names) else "").strip()
                    selected_names.append(raw_name or normalized_key.replace("_", " ").title())
                if selected_keys:
                    active_index = max(0, int(stored_state.get("active_index", 0) or 0)) % len(selected_keys)
                    proc_count_this_turn = max(0, int(stored_state.get("proc_count_this_turn", 0) or 0))
                    next_index = (active_index + 1) % len(selected_keys) if len(selected_keys) > 1 else active_index
                    counted_names: list[str] = []
                    for index, label in enumerate(selected_names):
                        markers: list[str] = []
                        if index == active_index:
                            markers.append("Active")
                        elif len(selected_keys) > 1 and index == next_index:
                            markers.append("Next")
                        counted_names.append(f"{label} ({', '.join(markers)})" if markers else label)
                    character_row = {
                        "choice_count": len(selected_keys),
                        "selected_keys": selected_keys,
                        "selected_names": selected_names,
                        "display_name": str(system.get("display_name", resource_key)).strip(),
                        "is_active": 1,
                        "payload_json": {
                            "selected_keys": selected_keys,
                            "selected_names": selected_names,
                            "active_index": active_index,
                            "active_key": selected_keys[active_index],
                            "active_name": selected_names[active_index],
                            "next_key": selected_keys[next_index],
                            "next_name": selected_names[next_index],
                            "proc_count_this_turn": proc_count_this_turn,
                            "counted_names": counted_names,
                        },
                    }
        resource_rows.append(
            {
                **dict(system),
                "technique_name": technique_names.get(technique_key, ""),
                "technique_owned": owned,
                "owned_level": owned_level,
                "required_level": required_level,
                "configured": bool(character_row),
                "is_active": int(character_row.get("is_active", 0) or 0),
                "current_value": character_row.get("current_value", character_row.get("choice_count")),
                "maximum_value_current": character_row.get("maximum_value"),
                "character_row": character_row,
            }
        )
    return resource_rows


def _build_character_stances(bundle: dict) -> list[dict]:
    technique_levels = _technique_level_map(bundle.get("techniques", []))
    state_map: dict[str, dict] = {}
    for row in bundle.get("roll_state", []) or []:
        scene_key = str(row.get("scene_key", "")).strip().lower()
        state_key = str(row.get("state_key", "")).strip().lower()
        if scene_key != RESOURCE_CHOICE_SCENE_KEY or not state_key.endswith(":state"):
            continue
        state_map[state_key] = _json_load_dict(row.get("state_json", "{}"))
    rows: list[dict] = []
    for definition in STANCE_STATE_DEFINITIONS:
        technique_key = str(definition.get("technique_key", "")).strip().lower()
        if int(technique_levels.get(technique_key, 0) or 0) < 1:
            continue
        state_payload = dict(state_map.get(f"{technique_key}:state", {}) or {})
        state_field = str(definition.get("state_field", "")).strip()
        active_flag = bool(state_payload.get(state_field))
        raw_meta = state_payload.get("stance_meta", {})
        meta_bucket = raw_meta if isinstance(raw_meta, dict) else {}
        stance_meta = meta_bucket.get(str(definition.get("stance_key", "")).strip().lower(), {})
        stance_meta = stance_meta if isinstance(stance_meta, dict) else {}
        rows.append(
            {
                **dict(definition),
                "is_active": int(active_flag),
                "activated_at": str(stance_meta.get("activated_at", "")).strip(),
                "activated_by_action": str(stance_meta.get("activated_by_action", "")).strip().lower(),
                "deactivated_at": str(stance_meta.get("deactivated_at", "")).strip(),
                "deactivated_by_action": str(stance_meta.get("deactivated_by_action", "")).strip().lower(),
                "payload_json": state_payload,
            }
        )
    return rows


def get_character_snapshot(character_id: int) -> Optional[dict]:
    bundle = get_character_bundle(character_id)
    if not bundle["character"]:
        return None
    stats_by_key = {str(row["stat_key"]).strip().lower(): dict(row) for row in bundle["stats"]}
    trackers_by_key = {str(row["tracker_key"]).strip().lower(): dict(row) for row in bundle["trackers"]}
    character_techniques = bundle["techniques"]
    resource_systems = _build_character_resource_systems(bundle, stats_by_key=stats_by_key, trackers_by_key=trackers_by_key)
    stances = _build_character_stances(bundle)
    technique_passive_modifiers = get_passive_modifier_rows(character_techniques, action_key="skirmish")
    summary = aggregate_roll_modifiers(bundle["modifiers"] + technique_passive_modifiers, action_key="skirmish")
    options = build_action_options_for_character_techniques(character_techniques, action_key="skirmish")
    turn_state = get_character_turn_state(character_id)
    combo_state = get_character_combo_state(character_id)
    return {
        "character": bundle["character"],
        "character_db_path": CHARACTER_DB_PATH,
        "technique_db_path": TECHNIQUE_DB_PATH,
        "attributes": {key: stats_by_key.get(key, {}) for key in ATTRIBUTE_KEYS},
        "stats": stats_by_key,
        "skills": bundle["skills"],
        "boons": bundle["boons"],
        "bonds": bundle["bonds"],
        "techniques": character_techniques,
        "advancements": bundle["advancements"],
        "roll_state": bundle["roll_state"],
        "turn_state": turn_state,
        "combo_state": combo_state,
        "trackers": bundle["trackers"],
        "markers": bundle["markers"],
        "statuses": bundle.get("statuses", []),
        "resource_systems": resource_systems,
        "active_resource_systems": [row for row in resource_systems if int(row.get("is_active", 0) or 0)],
        "stances": stances,
        "active_stances": [row for row in stances if int(row.get("is_active", 0) or 0)],
        "technique_action_flags": list_action_flags_for_character_techniques(character_techniques),
        "skirmish_modifier_summary": {
            "totals": summary.totals,
            "annotations": summary.annotations,
            "sources": [
                {
                    "source_name": source.source_name,
                    "stat_key": source.stat_key,
                    "modifier_mode": source.modifier_mode,
                    "value": source.value,
                    "formula_text": source.formula_text,
                    "notes": source.notes,
                }
                for source in summary.sources
            ],
        },
        "skirmish_options": [
            {
                "technique_key": option.technique_key,
                "technique_name": option.technique_name,
                "option_key": option.option_key,
                "label": option.label,
                "source_name": option.source_name,
                "prompt": option.prompt,
                "brief": option.brief,
                "resource_costs": option.resource_costs,
                "applied_modifiers": option.applied_modifiers,
                "counts_as_action_keys": option.counts_as_action_keys,
                "counts_as_attribute_keys": option.counts_as_attribute_keys,
                "replaces_action_keys": option.replaces_action_keys,
                "replaces_attribute_keys": option.replaces_attribute_keys,
                "condition_text": option.condition_text,
                "condition_json": option.condition_json,
                "trigger_rows": option.trigger_rows,
                "post_resolution": option.post_resolution,
            }
            for option in options
        ],
    }


def get_character_choice_resource_state(character_id: int, technique_key: str, resource_key: str) -> dict:
    target_state_key = _choice_resource_state_key(technique_key, resource_key)
    state_map = get_character_roll_state_map(character_id, scene_key=RESOURCE_CHOICE_SCENE_KEY)
    return dict(state_map.get(target_state_key, {}) or {})


def set_character_choice_resource_state(character_id: int, technique_key: str, resource_key: str, state: dict) -> dict:
    target_state_key = _choice_resource_state_key(technique_key, resource_key)
    set_character_roll_state(
        character_id,
        target_state_key,
        dict(state or {}),
        scene_key=RESOURCE_CHOICE_SCENE_KEY,
    )
    return get_character_choice_resource_state(character_id, technique_key, resource_key)


def adjust_character_choice_resource_count(
    character_id: int,
    technique_key: str,
    resource_key: str,
    choice_key: str,
    delta: int,
    *,
    allowed_choice_keys: Optional[list[str]] = None,
) -> dict:
    target_choice_key = str(choice_key or "").strip().lower()
    if not target_choice_key:
        return get_character_choice_resource_state(character_id, technique_key, resource_key)
    allowed = {
        str(value or "").strip().lower()
        for value in list(allowed_choice_keys or [])
        if str(value).strip()
    }
    if allowed and target_choice_key not in allowed:
        return get_character_choice_resource_state(character_id, technique_key, resource_key)
    state = get_character_choice_resource_state(character_id, technique_key, resource_key)
    counts_by_key = state.get("counts_by_key", {})
    if not isinstance(counts_by_key, dict):
        counts_by_key = {}
    current_value = int(counts_by_key.get(target_choice_key, 0) or 0)
    next_value = max(0, current_value + int(delta or 0))
    if next_value:
        counts_by_key[target_choice_key] = next_value
    else:
        counts_by_key.pop(target_choice_key, None)
    state["counts_by_key"] = counts_by_key
    state["updated_at"] = _now()
    return set_character_choice_resource_state(character_id, technique_key, resource_key, state)


def get_character_by_name(name: str) -> Optional[dict]:
    init_db()
    target = str(name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_characters
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    return dict(row) if row else None


def get_character_by_id(character_id: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM dawn_characters WHERE id = ? LIMIT 1",
            (int(character_id),),
        ).fetchone()
    return dict(row) if row else None


TURN_STATE_SCENE_KEY = "turn"
TURN_STATE_HISTORY_KEY = "action_history"
COMBO_STATE_SCENE_KEY = "combo"
COMBO_STATE_HISTORY_KEY = "action_history"


def get_character_roll_state_map(character_id: int, *, scene_key: str = TURN_STATE_SCENE_KEY) -> dict[str, dict]:
    init_db()
    target_scene = str(scene_key or "").strip()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT state_key, state_json
            FROM dawn_character_roll_state
            WHERE character_id = ? AND scene_key = ?
            ORDER BY state_key ASC
            """,
            (int(character_id), target_scene),
        ).fetchall()
    result: dict[str, dict] = {}
    for row in rows:
        state_key = str(row["state_key"] or "").strip()
        if not state_key:
            continue
        result[state_key] = _json_load_dict(row["state_json"])
    return result


def set_character_roll_state(character_id: int, state_key: str, state_json: dict, *, scene_key: str = TURN_STATE_SCENE_KEY) -> None:
    init_db()
    target_scene = str(scene_key or "").strip()
    target_key = str(state_key or "").strip()
    if not target_scene or not target_key:
        return
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_character_roll_state (character_id, scene_key, state_key, state_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(character_id, scene_key, state_key) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (int(character_id), target_scene, target_key, _json_dump(state_json or {}), _now()),
        )
        conn.commit()


def delete_character_roll_state(character_id: int, state_key: str, *, scene_key: str = TURN_STATE_SCENE_KEY) -> None:
    init_db()
    target_scene = str(scene_key or "").strip()
    target_key = str(state_key or "").strip()
    if not target_scene or not target_key:
        return
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM dawn_character_roll_state
            WHERE character_id = ? AND scene_key = ? AND state_key = ?
            """,
            (int(character_id), target_scene, target_key),
        )
        conn.commit()


def clear_character_roll_state_scene(character_id: int, *, scene_key: str = TURN_STATE_SCENE_KEY) -> None:
    init_db()
    target_scene = str(scene_key or "").strip()
    if not target_scene:
        return
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM dawn_character_roll_state WHERE character_id = ? AND scene_key = ?",
            (int(character_id), target_scene),
        )
        conn.commit()


def _build_action_state_from_scene(character_id: int, *, scene_key: str, history_key: str) -> dict:
    state_map = get_character_roll_state_map(character_id, scene_key=scene_key)
    history_row = dict(state_map.get(history_key, {}) or {})
    history = _json_load_list(_json_dump(history_row.get("history", [])))
    normalized_history = [dict(row) for row in history if isinstance(row, dict)]
    counts: dict[str, int] = {}
    swift_count = 0
    non_swift_count = 0
    for row in normalized_history:
        effective_keys = {
            str(value).strip().lower()
            for value in list(row.get("effective_action_keys", []) or [])
            if str(value).strip()
        }
        base_key = str(row.get("action_key", "")).strip().lower()
        if base_key:
            effective_keys.add(base_key)
        if bool(row.get("is_swift")):
            swift_count += 1
        else:
            non_swift_count += 1
        for action_key in effective_keys:
            counts[action_key] = counts.get(action_key, 0) + 1
    return {
        "history": normalized_history,
        "counts": counts,
        "swift_count": swift_count,
        "non_swift_count": non_swift_count,
        "used_non_swift_action": non_swift_count > 0,
        "last_action": dict(normalized_history[-1]) if normalized_history else {},
    }


def get_character_turn_state(character_id: int) -> dict:
    return _build_action_state_from_scene(character_id, scene_key=TURN_STATE_SCENE_KEY, history_key=TURN_STATE_HISTORY_KEY)


def get_character_combo_state(character_id: int) -> dict:
    return _build_action_state_from_scene(character_id, scene_key=COMBO_STATE_SCENE_KEY, history_key=COMBO_STATE_HISTORY_KEY)


def reset_character_turn_state(character_id: int) -> None:
    clear_character_roll_state_scene(character_id, scene_key=TURN_STATE_SCENE_KEY)
    reset_character_turn_limited_stats(character_id)


def reset_character_turn_limited_stats(character_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_character_stats
            SET current_value = starting_value, updated_at = ?
            WHERE character_id = ? AND lower(stat_key) IN ('armor', 'evasion')
            """,
            (_now(), int(character_id)),
        )
        conn.commit()


def record_character_action(
    character_id: int,
    *,
    action_key: str,
    effective_action_keys: list[str] | None = None,
    attribute_key: str = "",
    option_keys: list[str] | None = None,
    notes: list[str] | None = None,
    is_swift: bool = False,
) -> dict:
    turn_state = get_character_turn_state(character_id)
    combo_state = get_character_combo_state(character_id)
    turn_history = [dict(row) for row in turn_state.get("history", [])]
    combo_history = [dict(row) for row in combo_state.get("history", [])]
    normalized_effective_keys = sorted(
        {
            str(value).strip().lower()
            for value in list(effective_action_keys or []) + [str(action_key or "").strip().lower()]
            if str(value).strip()
        }
    )
    entry = {
        "index": len(combo_history) + 1,
        "turn_index": len(turn_history) + 1,
        "action_key": str(action_key or "").strip().lower(),
        "effective_action_keys": normalized_effective_keys,
        "attribute_key": str(attribute_key or "").strip().lower(),
        "option_keys": [str(value).strip() for value in list(option_keys or []) if str(value).strip()],
        "notes": [str(value).strip() for value in list(notes or []) if str(value).strip()],
        "is_swift": bool(is_swift),
        "recorded_at": _now(),
    }
    turn_history.append(dict(entry))
    combo_history.append(dict(entry))
    set_character_roll_state(
        character_id,
        TURN_STATE_HISTORY_KEY,
        {
            "history": turn_history,
            "updated_at": entry["recorded_at"],
        },
        scene_key=TURN_STATE_SCENE_KEY,
    )
    set_character_roll_state(
        character_id,
        COMBO_STATE_HISTORY_KEY,
        {
            "history": combo_history,
            "updated_at": entry["recorded_at"],
        },
        scene_key=COMBO_STATE_SCENE_KEY,
    )
    return {
        "turn_state": get_character_turn_state(character_id),
        "combo_state": get_character_combo_state(character_id),
    }


def list_owned_characters(owner_user_id: int) -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_characters
            WHERE owner_id = ?
            ORDER BY name COLLATE NOCASE
            """,
            (int(owner_user_id or 0),),
        ).fetchall()
    return [dict(row) for row in rows]


def list_characters() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_characters
            ORDER BY name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) for row in rows]


def set_character_stat_current(character_id: int, stat_key: str, current_value: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_character_stats
            SET current_value = ?, updated_at = ?
            WHERE character_id = ? AND lower(stat_key) = lower(?)
            """,
            (int(current_value or 0), _now(), int(character_id), str(stat_key or "").strip()),
        )
        conn.commit()


def get_character_tracker(character_id: int, tracker_key: str) -> Optional[dict]:
    init_db()
    target_key = str(tracker_key or "").strip().lower()
    if not target_key:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_character_trackers
            WHERE character_id = ? AND lower(tracker_key) = lower(?)
            LIMIT 1
            """,
            (int(character_id), target_key),
        ).fetchone()
    if not row:
        return None
    payload = json.loads(str(row["payload_json"] or "{}"))
    return {
        **dict(row),
        "payload_json": payload if isinstance(payload, dict) else {},
    }


def get_character_status(character_id: int, status_key: str) -> Optional[dict]:
    init_db()
    target_key = str(status_key or "").strip().lower()
    if not target_key:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_character_statuses
            WHERE character_id = ? AND lower(status_key) = lower(?)
            LIMIT 1
            """,
            (int(character_id), target_key),
        ).fetchone()
    if not row:
        return None
    payload = _json_load_dict(row["payload_json"])
    return {
        **dict(row),
        "payload_json": payload if isinstance(payload, dict) else {},
    }


def set_character_status_active(character_id: int, status_key: str, is_active: bool) -> Optional[dict]:
    init_db()
    target_key = str(status_key or "").strip().lower()
    if not target_key:
        return None
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_character_statuses
            SET is_active = ?, updated_at = ?
            WHERE character_id = ? AND lower(status_key) = lower(?)
            """,
            (1 if is_active else 0, _now(), int(character_id), target_key),
        )
        conn.commit()
    return get_character_status(character_id, target_key)


def list_character_statuses(character_id: int, *, active_only: bool = False) -> list[dict]:
    init_db()
    with get_connection() as conn:
        query = """
            SELECT * FROM dawn_character_statuses
            WHERE character_id = ?
        """
        params: list[object] = [int(character_id)]
        if active_only:
            query += " AND is_active = 1"
        query += " ORDER BY status_group, display_name, status_key"
        rows = conn.execute(query, tuple(params)).fetchall()
    results: list[dict] = []
    for row in rows:
        payload = _json_load_dict(row["payload_json"])
        results.append(
            {
                **dict(row),
                "payload_json": payload if isinstance(payload, dict) else {},
            }
        )
    return results


def clear_character_statuses_by_timing(character_id: int, timings: list[str] | set[str] | tuple[str, ...]) -> list[dict]:
    init_db()
    target_timings = {
        str(value or "").strip().lower()
        for value in list(timings or [])
        if str(value).strip()
    }
    if not target_timings:
        return []
    active_rows = list_character_statuses(character_id, active_only=True)
    cleared: list[dict] = []
    for row in active_rows:
        payload = row.get("payload_json", {})
        timing = str(payload.get("removal_timing", "")).strip().lower()
        if timing not in target_timings:
            continue
        updated = set_character_status_active(character_id, str(row.get("status_key", "")).strip(), False)
        if updated:
            cleared.append(updated)
    return cleared


def set_character_tracker_current(character_id: int, tracker_key: str, current_value: int) -> Optional[dict]:
    init_db()
    target_key = str(tracker_key or "").strip().lower()
    row = get_character_tracker(character_id, target_key)
    if not row:
        return None
    maximum_value = row.get("maximum_value")
    new_value = int(current_value or 0)
    if maximum_value is not None:
        new_value = min(new_value, int(maximum_value or 0))
    new_value = max(0, new_value)
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_character_trackers
            SET current_value = ?, updated_at = ?
            WHERE character_id = ? AND lower(tracker_key) = lower(?)
            """,
            (new_value, _now(), int(character_id), target_key),
        )
        conn.commit()
    return get_character_tracker(character_id, target_key)


def adjust_character_tracker_current(character_id: int, tracker_key: str, delta: int) -> Optional[dict]:
    row = get_character_tracker(character_id, tracker_key)
    if not row:
        return None
    current_value = int(row.get("current_value", 0) or 0)
    return set_character_tracker_current(character_id, tracker_key, current_value + int(delta or 0))


def adjust_character_stat_current(character_id: int, stat_key: str, delta: int) -> Optional[dict]:
    init_db()
    target_key = str(stat_key or "").strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_character_stats
            WHERE character_id = ? AND lower(stat_key) = lower(?)
            LIMIT 1
            """,
            (int(character_id), target_key),
        ).fetchone()
        if not row:
            return None
        current_value = int(row["current_value"] or 0)
        maximum_value = row["maximum_value"]
        new_value = current_value + int(delta or 0)
        if maximum_value is not None:
            new_value = min(new_value, int(maximum_value or 0))
        new_value = max(0, new_value)
        conn.execute(
            """
            UPDATE dawn_character_stats
            SET current_value = ?, updated_at = ?
            WHERE character_id = ? AND lower(stat_key) = lower(?)
            """,
            (new_value, _now(), int(character_id), target_key),
        )
        conn.commit()
        updated = conn.execute(
            """
            SELECT * FROM dawn_character_stats
            WHERE character_id = ? AND lower(stat_key) = lower(?)
            LIMIT 1
            """,
            (int(character_id), target_key),
        ).fetchone()
    return dict(updated) if updated else None
