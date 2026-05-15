from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

from database_paths import CHARACTER_V2_DAWN_COMBAT_DB

DB_PATH = CHARACTER_V2_DAWN_COMBAT_DB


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


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_sql: str) -> None:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    existing = {str(row["name"]).strip().lower() for row in rows}
    if column_name.lower() in existing:
        return
    conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_sql}")


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dawn_active_characters (
                guild_id INTEGER NOT NULL DEFAULT 0,
                user_id INTEGER NOT NULL DEFAULT 0,
                character_id INTEGER NOT NULL DEFAULT 0,
                character_name TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (guild_id, user_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dawn_channel_encounters (
                channel_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL DEFAULT 0,
                manager_user_id INTEGER NOT NULL DEFAULT 0,
                encounter_name TEXT NOT NULL DEFAULT '',
                board_message_id INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'lobby',
                round_number INTEGER NOT NULL DEFAULT 1,
                current_member_id INTEGER NOT NULL DEFAULT 0,
                tension_current INTEGER NOT NULL DEFAULT 0,
                drama_current INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dawn_encounter_teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                team_key TEXT NOT NULL DEFAULT '',
                team_name TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_core INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(channel_id, team_key)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dawn_encounter_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                team_id INTEGER NOT NULL,
                member_type TEXT NOT NULL DEFAULT 'character',
                character_id INTEGER NOT NULL DEFAULT 0,
                character_name TEXT NOT NULL DEFAULT '',
                owner_user_id INTEGER NOT NULL DEFAULT 0,
                npc_name TEXT NOT NULL DEFAULT '',
                current_ap INTEGER NOT NULL DEFAULT 0,
                has_acted_round INTEGER NOT NULL DEFAULT 0,
                is_present INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(channel_id, member_type, character_id, npc_name)
            )
            """
        )
        _ensure_column(conn, "dawn_channel_encounters", "encounter_name", "encounter_name TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "dawn_channel_encounters", "tension_current", "tension_current INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "dawn_channel_encounters", "drama_current", "drama_current INTEGER NOT NULL DEFAULT 0")
        conn.commit()


def set_active_character(guild_id: int, user_id: int, character_id: int, character_name: str) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_active_characters (guild_id, user_id, character_id, character_name, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                character_id = excluded.character_id,
                character_name = excluded.character_name,
                updated_at = excluded.updated_at
            """,
            (int(guild_id or 0), int(user_id or 0), int(character_id or 0), str(character_name or "").strip(), _now()),
        )
        conn.commit()


def get_active_character(guild_id: int, user_id: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_active_characters
            WHERE guild_id = ? AND user_id = ?
            LIMIT 1
            """,
            (int(guild_id or 0), int(user_id or 0)),
        ).fetchone()
    return dict(row) if row else None


def ensure_encounter(channel_id: int, guild_id: int, manager_user_id: int, encounter_name: str = "") -> None:
    init_db()
    now = _now()
    cleaned_name = str(encounter_name or "").strip()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_channel_encounters (
                channel_id, guild_id, manager_user_id, encounter_name, board_message_id, status,
                round_number, current_member_id, tension_current, drama_current, updated_at, created_at
            ) VALUES (?, ?, ?, ?, 0, 'lobby', 1, 0, 0, 0, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                guild_id = excluded.guild_id,
                manager_user_id = excluded.manager_user_id,
                encounter_name = CASE
                    WHEN excluded.encounter_name != '' THEN excluded.encounter_name
                    ELSE dawn_channel_encounters.encounter_name
                END,
                updated_at = excluded.updated_at
            """,
            (int(channel_id), int(guild_id), int(manager_user_id), cleaned_name, now, now),
        )
        _ensure_core_teams(conn, int(channel_id))
        conn.commit()


def get_encounter_scene_state(channel_id: int) -> dict:
    encounter = get_encounter(int(channel_id) or 0) or {}
    return {
        "tension_current": int(encounter.get("tension_current", 0) or 0),
        "drama_current": int(encounter.get("drama_current", 0) or 0),
    }


def set_encounter_scene_resource(channel_id: int, resource_key: str, value: int) -> dict:
    init_db()
    target_key = str(resource_key or "").strip().lower()
    if target_key not in {"tension", "drama"}:
        return get_encounter_scene_state(channel_id)
    column_name = "tension_current" if target_key == "tension" else "drama_current"
    clamped_value = max(0, int(value or 0))
    with get_connection() as conn:
        conn.execute(
            f"""
            UPDATE dawn_channel_encounters
            SET {column_name} = ?, updated_at = ?
            WHERE channel_id = ?
            """,
            (clamped_value, _now(), int(channel_id)),
        )
        conn.commit()
    return get_encounter_scene_state(channel_id)


def adjust_encounter_scene_resource(channel_id: int, resource_key: str, delta: int) -> dict:
    state = get_encounter_scene_state(channel_id)
    target_key = str(resource_key or "").strip().lower()
    current_value = int(state.get(f"{target_key}_current", 0) or 0)
    return set_encounter_scene_resource(channel_id, target_key, current_value + int(delta or 0))


def set_encounter_tension(channel_id: int, value: int) -> dict:
    return set_encounter_scene_resource(channel_id, "tension", value)


def adjust_encounter_tension(channel_id: int, delta: int) -> dict:
    return adjust_encounter_scene_resource(channel_id, "tension", delta)


def set_encounter_drama(channel_id: int, value: int) -> dict:
    return set_encounter_scene_resource(channel_id, "drama", value)


def adjust_encounter_drama(channel_id: int, delta: int) -> dict:
    return adjust_encounter_scene_resource(channel_id, "drama", delta)


def reset_encounter(channel_id: int, guild_id: int, manager_user_id: int, encounter_name: str) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM dawn_encounter_members WHERE channel_id = ?", (int(channel_id),))
        conn.execute("DELETE FROM dawn_encounter_teams WHERE channel_id = ?", (int(channel_id),))
        conn.execute("DELETE FROM dawn_channel_encounters WHERE channel_id = ?", (int(channel_id),))
        conn.commit()
    ensure_encounter(channel_id, guild_id, manager_user_id, encounter_name=encounter_name)


def _ensure_core_teams(conn: sqlite3.Connection, channel_id: int) -> None:
    core_rows = [
        ("player_team", "PLAYER TEAM", 1, 1),
        ("enemy_team", "ENEMY TEAM", 2, 1),
    ]
    now = _now()
    for team_key, team_name, sort_order, is_core in core_rows:
        conn.execute(
            """
            INSERT INTO dawn_encounter_teams (channel_id, team_key, team_name, sort_order, is_core, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id, team_key) DO UPDATE SET
                team_name = excluded.team_name,
                sort_order = excluded.sort_order,
                is_core = excluded.is_core,
                updated_at = excluded.updated_at
            """,
            (channel_id, team_key, team_name, sort_order, is_core, now),
        )


def set_board_message_id(channel_id: int, message_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_channel_encounters
            SET board_message_id = ?, updated_at = ?
            WHERE channel_id = ?
            """,
            (int(message_id or 0), _now(), int(channel_id)),
        )
        conn.commit()


def get_team_by_key(channel_id: int, team_key: str) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_encounter_teams
            WHERE channel_id = ? AND lower(team_key) = lower(?)
            LIMIT 1
            """,
            (int(channel_id), str(team_key or "").strip()),
        ).fetchone()
    return dict(row) if row else None


def list_teams(channel_id: int) -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_encounter_teams
            WHERE channel_id = ?
            ORDER BY sort_order ASC, id ASC
            """,
            (int(channel_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def add_team(channel_id: int, team_name: str) -> int:
    init_db()
    cleaned_name = str(team_name or "").strip() or "NEW TEAM"
    key_base = cleaned_name.lower().replace(" ", "_")
    with get_connection() as conn:
        existing_count = conn.execute(
            "SELECT COUNT(*) AS c FROM dawn_encounter_teams WHERE channel_id = ?",
            (int(channel_id),),
        ).fetchone()["c"]
        team_key = f"{key_base}_{existing_count + 1}"
        cursor = conn.execute(
            """
            INSERT INTO dawn_encounter_teams (channel_id, team_key, team_name, sort_order, is_core, updated_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (int(channel_id), team_key, cleaned_name, int(existing_count) + 1, _now()),
        )
        conn.commit()
        return int(cursor.lastrowid)


def rename_team(team_id: int, team_name: str) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_encounter_teams
            SET team_name = ?, updated_at = ?
            WHERE id = ?
            """,
            (str(team_name or "").strip() or "TEAM", _now(), int(team_id)),
        )
        conn.commit()


def delete_team(team_id: int) -> bool:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM dawn_encounter_teams WHERE id = ? LIMIT 1",
            (int(team_id),),
        ).fetchone()
        if not row or int(row["is_core"] or 0):
            return False
        fallback = conn.execute(
            """
            SELECT * FROM dawn_encounter_teams
            WHERE channel_id = ? AND team_key = 'enemy_team'
            LIMIT 1
            """,
            (int(row["channel_id"]),),
        ).fetchone()
        if fallback:
            conn.execute(
                """
                UPDATE dawn_encounter_members
                SET team_id = ?, updated_at = ?
                WHERE team_id = ?
                """,
                (int(fallback["id"]), _now(), int(team_id)),
            )
        conn.execute("DELETE FROM dawn_encounter_teams WHERE id = ?", (int(team_id),))
        conn.commit()
        return True


def add_character_member(channel_id: int, team_id: int, character_id: int, character_name: str, owner_user_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_encounter_members (
                channel_id, team_id, member_type, character_id, character_name, owner_user_id,
                npc_name, current_ap, has_acted_round, is_present, updated_at
            ) VALUES (?, ?, 'character', ?, ?, ?, '', 0, 0, 1, ?)
            ON CONFLICT(channel_id, member_type, character_id, npc_name) DO UPDATE SET
                team_id = excluded.team_id,
                character_name = excluded.character_name,
                owner_user_id = excluded.owner_user_id,
                is_present = 1,
                updated_at = excluded.updated_at
            """,
            (
                int(channel_id),
                int(team_id),
                int(character_id),
                str(character_name or "").strip(),
                int(owner_user_id or 0),
                _now(),
            ),
        )
        conn.commit()


def add_npc_member(channel_id: int, team_id: int, npc_name: str) -> None:
    init_db()
    cleaned_name = str(npc_name or "").strip()
    if not cleaned_name:
        return
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dawn_encounter_members (
                channel_id, team_id, member_type, character_id, character_name, owner_user_id,
                npc_name, current_ap, has_acted_round, is_present, updated_at
            ) VALUES (?, ?, 'npc', 0, ?, 0, ?, 0, 0, 1, ?)
            ON CONFLICT(channel_id, member_type, character_id, npc_name) DO UPDATE SET
                team_id = excluded.team_id,
                character_name = excluded.character_name,
                is_present = 1,
                updated_at = excluded.updated_at
            """,
            (int(channel_id), int(team_id), cleaned_name, cleaned_name, _now()),
        )
        conn.commit()


def move_member(member_id: int, team_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET team_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (int(team_id), _now(), int(member_id)),
        )
        conn.commit()


def list_members(channel_id: int) -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT m.*, t.team_name, t.team_key
            FROM dawn_encounter_members m
            JOIN dawn_encounter_teams t ON t.id = m.team_id
            WHERE m.channel_id = ? AND m.is_present = 1
            ORDER BY t.sort_order ASC, lower(m.character_name) ASC, m.id ASC
            """,
            (int(channel_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def get_member(member_id: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT m.*, t.team_name, t.team_key
            FROM dawn_encounter_members m
            JOIN dawn_encounter_teams t ON t.id = m.team_id
            WHERE m.id = ?
            LIMIT 1
            """,
            (int(member_id),),
        ).fetchone()
    return dict(row) if row else None


def get_member_by_character(channel_id: int, character_id: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT m.*, t.team_name, t.team_key
            FROM dawn_encounter_members m
            JOIN dawn_encounter_teams t ON t.id = m.team_id
            WHERE m.channel_id = ? AND m.member_type = 'character' AND m.character_id = ?
            LIMIT 1
            """,
            (int(channel_id), int(character_id)),
        ).fetchone()
    return dict(row) if row else None


def get_encounter(channel_id: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM dawn_channel_encounters WHERE channel_id = ? LIMIT 1",
            (int(channel_id),),
        ).fetchone()
    return dict(row) if row else None


def start_combat(channel_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_channel_encounters
            SET status = 'active', round_number = 1, current_member_id = 0, tension_current = 0, drama_current = 0, updated_at = ?
            WHERE channel_id = ?
            """,
            (_now(), int(channel_id)),
        )
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET current_ap = 0, has_acted_round = 0, updated_at = ?
            WHERE channel_id = ?
            """,
            (_now(), int(channel_id)),
        )
        conn.commit()


def end_combat(channel_id: int) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_channel_encounters
            SET status = 'ended', current_member_id = 0, updated_at = ?
            WHERE channel_id = ?
            """,
            (_now(), int(channel_id)),
        )
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET current_ap = 0, has_acted_round = 0, updated_at = ?
            WHERE channel_id = ?
            """,
            (_now(), int(channel_id)),
        )
        conn.commit()


def start_turn(channel_id: int, member_id: int) -> dict:
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE dawn_channel_encounters
            SET current_member_id = ?, updated_at = ?
            WHERE channel_id = ?
            """,
            (int(member_id), _now(), int(channel_id)),
        )
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET current_ap = 3, updated_at = ?
            WHERE id = ? AND channel_id = ?
            """,
            (_now(), int(member_id), int(channel_id)),
        )
        conn.commit()
    return get_encounter_snapshot(channel_id)


def end_turn(channel_id: int) -> dict:
    init_db()
    with get_connection() as conn:
        encounter = conn.execute(
            "SELECT * FROM dawn_channel_encounters WHERE channel_id = ? LIMIT 1",
            (int(channel_id),),
        ).fetchone()
        if not encounter:
            return get_encounter_snapshot(channel_id)
        current_member_id = int(encounter["current_member_id"] or 0)
        if current_member_id:
            conn.execute(
                """
                UPDATE dawn_encounter_members
                SET has_acted_round = 1, current_ap = 0, updated_at = ?
                WHERE id = ? AND channel_id = ?
                """,
                (_now(), current_member_id, int(channel_id)),
            )
        conn.execute(
            """
            UPDATE dawn_channel_encounters
            SET current_member_id = 0, updated_at = ?
            WHERE channel_id = ?
            """,
            (_now(), int(channel_id)),
        )
        member_rows = conn.execute(
            """
            SELECT has_acted_round FROM dawn_encounter_members
            WHERE channel_id = ? AND is_present = 1
            """,
            (int(channel_id),),
        ).fetchall()
        if member_rows and all(int(row["has_acted_round"] or 0) for row in member_rows):
            next_round = int(encounter["round_number"] or 1) + 1
            conn.execute(
                """
                UPDATE dawn_channel_encounters
                SET round_number = ?, updated_at = ?
                WHERE channel_id = ?
                """,
                (next_round, _now(), int(channel_id)),
            )
            conn.execute(
                """
                UPDATE dawn_encounter_members
                SET has_acted_round = 0, current_ap = 0, updated_at = ?
                WHERE channel_id = ?
                """,
                (_now(), int(channel_id)),
            )
        conn.commit()
    return get_encounter_snapshot(channel_id)


def spend_ap(channel_id: int, amount: int) -> Optional[dict]:
    init_db()
    with get_connection() as conn:
        encounter = conn.execute(
            "SELECT * FROM dawn_channel_encounters WHERE channel_id = ? LIMIT 1",
            (int(channel_id),),
        ).fetchone()
        if not encounter or not int(encounter["current_member_id"] or 0):
            return None
        member = conn.execute(
            "SELECT * FROM dawn_encounter_members WHERE id = ? LIMIT 1",
            (int(encounter["current_member_id"]),),
        ).fetchone()
        if not member:
            return None
        current_ap = int(member["current_ap"] or 0)
        spend = max(0, int(amount or 0))
        if current_ap < spend:
            return None
        new_ap = current_ap - spend
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET current_ap = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_ap, _now(), int(member["id"])),
        )
        conn.commit()
    return get_member(int(member["id"]))


def adjust_current_ap(channel_id: int, delta: int) -> Optional[dict]:
    init_db()
    change = int(delta or 0)
    with get_connection() as conn:
        encounter = conn.execute(
            "SELECT * FROM dawn_channel_encounters WHERE channel_id = ? LIMIT 1",
            (int(channel_id),),
        ).fetchone()
        if not encounter or not int(encounter["current_member_id"] or 0):
            return None
        member = conn.execute(
            "SELECT * FROM dawn_encounter_members WHERE id = ? LIMIT 1",
            (int(encounter["current_member_id"]),),
        ).fetchone()
        if not member:
            return None
        current_ap = int(member["current_ap"] or 0)
        new_ap = max(0, current_ap + change)
        conn.execute(
            """
            UPDATE dawn_encounter_members
            SET current_ap = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_ap, _now(), int(member["id"])),
        )
        conn.commit()
    return get_member(int(member["id"]))


def get_encounter_snapshot(channel_id: int) -> dict:
    init_db()
    encounter = get_encounter(channel_id) or {}
    teams = list_teams(channel_id)
    members = list_members(channel_id)
    current_member_id = int((encounter or {}).get("current_member_id", 0) or 0)
    by_team: dict[int, list[dict]] = {}
    current_member: Optional[dict] = None
    for member in members:
        by_team.setdefault(int(member["team_id"]), []).append(member)
        if int(member["id"]) == current_member_id:
            current_member = member
    return {
        "encounter": encounter,
        "teams": teams,
        "members": members,
        "members_by_team": by_team,
        "current_member": current_member,
    }
