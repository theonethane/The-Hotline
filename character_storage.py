import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional
import json
import openpyxl

from altimit_site_storage import delete_site_profile
from bond_storage import delete_character_bonds
from character_repository import (
    delete_character_core,
    get_character_core,
    get_character_core_by_legacy_id,
    list_character_cores,
    list_owned_character_cores,
    sync_character_core_from_legacy,
)
from cogs.character_v2_dawn.storage import delete_character_external_snapshots
from config_storage import get_tier_for_group as get_config_tier_for_group
from database_paths import BASE_DIR, POST_STORAGE_DB


DB_PATH = POST_STORAGE_DB
CHARACTER_LIST_WORKSHEET_NAME = "Character List"
MASTER_WORKBOOK_PATH = os.path.join(str(BASE_DIR), "CONTROL Master Sheet.xlsx")
CHARACTER_HEADERS = [
    "Owner",
    "Name",
    "Codename",
    "Age",
    "Tier",
    "Classification",
    "Status",
    "Image",
    "Mission Count",
    "Last Mission",
    "Group",
    "Character Sheet",
    "Character Thread",
    "Embed Color",
    "Influence",
    "Character ID",
    "Approved",
]


def _normalize_approved(value: object, default: str = "1") -> str:
    text = str(value if value is not None else default).strip().casefold()
    if not text:
        text = str(default).strip().casefold()
    if text in {"0", "false", "no", "n", "pending", "unapproved"}:
        return "0"
    return "1"


def _normalize_application_state(value: object, default: str = "approved") -> str:
    text = str(value if value is not None else default).strip().casefold()
    if text in {"draft", "pending", "approved"}:
        return text
    return str(default or "approved").strip().casefold() or "approved"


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


def _column_letter(index: int) -> str:
    target = max(1, int(index or 1))
    value = ""
    while target > 0:
        target, remainder = divmod(target - 1, 26)
        value = chr(65 + remainder) + value
    return value


def _generate_character_id(*, reserved: Optional[set[str]] = None) -> str:
    used = {str(value).strip().lower() for value in (reserved or set()) if str(value).strip()}
    while True:
        candidate = f"char_{secrets.token_hex(8)}"
        if candidate.lower() not in used:
            return candidate


def _record_row_values(record: dict) -> list[str]:
    return [str(record.get(header, "")).strip() for header in CHARACTER_HEADERS]


def _sheet_row_to_record(headers: list[str], row_values: list[str]) -> dict:
    return {
        str(header).strip(): str(row_values[index]).strip() if index < len(row_values) else ""
        for index, header in enumerate(headers)
        if str(header).strip()
    }


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS character_records (
                name TEXT PRIMARY KEY,
                character_id TEXT NOT NULL DEFAULT '',
                owner TEXT NOT NULL DEFAULT '',
                codename TEXT NOT NULL DEFAULT '',
                age TEXT NOT NULL DEFAULT '',
                tier TEXT NOT NULL DEFAULT '',
                classification TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                image TEXT NOT NULL DEFAULT '',
                mission_count TEXT NOT NULL DEFAULT '',
                last_mission TEXT NOT NULL DEFAULT '',
                group_name TEXT NOT NULL DEFAULT '',
                character_sheet TEXT NOT NULL DEFAULT '',
                character_thread TEXT NOT NULL DEFAULT '',
                embed_color TEXT NOT NULL DEFAULT '',
                influence TEXT NOT NULL DEFAULT '1',
                approved TEXT NOT NULL DEFAULT '1',
                application_state TEXT NOT NULL DEFAULT 'approved',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS character_private_profiles (
                name TEXT PRIMARY KEY,
                rp_answers_json TEXT NOT NULL DEFAULT '{}',
                application_json TEXT NOT NULL DEFAULT '{}',
                generated_summary TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(character_records)").fetchall()
        }
        if "influence" not in columns:
            conn.execute("ALTER TABLE character_records ADD COLUMN influence TEXT NOT NULL DEFAULT '1'")
        if "approved" not in columns:
            conn.execute("ALTER TABLE character_records ADD COLUMN approved TEXT NOT NULL DEFAULT '1'")
        if "application_state" not in columns:
            conn.execute("ALTER TABLE character_records ADD COLUMN application_state TEXT NOT NULL DEFAULT 'approved'")
        if "character_id" not in columns:
            conn.execute("ALTER TABLE character_records ADD COLUMN character_id TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_character_records_character_id
            ON character_records(character_id)
            WHERE trim(character_id) <> ''
            """
        )
        conn.execute(
            """
            UPDATE character_records
            SET influence = '1'
            WHERE influence IS NULL OR trim(influence) = ''
            """
        )
        conn.execute(
            """
            UPDATE character_records
            SET approved = '1'
            WHERE approved IS NULL OR trim(approved) = ''
            """
        )
        conn.execute(
            """
            UPDATE character_records
            SET application_state = CASE
                WHEN approved = '1' THEN 'approved'
                ELSE 'draft'
            END
            WHERE application_state IS NULL OR trim(application_state) = ''
            """
        )
        existing_ids = {
            str(row["character_id"]).strip().lower()
            for row in conn.execute(
                """
                SELECT character_id
                FROM character_records
                WHERE character_id IS NOT NULL AND trim(character_id) <> ''
                """
            ).fetchall()
        }
        missing_rows = conn.execute(
            """
            SELECT name
            FROM character_records
            WHERE character_id IS NULL OR trim(character_id) = ''
            ORDER BY name COLLATE NOCASE
            """
        ).fetchall()
        for row in missing_rows:
            next_id = _generate_character_id(reserved=existing_ids)
            existing_ids.add(next_id.lower())
            conn.execute(
                """
                UPDATE character_records
                SET character_id = ?
                WHERE lower(name) = lower(?)
                """,
                (next_id, str(row["name"]).strip()),
            )
        profile_columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(character_private_profiles)").fetchall()
        }
        if "application_json" not in profile_columns:
            conn.execute("ALTER TABLE character_private_profiles ADD COLUMN application_json TEXT NOT NULL DEFAULT '{}'")
        conn.execute(
            """
            UPDATE character_private_profiles
            SET application_json = '{}'
            WHERE application_json IS NULL OR trim(application_json) = ''
            """
        )
        conn.commit()


def ensure_character_headers(ws=None):
    del ws
    return


def _record_from_dict(data: dict) -> dict:
    group_value = str(data.get("Group", "")).strip()
    stored_tier = str(data.get("Tier", "")).strip()
    fallback_tier = int(stored_tier) if stored_tier.isdigit() else 1
    resolved_tier = str(get_config_tier_for_group(group_value, fallback_tier)).strip() if group_value else stored_tier
    return {
        "Owner": str(data.get("Owner", "")).strip(),
        "Name": str(data.get("Name", "")).strip(),
        "Codename": str(data.get("Codename", "")).strip(),
        "Age": str(data.get("Age", "")).strip(),
        "Tier": resolved_tier,
        "Classification": str(data.get("Classification", "")).strip(),
        "Status": str(data.get("Status", "")).strip(),
        "Image": str(data.get("Image", "")).strip(),
        "Mission Count": str(data.get("Mission Count", "")).strip(),
        "Last Mission": str(data.get("Last Mission", "")).strip(),
        "Group": group_value,
        "Character Sheet": str(data.get("Character Sheet", "")).strip(),
        "Character Thread": str(data.get("Character Thread", "")).strip(),
        "Embed Color": str(data.get("Embed Color", "")).strip(),
        "Influence": str(data.get("Influence", "1")).strip() or "1",
        "Character ID": str(data.get("Character ID", "")).strip(),
        "Approved": _normalize_approved(data.get("Approved", "1")),
        "Application State": _normalize_application_state(data.get("Application State", "approved")),
    }


def _row_to_dict(row: sqlite3.Row) -> dict:
    group_value = str(row["group_name"] or "").strip()
    stored_tier = str(row["tier"] or "").strip()
    fallback_tier = int(stored_tier) if stored_tier.isdigit() else 1
    resolved_tier = str(get_config_tier_for_group(group_value, fallback_tier)).strip() if group_value else stored_tier
    return {
        "Owner": str(row["owner"]),
        "Name": str(row["name"]),
        "Codename": str(row["codename"]),
        "Age": str(row["age"]),
        "Tier": resolved_tier,
        "Classification": str(row["classification"]),
        "Status": str(row["status"]),
        "Image": str(row["image"]),
        "Mission Count": str(row["mission_count"]),
        "Last Mission": str(row["last_mission"]),
        "Group": group_value,
        "Character Sheet": str(row["character_sheet"]),
        "Character Thread": str(row["character_thread"]),
        "Embed Color": str(row["embed_color"]),
        "Influence": str(row["influence"] or "1"),
        "Character ID": str(row["character_id"] or ""),
        "Approved": _normalize_approved(row["approved"], default="1"),
        "Application State": _normalize_application_state(row["application_state"], default="approved"),
        "Updated At": str(row["updated_at"] or ""),
    }


def import_character_list_from_sheet():
    init_db()
    if not os.path.exists(MASTER_WORKBOOK_PATH):
        return
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=False, data_only=False)
    try:
        worksheet = workbook[CHARACTER_LIST_WORKSHEET_NAME]
        values = []
        for row in worksheet.iter_rows(values_only=True):
            values.append(["" if value is None else str(value).strip() for value in list(row or [])])
    finally:
        workbook.close()
    headers = list(values[0]) if values else list(CHARACTER_HEADERS)
    now = _now()
    seen_ids: set[str] = set()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM character_records")
        for row_index, row_values in enumerate(values[1:], start=2):
            data = _record_from_dict(_sheet_row_to_record(headers, row_values))
            if not data["Name"]:
                continue
            current_id = str(data.get("Character ID", "")).strip()
            normalized_id = current_id.lower()
            if not current_id or normalized_id in seen_ids:
                current_id = _generate_character_id(reserved=seen_ids)
                data["Character ID"] = current_id
                pending_id_updates.append((row_index, current_id))
            seen_ids.add(current_id.lower())
            cur.execute(
                """
                INSERT INTO character_records (
                    name, character_id, owner, codename, age, tier, classification, status, image,
                    mission_count, last_mission, group_name, character_sheet, character_thread,
                    embed_color, influence, approved, application_state, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["Name"],
                    data["Character ID"],
                    data["Owner"],
                    data["Codename"],
                    data["Age"],
                    data["Tier"],
                    data["Classification"],
                    data["Status"],
                    data["Image"],
                    data["Mission Count"],
                    data["Last Mission"],
                    data["Group"],
                    data["Character Sheet"],
                    data["Character Thread"],
                    data["Embed Color"],
                    data["Influence"],
                    data["Approved"],
                    data["Application State"],
                    now,
                ),
            )
        conn.commit()


def bootstrap_character_data():
    init_db()
    # Character records now bootstrap from the internal database only.
    # Do not silently repopulate live state from the legacy workbook.
    return


def _overlay_core_record(record: Optional[dict], core: Optional[dict]) -> Optional[dict]:
    if record is None and core is None:
        return None
    merged = dict(record or {})
    core = dict(core or {})
    if core:
        merged["Name"] = str(core.get("name", merged.get("Name", ""))).strip()
        owner_text = str(core.get("owner_id", "")).strip()
        try:
            owner_numeric = int(owner_text or 0)
        except Exception:
            owner_numeric = 0
        if owner_numeric > 0:
            merged["Owner"] = owner_text
        merged["Codename"] = str(core.get("codename", merged.get("Codename", ""))).strip()
        merged["Age"] = str(core.get("age_text", merged.get("Age", ""))).strip()
        merged["Group"] = str(core.get("group_value", merged.get("Group", ""))).strip()
        merged["Tier"] = str(core.get("tier", merged.get("Tier", ""))).strip()
        merged["Classification"] = str(core.get("classification", merged.get("Classification", ""))).strip()
        merged["Status"] = str(core.get("status_text", merged.get("Status", ""))).strip()
        portrait_url = str(core.get("primary_portrait_url", "")).strip()
        if portrait_url:
            merged["Primary Portrait URL"] = portrait_url
            merged["Image"] = portrait_url
        chat_portrait_url = str(core.get("chat_portrait_url", "")).strip()
        if chat_portrait_url:
            merged["Chat Portrait URL"] = chat_portrait_url
        merged["Influence"] = str(core.get("influence", merged.get("Influence", "1"))).strip()
        merged["Character ID"] = str(core.get("legacy_character_id", merged.get("Character ID", ""))).strip()
        approval_state = str(core.get("approval_state", "")).strip()
        if approval_state:
            merged["Application State"] = approval_state
    merged.setdefault("Influence", "1")
    merged.setdefault("Application State", "approved")
    merged.setdefault("Approved", "1")
    return merged


def list_character_records() -> list[dict]:
    bootstrap_character_data()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM character_records ORDER BY name COLLATE NOCASE"
        ).fetchall()
    records = [_row_to_dict(row) for row in rows]
    cores_by_id = {
        str(entry.get("legacy_character_id", "")).strip(): entry
        for entry in list_character_cores()
        if str(entry.get("legacy_character_id", "")).strip()
    }
    return [_overlay_core_record(record, cores_by_id.get(str(record.get("Character ID", "")).strip())) for record in records]


def list_owned_characters(user_id: str | int) -> list[dict]:
    bootstrap_character_data()
    owner = str(user_id).strip()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM character_records
            WHERE owner = ?
            ORDER BY name COLLATE NOCASE
            """,
            (owner,),
        ).fetchall()
    records = [_row_to_dict(row) for row in rows]
    cores_by_id = {
        str(entry.get("legacy_character_id", "")).strip(): entry
        for entry in list_owned_character_cores(owner)
        if str(entry.get("legacy_character_id", "")).strip()
    }
    return [_overlay_core_record(record, cores_by_id.get(str(record.get("Character ID", "")).strip())) for record in records]


def get_character_record(name: str) -> Optional[dict]:
    bootstrap_character_data()
    target = str(name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM character_records
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    record = _row_to_dict(row) if row else None
    core = get_character_core(target)
    return _overlay_core_record(record, core)


def get_character_record_by_id(character_id: str) -> Optional[dict]:
    bootstrap_character_data()
    target = str(character_id or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM character_records
            WHERE character_id = ?
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    record = _row_to_dict(row) if row else None
    core = get_character_core_by_legacy_id(target)
    return _overlay_core_record(record, core)


def list_character_names_sorted() -> list[str]:
    return [str(record.get("Name", "")).strip() for record in list_character_records() if str(record.get("Name", "")).strip()]


def upsert_character_record(data: dict):
    init_db()
    record = _record_from_dict(data)
    if not record["Name"]:
        return False
    previous_name = ""
    with get_connection() as conn:
        existing_by_id = None
        if record["Character ID"]:
            existing_by_id = conn.execute(
                """
                SELECT *
                FROM character_records
                WHERE character_id = ?
                LIMIT 1
                """,
                (record["Character ID"],),
            ).fetchone()
        existing_by_name = conn.execute(
            """
            SELECT *
            FROM character_records
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (record["Name"],),
        ).fetchone()
        if (
            existing_by_id is not None
            and existing_by_name is not None
            and str(existing_by_id["name"]).strip().casefold() != str(existing_by_name["name"]).strip().casefold()
        ):
            return False
        existing_row = existing_by_id or existing_by_name
        existing_ids = {
            str(row["character_id"]).strip().lower()
            for row in conn.execute(
                """
                SELECT character_id
                FROM character_records
                WHERE character_id IS NOT NULL AND trim(character_id) <> ''
                """
            ).fetchall()
        }
        if existing_row is not None and str(existing_row["character_id"] or "").strip():
            existing_ids.discard(str(existing_row["character_id"]).strip().lower())
        if not record["Character ID"]:
            record["Character ID"] = (
                str(existing_row["character_id"]).strip()
                if existing_row is not None and str(existing_row["character_id"] or "").strip()
                else _generate_character_id(reserved=existing_ids)
            )
        elif record["Character ID"].lower() in existing_ids:
            return False
        approved_value = (
            data.get("Approved")
            if "Approved" in data
            else (existing_row["approved"] if existing_row is not None else "1")
        )
        record["Approved"] = _normalize_approved(approved_value, default="1")
        application_state_value = (
            data.get("Application State")
            if "Application State" in data
            else (existing_row["application_state"] if existing_row is not None else ("approved" if record["Approved"] == "1" else "draft"))
        )
        record["Application State"] = _normalize_application_state(
            application_state_value,
            default="approved" if record["Approved"] == "1" else "draft",
        )
        previous_name = str(existing_row["name"]).strip() if existing_row is not None else ""
        if existing_row is not None and previous_name.casefold() != record["Name"].casefold():
            conflict_row = conn.execute(
                """
                SELECT name
                FROM character_records
                WHERE lower(name) = lower(?) AND lower(name) <> lower(?)
                LIMIT 1
                """,
                (record["Name"], previous_name),
            ).fetchone()
            if conflict_row is not None:
                return False
        params = (
            record["Name"],
            record["Character ID"],
            record["Owner"],
            record["Codename"],
            record["Age"],
            record["Tier"],
            record["Classification"],
            record["Status"],
            record["Image"],
            record["Mission Count"],
            record["Last Mission"],
            record["Group"],
            record["Character Sheet"],
            record["Character Thread"],
            record["Embed Color"],
            record["Influence"],
            record["Approved"],
            record["Application State"],
            _now(),
        )
        if existing_row is None:
            conn.execute(
                """
                INSERT INTO character_records (
                    name, character_id, owner, codename, age, tier, classification, status, image,
                    mission_count, last_mission, group_name, character_sheet, character_thread,
                    embed_color, influence, approved, application_state, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                params,
            )
        else:
            conn.execute(
                """
                UPDATE character_records
                SET
                    name = ?,
                    character_id = ?,
                    owner = ?,
                    codename = ?,
                    age = ?,
                    tier = ?,
                    classification = ?,
                    status = ?,
                    image = ?,
                    mission_count = ?,
                    last_mission = ?,
                    group_name = ?,
                    character_sheet = ?,
                    character_thread = ?,
                    embed_color = ?,
                    influence = ?,
                    approved = ?,
                    application_state = ?,
                    updated_at = ?
                WHERE lower(name) = lower(?)
                """,
                params + (previous_name,),
            )
        conn.commit()
    try:
        sync_character_core_from_legacy(record["Name"], legacy_character_id=record["Character ID"])
    except Exception:
        pass
    return True


def get_character_private_profile(name: str) -> Optional[dict]:
    init_db()
    target = str(name or "").strip()
    if not target:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM character_private_profiles
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    if row is None:
        return None
    try:
        answers = json.loads(str(row["rp_answers_json"] or "{}"))
    except json.JSONDecodeError:
        answers = {}
    try:
        application_data = json.loads(str(row["application_json"] or "{}"))
    except json.JSONDecodeError:
        application_data = {}
    return {
        "Name": str(row["name"]),
        "RP Answers": answers if isinstance(answers, dict) else {},
        "Application Data": application_data if isinstance(application_data, dict) else {},
        "Generated Summary": str(row["generated_summary"] or ""),
    }


def upsert_character_private_profile(name: str, rp_answers: dict, generated_summary: str) -> bool:
    init_db()
    target = str(name or "").strip()
    if not target:
        return False
    payload = rp_answers if isinstance(rp_answers, dict) else {}
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO character_private_profiles (
                name, rp_answers_json, application_json, generated_summary, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                rp_answers_json = excluded.rp_answers_json,
                application_json = character_private_profiles.application_json,
                generated_summary = excluded.generated_summary,
                updated_at = excluded.updated_at
            """,
            (
                target,
                json.dumps(payload),
                "{}",
                str(generated_summary or "").strip(),
                _now(),
            ),
        )
        conn.commit()
    return True


def upsert_character_application_profile(
    name: str,
    *,
    application_data: Optional[dict] = None,
    rp_answers: Optional[dict] = None,
    generated_summary: Optional[str] = None,
) -> bool:
    init_db()
    target = str(name or "").strip()
    if not target:
        return False
    existing = get_character_private_profile(target) or {}
    existing_answers = existing.get("RP Answers") if isinstance(existing.get("RP Answers"), dict) else {}
    existing_application = existing.get("Application Data") if isinstance(existing.get("Application Data"), dict) else {}
    final_answers = rp_answers if isinstance(rp_answers, dict) else existing_answers
    final_application = application_data if isinstance(application_data, dict) else existing_application
    final_summary = str(
        generated_summary
        if generated_summary is not None
        else existing.get("Generated Summary", "")
    ).strip()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO character_private_profiles (
                name, rp_answers_json, application_json, generated_summary, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                rp_answers_json = excluded.rp_answers_json,
                application_json = excluded.application_json,
                generated_summary = excluded.generated_summary,
                updated_at = excluded.updated_at
            """,
            (
                target,
                json.dumps(final_answers if isinstance(final_answers, dict) else {}),
                json.dumps(final_application if isinstance(final_application, dict) else {}),
                final_summary,
                _now(),
            ),
        )
        conn.commit()
    return True


def rename_character_private_profile(old_name: str, new_name: str) -> bool:
    init_db()
    old_target = str(old_name or "").strip()
    new_target = str(new_name or "").strip()
    if not old_target or not new_target:
        return False
    if old_target.casefold() == new_target.casefold():
        return True
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM character_private_profiles
            WHERE lower(name) = lower(?)
            LIMIT 1
            """,
            (old_target,),
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            "DELETE FROM character_private_profiles WHERE lower(name) = lower(?)",
            (new_target,),
        )
        conn.execute(
            """
            UPDATE character_private_profiles
            SET name = ?, updated_at = ?
            WHERE lower(name) = lower(?)
            """,
            (new_target, _now(), old_target),
        )
        conn.commit()
    return True


def delete_character_record(name: str, *, delete_sheet: bool = True) -> bool:
    del delete_sheet
    init_db()
    target = str(name or "").strip()
    if not target:
        return False
    record = get_character_record(target)
    character_id = str((record or {}).get("Character ID", "")).strip()
    deleted_any = False
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM character_private_profiles WHERE lower(name) = lower(?)", (target,))
        deleted_any = cur.rowcount > 0 or deleted_any
        cur.execute("DELETE FROM character_records WHERE lower(name) = lower(?)", (target,))
        deleted_any = cur.rowcount > 0 or deleted_any
        conn.commit()
    try:
        deleted_any = delete_site_profile(target) or deleted_any
    except Exception:
        pass
    try:
        deleted_any = bool(delete_character_bonds(target)) or deleted_any
    except Exception:
        pass
    try:
        deleted_any = bool(delete_character_external_snapshots(target)) or deleted_any
    except Exception:
        pass
    try:
        deleted_any = delete_character_core(target, legacy_character_id=character_id) or deleted_any
    except Exception:
        pass
    return deleted_any
