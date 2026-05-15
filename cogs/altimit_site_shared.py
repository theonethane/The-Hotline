import html
import ipaddress
import json
import re
import time
from typing import Optional


TECHNIQUE_ARCHETYPE_ORDER = [
    "Powerhouse",
    "Vagabond",
    "Bulwark",
    "Disruptor",
    "Altruist",
    "Ruiner",
]

DEFAULT_CLASS_CONFIGURATIONS = {
    "class_a": {
        "key": "class_a",
        "label": "Class A",
        "group_value": "A",
        "tier": "1",
        "advancement_count": "0",
        "bonus_advancement_count": "0",
        "clearance": "L1",
        "title": "Operative, In-Training",
    },
}

DEFAULT_NEW_CHARACTER_SETTINGS = {
    "starting_advancements": "10",
    "starting_class": "class_a",
    "starting_bonus_advancements": "0",
}

ADVANCEMENT_TIER_DEFS = [
    {"label": "Tier I", "header_cell": "J5", "progress_cell": "N5", "marker_col": "J", "choice_col": "K"},
    {"label": "Tier II", "header_cell": "Q5", "marker_col": "Q", "choice_col": "R"},
    {"label": "Tier III", "header_cell": "X5", "marker_col": "X", "choice_col": "Y"},
    {"label": "Tier IV", "header_cell": "AE5", "marker_col": "AE", "choice_col": "AF"},
    {"label": "Tier V", "header_cell": "AL5", "marker_col": "AL", "choice_col": "AM"},
    {"label": "Tier VI", "header_cell": "AS5", "marker_col": "AS", "choice_col": "AT"},
]

ONBOARD_SKILL_REFERENCE = [
    {"attribute": "Body", "name": "Break"},
    {"attribute": "Body", "name": "Defend"},
    {"attribute": "Body", "name": "Endure"},
    {"attribute": "Body", "name": "Menace"},
    {"attribute": "Talent", "name": "Finesse"},
    {"attribute": "Talent", "name": "Lurk"},
    {"attribute": "Talent", "name": "Move"},
    {"attribute": "Talent", "name": "React"},
    {"attribute": "Spirit", "name": "Absorb"},
    {"attribute": "Spirit", "name": "Connect"},
    {"attribute": "Spirit", "name": "Intuit"},
    {"attribute": "Spirit", "name": "Luck"},
    {"attribute": "Mind", "name": "Command"},
    {"attribute": "Mind", "name": "Deceive"},
    {"attribute": "Mind", "name": "Tinker"},
    {"attribute": "Mind", "name": "Unveil"},
]

TECHNIQUE_ARCHETYPE_BY_COLUMN = {
    "M": "Disruptor",
    "X": "Powerhouse",
    "AI": "Vagabond",
}

TECHNIQUE_SLOT_MAP = [
    {"name": "M73", "markers": ["T73", "U73", "V73"]},
    {"name": "X73", "markers": ["AE73", "AF73", "AG73"]},
    {"name": "AI73", "markers": ["AP73", "AQ73", "AR73"]},
    {"name": "M91", "markers": ["T91", "U91", "V91"]},
    {"name": "X91", "markers": ["AE91", "AF91", "AG91"]},
    {"name": "AI91", "markers": ["AP91", "AQ91", "AR91"]},
    {"name": "M109", "markers": ["T109", "U109", "V109"]},
    {"name": "X109", "markers": ["AE109", "AF109", "AG109"]},
    {"name": "AI109", "markers": ["AP109", "AQ109", "AR109"]},
    {"name": "M127", "markers": ["T127", "U127", "V127"]},
    {"name": "X127", "markers": ["AE127", "AF127", "AG127"]},
    {"name": "AI127", "markers": ["AP127", "AQ127", "AR127"]},
]

OLD_TEMPLATE_SKILL_ATTRIBUTE_ROWS = [
    ("Body", range(27, 31)),
    ("Talent", range(31, 35)),
    ("Spirit", range(35, 39)),
    ("Mind", range(39, 43)),
]

OLD_TEMPLATE_TECHNIQUE_SLOT_MAP = [
    {"name": "M58", "markers": ["T58", "U58", "V58"]},
    {"name": "X58", "markers": ["AE58", "AF58", "AG58"]},
    {"name": "AI58", "markers": ["AP58", "AQ58", "AR58"]},
    {"name": "M77", "markers": ["T77", "U77", "V77"]},
    {"name": "X77", "markers": ["AE77", "AF77", "AG77"]},
    {"name": "AI77", "markers": ["AP77", "AQ77", "AR77"]},
]

STATUS_EFFECT_NAME_ALIASES = {
    "regenerate": "regenerating",
}


def _normalize_technique_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().casefold()).strip("_")


def _normalize_class_configuration_key(value: object) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().casefold()).strip("_")
    if normalized in {"a", "classa", "class_a"}:
        return "class_a"
    return normalized


def _normalize_character_settings_group_key(value: object) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().casefold()).strip("_")
    if normalized in {"all", "allcharacter", "allcharacters", "all_character", "default", "default_override"}:
        return "all_character"
    return normalized


def _parse_reference_json(value: object) -> dict:
    raw = str(value or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _compose_status_rules_text(rules_text: object, remove_text: object) -> str:
    rules = str(rules_text or "").strip()
    removal = str(remove_text or "").strip()
    if not removal:
        return rules
    duration_line = f"Duration: {removal}"
    rules_lower = rules.casefold()
    if removal.casefold() in rules_lower or duration_line.casefold() in rules_lower:
        return rules
    if not rules:
        return duration_line
    return f"{rules}\n\n{duration_line}"


def _now_ts() -> int:
    return int(time.time())


def _escape(text: str) -> str:
    return html.escape(str(text or ""))


def _resource_profile_replaces_action_points(profile: Optional[dict]) -> bool:
    replaces_key = str((profile or {}).get("replaces_resource_key", "")).strip().casefold()
    return "ap" in replaces_key


def _host_without_port(host: object) -> str:
    raw = str(host or "").strip().lower()
    if not raw:
        return ""
    if raw.startswith("["):
        closing = raw.find("]")
        return raw[1:closing] if closing > 0 else raw.strip("[]")
    if ":" in raw:
        head, tail = raw.rsplit(":", 1)
        if tail.isdigit():
            return head
    return raw


def _host_is_local_or_private(host: object) -> bool:
    normalized = _host_without_port(host)
    if not normalized:
        return False
    if normalized == "localhost":
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return normalized.endswith(".local") or normalized.endswith(".lan")
    return bool(address.is_loopback or address.is_private or address.is_link_local)


def _cell_to_row_col(cell: str) -> tuple[int, int]:
    row = int("".join(ch for ch in cell if ch.isdigit()))
    col_text = "".join(ch for ch in cell if ch.isalpha())
    col = 0
    for ch in col_text:
        col = (col * 26) + (ord(ch.upper()) - 64)
    return row, col


def _roman_level(level: int) -> str:
    return {1: "I", 2: "II", 3: "III"}.get(int(level or 0), "I")


def _split_technique_level_display(
    detail_text: object,
    fallback_name: str,
    fallback_copy: str = "",
) -> tuple[str, str]:
    raw_text = str(detail_text or "").strip()
    fallback = str(fallback_name or "").strip() or "Technique Level"
    missing_copy = str(fallback_copy or "").strip() or "No technique details were readable from the linked sheet."
    if not raw_text:
        return fallback, missing_copy
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if lines and re.fullmatch(r"(?:level\s*)?(?:[1-3]|i{1,3})[.)\-:]*", lines[0], re.IGNORECASE):
        lines = lines[1:]
    if lines:
        numbered_name_match = re.match(
            r"^(?:level\s*)?(?:[1-3]|i{1,3})[.)\-:]*\s*([^:]+?)(?:\s*:\s*(.*))?$",
            lines[0],
            re.IGNORECASE,
        )
        if numbered_name_match:
            level_name = str(numbered_name_match.group(1) or "").strip() or fallback
            inline_copy = str(numbered_name_match.group(2) or "").strip()
            remainder = lines[1:]
            combined_copy = "\n".join(([inline_copy] if inline_copy else []) + remainder).strip()
            return level_name, combined_copy or missing_copy
    if not lines:
        return fallback, raw_text
    if len(lines) >= 2 and len(lines[0]) <= 72:
        return lines[0], "\n".join(lines[1:]).strip() or fallback
    return fallback, "\n".join(lines).strip() or raw_text
