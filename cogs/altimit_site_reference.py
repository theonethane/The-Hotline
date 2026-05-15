import json
import re

from cogs.altimit_site_shared import (
    _compose_status_rules_text,
    _normalize_technique_key,
    _parse_reference_json,
)
from cogs.character_v2_dawn.action_data import (
    REFERENCE_ACTION_DEFINITIONS,
    REFERENCE_GRANTED_ACTION_DEFINITIONS,
)
from cogs.character_v2_dawn.reference_data import (
    REFERENCE_ACTIONS,
    REFERENCE_FOLLOWUP_VARIANT_DEFS,
    REFERENCE_RESOURCE_SYSTEMS,
    REFERENCE_STATUS_EFFECTS,
)
from cogs.character_v2_dawn.sample_technique_string_rows import PILOT_TECHNIQUE_STRING_ROWS
from reference_storage import BOND_ACTIONS


BASIC_ACTION_ATTRIBUTE_MAP = {
    "skirmish": ["Body", "Talent"],
    "cast": ["Spirit"],
    "finisher": ["Body", "Talent", "Spirit", "Mind"],
    "charge": ["Spirit"],
    "block": ["Body"],
    "dodge": ["Talent", "Mind"],
    "clash": ["Spirit"],
    "punish": ["Body", "Talent"],
    "duel": ["Body", "Talent", "Spirit", "Mind"],
    "jump": ["Talent"],
    "hide": [],
    "interact": [],
    "improvise": [],
    "investigate": ["Mind"],
    "shove": [],
}

BASIC_ACTION_LABELS = {
    str(entry.get("display_name", "")).strip().casefold()
    for entry in list(REFERENCE_ACTION_DEFINITIONS or [])
    if str(entry.get("display_name", "")).strip()
}
BASIC_ACTION_LABELS.update(
    str(key or "").strip().casefold()
    for key in BASIC_ACTION_ATTRIBUTE_MAP.keys()
    if str(key or "").strip()
)

BASIC_ACTION_REFERENCE = [
    {"key": "jump", "label": "Jump", "group": "Move", "cost": "1 AP"},
    {"key": "stride", "label": "Stride", "group": "Move", "cost": "1 AP"},
    {"key": "cast", "label": "Cast", "group": "Attack", "cost": "1 AP"},
    {"key": "skirmish", "label": "Skirmish", "group": "Attack", "cost": "1 AP"},
    {"key": "finisher", "label": "Finisher", "group": "Attack", "cost": "2 AP"},
    {"key": "duel", "label": "Duel", "group": "Attack", "cost": "4 Infl."},
    {"key": "block", "label": "Block", "group": "Defense", "cost": "2 Focus"},
    {"key": "dodge", "label": "Dodge", "group": "Defense", "cost": "2 Focus"},
    {"key": "clash", "label": "Clash", "group": "Defense", "cost": "2 Focus"},
    {"key": "punish", "label": "Punish", "group": "Defense", "cost": "2 Focus"},
    {"key": "breathe", "label": "Breathe", "group": "Utility", "cost": "1 AP"},
    {"key": "charge", "label": "Charge", "group": "Utility", "cost": "2 AP"},
    {"key": "hide", "label": "Hide", "group": "Utility", "cost": "1 AP"},
    {"key": "interact", "label": "Interact", "group": "Utility", "cost": "1 AP"},
    {"key": "improvise", "label": "Improvise", "group": "Utility", "cost": "2 AP"},
    {"key": "investigate", "label": "Investigate", "group": "Utility", "cost": "1 AP"},
    {"key": "shove", "label": "Shove", "group": "Utility", "cost": "1 AP"},
    {"key": "custom action", "label": "Custom Action", "group": "Other", "cost": "X"},
    {"key": "custom action", "label": "Custom Action", "group": "Other", "cost": "X"},
]

_BASIC_ACTION_KEY_BY_LABEL = {
    str(entry.get("label", "")).strip().casefold(): str(entry.get("key", "")).strip().casefold()
    for entry in BASIC_ACTION_REFERENCE
    if str(entry.get("label", "")).strip() and str(entry.get("key", "")).strip()
}
_BASIC_ACTION_KEY_BY_LABEL.setdefault("prep", "prep")
_BASIC_ACTION_KEY_BY_LABEL.setdefault("prepare", "prep")
_BASIC_ACTION_KEYS = {value for value in _BASIC_ACTION_KEY_BY_LABEL.values() if value}
_REFERENCE_BASIC_ACTION_DESCRIPTION_BY_KEY = {
    str(entry.get("action_key", "")).strip().casefold(): str(entry.get("description", "")).strip()
    for entry in list(REFERENCE_ACTIONS or [])
    if str(entry.get("action_key", "")).strip() and str(entry.get("description", "")).strip()
}
_FLAT_BASIC_ACTION_BONUS_RE = re.compile(r"^(advantage|disadvantage):([+-]?\d+)$", re.IGNORECASE)


def _basic_action_reference_description_from_entry(entry: dict) -> str:
    row = dict(entry or {})
    display_name = str(row.get("display_name", "")).strip().casefold()
    reference_description = str(_REFERENCE_BASIC_ACTION_DESCRIPTION_BY_KEY.get(display_name, "")).strip()
    explicit_description = str(row.get("description", "")).strip()
    clinical_summary = str(row.get("clinical_summary", "")).strip()
    rules_text = str(row.get("rules_text", "")).strip()
    target_text = str((row.get("target_profile") or {}).get("display_text", "")).strip()
    roll_text = str((row.get("roll_profile") or {}).get("display_text", "")).strip()
    result_text = str((row.get("result_profile") or {}).get("display_text", "")).strip()
    detail_parts: list[str] = []
    for value in [target_text, roll_text, result_text]:
        if not value:
            continue
        if any(value.casefold() == existing.casefold() for existing in detail_parts):
            continue
        detail_parts.append(value)
    detail_text = " ".join(detail_parts).strip()
    generic_clinical = (
        not clinical_summary
        or (
            clinical_summary.casefold().startswith("resolve ")
            and (
                "active technique effects" in clinical_summary.casefold()
                or "selected interaction" in clinical_summary.casefold()
                or "selected improvisation effect" in clinical_summary.casefold()
            )
        )
    )
    generic_rules = (
        not rules_text
        or rules_text.casefold().startswith("technique-shaped")
        or rules_text.casefold().startswith("base ")
    )
    if reference_description:
        return reference_description
    if explicit_description:
        return explicit_description
    if detail_text and (generic_clinical or generic_rules):
        return detail_text
    return clinical_summary or detail_text or rules_text


def _basic_action_label_variants(label: str) -> list[str]:
    clean = str(label or "").strip()
    if not clean:
        return []
    variants = [clean]
    lower = clean.casefold()
    if lower.endswith(("s", "sh", "ch", "x", "z")):
        variants.append(f"{clean}es")
    elif lower.endswith("y") and len(clean) > 1 and lower[-2] not in "aeiou":
        variants.append(f"{clean[:-1]}ies")
    else:
        variants.append(f"{clean}s")
    return [
        value
        for index, value in enumerate(variants)
        if value and value.casefold() not in {variant.casefold() for variant in variants[:index]}
    ]


def _build_basic_action_tooltip_lookup() -> dict[str, dict[str, str]]:
    action_notes = {
        str(entry.get("display_name", "")).strip().casefold(): _basic_action_reference_description_from_entry(entry)
        for entry in REFERENCE_ACTION_DEFINITIONS
        if str(entry.get("display_name", "")).strip()
    }
    for action_key, description in _REFERENCE_BASIC_ACTION_DESCRIPTION_BY_KEY.items():
        if action_key and description:
            action_notes[action_key] = description
    lookup: dict[str, dict[str, str]] = {}
    for entry in BASIC_ACTION_REFERENCE:
        action_key = str(entry.get("key", "")).strip().casefold()
        label = str(entry.get("label", "")).strip()
        description = action_notes.get(action_key, "")
        if not label or not description:
            continue
        for variant in _basic_action_label_variants(label):
            lookup.setdefault(
                variant.casefold(),
                {
                    "label": label,
                    "description": description,
                },
            )
    prep_reference = next(
        (
            dict(entry)
            for entry in REFERENCE_GRANTED_ACTION_DEFINITIONS
            if str(entry.get("action_key", "")).strip().casefold() == "prep"
            and str(entry.get("technique_key", "")).strip().casefold() == "ranger"
        ),
        {},
    )
    prep_description = (
        str(prep_reference.get("description", "")).strip()
        or "Prepare costs 1 AP, is Swift, and gives you one Prep."
    )
    for variant in ["Prep", "Preps", "Prepare", "Prepares"]:
        lookup.setdefault(
            variant.casefold(),
            {
                "label": "Prep",
                "description": prep_description,
            },
        )
    return lookup


BASIC_ACTION_TOOLTIP_LOOKUP = _build_basic_action_tooltip_lookup()
BASIC_ACTION_TOOLTIP_LOOKUP_JSON = json.dumps(BASIC_ACTION_TOOLTIP_LOOKUP, ensure_ascii=False).replace("</", "<\\/")

REFERENCE_RESOURCE_SYSTEMS_BY_TECHNIQUE: dict[str, list[dict]] = {}
for _resource_entry in REFERENCE_RESOURCE_SYSTEMS:
    _technique_key = _normalize_technique_key(_resource_entry.get("technique_key", ""))
    if not _technique_key:
        continue
    REFERENCE_RESOURCE_SYSTEMS_BY_TECHNIQUE.setdefault(_technique_key, []).append(
        {
            "technique_key": _technique_key,
            "level": int(_resource_entry.get("level", 1) or 1),
            "resource_key": str(_resource_entry.get("resource_key", "")).strip(),
            "display_name": str(_resource_entry.get("display_name", "")).strip(),
            "resource_type": str(_resource_entry.get("resource_type", "")).strip(),
            "storage_kind": str(_resource_entry.get("storage_kind", "")).strip(),
            "scope": str(_resource_entry.get("scope", "")).strip(),
            "replaces_resource_key": str(_resource_entry.get("replaces_resource_key", "")).strip(),
            "starting_value": _resource_entry.get("starting_value"),
            "starting_value_formula": str(_resource_entry.get("starting_value_formula", "")).strip(),
            "maximum_value": _resource_entry.get("maximum_value"),
            "maximum_value_formula": str(_resource_entry.get("maximum_value_formula", "")).strip(),
            "gain_rules": str(_resource_entry.get("gain_rules", "")).strip(),
            "spend_rules": str(_resource_entry.get("spend_rules", "")).strip(),
            "choice_rules": str(_resource_entry.get("choice_rules", "")).strip(),
            "notes": str(_resource_entry.get("notes", "")).strip(),
            "payload": _parse_reference_json(_resource_entry.get("payload_json", "")),
        }
    )

REFERENCE_VARIANT_OPTIONS_BY_TECHNIQUE_ACTION: dict[tuple[str, str], list[dict]] = {}
for _variant_entry in REFERENCE_FOLLOWUP_VARIANT_DEFS:
    _technique_key = _normalize_technique_key(_variant_entry.get("technique_key", ""))
    _action_key = str(_variant_entry.get("action_key", "")).strip().casefold()
    if not _technique_key or not _action_key:
        continue
    REFERENCE_VARIANT_OPTIONS_BY_TECHNIQUE_ACTION[(_technique_key, _action_key)] = [
        {
            "key": str(choice.get("key", "")).strip(),
            "label": str(choice.get("label", "")).strip(),
            "description": str(choice.get("description", "")).strip(),
            "helper_text": str(choice.get("helper_text", "")).strip(),
        }
        for choice in list(_variant_entry.get("choices") or [])
        if str(choice.get("key", "")).strip() and str(choice.get("label", "")).strip()
    ]

REFERENCE_STANCES_BY_TECHNIQUE: dict[str, list[dict]] = {}
for _stance_row in PILOT_TECHNIQUE_STRING_ROWS:
    _technique_key = _normalize_technique_key(_stance_row.get("technique_key", ""))
    _effect_text = str(_stance_row.get("effect", "")).strip()
    if not _technique_key or "stance:enter:" not in _effect_text:
        continue
    _stance_key = _effect_text.split("stance:enter:", 1)[1].split(";", 1)[0].strip()
    if not _stance_key:
        continue
    _label = str(_stance_row.get("label", "")).strip() or _stance_key.replace("_", " ").title()
    _existing = REFERENCE_STANCES_BY_TECHNIQUE.setdefault(_technique_key, [])
    if any(str(entry.get("key", "")).strip() == _stance_key for entry in _existing):
        continue
    _existing.append({"key": _stance_key, "label": _label})

ABILITY_PHONE_ICON_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
    '<path fill="currentColor" d="M6.62 10.79a15.05 15.05 0 0 0 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24'
    ' 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20a1 1 0 0 1-1 1C10.61 21 3 13.39 3 4'
    ' a1 1 0 0 1 1-1h3.5c.55 0 1 .45 1 1 0 1.24.2 2.45.57 3.57.12.35.03.74-.25 1.02l-2.2 2.2Z"/>'
    '</svg>'
)

ATTRIBUTE_THEME = {
    "body": {
        "icon": "\u25c6",
        "icon_url": "https://i.imgur.com/Geqqi5Q.png",
        "accent": "#ea4335",
        "soft": "rgba(234, 67, 53, 0.16)",
    },
    "talent": {
        "icon": "\u25b2",
        "icon_url": "https://i.imgur.com/rgBRorg.png",
        "accent": "#fbbc04",
        "soft": "rgba(251, 188, 4, 0.16)",
    },
    "spirit": {
        "icon": "\u25c9",
        "icon_url": "https://i.imgur.com/blWrebq.png",
        "accent": "#34a853",
        "soft": "rgba(52, 168, 83, 0.16)",
    },
    "mind": {
        "icon": "\u25c7",
        "icon_url": "https://i.imgur.com/Ik9uigr.png",
        "accent": "#4285f4",
        "soft": "rgba(66, 133, 244, 0.16)",
    },
    "ability": {
        "icon": "\u2726",
        "icon_svg": ABILITY_PHONE_ICON_SVG,
        "accent": "#a974ff",
        "soft": "rgba(169, 116, 255, 0.18)",
    },
}

SKILL_ATTRIBUTE_ROWS = [
    ("Body", range(26, 30)),
    ("Talent", range(30, 34)),
    ("Spirit", range(34, 38)),
    ("Mind", range(38, 42)),
]

ATTRIBUTE_EXTRA_THEME = {
    "strain": {
        "icon": "\u2715",
        "icon_svg": (
            '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<g stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
            '<rect x="3.4" y="8.9" width="17.2" height="6.2" rx="2.4" transform="rotate(-45 12 12)"/>'
            '<rect x="3.4" y="8.9" width="17.2" height="6.2" rx="2.4" transform="rotate(45 12 12)"/>'
            "</g>"
            '<rect x="8.2" y="8.2" width="7.6" height="7.6" rx="1.9" fill="currentColor" opacity="0.18"/>'
            "<g fill=\"currentColor\">"
            '<circle cx="10.1" cy="10.1" r="0.75"/>'
            '<circle cx="13.9" cy="10.1" r="0.75"/>'
            '<circle cx="10.1" cy="13.9" r="0.75"/>'
            '<circle cx="13.9" cy="13.9" r="0.75"/>'
            "</g>"
            "</svg>"
        ),
        "accent": "#ff8a3d",
        "soft": "rgba(255, 138, 61, 0.16)",
        "icon_url": "https://static.thenounproject.com/png/512877-200.png",
        "icon_filter": "brightness(0) invert(1)",
    },
    "influence": {"icon": "\u2742", "accent": "#45d7ff", "soft": "rgba(69, 215, 255, 0.14)"},
    "tier": {"icon": "\u25a3", "accent": "#f2d15f", "soft": "rgba(242, 209, 95, 0.16)"},
    "resonance": {"icon": "\u25ce", "accent": "#c087ff", "soft": "rgba(192, 135, 255, 0.16)"},
}

BOND_ACTION_REFERENCE = {
    str(entry.get("name", "")).strip().casefold(): {
        "cost": str(entry.get("cost", "")).strip(),
        "description": str(entry.get("description", "")).strip(),
        "details": str(entry.get("details", "")).strip(),
    }
    for entry in BOND_ACTIONS
}

BOND_ACTION_REFERENCE_ORDER = [
    {"name": "Help", "effect": "Give Advantage"},
    {"name": "Study", "effect": "Share Influence"},
    {"name": "Protect", "effect": "Remove Strain"},
    {"name": "Teach", "effect": "Give Skills"},
    {"name": "Hate", "effect": "Gain Advantage"},
    {"name": "Abandon", "effect": "Gain Influence"},
]

STATUS_REFERENCE = {
    str(entry.get("display_name", "")).strip().casefold(): {
        "display_name": str(entry.get("display_name", "")).strip(),
        "status_group": str(entry.get("status_group", "")).strip().lower(),
        "rules_text": _compose_status_rules_text(
            entry.get("rules_text", ""),
            entry.get("remove_text", ""),
        ),
        "remove_text": str(entry.get("remove_text", "")).strip(),
    }
    for entry in REFERENCE_STATUS_EFFECTS
}

OUTLOOK_BLURBS = {
    "rebel": (
        "Those who\u2019ve lost their belief in, and respect for, the authority above them. "
        "Be it The Rebel\u2019s immediate superiors or those completely out of reach."
    ),
    "loyal": (
        "A person dedicated to, and participating in, the systems and authority of those in power. "
        "The Loyal\u2019s oath to this cause reaps benefits others could only dream of."
    ),
    "light": (
        "A provider, protector, or pacifist, and more importantly than any of that, a person to be depended upon. "
        "The Light naturally draws those in their darkest hour."
    ),
    "wolf": (
        "A person scarred and scared, left behind by or who has left behind those they depended on most. "
        "The Wolf is a loner, though they\u2019re unlikely to stay that way."
    ),
    "mentor": (
        "Wise for your years, no matter how many, a towering beacon of experience and strength. "
        "Though maybe this isn't The Mentor\u2019s story to use this."
    ),
    "apprentice": (
        "Bright-eyed greenhorns looking to make up for the experience they lack and make a name for themselves. "
        "The Apprentice starts small, but holds big ambitions."
    ),
    "accursed": (
        "Doomed from the beginning, a being of ill fortune, granted power they never asked for. "
        "What is the power? How can they get rid of it? The Accursed rarely knows."
    ),
    "blessed": (
        "Living in near-edenic plenty, a person granted fortune beyond imagination. "
        "Some combination of pride and ignorance is almost necessary for The Blessed."
    ),
    "quiet": (
        "Modest and unassuming people, with a life on the fringes, not concerned with image. "
        "Though it\u2019s hard to say how many of The Quiet would like a story of their own."
    ),
    "confident": (
        "A person who must make themselves known, who fears a decline in image more than their death. "
        "Who wouldn\u2019t agree with The Confident when your life has eyes on it."
    ),
}

MANUAL_SECTION_COPY = {
    "overview": {
        "label": "Overview",
        "title": "DAWN // Field Manual",
        "body": (
            "The Field Manual mirrors the source site's rules index structure, but points it at the "
            "DAWN combat engine this bot is already running. This first pass is grounded in the "
            "live action definitions and current command surface rather than placeholder lore copy."
        ),
    },
    "combat-loop": {
        "label": "Combat Loop",
        "title": "Combat Loop",
        "body": (
            "A typical DAWN turn cycles through setup, targeting, attribute rolls, and post-resolution "
            "technique riders. Actions consume AP, may spend Focus-like resources, and can branch into "
            "command surfaces or generic follow-up ops depending on owned techniques."
        ),
    },
    "scene-state": {
        "label": "Scene State",
        "title": "Scene State",
        "body": (
            "Scene state is carried by Tension, Drama, statuses, resources, and board position. "
            "Those pieces are what your techniques hook into when they alter targeting, spend rules, "
            "damage, movement, or follow-up timing."
        ),
    },
    "growth-loadout": {
        "label": "Growth & Loadout",
        "title": "Growth & Loadout",
        "body": (
            "Character sheets define attributes, skills, outlooks, boons, and a technique loadout. "
            "The site can grow into a proper guide for those sections later, but the live engine already "
            "reads them from the linked DAWN Google Sheets."
        ),
    },
    "outlooks-boons": {
        "label": "Outlooks & Boons",
        "title": "Outlooks & Boons",
        "body": (
            "Outlooks frame a character's worldview and unlock the Boons they can equip. "
            "This section mirrors the live outlook catalog and boon helper text currently feeding character creation and dossier logic."
        ),
    },
    "status-effects": {
        "label": "Status Effects",
        "title": "Status Effects",
        "body": (
            "Status effects are the scene-state overlays most often referenced by techniques, actions, and combat flow. "
            "Each entry below includes its rules text plus how it is typically applied and removed."
        ),
    },
    "basic-rules": {
        "label": "Basic Gameplay Rules",
        "title": "Basic Gameplay Rules",
        "body": (
            "This is the operating baseline for DAWN sheets on the site: AP economy, resources, sheet values, and the core combat surfaces characters touch every scene."
        ),
    },
    "taccomat": {
        "label": "TACCOMAT",
        "title": "TACCOMAT",
        "body": (
            "The Bureau TACCOMAT layer is the targeting and turn-order lens for combat: who can be chosen, when turns rotate, how range and movement matter, and where reactions slot in."
        ),
    },
}


def _normalize_basic_action_key(value: object) -> str:
    text = str(value or "").strip().casefold()
    if not text:
        return ""
    return _BASIC_ACTION_KEY_BY_LABEL.get(text, re.sub(r"[^a-z0-9]+", "_", text).strip("_"))


def _basic_action_bonus_conditions_action_key(raw_conditions: object) -> str:
    tokens = [str(token).strip() for token in str(raw_conditions or "").split(";") if str(token).strip()]
    if len(tokens) != 1 or "=" not in tokens[0]:
        return ""
    key, value = tokens[0].split("=", 1)
    if str(key or "").strip().casefold() != "action":
        return ""
    return _normalize_basic_action_key(value)


def _summarize_basic_action_flat_bonuses(techniques: list[dict]) -> dict[str, dict[str, dict[str, object]]]:
    owned_levels: dict[str, dict[str, object]] = {}
    for entry in list(techniques or []):
        technique_name = str(entry.get("name", "")).strip()
        technique_key = _normalize_technique_key(technique_name)
        technique_level = max(0, int(entry.get("level", 0) or 0))
        if not technique_key or technique_level <= 0:
            continue
        previous = owned_levels.get(technique_key)
        if previous and int(previous.get("level", 0) or 0) >= technique_level:
            continue
        owned_levels[technique_key] = {
            "name": technique_name or technique_key.replace("_", " ").title(),
            "level": technique_level,
        }
    summary: dict[str, dict[str, dict[str, object]]] = {}
    for row in PILOT_TECHNIQUE_STRING_ROWS:
        technique_key = _normalize_technique_key(row.get("technique_key", ""))
        owned_entry = owned_levels.get(technique_key)
        if not owned_entry:
            continue
        row_level = max(0, int(row.get("level", 0) or 0))
        if row_level <= 0 or int(owned_entry.get("level", 0) or 0) < row_level:
            continue
        if str(row.get("placement", "")).strip().casefold() != "setup:auto":
            continue
        duration = str(row.get("duration", "")).strip().casefold()
        if duration not in {"", "this_action"}:
            continue
        trigger_text = str(row.get("trigger", "")).strip().casefold()
        conditions_text = str(row.get("conditions", "")).strip()
        action_key = ""
        if trigger_text.startswith("on:"):
            trigger_event = trigger_text[3:].strip()
            if trigger_event in _BASIC_ACTION_KEYS:
                if conditions_text:
                    continue
                action_key = trigger_event
            elif trigger_event == "action":
                action_key = _basic_action_bonus_conditions_action_key(conditions_text)
        if not action_key:
            continue
        source_label = f"{str(owned_entry.get('name', '')).strip()} {row_level}".strip()
        for effect_token in str(row.get("effect", "")).split(";"):
            match = _FLAT_BASIC_ACTION_BONUS_RE.match(str(effect_token).strip())
            if not match:
                continue
            kind = match.group(1).casefold()
            amount = int(match.group(2))
            if amount == 0:
                continue
            action_summary = summary.setdefault(
                action_key,
                {
                    "advantage": {"total": 0, "sources": []},
                    "disadvantage": {"total": 0, "sources": []},
                },
            )
            bucket = action_summary[kind]
            bucket["total"] = int(bucket.get("total", 0) or 0) + amount
            source_list = bucket.setdefault("sources", [])
            if source_label and source_label not in source_list:
                source_list.append(source_label)
    return summary
