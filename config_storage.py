from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

import openpyxl

from cogs.altimit_site_shared import (
    DEFAULT_CLASS_CONFIGURATIONS,
    DEFAULT_NEW_CHARACTER_SETTINGS,
    _normalize_class_configuration_key,
)
from database_paths import BASE_DIR, CONFIG_STORAGE_DB


DB_PATH = CONFIG_STORAGE_DB
RUNTIME_CLASS_CONFIGURATION_PATH = BASE_DIR / "runtime" / "class_configuration.json"
MASTER_WORKBOOK_PATH = BASE_DIR / "CONTROL Master Sheet.xlsx"
_CONFIG_READY = False
_CONFIG_PAYLOAD_CACHE: dict | None = None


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


def _parse_int(value: object, default: int = 0) -> int:
    text = str(value or "").strip()
    if not text:
        return default
    try:
        return int(text)
    except Exception:
        return default


def _derived_tier_from_advancement_count(advancement_count: object) -> str:
    normalized_count = max(0, _parse_int(advancement_count, 0))
    return str(max(1, 1 + (normalized_count // 7)))


def _default_class_configurations() -> dict[str, dict[str, str]]:
    return {
        key: {field: str(value).strip() for field, value in dict(entry).items()}
        for key, entry in DEFAULT_CLASS_CONFIGURATIONS.items()
    }


def _default_new_character_settings() -> dict[str, str]:
    return {
        "starting_advancements": str(DEFAULT_NEW_CHARACTER_SETTINGS.get("starting_advancements", "10")).strip() or "10",
        "starting_class": _normalize_class_configuration_key(
            DEFAULT_NEW_CHARACTER_SETTINGS.get("starting_class", "class_a")
        ) or "class_a",
        "starting_bonus_advancements": (
            str(DEFAULT_NEW_CHARACTER_SETTINGS.get("starting_bonus_advancements", "0")).strip() or "0"
        ),
    }


def _default_character_settings() -> dict[str, object]:
    return {
        "groups": [
            {
                "key": "all_character",
                "name": "All Character",
                "rows": [],
            }
        ],
        "rows": [],
    }


def _load_runtime_configuration_payload() -> dict:
    try:
        if RUNTIME_CLASS_CONFIGURATION_PATH.exists():
            payload = json.loads(RUNTIME_CLASS_CONFIGURATION_PATH.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                return dict(payload)
    except Exception:
        pass
    return {}


def _normalize_class_configurations(raw_classes: object) -> dict[str, dict[str, str]]:
    configurations = _default_class_configurations()
    if not isinstance(raw_classes, dict):
        return configurations
    for raw_key, raw_value in dict(raw_classes).items():
        if not isinstance(raw_value, dict):
            continue
        config_key = _normalize_class_configuration_key(raw_key)
        if not config_key:
            continue
        base = dict(configurations.get(config_key) or {})
        advancement_count = str(
            raw_value.get("advancement_count", "")
            or base.get("advancement_count", "0")
            or "0"
        ).strip() or "0"
        normalized = {
            "key": config_key,
            "label": str(raw_value.get("label", "") or base.get("label", "") or raw_key).strip()
            or config_key.replace("_", " ").title(),
            "group_value": str(
                raw_value.get("group_value", "")
                or base.get("group_value", "")
                or raw_value.get("label", "")
                or raw_key
            ).strip(),
            "tier": str(raw_value.get("tier", "")).strip() or _derived_tier_from_advancement_count(advancement_count),
            "advancement_count": advancement_count,
            "bonus_advancement_count": str(
                raw_value.get("bonus_advancement_count", "")
                or base.get("bonus_advancement_count", "0")
                or "0"
            ).strip() or "0",
            "clearance": str(raw_value.get("clearance", "") or base.get("clearance", "L1") or "L1").strip() or "L1",
            "title": str(raw_value.get("title", "") or base.get("title", "") or "").strip(),
        }
        if not normalized["group_value"]:
            normalized["group_value"] = normalized["label"]
        configurations[config_key] = normalized
    return configurations


def _normalize_new_character_settings(raw_settings: object, class_configurations: dict[str, dict[str, str]]) -> dict[str, str]:
    defaults = _default_new_character_settings()
    payload = dict(raw_settings or {}) if isinstance(raw_settings, dict) else {}
    starting_class = _normalize_class_configuration_key(
        payload.get("starting_class", defaults.get("starting_class", "class_a"))
    ) or defaults.get("starting_class", "class_a") or "class_a"
    if class_configurations and starting_class not in class_configurations:
        starting_class = next(iter(class_configurations.keys()))
    return {
        "starting_advancements": (
            str(payload.get("starting_advancements", defaults.get("starting_advancements", "10"))).strip()
            or defaults.get("starting_advancements", "10")
            or "10"
        ),
        "starting_class": starting_class,
        "starting_bonus_advancements": (
            str(payload.get("starting_bonus_advancements", defaults.get("starting_bonus_advancements", "0"))).strip()
            or defaults.get("starting_bonus_advancements", "0")
            or "0"
        ),
    }


def _normalize_character_settings(raw_settings: object) -> dict[str, object]:
    if not isinstance(raw_settings, dict):
        return _default_character_settings()
    groups = raw_settings.get("groups")
    rows = raw_settings.get("rows")
    payload = _default_character_settings()
    if isinstance(groups, list) and groups:
        payload["groups"] = groups
    if isinstance(rows, list):
        payload["rows"] = rows
    return payload


def _load_workbook_server_group() -> str:
    if not MASTER_WORKBOOK_PATH.exists():
        return "A"
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=True, data_only=True)
    try:
        worksheet = workbook["Server Stats"]
        value = worksheet["B3"].value
        return str(value or "A").strip() or "A"
    except Exception:
        return "A"
    finally:
        workbook.close()


def _load_workbook_classes() -> dict[str, dict[str, str]]:
    if not MASTER_WORKBOOK_PATH.exists():
        return _default_class_configurations()
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=True, data_only=True)
    try:
        worksheet = workbook["Classes"]
        rows = list(worksheet.iter_rows(values_only=True))
    except Exception:
        workbook.close()
        return _default_class_configurations()
    finally:
        try:
            workbook.close()
        except Exception:
            pass
    if not rows:
        return _default_class_configurations()
    headers = [str(value or "").strip() for value in list(rows[0] or [])]
    configurations = _default_class_configurations()
    for raw_row in rows[1:]:
        row = {
            headers[index]: str(raw_row[index] or "").strip()
            for index in range(min(len(headers), len(raw_row)))
            if str(headers[index] or "").strip()
        }
        group_value = str(row.get("Class", "")).strip()
        if not group_value:
            continue
        config_key = _normalize_class_configuration_key(f"class_{group_value}") or f"class_{group_value.casefold()}"
        advancement_count = str(row.get("Advancement", "") or "0").strip() or "0"
        tier_value = str(row.get("Tier", "")).strip() or _derived_tier_from_advancement_count(advancement_count)
        configurations[config_key] = {
            "key": config_key,
            "label": f"Class {group_value}",
            "group_value": group_value,
            "tier": tier_value,
            "advancement_count": advancement_count,
            "bonus_advancement_count": "0",
            "clearance": "L1",
            "title": "",
        }
    return configurations


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS class_configurations (
                key TEXT PRIMARY KEY,
                label TEXT NOT NULL DEFAULT '',
                group_value TEXT NOT NULL DEFAULT '',
                tier TEXT NOT NULL DEFAULT '1',
                advancement_count TEXT NOT NULL DEFAULT '0',
                bonus_advancement_count TEXT NOT NULL DEFAULT '0',
                clearance TEXT NOT NULL DEFAULT 'L1',
                title TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS config_documents (
                name TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS server_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def _read_config_document(conn: sqlite3.Connection, name: str, default: object) -> object:
    row = conn.execute(
        "SELECT payload_json FROM config_documents WHERE name = ? LIMIT 1",
        (str(name or "").strip(),),
    ).fetchone()
    if row is None:
        return default
    try:
        payload = json.loads(str(row["payload_json"] or "{}"))
    except Exception:
        return default
    return payload


def _write_config_document(conn: sqlite3.Connection, name: str, payload: object) -> None:
    conn.execute(
        """
        INSERT INTO config_documents (name, payload_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            payload_json = excluded.payload_json,
            updated_at = excluded.updated_at
        """,
        (
            str(name or "").strip(),
            json.dumps(payload, ensure_ascii=False),
            _now(),
        ),
    )


def _read_class_configurations(conn: sqlite3.Connection) -> dict[str, dict[str, str]]:
    rows = conn.execute(
        """
        SELECT key, label, group_value, tier, advancement_count, bonus_advancement_count, clearance, title
        FROM class_configurations
        ORDER BY key
        """
    ).fetchall()
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        key = str(row["key"] or "").strip()
        if not key:
            continue
        advancement_count = str(row["advancement_count"] or "").strip() or "0"
        result[key] = {
            "key": key,
            "label": str(row["label"] or "").strip(),
            "group_value": str(row["group_value"] or "").strip(),
            "tier": str(row["tier"] or "").strip() or _derived_tier_from_advancement_count(advancement_count),
            "advancement_count": advancement_count,
            "bonus_advancement_count": str(row["bonus_advancement_count"] or "").strip() or "0",
            "clearance": str(row["clearance"] or "").strip() or "L1",
            "title": str(row["title"] or "").strip(),
        }
    return result


def _write_class_configurations(conn: sqlite3.Connection, configurations: dict[str, dict[str, str]]) -> None:
    conn.execute("DELETE FROM class_configurations")
    timestamp = _now()
    for key, entry in dict(configurations or {}).items():
        config_key = _normalize_class_configuration_key(key) or str(key or "").strip()
        if not config_key:
            continue
        advancement_count = str((entry or {}).get("advancement_count", "")).strip() or "0"
        conn.execute(
            """
            INSERT INTO class_configurations (
                key, label, group_value, tier, advancement_count, bonus_advancement_count, clearance, title, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                config_key,
                str((entry or {}).get("label", "")).strip(),
                str((entry or {}).get("group_value", "")).strip(),
                _derived_tier_from_advancement_count(advancement_count),
                advancement_count,
                str((entry or {}).get("bonus_advancement_count", "")).strip() or "0",
                str((entry or {}).get("clearance", "")).strip() or "L1",
                str((entry or {}).get("title", "")).strip(),
                timestamp,
            ),
        )


def _read_server_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute(
        "SELECT value FROM server_settings WHERE key = ? LIMIT 1",
        (str(key or "").strip(),),
    ).fetchone()
    if row is None:
        return default
    return str(row["value"] or "").strip() or default


def _write_server_setting(conn: sqlite3.Connection, key: str, value: object) -> None:
    conn.execute(
        """
        INSERT INTO server_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
        """,
        (str(key or "").strip(), str(value or "").strip(), _now()),
    )


def _build_payload_from_connection(conn: sqlite3.Connection) -> dict:
    class_configurations = _read_class_configurations(conn)
    new_character_settings = _normalize_new_character_settings(
        _read_config_document(conn, "new_character_settings", _default_new_character_settings()),
        class_configurations,
    )
    character_settings = _normalize_character_settings(
        _read_config_document(conn, "character_settings", _default_character_settings())
    )
    return {
        "classes": class_configurations,
        "new_character_settings": new_character_settings,
        "character_settings": character_settings,
    }


def _write_runtime_configuration_mirror(payload: dict) -> None:
    try:
        RUNTIME_CLASS_CONFIGURATION_PATH.parent.mkdir(parents=True, exist_ok=True)
        RUNTIME_CLASS_CONFIGURATION_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _migrate_if_needed() -> None:
    global _CONFIG_READY, _CONFIG_PAYLOAD_CACHE
    if _CONFIG_READY:
        return
    init_db()
    runtime_payload = _load_runtime_configuration_payload()
    runtime_classes = runtime_payload.get("classes") if isinstance(runtime_payload, dict) else {}
    runtime_new_settings = runtime_payload.get("new_character_settings") if isinstance(runtime_payload, dict) else {}
    runtime_character_settings = runtime_payload.get("character_settings") if isinstance(runtime_payload, dict) else {}
    workbook_classes = _load_workbook_classes()
    workbook_group = _load_workbook_server_group()
    with get_connection() as conn:
        existing_classes = _read_class_configurations(conn)
        if not existing_classes:
            seeded_classes = _normalize_class_configurations(runtime_classes) if runtime_classes else workbook_classes
            _write_class_configurations(conn, seeded_classes)
        class_configurations = _read_class_configurations(conn)
        if not _read_config_document(conn, "new_character_settings", None):
            _write_config_document(
                conn,
                "new_character_settings",
                _normalize_new_character_settings(runtime_new_settings, class_configurations),
            )
        if not _read_config_document(conn, "character_settings", None):
            _write_config_document(
                conn,
                "character_settings",
                _normalize_character_settings(runtime_character_settings),
            )
        if not _read_server_setting(conn, "current_group", ""):
            _write_server_setting(conn, "current_group", workbook_group or "A")
        conn.commit()
        payload = _build_payload_from_connection(conn)
    _write_runtime_configuration_mirror(payload)
    _CONFIG_PAYLOAD_CACHE = payload
    _CONFIG_READY = True


def get_configuration_payload() -> dict:
    _migrate_if_needed()
    global _CONFIG_PAYLOAD_CACHE
    if isinstance(_CONFIG_PAYLOAD_CACHE, dict):
        return dict(_CONFIG_PAYLOAD_CACHE)
    with get_connection() as conn:
        payload = _build_payload_from_connection(conn)
    _CONFIG_PAYLOAD_CACHE = payload
    return dict(payload)


def save_configuration_payload(
    *,
    class_configurations: dict[str, dict[str, str]],
    new_character_settings: dict[str, str],
    character_settings: dict[str, object],
) -> dict:
    global _CONFIG_PAYLOAD_CACHE, _CONFIG_READY
    _migrate_if_needed()
    normalized_classes = _normalize_class_configurations(class_configurations)
    normalized_settings = _normalize_new_character_settings(new_character_settings, normalized_classes)
    normalized_character_settings = _normalize_character_settings(character_settings)
    with get_connection() as conn:
        _write_class_configurations(conn, normalized_classes)
        _write_config_document(conn, "new_character_settings", normalized_settings)
        _write_config_document(conn, "character_settings", normalized_character_settings)
        conn.commit()
        payload = _build_payload_from_connection(conn)
    _write_runtime_configuration_mirror(payload)
    _CONFIG_PAYLOAD_CACHE = payload
    _CONFIG_READY = True
    return payload


def get_class_configurations() -> dict[str, dict[str, str]]:
    return dict(get_configuration_payload().get("classes") or {})


def get_new_character_settings() -> dict[str, str]:
    return dict(get_configuration_payload().get("new_character_settings") or {})


def get_character_settings() -> dict[str, object]:
    payload = get_configuration_payload().get("character_settings") or {}
    return dict(payload) if isinstance(payload, dict) else _default_character_settings()


def get_current_group(default: str = "A") -> str:
    _migrate_if_needed()
    with get_connection() as conn:
        return _read_server_setting(conn, "current_group", str(default or "A").strip() or "A")


def set_current_group(value: object) -> str:
    global _CONFIG_PAYLOAD_CACHE, _CONFIG_READY
    _migrate_if_needed()
    normalized = str(value or "").strip() or "A"
    with get_connection() as conn:
        _write_server_setting(conn, "current_group", normalized)
        conn.commit()
        payload = _build_payload_from_connection(conn)
    _CONFIG_PAYLOAD_CACHE = payload
    _CONFIG_READY = True
    return normalized


def get_class_configuration_for_group(value: object) -> Optional[dict[str, str]]:
    target_key = _normalize_class_configuration_key(value)
    target_text = str(value or "").strip()
    target_casefold = target_text.casefold()
    for entry in get_class_configurations().values():
        key = str(entry.get("key", "")).strip()
        label = str(entry.get("label", "")).strip()
        group_value = str(entry.get("group_value", "")).strip()
        if target_key and key == target_key:
            return dict(entry)
        if label and label.casefold() == target_casefold:
            return dict(entry)
        if group_value and group_value.casefold() == target_casefold:
            return dict(entry)
    return None


def get_tier_for_group(value: object, default: int = 1) -> int:
    config = get_class_configuration_for_group(value)
    if not config:
        return max(1, int(default or 1))
    return max(1, _parse_int(config.get("tier", default), default))
