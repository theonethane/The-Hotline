from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from config_storage import get_class_configuration_for_group, get_tier_for_group
from database_paths import ALTIMIT_SITE_STORAGE_DB, CHARACTER_V2_DAWN_CHARACTERS_DB, POST_STORAGE_DB
from cogs.character_v2_dawn import storage as dawn_storage


_REPOSITORY_READY = False
_DEFAULT_RULESET_KEY = "dawn_house_default"
_DEFAULT_PROFILE_KEY = "__default__"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_int(value: object, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return int(default)


def _json_load(raw_value: object, default: Any) -> Any:
    try:
        loaded = json.loads(str(raw_value))
    except Exception:
        return default
    return loaded


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _normalize_name(value: object) -> str:
    return str(value or "").strip()


def _normalize_owner_id(value: object) -> int:
    return max(0, _parse_int(value, 0))


def _connect_post() -> sqlite3.Connection:
    conn = sqlite3.connect(POST_STORAGE_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _connect_site() -> sqlite3.Connection:
    conn = sqlite3.connect(ALTIMIT_SITE_STORAGE_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _connect_dawn() -> sqlite3.Connection:
    conn = sqlite3.connect(CHARACTER_V2_DAWN_CHARACTERS_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _extract_personal_value(site_payload: dict, *labels: str) -> str:
    editor = site_payload.get("character_editor") if isinstance(site_payload.get("character_editor"), dict) else {}
    personal = editor.get("personal") if isinstance(editor.get("personal"), dict) else {}
    label_map = {
        "Codename": "codename",
        "Age / DOB": "age_dob",
        "Pronouns": "pronouns",
        "Program Class": "program_class",
        "Status": "status",
        "Classification": "classification",
    }
    for label in labels:
        mapped = label_map.get(label)
        if mapped:
            value = str(personal.get(mapped, "")).strip()
            if value:
                return value
    snapshot = site_payload.get("snapshot") if isinstance(site_payload.get("snapshot"), dict) else {}
    details = snapshot.get("personal_details") if isinstance(snapshot.get("personal_details"), list) else []
    for entry in details:
        if not isinstance(entry, dict):
            continue
        entry_label = str(entry.get("label", "")).strip().casefold()
        if entry_label in {str(label).strip().casefold() for label in labels}:
            value = str(entry.get("value", "")).strip()
            if value:
                return value
    if "Program Class" in labels:
        value = str(snapshot.get("program_class", "")).strip()
        if value:
            return value
    return ""


def _extract_site_image(site_payload: dict) -> str:
    editor = site_payload.get("character_editor") if isinstance(site_payload.get("character_editor"), dict) else {}
    image = str(editor.get("image", "")).strip()
    if image:
        return image
    directory_preview = site_payload.get("directory_preview") if isinstance(site_payload.get("directory_preview"), dict) else {}
    for key in ("image", "portrait", "avatar_url"):
        value = str(directory_preview.get(key, "")).strip()
        if value:
            return value
    return ""


def _extract_chat_portrait_url(site_payload: dict, fallback_image: str) -> str:
    editor = site_payload.get("character_editor") if isinstance(site_payload.get("character_editor"), dict) else {}
    personal = editor.get("personal") if isinstance(editor.get("personal"), dict) else {}
    explicit = str(personal.get("chat_portrait_url", "")).strip()
    if explicit:
        return explicit
    resolved = str(personal.get("chat_portrait_resolved_url", "")).strip()
    if resolved and resolved != str(fallback_image or "").strip():
        return resolved
    return ""


def _extract_influence(site_payload: dict, default: int) -> int:
    snapshot = site_payload.get("snapshot") if isinstance(site_payload.get("snapshot"), dict) else {}
    extras = snapshot.get("attribute_extras") if isinstance(snapshot.get("attribute_extras"), list) else []
    editor = site_payload.get("character_editor") if isinstance(site_payload.get("character_editor"), dict) else {}
    if isinstance(editor.get("attribute_extras"), list):
        extras = editor.get("attribute_extras") or extras
    for entry in extras:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("label", "")).strip().casefold() == "influence":
            return max(0, _parse_int(entry.get("value", default), default))
    return max(0, int(default))


def _normalize_group_value(raw_value: object, fallback: str = "") -> str:
    raw_text = str(raw_value or "").strip()
    if raw_text:
        config = get_class_configuration_for_group(raw_text)
        if config:
            normalized = str(config.get("group_value", "")).strip()
            if normalized:
                return normalized
    return str(fallback or raw_text or "").strip()


def _candidate_aliases(name: str, codename: str, owner_source_names: list[str]) -> set[str]:
    aliases: set[str] = set()
    target = str(name or "").strip()
    codename_text = str(codename or "").strip()
    first_token = target.split()[0] if target.split() else ""
    preferred_codename_alias = f"{first_token} {codename_text}".strip() if first_token and codename_text else ""
    for source_name in owner_source_names:
        cleaned = str(source_name or "").strip()
        if not cleaned or cleaned.casefold() == target.casefold():
            continue
        if preferred_codename_alias and cleaned.casefold() == preferred_codename_alias.casefold():
            aliases.add(cleaned)
            continue
        if first_token and cleaned.casefold().startswith(first_token.casefold() + " ") and codename_text:
            if codename_text.casefold() in cleaned.casefold():
                aliases.add(cleaned)
    return aliases


def _load_post_profile_state() -> tuple[dict[str, list[dict]], dict[tuple[str, str], dict]]:
    by_owner: dict[str, list[dict]] = {}
    by_owner_and_source: dict[tuple[str, str], dict] = {}
    with _connect_post() as conn:
        rows = [dict(row) for row in conn.execute("SELECT * FROM character_post_profiles").fetchall()]
    for row in rows:
        owner_key = str(row.get("owner_user_id", "")).strip()
        source_name = str(row.get("source_character_name", "")).strip()
        by_owner.setdefault(owner_key, []).append(row)
        if owner_key and source_name:
            profile_key = (owner_key.casefold(), source_name.casefold())
            current = by_owner_and_source.get(profile_key)
            is_default = str(row.get("profile_name", "")).strip() == _DEFAULT_PROFILE_KEY
            is_active = _parse_int(row.get("is_active", 0), 0) == 1
            if current is None or (is_default and is_active):
                by_owner_and_source[profile_key] = row
    return by_owner, by_owner_and_source


def _choose_portrait_seed(
    *,
    owner_id: int,
    canonical_name: str,
    aliases: set[str],
    site_image: str,
    record_image: str,
    profiles_by_owner_and_source: dict[tuple[str, str], dict],
) -> tuple[str, str]:
    owner_key = str(owner_id).strip().casefold()
    candidate_names = [canonical_name] + sorted(aliases)
    for source_name in candidate_names:
        row = profiles_by_owner_and_source.get((owner_key, str(source_name).strip().casefold()))
        if not row:
            continue
        avatar_url = str(row.get("avatar_url", "")).strip()
        if avatar_url:
            return avatar_url, f"post_profile:{source_name}"
    if site_image:
        return site_image, "site_image"
    if record_image:
        return record_image, "legacy_record_image"
    return "", "missing"


def _load_site_profile_map() -> dict[str, dict]:
    results: dict[str, dict] = {}
    with _connect_site() as conn:
        rows = conn.execute("SELECT name, payload_json, updated_at FROM site_profiles").fetchall()
    for row in rows:
        name = _normalize_name(row["name"])
        if not name:
            continue
        payload = _json_load(row["payload_json"] or "{}", {})
        if not isinstance(payload, dict):
            payload = {}
        payload["updated_at"] = str(row["updated_at"] or "").strip()
        results[name.casefold()] = payload
    return results


def _load_legacy_record_map() -> dict[str, dict]:
    results: dict[str, dict] = {}
    with _connect_post() as conn:
        rows = conn.execute("SELECT * FROM character_records ORDER BY name COLLATE NOCASE").fetchall()
    for row in rows:
        name = _normalize_name(row["name"])
        if name:
            results[name.casefold()] = dict(row)
    return results


def _load_dawn_rows() -> list[dict]:
    dawn_storage.init_db()
    with _connect_dawn() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM dawn_characters ORDER BY id ASC").fetchall()]


def _canonical_row_count() -> int:
    with _connect_dawn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS count FROM dawn_characters WHERE trim(legacy_character_id) <> ''"
        ).fetchone()
    return max(0, int((row or {})["count"] if row else 0))


def _legacy_record_count() -> int:
    with _connect_post() as conn:
        row = conn.execute("SELECT COUNT(*) AS count FROM character_records").fetchone()
    return max(0, int((row or {})["count"] if row else 0))


def _find_existing_dawn_row(
    *,
    dawn_rows: list[dict],
    legacy_character_id: str,
    canonical_name: str,
    owner_id: int,
    aliases: set[str],
) -> Optional[dict]:
    legacy_target = str(legacy_character_id or "").strip().casefold()
    canonical_casefold = canonical_name.casefold()
    owner_target = int(owner_id or 0)
    if legacy_target:
        for row in dawn_rows:
            if str(row.get("legacy_character_id", "")).strip().casefold() == legacy_target:
                return row
    for row in dawn_rows:
        if str(row.get("name", "")).strip().casefold() == canonical_casefold:
            return row
    alias_casefolds = {alias.casefold() for alias in aliases if str(alias).strip()}
    if alias_casefolds:
        for row in dawn_rows:
            row_name = str(row.get("name", "")).strip().casefold()
            if row_name in alias_casefolds and (owner_target <= 0 or _normalize_owner_id(row.get("owner_id")) == owner_target):
                return row
    return None


def _canonical_payload_from_sources(
    *,
    canonical_name: str,
    record: Optional[dict],
    site_payload: Optional[dict],
    owner_profiles: list[dict],
    profiles_by_owner_and_source: dict[tuple[str, str], dict],
    existing_core: Optional[dict],
) -> dict:
    record = dict(record or {})
    site_payload = dict(site_payload or {})
    def _record_value(*keys: str) -> object:
        for key in keys:
            if key in record:
                return record.get(key)
        return ""

    owner_id = _normalize_owner_id(_record_value("owner", "Owner"))
    codename = _extract_personal_value(site_payload, "Codename") or str(_record_value("codename", "Codename")).strip()
    age_text = _extract_personal_value(site_payload, "Age / DOB") or str(_record_value("age", "Age")).strip()
    pronouns = _extract_personal_value(site_payload, "Pronouns") or str((existing_core or {}).get("pronouns", "")).strip()
    group_raw = (
        _extract_personal_value(site_payload, "Program Class")
        or str(_record_value("group_name", "Group")).strip()
        or str((existing_core or {}).get("group_value", "")).strip()
    )
    group_value = _normalize_group_value(group_raw, str(_record_value("group_name", "Group")).strip())
    status_text = _extract_personal_value(site_payload, "Status") or str(_record_value("status", "Status")).strip() or str((existing_core or {}).get("status_text", "")).strip()
    classification = _extract_personal_value(site_payload, "Classification") or str(_record_value("classification", "Classification")).strip() or str((existing_core or {}).get("classification", "")).strip()
    site_image = _extract_site_image(site_payload)
    record_image = str(_record_value("image", "Image")).strip()
    owner_source_names = [str(row.get("source_character_name", "")).strip() for row in owner_profiles if str(row.get("source_character_name", "")).strip()]
    aliases = _candidate_aliases(canonical_name, codename, owner_source_names)
    existing_aliases = _json_load((existing_core or {}).get("source_name_aliases_json", "[]"), [])
    if isinstance(existing_aliases, list):
        aliases.update(str(value).strip() for value in existing_aliases if str(value).strip())
    portrait_seed, _portrait_source = _choose_portrait_seed(
        owner_id=owner_id,
        canonical_name=canonical_name,
        aliases=aliases,
        site_image=site_image,
        record_image=record_image,
        profiles_by_owner_and_source=profiles_by_owner_and_source,
    )
    chat_portrait_url = _extract_chat_portrait_url(site_payload, portrait_seed)
    record_influence = _parse_int(_record_value("influence", "Influence"), 1)
    influence_value = record_influence if ("influence" in record or "Influence" in record) else _extract_influence(site_payload, _parse_int((existing_core or {}).get("influence", 1), 1))
    approval_state = str(_record_value("application_state", "Application State")).strip() or str((existing_core or {}).get("approval_state", "")).strip() or "approved"
    legacy_character_id = str(_record_value("character_id", "Character ID")).strip() or str((existing_core or {}).get("legacy_character_id", "")).strip()
    tier_value = get_tier_for_group(group_value, _parse_int((existing_core or {}).get("tier", 1), 1))
    return {
        "legacy_character_id": legacy_character_id,
        "name": canonical_name,
        "owner_id": owner_id,
        "player_name": str((existing_core or {}).get("player_name", "")).strip(),
        "pronouns": pronouns,
        "tier": tier_value,
        "codename": codename,
        "age_text": age_text,
        "classification": classification,
        "status_text": status_text,
        "influence": max(0, int(influence_value)),
        "group_value": group_value,
        "primary_portrait_url": portrait_seed or str((existing_core or {}).get("primary_portrait_url", "")).strip() or site_image or record_image,
        "chat_portrait_url": chat_portrait_url,
        "approval_state": approval_state,
        "source_name_aliases_json": sorted({alias for alias in aliases if alias and alias.casefold() != canonical_name.casefold()}),
        "notes_json": str((existing_core or {}).get("notes_json", "{}") or "{}"),
        "ruleset_key": str((existing_core or {}).get("ruleset_key", "")).strip() or _DEFAULT_RULESET_KEY,
    }


def _upsert_dawn_core(conn: sqlite3.Connection, existing_row: Optional[dict], payload: dict) -> dict:
    now = _now()
    aliases_json = _json_dump(payload.get("source_name_aliases_json", []))
    if existing_row is None:
        cur = conn.execute(
            """
            INSERT INTO dawn_characters (
                ruleset_key, name, owner_id, player_name, pronouns, tier,
                legacy_character_id, codename, age_text, classification, status_text,
                influence, group_value, primary_portrait_url, chat_portrait_url,
                approval_state, source_name_aliases_json, notes_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("ruleset_key", _DEFAULT_RULESET_KEY),
                payload["name"],
                int(payload.get("owner_id", 0) or 0),
                payload.get("player_name", ""),
                payload.get("pronouns", ""),
                int(payload.get("tier", 1) or 1),
                payload.get("legacy_character_id", ""),
                payload.get("codename", ""),
                payload.get("age_text", ""),
                payload.get("classification", ""),
                payload.get("status_text", ""),
                int(payload.get("influence", 1) or 1),
                payload.get("group_value", ""),
                payload.get("primary_portrait_url", ""),
                payload.get("chat_portrait_url", ""),
                payload.get("approval_state", "approved"),
                aliases_json,
                payload.get("notes_json", "{}"),
                now,
                now,
            ),
        )
        row_id = cur.lastrowid
    else:
        row_id = int(existing_row["id"])
        conn.execute(
            """
            UPDATE dawn_characters
            SET
                ruleset_key = ?,
                name = ?,
                owner_id = ?,
                player_name = ?,
                pronouns = ?,
                tier = ?,
                legacy_character_id = ?,
                codename = ?,
                age_text = ?,
                classification = ?,
                status_text = ?,
                influence = ?,
                group_value = ?,
                primary_portrait_url = ?,
                chat_portrait_url = ?,
                approval_state = ?,
                source_name_aliases_json = ?,
                notes_json = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                payload.get("ruleset_key", _DEFAULT_RULESET_KEY),
                payload["name"],
                int(payload.get("owner_id", 0) or 0),
                payload.get("player_name", ""),
                payload.get("pronouns", ""),
                int(payload.get("tier", 1) or 1),
                payload.get("legacy_character_id", ""),
                payload.get("codename", ""),
                payload.get("age_text", ""),
                payload.get("classification", ""),
                payload.get("status_text", ""),
                int(payload.get("influence", 1) or 1),
                payload.get("group_value", ""),
                payload.get("primary_portrait_url", ""),
                payload.get("chat_portrait_url", ""),
                payload.get("approval_state", "approved"),
                aliases_json,
                payload.get("notes_json", "{}"),
                now,
                row_id,
            ),
        )
    row = conn.execute("SELECT * FROM dawn_characters WHERE id = ?", (row_id,)).fetchone()
    return dict(row) if row else {}


def _sync_single_character(
    *,
    casefold_name: str,
    site_profiles: dict[str, dict],
    legacy_records: dict[str, dict],
    profiles_by_owner: dict[str, list[dict]],
    profiles_by_owner_and_source: dict[tuple[str, str], dict],
    dawn_rows: list[dict],
    conn: sqlite3.Connection,
    site_payload_override: Optional[dict] = None,
    record_override: Optional[dict] = None,
) -> Optional[dict]:
    site_payload = (
        dict(site_payload_override or {})
        if isinstance(site_payload_override, dict)
        else site_profiles.get(casefold_name)
    )
    record = (
        dict(record_override or {})
        if isinstance(record_override, dict)
        else legacy_records.get(casefold_name)
    )
    def _record_value(*keys: str) -> object:
        for key in keys:
            if key in (record or {}):
                return (record or {}).get(key)
        return ""
    canonical_name = (
        _normalize_name((site_payload or {}).get("character_editor", {}).get("personal", {}).get("name"))
        or _normalize_name(_record_value("name", "Name"))
        or _normalize_name(casefold_name)
    )
    if not canonical_name:
        return None
    owner_id = _normalize_owner_id(_record_value("owner", "Owner"))
    owner_profiles = profiles_by_owner.get(str(owner_id), [])
    record_id = str(_record_value("character_id", "Character ID")).strip()
    codename = _extract_personal_value(site_payload or {}, "Codename") or str(_record_value("codename", "Codename")).strip()
    aliases = _candidate_aliases(canonical_name, codename, [str(row.get("source_character_name", "")).strip() for row in owner_profiles])
    existing = _find_existing_dawn_row(
        dawn_rows=dawn_rows,
        legacy_character_id=record_id,
        canonical_name=canonical_name,
        owner_id=owner_id,
        aliases=aliases,
    )
    payload = _canonical_payload_from_sources(
        canonical_name=canonical_name,
        record=record,
        site_payload=site_payload,
        owner_profiles=owner_profiles,
        profiles_by_owner_and_source=profiles_by_owner_and_source,
        existing_core=existing,
    )
    if not payload.get("legacy_character_id") and canonical_name.casefold() not in {"preview matrix", "test"}:
        return None
    row = _upsert_dawn_core(conn, existing, payload)
    if row:
        updated_row = dict(row)
        replaced = False
        for index, current in enumerate(dawn_rows):
            if int(current.get("id", 0) or 0) == int(updated_row.get("id", 0) or 0):
                dawn_rows[index] = updated_row
                replaced = True
                break
        if not replaced:
            dawn_rows.append(updated_row)
        return updated_row
    return None


def init_character_repository(*, force: bool = False) -> None:
    global _REPOSITORY_READY
    dawn_storage.init_db()
    if _REPOSITORY_READY and not force:
        return
    if not force:
        try:
            canonical_count = _canonical_row_count()
            legacy_count = _legacy_record_count()
            if canonical_count > 0 and canonical_count == legacy_count:
                _REPOSITORY_READY = True
                return
        except Exception:
            pass
    backfill_character_cores(force=force)
    _REPOSITORY_READY = True


def backfill_character_cores(*, force: bool = False) -> dict[str, int]:
    del force
    dawn_storage.init_db()
    site_profiles = _load_site_profile_map()
    legacy_records = _load_legacy_record_map()
    profiles_by_owner, profiles_by_owner_and_source = _load_post_profile_state()
    dawn_rows = _load_dawn_rows()
    candidate_names = sorted(set(site_profiles.keys()) | set(legacy_records.keys()))
    upserted = 0
    reused = 0
    inserted = 0
    with _connect_dawn() as conn:
        for casefold_name in candidate_names:
            before_ids = {int(row.get("id", 0) or 0) for row in dawn_rows}
            row = _sync_single_character(
                casefold_name=casefold_name,
                site_profiles=site_profiles,
                legacy_records=legacy_records,
                profiles_by_owner=profiles_by_owner,
                profiles_by_owner_and_source=profiles_by_owner_and_source,
                dawn_rows=dawn_rows,
                conn=conn,
            )
            if row:
                upserted += 1
                if int(row.get("id", 0) or 0) not in before_ids:
                    inserted += 1
                else:
                    reused += 1
        conn.commit()
    return {"upserted": upserted, "reused": reused, "inserted": inserted}


def _row_to_core(row: dict) -> dict:
    result = dict(row)
    aliases = _json_load(result.get("source_name_aliases_json", "[]"), [])
    result["source_name_aliases_json"] = aliases if isinstance(aliases, list) else []
    result["tier"] = max(1, _parse_int(result.get("tier", 1), 1))
    result["influence"] = max(0, _parse_int(result.get("influence", 1), 1))
    return result


def list_character_cores() -> list[dict]:
    init_character_repository()
    with _connect_dawn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM dawn_characters
            WHERE trim(legacy_character_id) <> ''
            ORDER BY name COLLATE NOCASE
            """
        ).fetchall()
    return [_row_to_core(dict(row)) for row in rows]


def list_owned_character_cores(owner_id: str | int) -> list[dict]:
    init_character_repository()
    with _connect_dawn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM dawn_characters
            WHERE trim(legacy_character_id) <> '' AND owner_id = ?
            ORDER BY name COLLATE NOCASE
            """,
            (_normalize_owner_id(owner_id),),
        ).fetchall()
    return [_row_to_core(dict(row)) for row in rows]


def get_character_core_by_legacy_id(legacy_character_id: str) -> Optional[dict]:
    init_character_repository()
    target = str(legacy_character_id or "").strip()
    if not target:
        return None
    with _connect_dawn() as conn:
        row = conn.execute(
            "SELECT * FROM dawn_characters WHERE legacy_character_id = ? LIMIT 1",
            (target,),
        ).fetchone()
    return _row_to_core(dict(row)) if row else None


def get_character_core_by_name(name: str) -> Optional[dict]:
    init_character_repository()
    target = _normalize_name(name)
    if not target:
        return None
    with _connect_dawn() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM dawn_characters
            WHERE lower(name) = lower(?) AND trim(legacy_character_id) <> ''
            LIMIT 1
            """,
            (target,),
        ).fetchone()
    if row:
        return _row_to_core(dict(row))
    target_casefold = target.casefold()
    for core in list_character_cores():
        aliases = [str(value).strip() for value in list(core.get("source_name_aliases_json") or []) if str(value).strip()]
        if any(alias.casefold() == target_casefold for alias in aliases):
            return core
    return None


def get_character_core(name_or_id: str) -> Optional[dict]:
    target = str(name_or_id or "").strip()
    if not target:
        return None
    core = get_character_core_by_legacy_id(target)
    if core:
        return core
    return get_character_core_by_name(target)


def sync_character_core_from_legacy(
    name: str = "",
    *,
    legacy_character_id: str = "",
    site_payload_override: Optional[dict] = None,
    record_override: Optional[dict] = None,
) -> Optional[dict]:
    target_name = str(name or "").strip()
    target_id = str(legacy_character_id or "").strip()
    dawn_storage.init_db()
    site_profiles = _load_site_profile_map()
    legacy_records = _load_legacy_record_map()
    profiles_by_owner, profiles_by_owner_and_source = _load_post_profile_state()
    dawn_rows = _load_dawn_rows()
    casefold_name = ""
    if target_name:
        casefold_name = target_name.casefold()
    elif target_id:
        for row in legacy_records.values():
            if str(row.get("character_id", "")).strip() == target_id:
                casefold_name = str(row.get("name", "")).strip().casefold()
                break
    if not casefold_name:
        init_character_repository(force=True)
        return get_character_core_by_legacy_id(target_id) if target_id else None
    with _connect_dawn() as conn:
        _sync_single_character(
            casefold_name=casefold_name,
            site_profiles=site_profiles,
            legacy_records=legacy_records,
            profiles_by_owner=profiles_by_owner,
            profiles_by_owner_and_source=profiles_by_owner_and_source,
            dawn_rows=dawn_rows,
            conn=conn,
            site_payload_override=site_payload_override,
            record_override=record_override,
        )
        conn.commit()
    global _REPOSITORY_READY
    _REPOSITORY_READY = True
    if target_id:
        return get_character_core_by_legacy_id(target_id)
    return get_character_core_by_name(target_name)


def set_character_influence(character_id: str, value: int) -> Optional[dict]:
    init_character_repository()
    target = get_character_core_by_legacy_id(character_id)
    if not target:
        return None
    with _connect_dawn() as conn:
        conn.execute(
            "UPDATE dawn_characters SET influence = ?, updated_at = ? WHERE id = ?",
            (max(0, int(value or 0)), _now(), int(target["id"])),
        )
        conn.commit()
    return get_character_core_by_legacy_id(character_id)


def adjust_character_influence(character_id: str, delta: int) -> Optional[dict]:
    target = get_character_core_by_legacy_id(character_id)
    if not target:
        return None
    return set_character_influence(character_id, max(0, int(target.get("influence", 0)) + int(delta or 0)))


def spend_character_influence(character_id: str, amount: int) -> Optional[dict]:
    target = get_character_core_by_legacy_id(character_id)
    if not target:
        return None
    remaining = max(0, int(target.get("influence", 0)) - max(0, int(amount or 0)))
    return set_character_influence(character_id, remaining)


def delete_character_core(name: str = "", *, legacy_character_id: str = "") -> bool:
    init_character_repository()
    core = get_character_core_by_legacy_id(legacy_character_id) if legacy_character_id else None
    if core is None and name:
        core = get_character_core_by_name(name)
    if core is None:
        return False
    with _connect_dawn() as conn:
        cur = conn.execute("DELETE FROM dawn_characters WHERE id = ?", (int(core["id"]),))
        conn.commit()
    return cur.rowcount > 0
