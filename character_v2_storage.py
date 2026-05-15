import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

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


def _load_json_list(raw_value: str) -> list:
    try:
        value = json.loads(str(raw_value or "[]"))
    except Exception:
        return []
    return value if isinstance(value, list) else []


def _load_json_dict(raw_value: str) -> dict:
    try:
        value = json.loads(str(raw_value or "{}"))
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _normalize_name_list(values: list[str], *, limit: Optional[int] = None) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = str(raw_value or "").strip()
        if not value:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(value)
        if limit is not None and len(cleaned) >= limit:
            break
    return cleaned


def _normalize_techniques(values: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    seen: set[str] = set()
    for entry in values:
        name = str((entry or {}).get("name", "")).strip()
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        try:
            level = int((entry or {}).get("level", 1) or 1)
        except Exception:
            level = 1
        cleaned.append({"name": name, "level": max(1, min(3, level))})
    return cleaned


def _normalize_tier_list(values: list[str]) -> list[str]:
    allowed = {"tier i", "tier ii", "tier iii"}
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = str(raw_value or "").strip()
        if not value:
            continue
        key = value.casefold()
        if key not in allowed or key in seen:
            continue
        seen.add(key)
        cleaned.append(value.upper())
    return cleaned


def _normalize_skills(values: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for entry in values:
        attribute = str((entry or {}).get("attribute", "")).strip()
        name = str((entry or {}).get("name", "")).strip()
        if not attribute or not name:
            continue
        key = (attribute.casefold(), name.casefold())
        if key in seen:
            continue
        seen.add(key)
        try:
            rank = int((entry or {}).get("rank", 0) or 0)
        except Exception:
            rank = 0
        cleaned.append(
            {
                "attribute": attribute,
                "name": name,
                "rank": max(0, min(3, rank)),
            }
        )
    return cleaned


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS character_v2_profiles (
                character_name TEXT PRIMARY KEY,
                body TEXT NOT NULL DEFAULT '',
                talent TEXT NOT NULL DEFAULT '',
                spirit TEXT NOT NULL DEFAULT '',
                mind TEXT NOT NULL DEFAULT '',
                ability_rank TEXT NOT NULL DEFAULT '',
                tier TEXT NOT NULL DEFAULT '',
                advancement_points_spent INTEGER NOT NULL DEFAULT 0,
                advancement_points_available INTEGER NOT NULL DEFAULT 0,
                unlocked_advancement_tiers_json TEXT NOT NULL DEFAULT '[]',
                skills_json TEXT NOT NULL DEFAULT '[]',
                combat_json TEXT NOT NULL DEFAULT '{}',
                outlooks_json TEXT NOT NULL DEFAULT '[]',
                boons_json TEXT NOT NULL DEFAULT '[]',
                archetypes_json TEXT NOT NULL DEFAULT '[]',
                techniques_json TEXT NOT NULL DEFAULT '[]',
                technique_level_cap INTEGER NOT NULL DEFAULT 5,
                seeded_from_sheet INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS character_v2_panels (
                message_id INTEGER PRIMARY KEY,
                requester_id INTEGER NOT NULL DEFAULT 0,
                character_name TEXT NOT NULL DEFAULT '',
                section TEXT NOT NULL DEFAULT '',
                section_state_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(character_v2_profiles)").fetchall()
        }
        if "combat_json" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN combat_json TEXT NOT NULL DEFAULT '{}'")
            conn.execute(
                """
                UPDATE character_v2_profiles
                SET combat_json = '{}'
                WHERE combat_json IS NULL OR trim(combat_json) = ''
                """
            )
        if "tier" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN tier TEXT NOT NULL DEFAULT ''")
        if "ability_rank" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN ability_rank TEXT NOT NULL DEFAULT ''")
        if "advancement_points_spent" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN advancement_points_spent INTEGER NOT NULL DEFAULT 0")
        if "advancement_points_available" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN advancement_points_available INTEGER NOT NULL DEFAULT 0")
        if "unlocked_advancement_tiers_json" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN unlocked_advancement_tiers_json TEXT NOT NULL DEFAULT '[]'")
        if "skills_json" not in columns:
            conn.execute("ALTER TABLE character_v2_profiles ADD COLUMN skills_json TEXT NOT NULL DEFAULT '[]'")
        conn.commit()


def _row_to_profile(row: sqlite3.Row) -> dict:
    return {
        "character_name": str(row["character_name"]),
        "body": str(row["body"] or ""),
        "talent": str(row["talent"] or ""),
        "spirit": str(row["spirit"] or ""),
        "mind": str(row["mind"] or ""),
        "ability_rank": str(row["ability_rank"] or "").strip(),
        "tier": str(row["tier"] or "").strip(),
        "advancement_points_spent": max(0, int(row["advancement_points_spent"] or 0)),
        "advancement_points_available": max(0, int(row["advancement_points_available"] or 0)),
        "unlocked_advancement_tiers": _normalize_tier_list(_load_json_list(row["unlocked_advancement_tiers_json"])),
        "skills": _normalize_skills(_load_json_list(row["skills_json"])),
        "combat": _load_json_dict(row["combat_json"]),
        "outlooks": _normalize_name_list(_load_json_list(row["outlooks_json"]), limit=3),
        "boons": _normalize_name_list(_load_json_list(row["boons_json"]), limit=8),
        "archetypes": _normalize_name_list(_load_json_list(row["archetypes_json"]), limit=3),
        "techniques": _normalize_techniques(_load_json_list(row["techniques_json"])),
        "technique_level_cap": max(1, int(row["technique_level_cap"] or 5)),
        "seeded_from_sheet": bool(row["seeded_from_sheet"]),
        "updated_at": str(row["updated_at"] or ""),
    }


def get_profile(character_name: str) -> Optional[dict]:
    init_db()
    target = str(character_name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM character_v2_profiles
            WHERE lower(character_name) = lower(?)
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    return _row_to_profile(row) if row else None


def upsert_profile(data: dict) -> bool:
    init_db()
    character_name = str((data or {}).get("character_name", "")).strip()
    if not character_name:
        return False
    outlooks = _normalize_name_list(list((data or {}).get("outlooks") or []), limit=3)
    boons = _normalize_name_list(list((data or {}).get("boons") or []), limit=8)
    archetypes = _normalize_name_list(list((data or {}).get("archetypes") or []), limit=3)
    techniques = _normalize_techniques(list((data or {}).get("techniques") or []))
    unlocked_advancement_tiers = _normalize_tier_list(list((data or {}).get("unlocked_advancement_tiers") or []))
    skills = _normalize_skills(list((data or {}).get("skills") or []))
    combat = dict((data or {}).get("combat") or {})
    try:
        technique_level_cap = int((data or {}).get("technique_level_cap", 5) or 5)
    except Exception:
        technique_level_cap = 5
    try:
        advancement_points_spent = int((data or {}).get("advancement_points_spent", 0) or 0)
    except Exception:
        advancement_points_spent = 0
    try:
        advancement_points_available = int((data or {}).get("advancement_points_available", 0) or 0)
    except Exception:
        advancement_points_available = 0
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO character_v2_profiles (
                character_name, body, talent, spirit, mind, tier, advancement_points_spent,
                ability_rank, advancement_points_available, unlocked_advancement_tiers_json, skills_json, combat_json, outlooks_json, boons_json,
                archetypes_json, techniques_json, technique_level_cap, seeded_from_sheet, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(character_name) DO UPDATE SET
                body = excluded.body,
                talent = excluded.talent,
                spirit = excluded.spirit,
                mind = excluded.mind,
                tier = excluded.tier,
                advancement_points_spent = excluded.advancement_points_spent,
                ability_rank = excluded.ability_rank,
                advancement_points_available = excluded.advancement_points_available,
                unlocked_advancement_tiers_json = excluded.unlocked_advancement_tiers_json,
                skills_json = excluded.skills_json,
                combat_json = excluded.combat_json,
                outlooks_json = excluded.outlooks_json,
                boons_json = excluded.boons_json,
                archetypes_json = excluded.archetypes_json,
                techniques_json = excluded.techniques_json,
                technique_level_cap = excluded.technique_level_cap,
                seeded_from_sheet = excluded.seeded_from_sheet,
                updated_at = excluded.updated_at
            """,
            (
                character_name,
                str((data or {}).get("body", "")).strip(),
                str((data or {}).get("talent", "")).strip(),
                str((data or {}).get("spirit", "")).strip(),
                str((data or {}).get("mind", "")).strip(),
                str((data or {}).get("tier", "")).strip(),
                max(0, advancement_points_spent),
                str((data or {}).get("ability_rank", "")).strip(),
                max(0, advancement_points_available),
                json.dumps(unlocked_advancement_tiers),
                json.dumps(skills),
                json.dumps(combat),
                json.dumps(outlooks),
                json.dumps(boons),
                json.dumps(archetypes),
                json.dumps(techniques),
                max(1, technique_level_cap),
                1 if (data or {}).get("seeded_from_sheet") else 0,
                _now(),
            ),
        )
        conn.commit()
    return True


def ensure_profile(character_name: str) -> dict:
    existing = get_profile(character_name)
    if existing is not None:
        return existing
    upsert_profile({"character_name": character_name})
    return get_profile(character_name) or {
        "character_name": str(character_name or "").strip(),
        "body": "",
        "talent": "",
        "spirit": "",
        "mind": "",
        "ability_rank": "",
        "tier": "",
        "advancement_points_spent": 0,
        "advancement_points_available": 0,
        "unlocked_advancement_tiers": [],
        "skills": [],
        "combat": {},
        "outlooks": [],
        "boons": [],
        "archetypes": [],
        "techniques": [],
        "technique_level_cap": 5,
        "seeded_from_sheet": False,
        "updated_at": "",
    }


def update_profile(character_name: str, **changes) -> dict:
    current = ensure_profile(character_name)
    merged = dict(current)
    merged.update(changes)
    upsert_profile(merged)
    return get_profile(character_name) or merged


def get_panel_state(message_id: int) -> Optional[dict]:
    init_db()
    try:
        target = int(message_id or 0)
    except Exception:
        return None
    if target <= 0:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM character_v2_panels
            WHERE message_id = ?
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    if row is None:
        return None
    return {
        "message_id": int(row["message_id"] or 0),
        "requester_id": int(row["requester_id"] or 0),
        "character_name": str(row["character_name"] or "").strip(),
        "section": str(row["section"] or "").strip(),
        "section_state": _load_json_dict(row["section_state_json"]),
        "updated_at": str(row["updated_at"] or ""),
    }


def upsert_panel_state(message_id: int, requester_id: int, character_name: str, *, section: str = "", section_state: Optional[dict] = None) -> bool:
    init_db()
    try:
        target_message_id = int(message_id or 0)
        target_requester_id = int(requester_id or 0)
    except Exception:
        return False
    target_name = str(character_name or "").strip()
    if target_message_id <= 0 or target_requester_id <= 0 or not target_name:
        return False
    state_json = json.dumps(dict(section_state or {}))
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO character_v2_panels (
                message_id, requester_id, character_name, section, section_state_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET
                requester_id = excluded.requester_id,
                character_name = excluded.character_name,
                section = excluded.section,
                section_state_json = excluded.section_state_json,
                updated_at = excluded.updated_at
            """,
            (
                target_message_id,
                target_requester_id,
                target_name,
                str(section or "").strip(),
                state_json,
                _now(),
            ),
        )
        conn.commit()
    return True


def delete_panel_state(message_id: int) -> bool:
    init_db()
    try:
        target = int(message_id or 0)
    except Exception:
        return False
    if target <= 0:
        return False
    with get_connection() as conn:
        conn.execute("DELETE FROM character_v2_panels WHERE message_id = ?", (target,))
        conn.commit()
    return True


def upsert_technique(character_name: str, technique_name: str, level: int) -> dict:
    current = ensure_profile(character_name)
    target_name = str(technique_name or "").strip()
    if not target_name:
        return current
    techniques = []
    updated = False
    for entry in list(current.get("techniques") or []):
        name = str((entry or {}).get("name", "")).strip()
        if not name:
            continue
        if name.casefold() == target_name.casefold():
            techniques.append({"name": name, "level": max(1, min(3, int(level or 1)))})
            updated = True
        else:
            techniques.append({"name": name, "level": max(1, min(3, int((entry or {}).get("level", 1) or 1)))})
    if not updated:
        techniques.append({"name": target_name, "level": max(1, min(3, int(level or 1)))})
    return update_profile(character_name, techniques=techniques)


def remove_technique(character_name: str, technique_name: str) -> dict:
    current = ensure_profile(character_name)
    target_name = str(technique_name or "").strip().casefold()
    techniques = [
        {"name": str((entry or {}).get("name", "")).strip(), "level": max(1, min(3, int((entry or {}).get("level", 1) or 1)))}
        for entry in list(current.get("techniques") or [])
        if str((entry or {}).get("name", "")).strip()
        and str((entry or {}).get("name", "")).strip().casefold() != target_name
    ]
    return update_profile(character_name, techniques=techniques)
