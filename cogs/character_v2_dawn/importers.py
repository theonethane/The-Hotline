from __future__ import annotations

import json
import sqlite3

from database_paths import POST_STORAGE_DB
from .storage import (
    create_character,
    get_character_by_name,
    get_character_choice_resource_state,
    get_character_snapshot,
    refresh_character_stats,
    set_character_choice_resource_state,
    set_character_stat_current,
    upsert_boon,
    upsert_outlook,
    upsert_skill,
    upsert_technique,
)


LEGACY_DB_PATH = POST_STORAGE_DB
IMPORT_NAME_ALIASES = {
    "jkune valencia": "June Valencia",
    "june valencia": "June Valencia",
}
CAST_TESTBED_NAME = "Dawn Cast Testbed"
CAST_TESTBED_TECHNIQUES = [
    {"technique_key": "compassionate_sage", "technique_name": "Compassionate Sage", "level": 1},
    {"technique_key": "flame_heart", "technique_name": "Flame Heart", "level": 2},
    {"technique_key": "frost_veiler", "technique_name": "Frost Veiler", "level": 1},
]
DUAL_WIELDER_VARIED_BLADES_TEST_FEATURES = [
    ("astral", "Astral"),
    ("blazing", "Blazing"),
]
RESOURCE_TESTBED_CHARACTERS = [
    {
        "name": "Dawn Arsenal Testbed",
        "tier": 1,
        "allocations": {
            "body": "primary",
            "talent": "secondary",
            "spirit": "tertiary",
            "mind": "tertiary",
        },
        "techniques": [
            {"technique_key": "blade_smith", "technique_name": "Blade Smith", "level": 3},
            {"technique_key": "knife_juggler", "technique_name": "Knife Juggler", "level": 2},
            {"technique_key": "thunder_blood", "technique_name": "Thunder Blood", "level": 1},
            {"technique_key": "dual_wielder", "technique_name": "Dual Wielder", "level": 1},
        ],
    },
    {
        "name": "Dawn Compassion Testbed",
        "tier": 1,
        "allocations": {
            "body": "tertiary",
            "talent": "tertiary",
            "spirit": "primary",
            "mind": "secondary",
        },
        "techniques": [
            {"technique_key": "compassionate_sage", "technique_name": "Compassionate Sage", "level": 1},
            {"technique_key": "zealot", "technique_name": "Zealot", "level": 1},
            {"technique_key": "flame_heart", "technique_name": "Flame Heart", "level": 2},
            {"technique_key": "frost_veiler", "technique_name": "Frost Veiler", "level": 1},
        ],
    },
    {
        "name": "Dawn Tempo Testbed",
        "tier": 1,
        "allocations": {
            "body": "secondary",
            "talent": "primary",
            "spirit": "tertiary",
            "mind": "tertiary",
        },
        "techniques": [
            {"technique_key": "modified_meister", "technique_name": "Modified Meister", "level": 1},
            {"technique_key": "temporal_sage", "technique_name": "Temporal Sage", "level": 1},
            {"technique_key": "skirmisher", "technique_name": "Skirmisher", "level": 3},
            {"technique_key": "master_at_arms", "technique_name": "Master-At-Arms", "level": 2},
        ],
    },
    {
        "name": "Dawn Mistforge Testbed",
        "tier": 1,
        "allocations": {
            "body": "tertiary",
            "talent": "tertiary",
            "spirit": "primary",
            "mind": "secondary",
        },
        "techniques": [
            {"technique_key": "fog_walker", "technique_name": "Fog Walker", "level": 3},
            {"technique_key": "creator", "technique_name": "Creator", "level": 2},
        ],
    },
]


def _allocation_from_attributes(body: int, talent: int, spirit: int, mind: int) -> dict[str, str]:
    values = {
        "body": int(body or 0),
        "talent": int(talent or 0),
        "spirit": int(spirit or 0),
        "mind": int(mind or 0),
    }
    sorted_items = sorted(values.items(), key=lambda item: (-item[1], item[0]))
    allocations = {}
    primary_key = sorted_items[0][0]
    secondary_key = sorted_items[1][0]
    allocations[primary_key] = "primary"
    allocations[secondary_key] = "secondary"
    for key in values:
        allocations.setdefault(key, "tertiary")
    return allocations


def ensure_dawn_cast_testbed_character(*, owner_id: int = 0, tier: int = 1) -> dict:
    target_name = CAST_TESTBED_NAME
    existing = get_character_by_name(target_name)
    if existing:
        character_id = int(existing["id"])
    else:
        character_id = create_character(
            name=target_name,
            allocations={
                "body": "tertiary",
                "talent": "tertiary",
                "spirit": "primary",
                "mind": "secondary",
            },
            owner_id=int(owner_id or 0),
            tier=int(tier or 1),
        )
    for technique in CAST_TESTBED_TECHNIQUES:
        upsert_technique(
            character_id,
            dict(technique),
            refresh=False,
        )
    refresh_character_stats(character_id)
    return {
        "character_id": character_id,
        "name": target_name,
        "owner_id": int(owner_id or 0),
        "tier": int(tier or 1),
        "techniques": [dict(row) for row in CAST_TESTBED_TECHNIQUES],
    }


def ensure_dawn_resource_test_characters(*, owner_id: int = 0) -> list[dict]:
    created_rows: list[dict] = []
    for spec in RESOURCE_TESTBED_CHARACTERS:
        target_name = str(spec.get("name", "")).strip()
        if not target_name:
            continue
        tier = int(spec.get("tier", 1) or 1)
        existing = get_character_by_name(target_name)
        if existing:
            character_id = int(existing["id"])
        else:
            character_id = create_character(
                name=target_name,
                allocations=dict(spec.get("allocations", {})),
                owner_id=int(owner_id or 0),
                tier=tier,
            )
        for technique in list(spec.get("techniques") or []):
            upsert_technique(
                character_id,
                dict(technique),
                refresh=False,
            )
        refresh_character_stats(character_id)
        created_rows.append(
            {
                "character_id": character_id,
                "name": target_name,
                "owner_id": int(owner_id or 0),
                "tier": tier,
                "techniques": [dict(row) for row in list(spec.get("techniques") or [])],
            }
        )
    return created_rows


def _ensure_dual_wielder_varied_blades_test_state(character_id: int) -> dict:
    snapshot = get_character_snapshot(int(character_id)) or {}
    dual_wielder_level = next(
        (
            int(row.get("level", 0) or 0)
            for row in list(snapshot.get("techniques") or [])
            if str(row.get("technique_key", "")).strip().lower() == "dual_wielder"
        ),
        0,
    )
    if dual_wielder_level < 3:
        return {}
    stored_state = get_character_choice_resource_state(int(character_id), "dual_wielder", "varied_blades_features")
    selected_keys = [
        str(value).strip().lower()
        for value in list(stored_state.get("selected_keys", []) or [])
        if str(value).strip()
    ]
    selected_names = [str(value).strip() for value in list(stored_state.get("selected_names", []) or []) if str(value).strip()]
    normalized_keys: list[str] = []
    normalized_names: list[str] = []
    for index, selected_key in enumerate(selected_keys):
        canonical_key = "blazing" if selected_key == "infernal" else selected_key
        canonical_name = str(selected_names[index] if index < len(selected_names) else "").strip()
        if not canonical_name or canonical_name.lower() == "infernal":
            canonical_name = canonical_key.replace("_", " ").title()
        normalized_keys.append(canonical_key)
        normalized_names.append(canonical_name)
    selected_keys = normalized_keys
    selected_names = normalized_names
    if not selected_keys:
        selected_keys = [row[0] for row in DUAL_WIELDER_VARIED_BLADES_TEST_FEATURES]
        selected_names = [row[1] for row in DUAL_WIELDER_VARIED_BLADES_TEST_FEATURES]
    while len(selected_names) < len(selected_keys):
        selected_names.append(selected_keys[len(selected_names)].replace("_", " ").title())
    active_index = max(0, int(stored_state.get("active_index", 0) or 0))
    if selected_keys:
        active_index %= len(selected_keys)
    next_state = dict(stored_state)
    next_state["selected_keys"] = selected_keys
    next_state["selected_names"] = selected_names
    next_state["active_index"] = active_index
    next_state["proc_count_this_turn"] = max(0, int(stored_state.get("proc_count_this_turn", 0) or 0))
    return set_character_choice_resource_state(int(character_id), "dual_wielder", "varied_blades_features", next_state)


def import_june_valencia_testbed(*, target_name: str = "June Valencia") -> dict:
    target_name = IMPORT_NAME_ALIASES.get(str(target_name or "").strip().lower(), target_name)
    conn = sqlite3.connect(LEGACY_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        record = conn.execute(
            "SELECT * FROM character_records WHERE lower(name)=lower(?) LIMIT 1",
            (target_name,),
        ).fetchone()
        profile = conn.execute(
            "SELECT * FROM character_v2_profiles WHERE lower(character_name)=lower(?) LIMIT 1",
            (target_name,),
        ).fetchone()
    finally:
        conn.close()

    if not record or not profile:
        raise ValueError(f"Could not find legacy data for {target_name}.")

    legacy_record = dict(record)
    legacy_profile = dict(profile)
    owner_id = int(str(legacy_record.get("owner", "0") or "0").strip() or "0")
    tier = int(str(legacy_record.get("tier", "1") or "1").strip() or "1")
    allocations = _allocation_from_attributes(
        int(legacy_profile.get("body", 0) or 0),
        int(legacy_profile.get("talent", 0) or 0),
        int(legacy_profile.get("spirit", 0) or 0),
        int(legacy_profile.get("mind", 0) or 0),
    )

    existing = get_character_by_name(target_name)
    if existing:
        character_id = int(existing["id"])
        already_seeded = True
    else:
        already_seeded = False
        character_id = create_character(
            name=target_name,
            allocations=allocations,
            owner_id=owner_id,
            tier=tier,
        )
    if already_seeded:
        _ensure_dual_wielder_varied_blades_test_state(character_id)
        ensure_dawn_cast_testbed_character(owner_id=owner_id, tier=tier)
        return {
            "character_id": character_id,
            "name": target_name,
            "owner_id": owner_id,
            "tier": tier,
            "allocations": allocations,
        }

    combat_json = json.loads(str(legacy_profile.get("combat_json", "{}") or "{}"))
    skills_json = json.loads(str(legacy_profile.get("skills_json", "[]") or "[]"))
    outlooks_json = json.loads(str(legacy_profile.get("outlooks_json", "[]") or "[]"))
    boons_json = json.loads(str(legacy_profile.get("boons_json", "[]") or "[]"))
    techniques_json = json.loads(str(legacy_profile.get("techniques_json", "[]") or "[]"))

    for outlook_index, outlook_name in enumerate(outlooks_json, start=1):
        upsert_outlook(
            character_id,
            {
                "outlook_key": str(outlook_name).strip().lower().replace(" ", "_"),
                "display_name": str(outlook_name).strip(),
                "is_primary": outlook_index == 1,
                "slot_index": outlook_index,
            },
        )

    for boon_name in boons_json:
        upsert_boon(
            character_id,
            {
                "outlook_key": str(outlooks_json[0]).strip().lower().replace(" ", "_") if outlooks_json else "",
                "boon_name": str(boon_name).strip(),
            },
        )

    for skill in skills_json:
        rank = int(skill.get("rank", 0) or 0)
        if rank <= 0:
            continue
        upsert_skill(
            character_id,
            {
                "skill_key": str(skill.get("name", "")).strip().lower(),
                "attribute_key": str(skill.get("attribute", "")).strip().lower(),
                "rank": rank,
            },
        )

    for technique in techniques_json:
        upsert_technique(
            character_id,
            {
                "technique_key": str(technique.get("name", "")).strip().lower().replace(" ", "_").replace("-", "_"),
                "technique_name": str(technique.get("name", "")).strip(),
                "level": int(technique.get("level", 1) or 1),
            },
            refresh=False,
        )

    influence = int(str(legacy_record.get("influence", "0") or "0").strip() or "0")
    set_character_stat_current(character_id, "influence", influence)

    health = int(str(((combat_json.get("health") or {}).get("current", "0")) or "0").strip() or "0")
    focus = int(str(((combat_json.get("focus") or {}).get("current", "0")) or "0").strip() or "0")
    armor = int(str(((combat_json.get("armor") or {}).get("current", "0")) or "0").strip() or "0")
    evasion = int(str(((combat_json.get("evasion") or {}).get("current", "0")) or "0").strip() or "0")
    set_character_stat_current(character_id, "health", health)
    set_character_stat_current(character_id, "focus", focus)
    set_character_stat_current(character_id, "armor", armor)
    set_character_stat_current(character_id, "evasion", evasion)
    refresh_character_stats(character_id)
    _ensure_dual_wielder_varied_blades_test_state(character_id)
    ensure_dawn_cast_testbed_character(owner_id=owner_id, tier=tier)

    return {
        "character_id": character_id,
        "name": target_name,
        "owner_id": owner_id,
        "tier": tier,
        "allocations": allocations,
    }
