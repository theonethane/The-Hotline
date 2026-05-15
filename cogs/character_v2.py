import aiohttp
import re
import asyncio
import time
from typing import Optional
import nextcord
from nextcord.ext import commands
from character_v2_storage import ensure_profile as ensure_v2_profile_record, update_profile as update_v2_profile_record, upsert_profile as upsert_v2_profile_record, upsert_technique as upsert_v2_technique_record, remove_technique as remove_v2_technique_record, get_panel_state as get_v2_panel_state_record, upsert_panel_state as upsert_v2_panel_state_record, delete_panel_state as delete_v2_panel_state_record
from cogs.bond import BASIC_BOND_TAGS, COMMON_BOND_TAGS, character_link, format_bond_rank, format_tag_icons, format_tag_list
from bond_storage import delete_bond_record, get_bond_record, list_bonds, set_bond_tags, set_bond_value, upsert_bond_record
from character_storage import list_character_records, get_character_record

from cogs.character import (
    CharacterCreateView,
    DeleteConfirmView,
    EMBED_COLOR,
    find_character_row_for_actor,
    find_owned_character_row,
    get_manageable_characters,
    owner_mention,
    user_is_director,
    validate_name,
)
from reference_storage import get_technique, list_boons, list_techniques
IS_COMPONENTS_V2 = 1 << 15
SHEET_CACHE_TTL = 300.0
PROFILE_CACHE_TTL = 30.0
OUTLOOK_SLOT_CELLS = ["AB21", "AG21", "AL21"]
BOON_SLOT_CELLS = ["W25", "AK25", "W31", "AK31", "W37", "AK37", "W43", "AK43"]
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
ARCHETYPE_ORDER = ["Powerhouse", "Vagabond", "Bulwark", "Disruptor", "Altruist", "Ruiner"]
ARCHETYPE_EMOJIS = {
    "powerhouse": "💥",
    "vagabond": "🪽",
    "bulwark": "🛡️",
    "disruptor": "🪤",
    "altruist": "🤲",
    "ruiner": "🔥",
}
OUTLOOK_EMOJIS = {
    "the rebel": "🧨",
    "the guardian": "🛡️",
    "the caregiver": "🤲",
    "the charmer": "💋",
    "the stoic": "🪨",
    "the fanatic": "🕯️",
    "the sleuth": "🕵️",
    "the hunter": "🏹",
    "the scholar": "📚",
    "the visionary": "🔮",
}


def build_link_button(label: str, url: str) -> dict:
    return {
        "type": 2,
        "style": 5,
        "label": label[:80],
        "url": url,
    }


def build_interactive_button(label: str, custom_id: str, style: int, *, disabled: bool = False) -> dict:
    button = {
        "type": 2,
        "style": style,
        "label": label[:80],
        "custom_id": custom_id,
    }
    if disabled:
        button["disabled"] = True
    return button


def build_string_select(
    custom_id: str,
    placeholder: str,
    options: list[dict],
    *,
    min_values: int = 1,
    max_values: int = 1,
    disabled: bool = False,
) -> dict:
    select = {
        "type": 3,
        "custom_id": custom_id,
        "placeholder": placeholder[:150],
        "min_values": min_values,
        "max_values": max_values,
        "options": options[:25],
    }
    if disabled:
        select["disabled"] = True
    return select


def build_text(content: str) -> dict:
    text = str(content or "")
    if text == "":
        text = " "
    return {
        "type": 10,
        "content": text,
    }


def build_text_chunks(content: str, *, limit: int = 3900) -> list[dict]:
    text = str(content or "")
    if text == "":
        return [build_text(" ")]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunk = remaining[:split_at].rstrip()
        if not chunk:
            chunk = remaining[:limit]
            split_at = limit
        chunks.append(chunk)
        remaining = remaining[split_at:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return [build_text(chunk) for chunk in chunks]


def build_separator() -> dict:
    return {
        "type": 14,
        "divider": True,
        "spacing": 1,
    }


def parse_color(value: str) -> int:
    text = str(value or "").strip()
    if text.startswith("#"):
        text = text[1:]
    try:
        return int(text, 16)
    except ValueError:
        return EMBED_COLOR


def cell_to_row_col(cell: str) -> tuple[int, int]:
    row = int("".join(ch for ch in cell if ch.isdigit()))
    col_text = "".join(ch for ch in cell if ch.isalpha())
    col = 0
    for ch in col_text:
        col = (col * 26) + (ord(ch.upper()) - 64)
    return row, col


def archetype_emoji(name: str) -> str:
    return ARCHETYPE_EMOJIS.get(str(name or "").strip().lower(), "⚙️")


def outlook_emoji(name: str) -> str:
    return OUTLOOK_EMOJIS.get(str(name or "").strip().lower(), "◻️")


def roman_level(level: int) -> str:
    return {1: "I", 2: "II", 3: "III"}.get(int(level or 0), "I")


def technique_rank(level: int) -> str:
    rank = max(1, min(3, int(level or 1)))
    return roman_level(rank)


def resolve_technique_reference(technique_name: str) -> dict:
    name = str(technique_name or "").strip()
    if not name:
        return {}
    entry = get_technique(name) or {}
    if entry:
        return dict(entry)
    target = name.casefold()
    for candidate in list_techniques():
        candidate_name = str(candidate.get("name", "")).strip()
        if candidate_name and candidate_name.casefold() == target:
            return dict(candidate)
    return {}


def technique_archetype_name(technique: dict) -> str:
    technique_name = str((technique or {}).get("name", "")).strip()
    archetype = str((technique or {}).get("archetype", "")).strip()
    if archetype:
        return archetype
    if technique_name:
        entry = resolve_technique_reference(technique_name)
        return str(entry.get("archetype", "")).strip()
    return ""


def attribute_emoji(name: str) -> str:
    return {
        "body": "💪",
        "talent": "🎯",
        "spirit": "✨",
        "mind": "🧠",
    }.get(str(name or "").strip().lower(), "◻️")


def combat_stat_emoji(name: str) -> str:
    return {
        "health": "❤️",
        "focus": "✨",
        "speed": "👟",
        "armor": "🛡️",
        "evasion": "💨",
    }.get(str(name or "").strip().lower(), "◻️")


def build_character_v2_components(
    record: dict,
    attributes: Optional[list[tuple[str, str]]] = None,
    section_key: str = "",
    section_title: str = "",
    section_body: str = "",
    section_state: Optional[dict] = None,
) -> list[dict]:
    name = str(record.get("Name", "")).strip() or "UNNAMED"
    codename = str(record.get("Codename", "")).strip() or "N/A"
    age = str(record.get("Age", "")).strip() or "N/A"
    tier = str(record.get("Tier", "")).strip() or "N/A"
    classification = str(record.get("Classification", "")).strip() or "N/A"
    status = str(record.get("Status", "")).strip() or "N/A"
    strain = str(record.get("Strain", "")).strip() or "0"
    influence = str(record.get("Influence", "")).strip() or "1"
    owner = owner_mention(record.get("Owner", ""))
    image = str(record.get("Image", "")).strip()
    character_sheet = str(record.get("Character Sheet", "")).strip()
    character_thread = str(record.get("Character Thread", "")).strip()
    attribute_map = {str(label).strip().lower(): str(value).strip() for label, value in (attributes or [])}
    body = attribute_map.get("body", "?")
    talent = attribute_map.get("talent", "?")
    spirit = attribute_map.get("spirit", "?")
    mind = attribute_map.get("mind", "?")

    header_block = f"# ⠀🗀⠀{name.upper()}"
    detail_block = (
        "⠀‣⠀⠀FBC // PERSONNEL FILE\n"
        "```ini\n"
        f"TIER     = {tier} {classification.upper()}\n"
        f"CODENAME = {codename.upper()}\n"
        f"AGE      = {age}\n"
        f"STATUS   = {status.upper()}\n"
        "```"
    )
    secondary_block = (
        "```ansi\n"
        f"\u001b[1;31m{attribute_emoji('body')} BODY {body:<2}\u001b[0m   \u001b[1;33m{attribute_emoji('talent')} TALENT {talent:<2}\u001b[0m\n"
        f"\u001b[1;32m{attribute_emoji('spirit')} SPIRIT {spirit:<2}\u001b[0m \u001b[1;34m{attribute_emoji('mind')} MIND {mind:<2}\u001b[0m\n"
        f"\u001b[1;37m🤍 STRAIN {strain:<2}\u001b[0m \u001b[1;37m☎️ INFLUENCE {influence}\u001b[0m"
        "\n```"
    )
    owner_block = f"-# Registered to {owner}"

    header_section = {
        "type": 9,
        "components": [
            build_text(header_block),
            build_text(detail_block),
            build_text(secondary_block),
        ],
    }
    if image:
        header_section["accessory"] = {
            "type": 11,
            "media": {"url": image},
            "description": f"{name} portrait",
        }

    container_children: list[dict] = [
        header_section,
    ]

    container_children.append(build_separator())
    container_children.append(
        {
            "type": 1,
            "components": [
                build_interactive_button("Advancements", "character_v2:advancements", 1 if section_key == "advancements" else 2),
                build_interactive_button("Unstructured Play", "character_v2:unstructured", 1 if section_key == "unstructured" else 2),
                build_interactive_button("Structured Combat", "character_v2:techniques", 1 if section_key == "techniques" else 2),
            ],
        }
    )
    if section_title and (section_body or section_key == "unstructured"):
        container_children.append(build_separator())
        if section_key not in {"techniques", "boons", "bonds", "ability_skills", "unstructured"}:
            container_children.append(build_text(f"## {section_title}"))
        if section_key == "unstructured":
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## ABILITY & SKILLS")],
                    "accessory": build_interactive_button("Manage", "character_v2:ability_skills:manage", 2, disabled=True),
                }
            )
            container_children.extend(build_text_chunks(str((section_state or {}).get("ability_body", "") or "")))
            container_children.append(build_separator())
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## BOONS")],
                    "accessory": build_interactive_button("Manage", "character_v2:boons:manage", 2),
                }
                )
            container_children.extend(build_text_chunks(str((section_state or {}).get("boons_body", "") or "")))
            boon_mode = str((section_state or {}).get("boons_mode", "") or "")
            if bool((section_state or {}).get("boons_show_manage_menu")):
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:manage:boons",
                                "Manage Boons & Outlooks...",
                                [
                                    {"label": "Manage Outlooks", "value": "manage_outlooks"},
                                    {"label": "Manage Boons", "value": "manage_boons"},
                                    {"label": "Cancel", "value": "cancel_manage"},
                                ],
                            )
                        ],
                    }
                )
            if boon_mode:
                management_title = str((section_state or {}).get("boons_management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("boons_management_body", "") or "").strip()
                if manage_body:
                    container_children.extend(build_text_chunks(manage_body))
                select_options = (
                    (section_state or {}).get("boons_outlook_options", [])
                    if boon_mode == "manage_outlooks"
                    else (section_state or {}).get("boons_boon_options", [])
                )
                placeholder = "Select outlooks from..." if boon_mode == "manage_outlooks" else "Choose up to 8 boons..."
                max_values = min(3, max(1, len(select_options))) if boon_mode == "manage_outlooks" else min(8, max(1, len(select_options)))
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:pick:boons",
                                placeholder,
                                select_options,
                                min_values=0,
                                max_values=max_values,
                            )
                        ],
                    }
                )
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_interactive_button("Back", "character_v2:boons:back", 2),
                            build_interactive_button(
                                "Save Outlooks" if boon_mode == "manage_outlooks" else "Save Boons",
                                "character_v2:boons:save",
                                3,
                            ),
                        ],
                    }
                )
            container_children.append(build_separator())
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## BONDS")],
                    "accessory": build_interactive_button("Manage", "character_v2:bonds:manage", 2),
                }
            )
            container_children.extend(build_text_chunks(str((section_state or {}).get("bonds_body", "") or "")))
            bond_mode = str((section_state or {}).get("bonds_mode", "") or "")
            if bool((section_state or {}).get("bonds_show_manage_menu")):
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:manage:bonds",
                                "Manage bonds...",
                                [
                                    {"label": "Add Bond", "value": "add_bond"},
                                    {"label": "Manage Bond", "value": "manage_bond"},
                                    {"label": "Delete Bond", "value": "delete_bond"},
                                    {"label": "Cancel", "value": "cancel_manage"},
                                ],
                            )
                        ],
                    }
                )
            if bond_mode:
                management_title = str((section_state or {}).get("bonds_management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("bonds_management_body", "") or "").strip()
                if manage_body:
                    container_children.extend(build_text_chunks(manage_body))
                target_options = (section_state or {}).get("bonds_target_options", [])
                if bond_mode == "add_bond":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond target...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("bonds_target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:tag",
                                    "Choose a basic tag...",
                                    (section_state or {}).get("bonds_tag_options", []),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                                build_interactive_button(
                                    "Save Bond",
                                    "character_v2:bonds:save",
                                    3,
                                    disabled=not bool((section_state or {}).get("bonds_selected_target_name")) or not bool((section_state or {}).get("bonds_selected_basic_tag")),
                                ),
                            ],
                        }
                    )
                elif bond_mode == "manage_bond":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond to manage...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("bonds_target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Rank Down", "character_v2:bonds:rank_down", 4, disabled=not bool((section_state or {}).get("bonds_selected_target_name"))),
                                build_interactive_button("Rank Up", "character_v2:bonds:rank_up", 3, disabled=not bool((section_state or {}).get("bonds_selected_target_name"))),
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                            ],
                        }
                    )
                else:
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond to delete...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("bonds_target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                                build_interactive_button(
                                    "Delete Bond",
                                    "character_v2:bonds:save",
                                    4,
                                    disabled=not bool((section_state or {}).get("bonds_selected_target_name")),
                                ),
                            ],
                        }
                    )
            container_children.append(build_separator())
        if section_key == "boons":
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## BOONS")],
                    "accessory": build_interactive_button("Manage", "character_v2:boons:manage", 2),
                }
            )
            container_children.extend(build_text_chunks(section_body))
            boon_mode = str((section_state or {}).get("mode", "") or "")
            if bool((section_state or {}).get("show_manage_menu")):
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:manage:boons",
                                "Manage Boons & Outlooks...",
                                [
                                    {"label": "Manage Outlooks", "value": "manage_outlooks"},
                                    {"label": "Manage Boons", "value": "manage_boons"},
                                    {"label": "Cancel", "value": "cancel_manage"},
                                ],
                            )
                        ],
                    }
                )
            if boon_mode:
                management_title = str((section_state or {}).get("management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("management_body", "") or "").strip()
                if manage_body:
                    container_children.append(build_text(manage_body))
                select_options = (
                    (section_state or {}).get("outlook_options", [])
                    if boon_mode == "manage_outlooks"
                    else (section_state or {}).get("boon_options", [])
                )
                selection_disabled = bool((section_state or {}).get("selection_disabled"))
                save_label = "Save Outlooks" if boon_mode == "manage_outlooks" else "Save Boons"
                placeholder = (
                    "Select outlooks from..."
                    if boon_mode == "manage_outlooks"
                    else "Choose up to 8 boons..."
                )
                max_values = (
                    min(3, max(1, len(select_options)))
                    if boon_mode == "manage_outlooks"
                    else min(8, max(1, len(select_options)))
                )
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:pick:boons",
                                placeholder,
                                select_options,
                                min_values=0,
                                max_values=max_values,
                            )
                        ],
                    }
                )
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_interactive_button("Back", "character_v2:boons:back", 2),
                            build_interactive_button(
                                save_label,
                                "character_v2:boons:save",
                                3,
                                disabled=selection_disabled,
                            ),
                        ],
                    }
                )
        elif section_key == "bonds":
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## BONDS")],
                    "accessory": build_interactive_button("Manage", "character_v2:bonds:manage", 2),
                }
            )
            container_children.extend(build_text_chunks(section_body))
            bond_mode = str((section_state or {}).get("mode", "") or "")
            if bool((section_state or {}).get("show_manage_menu")):
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:manage:bonds",
                                "Manage bonds...",
                                [
                                    {"label": "Add Bond", "value": "add_bond"},
                                    {"label": "Manage Bond", "value": "manage_bond"},
                                    {"label": "Delete Bond", "value": "delete_bond"},
                                    {"label": "Cancel", "value": "cancel_manage"},
                                ],
                            )
                        ],
                    }
                )
            if bond_mode:
                management_title = str((section_state or {}).get("management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("management_body", "") or "").strip()
                if manage_body:
                    container_children.extend(build_text_chunks(manage_body))
                target_options = (section_state or {}).get("target_options", [])
                if bond_mode == "add_bond":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond target...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:tag",
                                    "Choose a basic tag...",
                                    (section_state or {}).get("tag_options", []),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                                build_interactive_button(
                                    "Save Bond",
                                    "character_v2:bonds:save",
                                    3,
                                    disabled=not bool((section_state or {}).get("selected_target_name")) or not bool((section_state or {}).get("selected_basic_tag")),
                                ),
                            ],
                        }
                    )
                elif bond_mode == "manage_bond":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond to manage...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Rank Down", "character_v2:bonds:rank_down", 4, disabled=not bool((section_state or {}).get("selected_target_name"))),
                                build_interactive_button("Rank Up", "character_v2:bonds:rank_up", 3, disabled=not bool((section_state or {}).get("selected_target_name"))),
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                            ],
                        }
                    )
                else:
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:bonds:target",
                                    "Choose a bond to delete...",
                                    target_options,
                                    disabled=bool((section_state or {}).get("target_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_interactive_button("Back", "character_v2:bonds:back", 2),
                                build_interactive_button(
                                    "Delete Bond",
                                    "character_v2:bonds:save",
                                    4,
                                    disabled=not bool((section_state or {}).get("selected_target_name")),
                                ),
                            ],
                        }
                    )
        elif section_key == "ability_skills":
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [build_text("## ABILITY & SKILLS")],
                    "accessory": build_interactive_button("Manage", "character_v2:ability_skills:manage", 2, disabled=True),
                }
            )
            container_children.append(build_text(section_body))
        elif section_key == "techniques":
            technique_mode = str((section_state or {}).get("mode", "") or "")
            container_children.append(build_text("## COMBAT VALUES"))
            container_children.append(build_text(section_body))
            status_effects = list((section_state or {}).get("status_effects") or [])
            if status_effects:
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:status:select",
                                "Choose a status effect to toggle...",
                                [
                                    {
                                        "label": str(entry.get("name", "")).strip()[:100],
                                        "value": str(entry.get("name", "")).strip(),
                                        "default": bool(entry.get("active")),
                                        "description": ("Active" if bool(entry.get("active")) else "Inactive"),
                                    }
                                    for entry in status_effects
                                    if str(entry.get("name", "")).strip()
                                ],
                                min_values=0,
                                max_values=min(25, max(1, len([entry for entry in status_effects if str(entry.get("name", "")).strip()]))),
                            )
                        ],
                    }
                )
                container_children.append(build_separator())
            if technique_mode == "manage_archetypes":
                container_children.append(
                    {
                        "type": 9,
                        "components": [build_text("### ARCHETYPES")],
                        "accessory": build_interactive_button("Manage", "character_v2:archetypes:manage", 2),
                    }
                )
                management_title = str((section_state or {}).get("management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("management_body", "") or "").strip()
                if manage_body:
                    container_children.extend(build_text_chunks(manage_body))
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:pick:techniques:main",
                                "Choose archetypes...",
                                (section_state or {}).get("archetype_options", []),
                                min_values=0,
                                max_values=3,
                            )
                        ],
                    }
                )
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_interactive_button("Back", "character_v2:techniques:back", 2),
                            build_interactive_button(
                                "Save Archetypes",
                                "character_v2:techniques:save",
                                3,
                                disabled=not bool((section_state or {}).get("pending_archetypes")),
                            ),
                        ],
                    }
                )
            container_children.append(build_separator())
            container_children.append(
                {
                    "type": 9,
                    "components": [
                        build_text("### TECHNIQUES"),
                        build_text(
                            f"-# {str((section_state or {}).get('known_levels_text', '0 levels known') or '0 levels known')}"
                            f"{(' - ' + str((section_state or {}).get('archetypes_text', '') or '').strip()) if str((section_state or {}).get('archetypes_text', '') or '').strip() else ''}"
                        ),
                    ],
                    "accessory": build_interactive_button("Manage", "character_v2:techniques:manage", 2),
                }
            )
            technique_buttons = list((section_state or {}).get("technique_buttons") or [])
            for start in range(0, len(technique_buttons), 5):
                row_buttons = technique_buttons[start:start + 5]
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_interactive_button(
                                str(entry.get("label", "") or "Technique"),
                                f"character_v2:technique:toggle:{start + offset}",
                                1 if bool(entry.get("active")) else 2,
                            )
                            for offset, entry in enumerate(row_buttons)
                        ],
                    }
                )
            detail_text = str((section_state or {}).get("expanded_detail_text", "") or "").strip()
            if detail_text:
                container_children.append(build_text(detail_text))
            if bool((section_state or {}).get("show_manage_menu")) and technique_mode != "manage_archetypes":
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_string_select(
                                "character_v2:manage:techniques",
                                "Manage Archetypes & Techniques...",
                                [
                                    {"label": "Add a Technique", "value": "add_technique"},
                                    {"label": "Modify a Technique", "value": "modify_technique"},
                                    {"label": "Remove a Technique", "value": "remove_technique"},
                                    {"label": "Cancel", "value": "cancel_manage"},
                                ],
                            )
                        ],
                    }
                )
            if technique_mode and technique_mode != "manage_archetypes":
                management_title = str((section_state or {}).get("management_title", "") or "").strip()
                if management_title:
                    container_children.append(build_separator())
                    container_children.append(build_text(f"## {management_title}"))
                manage_body = str((section_state or {}).get("management_body", "") or "").strip()
                if manage_body:
                    container_children.append(build_text(manage_body))
                if technique_mode == "add_technique":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:filter",
                                    "Filter techniques...",
                                    (section_state or {}).get("filter_options", []),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:main",
                                    "Choose a technique...",
                                    (section_state or {}).get("candidate_options", []),
                                    disabled=not bool(str((section_state or {}).get("selected_candidate_filter", "") or "").strip()),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:level",
                                    "Choose a level...",
                                    (section_state or {}).get("level_options", []),
                                )
                            ],
                        }
                    )
                elif technique_mode == "modify_technique":
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:main",
                                    "Choose a technique to modify...",
                                    (section_state or {}).get("existing_options", []),
                                    disabled=bool((section_state or {}).get("selection_disabled")),
                                )
                            ],
                        }
                    )
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:level",
                                    "Choose a level...",
                                    (section_state or {}).get("level_options", []),
                                    disabled=not bool((section_state or {}).get("selected_existing_name")),
                                )
                            ],
                        }
                    )
                else:
                    container_children.append(
                        {
                            "type": 1,
                            "components": [
                                build_string_select(
                                    "character_v2:pick:techniques:main",
                                    "Choose a technique to remove...",
                                    (section_state or {}).get("existing_options", []),
                                    disabled=bool((section_state or {}).get("selection_disabled")),
                                )
                            ],
                        }
                    )
                container_children.append(
                    {
                        "type": 1,
                        "components": [
                            build_interactive_button("Back", "character_v2:techniques:back", 2),
                            build_interactive_button(
                                "Save Archetypes" if technique_mode == "manage_archetypes" else ("Remove Technique" if technique_mode == "remove_technique" else "Save Technique"),
                                "character_v2:techniques:save",
                                4 if technique_mode == "remove_technique" else 3,
                                disabled=(
                                    not bool((section_state or {}).get("pending_archetypes")) and technique_mode == "manage_archetypes"
                                ) or (
                                    (
                                        not bool((section_state or {}).get("selected_candidate_name"))
                                        or not bool(str((section_state or {}).get("selected_level", "") or "").strip())
                                    ) and technique_mode == "add_technique"
                                ) or (
                                    not bool((section_state or {}).get("selected_existing_name")) and technique_mode in {"modify_technique", "remove_technique"}
                                ),
                            ),
                        ],
                    }
                )
        else:
            if section_key != "unstructured":
                container_children.extend(build_text_chunks(section_body))
    container_children.append(build_separator())
    container_children.append(build_text(owner_block))
    if character_thread or character_sheet:
        container_children.append(
            {
                "type": 1,
                "components": [
                    *([build_link_button("File", character_thread)] if character_thread else []),
                    *([build_link_button("Sheet", character_sheet)] if character_sheet else []),
                    build_interactive_button("Close", "character_v2:close", 4),
                ],
            }
        )
    else:
        container_children.append(
            {
                "type": 1,
                "components": [
                    build_interactive_button("Close", "character_v2:close", 4),
                ],
            }
        )

    return [
        {
            "type": 17,
            "accent_color": parse_color(record.get("Embed Color", "#FF0000")),
            "components": container_children,
        }
    ]


def build_character_v2_loading_components(record: dict) -> list[dict]:
    name = str(record.get("Name", "")).strip() or "UNNAMED"
    return [
        {
            "type": 17,
            "accent_color": parse_color(record.get("Embed Color", "#FF0000")),
            "components": [
                build_text(
                    "\n".join(
                        [
                            f"# ⠀🗀⠀{name.upper()}",
                            "## Opening Local Character Profile...",
                            "> Pulling the stored V2 profile from the local database.",
                            "",
                            "**Loading:** `Attributes`, `Advancements`, `Ability Rank`, `Skills`, `Combat Values`, `Outlooks`, `Boons`, `Archetypes`, `Known Techniques`, `Technique Level Cap`",
                        ]
                    )
                )
            ],
        }
    ]


class CharacterV2(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._main_sheet_cache: dict[str, tuple[float, list[list[str]]]] = {}
        self._profile_cache: dict[str, tuple[float, dict]] = {}
        self._detail_records: dict[int, dict] = {}
        self._http_session: Optional[aiohttp.ClientSession] = None

    async def get_http_session(self) -> aiohttp.ClientSession:
        session = self._http_session
        if session is None or session.closed:
            timeout = aiohttp.ClientTimeout(total=15)
            self._http_session = aiohttp.ClientSession(timeout=timeout)
        return self._http_session

    def cog_unload(self):
        session = self._http_session
        self._http_session = None
        if session is not None and not session.closed:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(session.close())
            except RuntimeError:
                pass

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if not isinstance(interaction.user, nextcord.Member):
            await interaction.response.send_message("This command can only be used in the server.", ephemeral=True)
            return False
        if not user_is_director(interaction.user):
            await interaction.response.send_message("Only Directors can use /character-v2.", ephemeral=True)
            return False
        return True

    async def send_components_v2_response(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
        ephemeral: bool = False,
    ):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {
            "type": 4,
            "data": {
                "flags": IS_COMPONENTS_V2 | (64 if ephemeral else 0),
                "components": components,
            },
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 response failed: {response.status} {body}")

    async def update_components_v2_message(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
    ):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {
            "type": 7,
            "data": {
                "flags": IS_COMPONENTS_V2,
                "components": components,
            },
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 update failed: {response.status} {body}")

    async def defer_component_interaction(self, interaction: nextcord.Interaction):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {"type": 6}
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Component defer failed: {response.status} {body}")

    async def patch_components_v2_message(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
    ):
        application_id = getattr(interaction, "application_id", None)
        if not application_id:
            raise RuntimeError("Interaction application id was not available for message patch.")
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction.token}/messages/@original"
        payload = {
            "flags": IS_COMPONENTS_V2,
            "components": components,
        }
        session = await self.get_http_session()
        async with session.patch(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 patch failed: {response.status} {body}")

    def get_main_sheet_values(self, sheet_url: str) -> list[list[str]]:
        del sheet_url
        raise ValueError("Linked Google Sheet sync is no longer used by the V2 runtime.")

    def invalidate_profile_cache(self, character_name: str):
        self._profile_cache.pop(str(character_name or "").strip().casefold(), None)

    def cache_profile(self, profile: dict) -> dict:
        character_name = str((profile or {}).get("character_name", "") or "").strip()
        if character_name:
            self._profile_cache[character_name.casefold()] = (time.time(), dict(profile))
        return dict(profile)

    def can_access_panel(self, interaction: nextcord.Interaction, requester_id: int) -> bool:
        return bool(interaction.user.id == int(requester_id or 0) or user_is_director(interaction.user))

    def restore_detail_record(self, message_id: int) -> Optional[dict]:
        stored = self._detail_records.get(message_id)
        if stored:
            return dict(stored)
        panel_state = get_v2_panel_state_record(message_id)
        if not panel_state:
            return None
        character_name = str(panel_state.get("character_name", "")).strip()
        record = get_character_record(character_name)
        if not record:
            return None
        restored = {
            "requester_id": int(panel_state.get("requester_id", 0) or 0),
            "record": dict(record),
            "section": str(panel_state.get("section", "") or ""),
            "section_state": dict(panel_state.get("section_state", {}) or {}),
        }
        self._detail_records[message_id] = dict(restored)
        return restored

    def get_main_sheet_worksheet(self, sheet_url: str):
        del sheet_url
        raise ValueError("Linked Google Sheet sync is no longer used by the V2 runtime.")

    @staticmethod
    def get_sheet_cell(values: list[list[str]], row: int, col: int) -> str:
        try:
            return str(values[row - 1][col - 1]).strip()
        except Exception:
            return ""

    def parse_sheet_attributes(self, values: list[list[str]]) -> list[tuple[str, str]]:
        attribute_cells = [
            ("Body", 7, 31),
            ("Talent", 9, 31),
            ("Spirit", 11, 31),
            ("Mind", 13, 31),
        ]
        parsed: list[tuple[str, str]] = []
        for label, row, value_col in attribute_cells:
            value = self.get_sheet_cell(values, row, value_col) or "?"
            parsed.append((label, value))
        return parsed

    def parse_sheet_ability_skills_profile(self, values: list[list[str]]) -> dict:
        skill_groups = [
            ("Body", [26, 27, 28, 29]),
            ("Talent", [30, 31, 32, 33]),
            ("Spirit", [34, 35, 36, 37]),
            ("Mind", [38, 39, 40, 41]),
        ]
        skills: list[dict] = []
        for attribute, rows in skill_groups:
            for row in rows:
                skill_name = str(self.get_sheet_cell(values, row, 4) or "").strip()
                if not skill_name:
                    continue
                try:
                    rank = int(float(str(self.get_sheet_cell(values, row, 7) or "0").strip() or "0"))
                except Exception:
                    rank = 0
                skills.append(
                    {
                        "attribute": attribute,
                        "name": skill_name,
                        "rank": max(0, min(3, rank)),
                    }
                )
        return {
            "ability_rank": str(self.get_sheet_cell(values, 21, 20) or "").strip(),
            "skills": skills,
        }

    def parse_sheet_boons(self, values: list[list[str]]) -> list[dict]:
        known_lookup = {
            str(entry.get("boon", "")).strip().casefold(): dict(entry)
            for entry in list_boons()
            if str(entry.get("boon", "")).strip()
        }
        boons: list[dict] = []
        seen: set[str] = set()
        for cell in BOON_SLOT_CELLS:
            row = int("".join(ch for ch in cell if ch.isdigit()))
            col_text = "".join(ch for ch in cell if ch.isalpha())
            col = 0
            for ch in col_text:
                col = (col * 26) + (ord(ch.upper()) - 64)
            boon_name = self.get_sheet_cell(values, row, col)
            if not boon_name or boon_name == "..." or boon_name.startswith("="):
                continue
            key = boon_name.casefold()
            if key in seen:
                continue
            seen.add(key)
            entry = dict(known_lookup.get(key, {}))
            boons.append(
                {
                    "name": boon_name,
                    "outlook": str(entry.get("outlook", "")).strip(),
                    "description": str(entry.get("description", "")).strip(),
                    "slot": cell,
                }
            )
        return boons

    def parse_sheet_outlooks(self, values: list[list[str]]) -> list[dict]:
        outlooks: list[dict] = []
        for cell in OUTLOOK_SLOT_CELLS:
            row, col = cell_to_row_col(cell)
            outlook_name = self.get_sheet_cell(values, row, col)
            if not outlook_name:
                continue
            outlooks.append({"name": outlook_name, "slot": cell})
        return outlooks

    def parse_sheet_techniques(self, values: list[list[str]]) -> list[dict]:
        techniques: list[dict] = []
        seen: set[str] = set()

        for slot in TECHNIQUE_SLOT_MAP:
            name_row, name_col = cell_to_row_col(str(slot["name"]))
            technique_name = self.get_sheet_cell(values, name_row, name_col)
            if not technique_name or technique_name == "..." or technique_name.startswith("="):
                continue
            key = technique_name.casefold()
            if key in seen:
                continue
            seen.add(key)
            markers = []
            for marker_cell in slot["markers"]:
                marker_row, marker_col = cell_to_row_col(str(marker_cell))
                markers.append(self.get_sheet_cell(values, marker_row, marker_col))
            level = max(0, min(3, sum(1 for marker in markers if marker in {"✦", "▼"})))
            source = ""
            if any("✦" in marker for marker in markers):
                source = "Spent Levels"
            elif any("▼" in marker for marker in markers):
                source = "Other Source"
            technique_entry = resolve_technique_reference(technique_name)
            techniques.append(
                {
                    "name": technique_name,
                    "level": level,
                    "source": source,
                    "keywords": str(technique_entry.get("keywords", "")).strip(),
                    "archetype": str(technique_entry.get("archetype", "")).strip(),
                    "complexity": str(technique_entry.get("complexity", "")).strip(),
                    "level_1_name": str(technique_entry.get("level_1_name", "")).strip(),
                    "level_1_description": str(technique_entry.get("level_1_description", "")).strip(),
                    "level_2_name": str(technique_entry.get("level_2_name", "")).strip(),
                    "level_2_description": str(technique_entry.get("level_2_description", "")).strip(),
                    "level_3_name": str(technique_entry.get("level_3_name", "")).strip(),
                    "level_3_description": str(technique_entry.get("level_3_description", "")).strip(),
                    "slot": str(slot["name"]),
                    "marker_cells": list(slot["markers"]),
                }
            )
        return techniques

    def parse_sheet_technique_limit(self, sheet_url: str, techniques: list[dict]) -> tuple[int, int]:
        current_levels = sum(max(0, min(3, int(entry.get("level", 0) or 0))) for entry in techniques)
        del sheet_url
        return current_levels, max(current_levels, 5)

    def parse_sheet_advancement_profile(self, sheet_url: str) -> dict:
        profile = {
            "tier": "",
            "advancement_points_spent": 0,
            "advancement_points_available": 0,
            "unlocked_advancement_tiers": ["TIER I"],
        }
        del sheet_url
        return profile

    @staticmethod
    def normalize_name_list(values: list[str], *, limit: Optional[int] = None) -> list[str]:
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

    def build_v2_seed_profile(self, record: dict) -> dict:
        seed = {
            "character_name": str(record.get("Name", "")).strip(),
            "body": "",
            "talent": "",
            "spirit": "",
            "mind": "",
            "ability_rank": "",
            "tier": "",
            "advancement_points_spent": 0,
            "advancement_points_available": 0,
            "unlocked_advancement_tiers": ["TIER I"],
            "skills": [],
            "combat": {},
            "outlooks": [],
            "boons": [],
            "archetypes": [],
            "techniques": [],
            "technique_level_cap": 5,
            "seeded_from_sheet": False,
        }
        return seed

    def parse_sheet_combat_profile(self, values: list[list[str]]) -> dict:
        def clean_number(text: str, fallback: str = "0") -> str:
            match = re.search(r"[+-]?\d+(?:\.\d+)?", str(text or ""))
            if not match:
                return fallback
            raw = match.group(0)
            try:
                number = float(raw)
            except ValueError:
                return raw
            return str(int(number)) if number.is_integer() else raw

        def clean_label(text: str, fallback: str) -> str:
            value = str(text or "").strip()
            if not value or value.startswith("="):
                return fallback
            return value

        def clean_effect_name(text: str) -> str:
            value = re.sub(r"\s+", " ", str(text or "").strip())
            return value

        focus_label = clean_label(self.get_sheet_cell(values, 66, 8), "Focus")
        status_effects: list[dict] = []
        for row in range(72, 90):
            effect_name = clean_effect_name(self.get_sheet_cell(values, row, 46))
            if not effect_name:
                continue
            raw_active = str(self.get_sheet_cell(values, row, 52) or "").strip().upper()
            status_effects.append(
                {
                    "name": effect_name,
                    "active": raw_active in {"TRUE", "YES", "1", "☑", "✅"},
                }
            )

        return {
            "health": {
                "label": "Health",
                "current": clean_number(self.get_sheet_cell(values, 63, 7)),
                "normal": clean_number(self.get_sheet_cell(values, 63, 9)),
                "mode": "max",
            },
            "focus": {
                "label": focus_label,
                "current": clean_number(self.get_sheet_cell(values, 66, 7)),
                "normal": clean_number(self.get_sheet_cell(values, 66, 9)),
                "mode": "starting",
            },
            "speed": {
                "label": "Speed",
                "current": clean_number(self.get_sheet_cell(values, 63, 26)),
                "normal": clean_number(self.get_sheet_cell(values, 63, 26)),
                "mode": "starting",
            },
            "armor": {
                "label": "Armor",
                "current": clean_number(self.get_sheet_cell(values, 63, 17)),
                "normal": clean_number(self.get_sheet_cell(values, 63, 17)),
                "mode": "starting",
            },
            "evasion": {
                "label": "Evasion",
                "current": clean_number(self.get_sheet_cell(values, 65, 17)),
                "normal": clean_number(self.get_sheet_cell(values, 65, 17)),
                "mode": "starting",
            },
            "status_effects": status_effects,
        }

    def sync_v2_profile_from_sheet(self, record: dict) -> dict:
        character_name = str(record.get("Name", "")).strip()
        profile = ensure_v2_profile_record(character_name)
        self.invalidate_profile_cache(character_name)
        return self.cache_profile(profile)

    def ensure_v2_profile(self, record: dict) -> dict:
        character_name = str(record.get("Name", "")).strip()
        cache_key = character_name.casefold()
        cached = self._profile_cache.get(cache_key)
        now = time.time()
        if cached and now - cached[0] < PROFILE_CACHE_TTL:
            return dict(cached[1])
        profile = ensure_v2_profile_record(character_name)
        has_seeded_content = any(
            [
                str(profile.get("body", "")).strip(),
                str(profile.get("talent", "")).strip(),
                str(profile.get("spirit", "")).strip(),
                str(profile.get("mind", "")).strip(),
                str(profile.get("ability_rank", "")).strip(),
                list(profile.get("skills") or []),
                list(profile.get("outlooks") or []),
                list(profile.get("boons") or []),
                list(profile.get("archetypes") or []),
                list(profile.get("techniques") or []),
            ]
        )
        if has_seeded_content or bool(profile.get("seeded_from_sheet")):
            return self.cache_profile(profile)
        return self.cache_profile(profile)

    def get_v2_attributes(self, record: dict) -> list[tuple[str, str]]:
        profile = self.ensure_v2_profile(record)
        return [
            ("Body", str(profile.get("body", "")).strip() or "?"),
            ("Talent", str(profile.get("talent", "")).strip() or "?"),
            ("Spirit", str(profile.get("spirit", "")).strip() or "?"),
            ("Mind", str(profile.get("mind", "")).strip() or "?"),
        ]

    def get_v2_outlooks(self, record: dict) -> list[dict]:
        profile = self.ensure_v2_profile(record)
        return [
            {"name": name}
            for name in self.normalize_name_list(list(profile.get("outlooks") or []), limit=3)
            if str(name).strip()
        ]

    def get_v2_boons(self, record: dict) -> list[dict]:
        profile = self.ensure_v2_profile(record)
        lookup = {
            str(entry.get("boon", "")).strip().casefold(): dict(entry)
            for entry in list_boons()
            if str(entry.get("boon", "")).strip()
        }
        boons = []
        for boon_name in self.normalize_name_list(list(profile.get("boons") or []), limit=8):
            entry = dict(lookup.get(str(boon_name).strip().casefold(), {}))
            boons.append(
                {
                    "name": boon_name,
                    "outlook": str(entry.get("outlook", "")).strip(),
                    "description": str(entry.get("description", "")).strip(),
                }
            )
        return boons

    def get_v2_techniques(self, record: dict) -> list[dict]:
        profile = self.ensure_v2_profile(record)
        techniques: list[dict] = []
        for entry in list(profile.get("techniques") or []):
            raw_name = str((entry or {}).get("name", "")).strip()
            if not raw_name:
                continue
            try:
                level = int((entry or {}).get("level", 1) or 1)
            except Exception:
                level = 1
            technique_entry = resolve_technique_reference(raw_name)
            technique_name = str(technique_entry.get("name", "")).strip() or raw_name
            techniques.append(
                {
                    "name": technique_name,
                    "level": max(1, min(3, level)),
                    "source": "V2 Profile",
                    "keywords": str(technique_entry.get("keywords", "")).strip(),
                    "archetype": str(technique_entry.get("archetype", "")).strip(),
                    "complexity": str(technique_entry.get("complexity", "")).strip(),
                    "level_1_name": str(technique_entry.get("level_1_name", "")).strip(),
                    "level_1_description": str(technique_entry.get("level_1_description", "")).strip(),
                    "level_2_name": str(technique_entry.get("level_2_name", "")).strip(),
                    "level_2_description": str(technique_entry.get("level_2_description", "")).strip(),
                    "level_3_name": str(technique_entry.get("level_3_name", "")).strip(),
                    "level_3_description": str(technique_entry.get("level_3_description", "")).strip(),
                }
            )
        return techniques

    def get_v2_archetypes(self, record: dict) -> list[str]:
        profile = self.ensure_v2_profile(record)
        archetypes = self.normalize_name_list(list(profile.get("archetypes") or []), limit=3)
        if archetypes:
            return archetypes
        return self.current_archetypes_from_techniques(self.get_v2_techniques(record))

    def get_v2_technique_limit(self, record: dict, techniques: list[dict]) -> tuple[int, int]:
        profile = self.ensure_v2_profile(record)
        current_levels = sum(max(0, min(3, int(entry.get("level", 0) or 0))) for entry in techniques)
        try:
            stored_cap = int(profile.get("technique_level_cap", 5) or 5)
        except Exception:
            stored_cap = 5
        return current_levels, max(current_levels, stored_cap, 1)

    def build_combat_stats_block(self, record: dict) -> str:
        profile = self.ensure_v2_profile(record)
        combat = dict(profile.get("combat") or {})
        archetypes = self.get_v2_archetypes(record)

        def render_value(entry: dict) -> str:
            current = str((entry or {}).get("current", "")).strip() or "?"
            normal = str((entry or {}).get("normal", "")).strip() or "?"
            mode = str((entry or {}).get("mode", "starting")).strip().lower()
            if current.casefold() in {"current", "max", "maximum", "starting", "normal", "?"}:
                current = "0"
            if mode == "max":
                if normal.casefold() in {"current", "max", "maximum", "?"}:
                    normal = current
                return f"{current}/{normal}"
            if normal.casefold() in {"current", "max", "maximum", "starting", "normal", "?"}:
                normal = current
            return f"{current} ({normal})"

        health = dict(combat.get("health") or {})
        focus = dict(combat.get("focus") or {})
        speed = dict(combat.get("speed") or {})
        armor = dict(combat.get("armor") or {})
        evasion = dict(combat.get("evasion") or {})

        def label(entry: dict, fallback: str) -> str:
            return str((entry or {}).get("label", fallback) or fallback).strip().upper()

        lines = [
            "```ansi",
            f"\u001b[1;31m{combat_stat_emoji('health')} {label(health, 'Health')} {render_value(health)}\u001b[0m  \u001b[1;32m{combat_stat_emoji('focus')} {label(focus, 'Focus')} {render_value(focus)}\u001b[0m",
            f"\u001b[1;33m{combat_stat_emoji('speed')} {label(speed, 'Speed')} {render_value(speed)}\u001b[0m",
            f"\u001b[1;37m{combat_stat_emoji('armor')} {label(armor, 'Armor')} {render_value(armor)}\u001b[0m  \u001b[1;35m{combat_stat_emoji('evasion')} {label(evasion, 'Evasion')} {render_value(evasion)}\u001b[0m",
            "```",
        ]
        return "\n".join(lines)

    def build_status_effects_state(self, record: dict) -> list[dict]:
        profile = self.ensure_v2_profile(record)
        combat = dict(profile.get("combat") or {})
        entries = list(combat.get("status_effects") or [])
        cleaned: list[dict] = []
        for entry in entries:
            name = re.sub(r"\s+", " ", str((entry or {}).get("name", "")).strip())
            if not name:
                continue
            cleaned.append({"name": name, "active": bool((entry or {}).get("active"))})
        return cleaned

    def set_v2_status_effects(self, record: dict, status_effects: list[dict]):
        character_name = str(record.get("Name", "")).strip()
        profile = self.ensure_v2_profile(record)
        combat = dict(profile.get("combat") or {})
        combat["status_effects"] = [
            {
                "name": re.sub(r"\s+", " ", str((entry or {}).get("name", "")).strip()),
                "active": bool((entry or {}).get("active")),
            }
            for entry in status_effects
            if re.sub(r"\s+", " ", str((entry or {}).get("name", "")).strip())
        ]
        update_v2_profile_record(character_name, combat=combat)
        self.invalidate_profile_cache(character_name)

    def list_all_techniques(self) -> list[dict]:
        return sorted(
            [dict(entry) for entry in list_techniques() if str(entry.get("name", "")).strip()],
            key=lambda entry: str(entry.get("name", "")).casefold(),
        )

    def set_technique_on_sheet(self, record: dict, technique_name: str, level: int):
        character_name = str(record.get("Name", "")).strip()
        current = self.get_v2_techniques(record)
        current_names = {
            str(entry.get("name", "")).strip().casefold()
            for entry in current
            if str(entry.get("name", "")).strip()
        }
        target_level = max(1, min(3, int(level or 1)))
        if technique_name.strip().casefold() not in current_names and len(current) >= len(TECHNIQUE_SLOT_MAP):
            raise ValueError("No open technique slot was found on the character sheet.")
        upsert_v2_technique_record(character_name, technique_name, target_level)
        self.invalidate_profile_cache(character_name)
        return

    def remove_technique_from_sheet(self, record: dict, technique_name: str):
        character_name = str(record.get("Name", "")).strip()
        current = self.get_v2_techniques(record)
        if technique_name.strip().casefold() not in {
            str(entry.get("name", "")).strip().casefold()
            for entry in current
            if str(entry.get("name", "")).strip()
        }:
            raise ValueError("That technique is not currently assigned.")
        remove_v2_technique_record(character_name, technique_name)
        self.invalidate_profile_cache(character_name)
        return

    def current_archetypes_from_techniques(self, techniques: list[dict]) -> list[str]:
        result = []
        seen = set()
        for technique in techniques:
            archetype = str(technique.get("archetype", "")).strip()
            if not archetype:
                continue
            key = archetype.casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(archetype)
        result.sort(key=lambda name: ARCHETYPE_ORDER.index(name) if name in ARCHETYPE_ORDER else 99)
        return result[:3]

    def build_inline_boons_section(self, record: dict) -> str:
        outlooks = self.get_v2_outlooks(record)
        boons = self.get_v2_boons(record)
        grouped: dict[str, list[dict]] = {}
        for boon in boons:
            grouped.setdefault(str(boon.get("outlook", "")).strip() or "Unknown", []).append(boon)
        parts: list[str] = []
        if not outlooks:
            return "*No outlooks are currently assigned.*"
        for outlook in outlooks:
            outlook_name = str(outlook.get("name", "")).strip()
            entries = grouped.get(outlook_name, [])
            if not entries:
                continue
            parts.append(f"### {outlook_name.upper()}")
            for boon in entries:
                line = f"> - **{str(boon.get('name', '')).upper()}** -"
                if boon.get("description"):
                    line += f" {str(boon.get('description', '')).strip()}"
                parts.append(line)
            parts.append("")
        result = "\n".join(parts).strip()
        return result or "*No boons assigned.*"

    def build_inline_boons_management_section(
        self,
        record: dict,
        mode: str,
        section_state: Optional[dict] = None,
    ) -> tuple[str, dict]:
        outlooks = self.get_v2_outlooks(record)
        boons = self.get_v2_boons(record)
        saved_outlooks = self.normalize_name_list(
            [str(entry.get("name", "")).strip() for entry in outlooks],
            limit=3,
        )
        saved_boons = self.normalize_name_list(
            [str(entry.get("name", "")).strip() for entry in boons],
            limit=8,
        )
        state: dict = {"mode": mode}
        status_message = str((section_state or {}).get("status_message", "") or "").strip()

        if mode == "manage_outlooks":
            known_outlooks = self.all_outlook_names()
            outlook_lookup = {name.casefold(): name for name in known_outlooks}
            selected_outlooks = self.normalize_name_list(
                [
                    outlook_lookup.get(str(name).strip().casefold(), str(name).strip())
                    for name in ((section_state or {}).get("selected_outlooks") or saved_outlooks)
                ],
                limit=3,
            )
            options = [
                {
                    "label": name[:100],
                    "value": name,
                    "default": name in selected_outlooks,
                    "emoji": {"name": outlook_emoji(name)},
                }
                for name in known_outlooks
            ]
            selection_disabled = not bool(options)
            if selection_disabled:
                options = [{"label": "No outlooks available", "value": "__none__"}]
            state["outlook_options"] = options
            state["selected_outlooks"] = selected_outlooks
            state["selection_disabled"] = selection_disabled
            body_parts = []
            if status_message:
                body_parts.append(f"> {status_message}")
            body_parts.append(f"**Outlooks:** `{', '.join(selected_outlooks) or 'None'}`")
            return "\n".join(body_parts).strip(), state

        grouped = self.boon_lookup_by_outlook()
        available_options: list[dict] = []
        boon_lookup: dict[str, str] = {}
        for outlook_name in saved_outlooks:
            for entry in grouped.get(outlook_name, []):
                boon_name = str(entry.get("boon", "")).strip()
                description = str(entry.get("description", "")).strip()
                if not boon_name:
                    continue
                boon_lookup[boon_name.casefold()] = boon_name
                available_options.append(
                    {
                        "label": boon_name[:100],
                        "value": boon_name,
                        "description": description[:100] if description else outlook_name[:100],
                        "emoji": {"name": outlook_emoji(outlook_name)},
                    }
                )
        selected_boons = self.normalize_name_list(
            [
                boon_lookup[str(name).strip().casefold()]
                for name in ((section_state or {}).get("selected_boons") or saved_boons)
                if str(name).strip().casefold() in boon_lookup
            ],
            limit=8,
        )
        options = [
            {
                **option,
                "default": option["value"] in selected_boons,
            }
            for option in available_options
        ]
        selection_disabled = not bool(options)
        if selection_disabled:
            options = [{"label": "No boons available", "value": "__none__"}]
        selected_lines = []
        for outlook_name in saved_outlooks:
            for entry in grouped.get(outlook_name, []):
                boon_name = str(entry.get("boon", "")).strip()
                description = str(entry.get("description", "")).strip()
                if boon_name in selected_boons:
                    selected_lines.append(f"> - **{boon_name.upper()}** {description}".strip())
        state["boon_options"] = options
        state["selected_boons"] = selected_boons
        state["selection_disabled"] = selection_disabled
        body_parts = []
        if status_message:
            body_parts.append(f"> {status_message}")
        body_parts.append(f"**Outlooks:** `{', '.join(saved_outlooks) or 'None'}`")
        body_parts.append(f"**Boons Selected:** `{len(selected_boons)}/8`")
        if not saved_outlooks:
            body_parts.append("> Choose outlooks first before assigning boons.")
        elif selection_disabled:
            body_parts.append("> No valid boons are available for the current outlooks.")
        if selected_lines:
            body_parts.append("")
            body_parts.append("**Pending Selection**")
            body_parts.extend(selected_lines)
        return "\n".join(body_parts).strip(), state

    def build_inline_bonds_section(self, record: dict) -> str:
        name = str(record.get("Name", "")).strip()
        bonds = list_bonds(name, include_zero=True)
        if not bonds:
            return "> - No bonds recorded."
        all_records = {}
        for entry in list_character_records():
            entry_name = str(entry.get("Name", "")).strip()
            if entry_name:
                all_records[entry_name.lower()] = dict(entry)
        lines = []
        for bond in bonds:
            target_name = str(bond.get("target_name", "")).strip()
            target_record = all_records.get(target_name.lower()) or {"Name": target_name, "Character Thread": ""}
            icons = format_tag_icons(list(bond.get("tags", [])))
            icon_suffix = f" {icons}" if icons else ""
            lines.append(f"> - {character_link(target_record)}{icon_suffix} - `{format_bond_rank(int(bond.get('bond_value', 0)))}`")
        return "\n".join(lines)

    def build_inline_advancements_section(self, record: dict) -> str:
        profile = self.ensure_v2_profile(record)
        tier = str(profile.get("tier", "")).strip() or str(record.get("Tier", "")).strip() or "?"
        spent = max(0, int(profile.get("advancement_points_spent", 0) or 0))
        available = max(0, int(profile.get("advancement_points_available", 0) or 0))
        unlocked = list(profile.get("unlocked_advancement_tiers") or ["TIER I"])
        next_tier = "TIER II" if available < 8 else ("TIER III" if available < 15 else "MAX")
        points_needed = max(0, (8 - available) if available < 8 else (15 - available) if available < 15 else 0)
        lines = [
            f"**Tier:** `{tier}`",
            f"**Advancement Points Spent:** `{spent}`",
            f"**Advancement Points Available:** `{available}`",
            f"**Unlocked Advancement Tiers:** `{', '.join(unlocked)}`",
        ]
        if next_tier != "MAX":
            lines.append(f"**Next Gate:** `{next_tier}`")
            lines.append(f"**Points To Next Gate:** `{points_needed}`")
        else:
            lines.append("**Next Gate:** `MAX`")
        lines.append("> V2 is now reading the advancement gate state from the sheet. Inline advancement editing comes next.")
        return "\n".join(lines)

    def build_inline_ability_skills_section(self, record: dict) -> str:
        profile = self.ensure_v2_profile(record)
        attribute_values = {
            str(label).strip().lower(): str(value).strip() or "?"
            for label, value in self.get_v2_attributes(record)
        }

        def stars_for_rank(raw_value: object) -> str:
            try:
                rank = max(0, min(3, int(float(str(raw_value or "0").strip() or "0"))))
            except Exception:
                rank = 0
            return ("✪" * rank) if rank > 0 else "-"

        skill_lookup: dict[str, list[dict]] = {"body": [], "talent": [], "spirit": [], "mind": []}
        for entry in list(profile.get("skills") or []):
            attribute_key = str((entry or {}).get("attribute", "")).strip().lower()
            if attribute_key in skill_lookup:
                skill_lookup[attribute_key].append(dict(entry))

        ability_rank = str(profile.get("ability_rank", "") or "").strip()
        skill_groups = [
            ("Body", "\u001b[1;31m"),
            ("Talent", "\u001b[1;33m"),
            ("Spirit", "\u001b[1;32m"),
            ("Mind", "\u001b[1;34m"),
        ]
        skill_blocks: list[str] = []
        for group_name, color in skill_groups:
            code_lines = ["```ansi"]
            group_value = attribute_values.get(group_name.lower(), "?")
            code_lines.append(f"{color}{group_name.upper()} [{group_value}]\u001b[0m")
            entries = []
            for skill in skill_lookup.get(group_name.lower(), []):
                skill_name = str((skill or {}).get("name", "")).strip()
                if not skill_name:
                    continue
                rank_text = stars_for_rank((skill or {}).get("rank", 0))
                full_name = skill_name.upper()
                entries.append(f"{full_name:<8} {rank_text}")
            for index in range(0, len(entries), 2):
                left = entries[index]
                right = entries[index + 1] if index + 1 < len(entries) else ""
                line = f"{left:<13} {right}".rstrip()
                code_lines.append(f"{color}{line}\u001b[0m")
            code_lines.append("```")
            skill_blocks.append("\n".join(code_lines))

        lines = []
        if ability_rank:
            lines.append(f"**Ability Rank:** `{ability_rank}`")
        lines.append("> Ability details placeholder.")
        lines.extend(skill_blocks)
        return "\n".join(lines).strip()

    def all_character_record_map(self) -> dict[str, dict]:
        return {
            str(entry.get("Name", "")).strip().lower(): dict(entry)
            for entry in list_character_records()
            if str(entry.get("Name", "")).strip()
        }

    def available_bond_targets(self, record: dict, *, existing_only: bool = False) -> list[str]:
        source_name = str(record.get("Name", "")).strip()
        owner_id = str(record.get("Owner", "")).strip()
        existing = {
            str(entry.get("target_name", "")).strip().lower()
            for entry in list_bonds(source_name, include_zero=True)
            if str(entry.get("target_name", "")).strip()
        }
        all_names = []
        for entry in list_character_records():
            target_name = str(entry.get("Name", "")).strip()
            if not target_name or target_name.lower() == source_name.lower():
                continue
            if str(entry.get("Owner", "")).strip() == owner_id:
                continue
            if existing_only and target_name.lower() not in existing:
                continue
            if not existing_only and target_name.lower() in existing:
                continue
            all_names.append(target_name)
        return sorted(all_names, key=str.lower)

    def build_inline_bonds_management_section(
        self,
        record: dict,
        mode: str,
        section_state: Optional[dict] = None,
    ) -> tuple[str, dict]:
        source_name = str(record.get("Name", "")).strip()
        state: dict = {"mode": mode}
        status_message = str((section_state or {}).get("status_message", "") or "").strip()
        selected_target = str((section_state or {}).get("selected_target_name", "") or "").strip()
        selected_basic_tag = str((section_state or {}).get("selected_basic_tag", "") or "").strip()
        existing_bonds = list_bonds(source_name, include_zero=True)
        existing_names = [
            str(entry.get("target_name", "")).strip()
            for entry in existing_bonds
            if str(entry.get("target_name", "")).strip()
        ]
        addable_names = self.available_bond_targets(record, existing_only=False)
        record_map = self.all_character_record_map()

        if mode == "add_bond":
            valid_targets = {name.lower(): name for name in addable_names}
            selected_target = valid_targets.get(selected_target.lower(), "") if selected_target else ""
            state["target_options"] = [{"label": name[:100], "value": name} for name in addable_names] or [{"label": "No valid characters", "value": "__none__"}]
            state["tag_options"] = [{"label": tag[:100], "value": tag, "default": tag == selected_basic_tag} for tag in BASIC_BOND_TAGS]
            state["selected_target_name"] = selected_target
            state["selected_basic_tag"] = selected_basic_tag if selected_basic_tag in BASIC_BOND_TAGS else ""
            state["target_disabled"] = not bool(addable_names)
            body_parts = []
            if status_message:
                body_parts.append(f"> {status_message}")
            body_parts.extend(
                [
                    f"**Selected Character:** {selected_target or 'None'}",
                    f"**Basic Tag:** {selected_basic_tag or 'None'}",
                    "> Choose a new bond target and basic tag, then press Save Bond.",
                ]
            )
            return "\n".join(body_parts).strip(), state

        selected_lookup = {name.lower(): name for name in existing_names}
        selected_target = selected_lookup.get(selected_target.lower(), "") if selected_target else ""
        selected_bond = get_bond_record(source_name, selected_target) if selected_target else None

        if mode == "manage_bond":
            state["target_options"] = [{"label": name[:100], "value": name, "default": name == selected_target} for name in existing_names] or [{"label": "No bonds recorded", "value": "__none__"}]
            state["selected_target_name"] = selected_target
            state["target_disabled"] = not bool(existing_names)
            lines = []
            if status_message:
                lines.append(f"> {status_message}")
            lines.append(f"**Selected Bond:** {selected_target or 'None'}")
            if selected_bond is not None:
                tags = format_tag_list(list(selected_bond.get("tags", []))) or "No tags"
                lines.append(f"**Rank:** `{format_bond_rank(int(selected_bond.get('bond_value', 0)))}`")
                lines.append(f"**Tags:** {tags}")
                target_record = record_map.get(selected_target.lower()) or {"Name": selected_target, "Character Thread": ""}
                lines.append(f"> Managing {character_link(target_record)} inline.")
            else:
                lines.append("> Choose one of the current bonds, then use Rank Up or Rank Down.")
            return "\n".join(lines).strip(), state

        state["target_options"] = [{"label": name[:100], "value": name, "default": name == selected_target} for name in existing_names] or [{"label": "No bonds recorded", "value": "__none__"}]
        state["selected_target_name"] = selected_target
        state["target_disabled"] = not bool(existing_names)
        lines = []
        if status_message:
            lines.append(f"> {status_message}")
        lines.append(f"**Selected Bond:** {selected_target or 'None'}")
        lines.append("> Choose an existing bond, then press Delete Bond.")
        return "\n".join(lines).strip(), state

    def build_inline_techniques_section(
        self,
        record: dict,
        section_state: Optional[dict] = None,
    ) -> tuple[str, dict]:
        techniques = self.get_v2_techniques(record)
        archetypes = self.get_v2_archetypes(record)
        current_levels, _max_levels = self.get_v2_technique_limit(record, techniques)
        combat_block = self.build_combat_stats_block(record)
        status_effects = self.build_status_effects_state(record)
        show_manage_menu = bool((section_state or {}).get("show_manage_menu"))
        if not techniques:
            page_size = 6
            total_pages = max(1, (len(status_effects) + page_size - 1) // page_size)
            current_page = max(0, min(total_pages - 1, int((section_state or {}).get("status_effects_page", 0) or 0)))
            return combat_block, {
                "technique_buttons": [],
                "expanded_technique_name": "",
                "expanded_detail_text": "",
                "status_effects": status_effects,
                "status_effects_page": current_page,
                "status_effects_total_pages": total_pages,
                "show_manage_menu": show_manage_menu,
                "known_levels_text": "0 levels known",
                "archetypes_text": " ".join(f"`{name}`" for name in archetypes),
                "archetype_buttons": [
                    {"label": f"{archetype_emoji(name)} {name}"[:80]}
                    for name in archetypes
                ],
            }
        expanded_name = str((section_state or {}).get("expanded_technique_name", "") or "").strip()
        technique_names = {
            str(entry.get("name", "")).strip().casefold()
            for entry in techniques
            if str(entry.get("name", "")).strip()
        }
        if expanded_name and expanded_name.casefold() not in technique_names:
            expanded_name = ""
        page_size = 6
        total_pages = max(1, (len(status_effects) + page_size - 1) // page_size)
        current_page = max(0, min(total_pages - 1, int((section_state or {}).get("status_effects_page", 0) or 0)))
        state = {
            "expanded_technique_name": expanded_name,
            "expanded_detail_text": "",
            "status_effects": status_effects,
            "status_effects_page": current_page,
            "status_effects_total_pages": total_pages,
            "show_manage_menu": show_manage_menu,
            "known_levels_text": f"{current_levels} levels known",
            "archetypes_text": " ".join(f"`{name}`" for name in archetypes),
            "archetype_buttons": [
                {"label": f"{archetype_emoji(name)} {name}"[:80]}
                for name in archetypes
            ],
            "technique_buttons": [],
        }
        for technique in techniques:
            canonical = resolve_technique_reference(str(technique.get("name", "")).strip())
            technique_name = str(canonical.get("name", "")).strip() or str(technique.get("name", "")).strip()
            if not technique_name:
                continue
            technique_archetype = str(canonical.get("archetype", "")).strip() or str(technique.get("archetype", "")).strip()
            state["technique_buttons"].append(
                {
                    "name": technique_name,
                    "label": f"{archetype_emoji(technique_archetype)} {technique_name} {technique_rank(int(technique.get('level', 1) or 1))}"[:80],
                    "active": technique_name.casefold() == expanded_name.casefold() if expanded_name else False,
                }
            )
        if not expanded_name:
            return combat_block, state
        expanded = next(
            (
                technique
                for technique in techniques
                if str(technique.get("name", "")).strip().casefold() == expanded_name.casefold()
            ),
            None,
        )
        if expanded is None:
            return combat_block, state
        if not any(
            str(expanded.get(field, "")).strip()
            for field in (
                "archetype",
                "level_1_name",
                "level_1_description",
                "level_2_name",
                "level_2_description",
                "level_3_name",
                "level_3_description",
            )
        ):
            reference = resolve_technique_reference(str(expanded.get("name", "")).strip())
            if reference:
                expanded = {
                    **expanded,
                    "name": str(reference.get("name", "")).strip() or str(expanded.get("name", "")).strip(),
                    "archetype": str(reference.get("archetype", "")).strip(),
                    "keywords": str(reference.get("keywords", "")).strip(),
                    "complexity": str(reference.get("complexity", "")).strip(),
                    "level_1_name": str(reference.get("level_1_name", "")).strip(),
                    "level_1_description": str(reference.get("level_1_description", "")).strip(),
                    "level_2_name": str(reference.get("level_2_name", "")).strip(),
                    "level_2_description": str(reference.get("level_2_description", "")).strip(),
                    "level_3_name": str(reference.get("level_3_name", "")).strip(),
                    "level_3_description": str(reference.get("level_3_description", "")).strip(),
                }
        detail = self._format_inline_technique_levels(expanded)
        if not detail:
            detail = "*No technique details are available for that level.*"
        state["expanded_detail_text"] = detail
        return combat_block, state

    def build_available_technique_candidates(self, record: dict, selected_archetypes: list[str]) -> list[dict]:
        current_techniques = self.get_v2_techniques(record)
        current_names = {str(entry.get("name", "")).strip().casefold() for entry in current_techniques}
        allowed_archetypes = {name.casefold() for name in selected_archetypes}
        candidates = []
        for entry in self.list_all_techniques():
            name = str(entry.get("name", "")).strip()
            archetype = str(entry.get("archetype", "")).strip()
            if not name or name.casefold() in current_names:
                continue
            if allowed_archetypes and archetype.casefold() not in allowed_archetypes:
                continue
            candidates.append(dict(entry))
        return candidates

    def build_technique_candidate_filters(self, candidates: list[dict], selected_archetypes: list[str]) -> tuple[list[dict], dict[str, list[dict]], dict[str, str]]:
        grouped: dict[str, list[dict]] = {}
        for entry in candidates:
            archetype = str(entry.get("archetype", "")).strip() or "Other"
            grouped.setdefault(archetype, []).append(dict(entry))
        ordered_archetypes = [name for name in selected_archetypes if name in grouped]
        ordered_archetypes.extend(
            name for name in ARCHETYPE_ORDER
            if name in grouped and name not in ordered_archetypes
        )
        ordered_archetypes.extend(
            name for name in grouped
            if name not in ordered_archetypes
        )
        filter_options: list[dict] = []
        filter_map: dict[str, list[dict]] = {}
        filter_labels: dict[str, str] = {}
        for archetype in ordered_archetypes:
            entries = list(grouped.get(archetype) or [])
            for index, start in enumerate(range(0, len(entries), 25), start=1):
                chunk = entries[start:start + 25]
                end = start + len(chunk)
                value = f"{archetype.casefold()}::{index}"
                label = archetype if len(entries) <= 25 else f"{archetype} {start + 1}-{end}"
                filter_options.append(
                    {
                        "label": label[:100],
                        "value": value,
                        "emoji": {"name": archetype_emoji(archetype)},
                    }
                )
                filter_map[value] = chunk
                filter_labels[value] = label
        return filter_options, filter_map, filter_labels

    def _format_inline_technique_levels(self, technique: dict) -> str:
        parts = []
        for level in range(1, max(1, min(3, int(technique.get("level", 1) or 1))) + 1):
            level_name = str(technique.get(f"level_{level}_name", "")).strip()
            level_description = str(technique.get(f"level_{level}_description", "")).strip()
            if not level_name and not level_description:
                continue
            header = f"**{roman_level(level)}. {level_name or 'Unnamed Level'}**"
            if level_description:
                description_lines = [line.rstrip() for line in str(level_description).splitlines()]
                if description_lines:
                    first_line = description_lines[0].strip()
                    parts.append(f"> {header} - {first_line}" if first_line else f"> {header}")
                    for extra_line in description_lines[1:]:
                        stripped = extra_line.strip()
                        parts.append(f"> {stripped}" if stripped else "> ")
                else:
                    parts.append(f"> {header}")
            else:
                parts.append(f"> {header}")
            parts.append("> ")
        if parts and parts[-1] == "> ":
            parts.pop()
        if not parts:
            return ""
        return "\n".join(parts)

    def build_inline_techniques_management_section(
        self,
        record: dict,
        mode: str,
        section_state: Optional[dict] = None,
    ) -> tuple[str, dict]:
        state: dict = {"mode": mode, "show_manage_menu": False}
        status_message = str((section_state or {}).get("status_message", "") or "").strip()
        current_techniques = self.get_v2_techniques(record)
        selected_archetypes = self.get_v2_archetypes(record)
        selected_candidate_name = str((section_state or {}).get("selected_candidate_name", "") or "").strip()
        selected_existing_name = str((section_state or {}).get("selected_existing_name", "") or "").strip()
        selected_level = str((section_state or {}).get("selected_level", "") or "").strip()
        current_levels, max_levels = self.get_v2_technique_limit(record, current_techniques)

        if mode == "manage_archetypes":
            pending_archetypes = self.normalize_name_list(list((section_state or {}).get("pending_archetypes") or selected_archetypes), limit=3)
            state["archetype_options"] = [
                {
                    "label": name,
                    "value": name,
                    "emoji": {"name": archetype_emoji(name)},
                    "default": name in pending_archetypes,
                }
                for name in ARCHETYPE_ORDER
            ]
            state["pending_archetypes"] = pending_archetypes
            lines = []
            if status_message:
                lines.append(f"> {status_message}")
            lines.extend(
                [
                    f"**Saved Archetypes:** {', '.join(selected_archetypes) or 'None'}",
                    f"**Pending Archetypes:** {', '.join(pending_archetypes) or 'None'}",
                    "> Choose up to 3 archetypes, then press Save Archetypes.",
                ]
            )
            return "\n".join(lines).strip(), state

        if mode in {"modify_technique", "remove_technique"}:
            existing_names = [str(entry.get("name", "")).strip() for entry in current_techniques if str(entry.get("name", "")).strip()]
            selected_lookup = {name.lower(): name for name in existing_names}
            selected_existing_name = selected_lookup.get(selected_existing_name.lower(), "") if selected_existing_name else ""
            state["existing_options"] = [
                {
                    "label": name[:100],
                    "value": name,
                    "default": name == selected_existing_name,
                }
                for name in existing_names
            ] or [{"label": "No techniques assigned", "value": "__none__"}]
            state["selected_existing_name"] = selected_existing_name
            state["selection_disabled"] = not bool(existing_names)
            if mode == "modify_technique":
                level_value = selected_level or (str(next((int(entry.get("level", 1) or 1) for entry in current_techniques if str(entry.get("name", "")).strip().lower() == selected_existing_name.lower()), 1)))
                state["selected_level"] = level_value
                state["level_options"] = [
                    {"label": "Level I", "value": "1", "default": level_value == "1"},
                    {"label": "Level II", "value": "2", "default": level_value == "2"},
                    {"label": "Level III", "value": "3", "default": level_value == "3"},
                ]
                lines = []
                if status_message:
                    lines.append(f"> {status_message}")
                previous_level = next((max(0, min(3, int(entry.get("level", 1) or 1))) for entry in current_techniques if str(entry.get("name", "")).strip().lower() == selected_existing_name.lower()), 0)
                projected_levels = max(0, current_levels - previous_level + max(1, min(3, int(level_value or "1"))))
                lines.extend(
                    [
                        f"**Technique Levels:** `{projected_levels}/{max_levels}`",
                    ]
                )
                return "\n".join(lines).strip(), state
            lines = []
            if status_message:
                lines.append(f"> {status_message}")
            previous_level = next((max(0, min(3, int(entry.get("level", 1) or 1))) for entry in current_techniques if str(entry.get("name", "")).strip().lower() == selected_existing_name.lower()), 0)
            projected_levels = max(0, current_levels - previous_level)
            lines.extend(
                [
                    f"**Technique Levels:** `{projected_levels}/{max_levels}`",
                ]
            )
            return "\n".join(lines).strip(), state

        all_candidates = self.build_available_technique_candidates(record, selected_archetypes)
        candidate_lookup_all = {str(entry.get("name", "")).strip().lower(): str(entry.get("name", "")).strip() for entry in all_candidates}
        selected_candidate_name = candidate_lookup_all.get(selected_candidate_name.lower(), "") if selected_candidate_name else ""
        level_value = selected_level
        filter_options, filter_map, filter_labels = self.build_technique_candidate_filters(all_candidates, selected_archetypes)
        selected_candidate_filter = str((section_state or {}).get("selected_candidate_filter", "") or "").strip()
        if len(filter_options) == 1 and not selected_candidate_filter:
            selected_candidate_filter = str(filter_options[0].get("value", "")).strip()
        valid_filter_values = {str(option.get("value", "")).strip() for option in filter_options}
        if selected_candidate_filter not in valid_filter_values:
            selected_candidate_filter = ""
        candidates = list(filter_map.get(selected_candidate_filter, [])) if selected_candidate_filter else []
        selected_candidate_lookup = {
            str(entry.get("name", "")).strip().lower(): str(entry.get("name", "")).strip()
            for entry in candidates
        }
        selected_candidate_name = selected_candidate_lookup.get(selected_candidate_name.lower(), "") if selected_candidate_name else ""
        state["filter_options"] = [
            {
                **option,
                "default": str(option.get("value", "")).strip() == selected_candidate_filter,
            }
            for option in filter_options
        ] or [{"label": "No technique groups available", "value": "__none__"}]
        state["selected_candidate_filter"] = selected_candidate_filter
        state["candidate_options"] = [
            {
                "label": str(entry.get("name", ""))[:100],
                "value": str(entry.get("name", "")),
                "description": str(entry.get("archetype", ""))[:100] or None,
                "default": str(entry.get("name", "")) == selected_candidate_name,
            }
            for entry in candidates
        ] or [{"label": "No matching techniques", "value": "__none__"}]
        state["selected_candidate_name"] = selected_candidate_name
        state["selected_level"] = level_value
        state["selection_disabled"] = not bool(candidates)
        state["candidate_total_matches"] = len(all_candidates)
        state["level_options"] = [
            {"label": "Level I", "value": "1", "default": level_value == "1"},
            {"label": "Level II", "value": "2", "default": level_value == "2"},
            {"label": "Level III", "value": "3", "default": level_value == "3"},
        ]
        projected_levels = current_levels + (max(1, min(3, int(level_value or "1"))) if selected_candidate_name and level_value else 0)
        lines = []
        if status_message:
            lines.append(f"> {status_message}")
        lines.extend(
            [
                f"**Allowed Archetypes:** {', '.join(selected_archetypes) or 'All'}",
                f"**Technique Group:** `{filter_labels.get(selected_candidate_filter, 'Choose a group')}`",
                f"**Technique Levels:** `{projected_levels}/{max_levels}`",
            ]
        )
        if len(filter_options) > 1:
            lines.append(f"**Technique Groups:** `{len(filter_options)}`  **Technique Matches:** `{len(all_candidates)}`")
        return "\n".join(lines).strip(), state

    def build_boons_embed(self, record: dict, outlooks: list[dict], boons: list[dict]) -> nextcord.Embed:
        name = str(record.get("Name", "")).strip() or "Unnamed"
        description_parts: list[str] = []
        grouped: dict[str, list[dict]] = {}
        for boon in boons:
            grouped.setdefault(str(boon.get("outlook", "")).strip() or "Unknown", []).append(boon)

        if outlooks:
            for outlook in outlooks:
                outlook_name = str(outlook.get("name", "")).strip()
                entries = grouped.get(outlook_name, [])
                if not entries:
                    continue
                description_parts.append(f"**{outlook_name.upper()}**")
                for boon in entries:
                    line = f"> - **{str(boon.get('name', '')).upper()}**"
                    if boon.get("description"):
                        line += f" {str(boon.get('description', '')).strip()}"
                    description_parts.append(line)
                description_parts.append("")
        else:
            description_parts.append("*No outlooks are currently assigned.*")
        embed = nextcord.Embed(
            title=f"KNOWN BOONS // {name.upper()}",
            description="\n".join(description_parts).strip(),
            color=parse_color(record.get("Embed Color", "#FF0000")),
        )
        image = str(record.get("Image", "")).strip()
        if image:
            embed.set_thumbnail(url=image)
        return embed

    def build_bonds_embed(self, record: dict) -> nextcord.Embed:
        name = str(record.get("Name", "")).strip() or "Unnamed"
        lines = []
        bonds = list_bonds(name, include_zero=True)
        if not bonds:
            lines.append("> - No bonds recorded.")
        else:
            all_records = {}
            from character_storage import list_character_records
            for entry in list_character_records():
                entry_name = str(entry.get("Name", "")).strip()
                if entry_name:
                    all_records[entry_name.lower()] = dict(entry)
            for bond in bonds:
                target_name = str(bond.get("target_name", "")).strip()
                target_record = all_records.get(target_name.lower()) or {"Name": target_name, "Character Thread": ""}
                icons = format_tag_icons(list(bond.get("tags", [])))
                icon_suffix = f" {icons}" if icons else ""
                lines.append(f"> - {character_link(target_record)}{icon_suffix} - `{format_bond_rank(int(bond.get('bond_value', 0)))}`")
        embed = nextcord.Embed(
            title=f"BONDS // {name.upper()}",
            description="\n".join(lines),
            color=parse_color(record.get("Embed Color", "#FF0000")),
        )
        image = str(record.get("Image", "")).strip()
        if image:
            embed.set_thumbnail(url=image)
        return embed

    def all_outlook_names(self) -> list[str]:
        names = sorted(
            {
                str(entry.get("outlook", "")).strip()
                for entry in list_boons()
                if str(entry.get("outlook", "")).strip()
            },
            key=str.lower,
        )
        return names

    def boon_lookup_by_outlook(self) -> dict[str, list[dict]]:
        grouped: dict[str, list[dict]] = {}
        for entry in list_boons():
            outlook = str(entry.get("outlook", "")).strip()
            boon_name = str(entry.get("boon", "")).strip()
            if not outlook or not boon_name:
                continue
            grouped.setdefault(outlook, []).append(dict(entry))
        for outlook in grouped:
            grouped[outlook].sort(key=lambda item: str(item.get("boon", "")).lower())
        return grouped

    def invalidate_sheet_cache(self, sheet_url: str):
        self._main_sheet_cache.pop(str(sheet_url or "").strip(), None)

    def add_outlook_to_sheet(self, record: dict, outlook_name: str):
        character_name = str(record.get("Name", "")).strip()
        profile = self.ensure_v2_profile(record)
        current_names = self.normalize_name_list(list(profile.get("outlooks") or []), limit=3)
        if len(current_names) >= 3:
            raise ValueError("A character can only have up to 3 outlooks.")
        if outlook_name.lower() in {name.lower() for name in current_names}:
            raise ValueError("That outlook is already assigned.")
        update_v2_profile_record(character_name, outlooks=current_names + [outlook_name])
        self.invalidate_profile_cache(character_name)

    def remove_outlook_from_sheet(self, record: dict, outlook_name: str):
        character_name = str(record.get("Name", "")).strip()
        profile = self.ensure_v2_profile(record)
        current_outlooks = self.normalize_name_list(list(profile.get("outlooks") or []), limit=3)
        if outlook_name.lower() not in {name.lower() for name in current_outlooks}:
            raise ValueError("That outlook is not currently assigned.")
        remaining_outlooks = [name for name in current_outlooks if name.lower() != outlook_name.lower()]
        boon_lookup = {
            str(entry.get("boon", "")).strip().casefold(): str(entry.get("outlook", "")).strip()
            for entry in list_boons()
            if str(entry.get("boon", "")).strip()
        }
        remaining_boons = [
            boon_name
            for boon_name in self.normalize_name_list(list(profile.get("boons") or []), limit=8)
            if boon_lookup.get(boon_name.casefold(), "").lower() != outlook_name.lower()
        ]
        update_v2_profile_record(character_name, outlooks=remaining_outlooks, boons=remaining_boons)
        self.invalidate_profile_cache(character_name)

    def add_boon_to_sheet(self, record: dict, boon_name: str):
        character_name = str(record.get("Name", "")).strip()
        profile = self.ensure_v2_profile(record)
        current_boons = self.normalize_name_list(list(profile.get("boons") or []), limit=8)
        if len(current_boons) >= 8:
            raise ValueError("A character can only have up to 8 boons.")
        current_names = {name.lower() for name in current_boons}
        if boon_name.lower() in current_names:
            raise ValueError("That boon is already assigned.")
        chosen_outlooks = {name.lower() for name in self.normalize_name_list(list(profile.get("outlooks") or []), limit=3)}
        boon_entry = next(
            (
                dict(entry)
                for entry in list_boons()
                if str(entry.get("boon", "")).strip().lower() == boon_name.lower()
            ),
            {},
        )
        boon_outlook = str(boon_entry.get("outlook", "")).strip().lower()
        if boon_outlook and boon_outlook not in chosen_outlooks:
            raise ValueError("That boon does not belong to one of this character's current outlooks.")
        update_v2_profile_record(character_name, boons=current_boons + [boon_name])
        self.invalidate_profile_cache(character_name)

    def remove_boon_from_sheet(self, record: dict, boon_name: str):
        character_name = str(record.get("Name", "")).strip()
        profile = self.ensure_v2_profile(record)
        current_boons = self.normalize_name_list(list(profile.get("boons") or []), limit=8)
        if boon_name.lower() not in {name.lower() for name in current_boons}:
            raise ValueError("That boon is not currently assigned.")
        update_v2_profile_record(character_name, boons=[name for name in current_boons if name.lower() != boon_name.lower()])
        self.invalidate_profile_cache(character_name)

    def set_outlooks_on_sheet(self, record: dict, selected_outlooks: list[str]):
        character_name = str(record.get("Name", "")).strip()
        chosen = self.normalize_name_list(selected_outlooks, limit=3)
        profile = self.ensure_v2_profile(record)
        chosen_set = {name.lower() for name in chosen}
        boon_lookup = {
            str(entry.get("boon", "")).strip().casefold(): str(entry.get("outlook", "")).strip()
            for entry in list_boons()
            if str(entry.get("boon", "")).strip()
        }
        filtered_boons = [
            boon_name
            for boon_name in self.normalize_name_list(list(profile.get("boons") or []), limit=8)
            if boon_lookup.get(boon_name.casefold(), "").lower() in chosen_set
        ]
        update_v2_profile_record(character_name, outlooks=chosen, boons=filtered_boons)
        self.invalidate_profile_cache(character_name)

    def set_boons_on_sheet(self, record: dict, selected_boons: list[str]):
        character_name = str(record.get("Name", "")).strip()
        chosen = self.normalize_name_list(selected_boons, limit=8)
        profile = self.ensure_v2_profile(record)
        chosen_outlooks = {name.lower() for name in self.normalize_name_list(list(profile.get("outlooks") or []), limit=3)}
        boon_lookup = {
            str(entry.get("boon", "")).strip().casefold(): str(entry.get("outlook", "")).strip()
            for entry in list_boons()
            if str(entry.get("boon", "")).strip()
        }
        filtered = [
            boon_name
            for boon_name in chosen
            if boon_lookup.get(boon_name.casefold(), "").lower() in chosen_outlooks
        ]
        update_v2_profile_record(character_name, boons=filtered)
        self.invalidate_profile_cache(character_name)

    def build_section_payload(self, record: dict, section_key: str, section_state: Optional[dict] = None) -> tuple[str, str, dict]:
        section_state = dict(section_state or {})
        if section_key == "unstructured":
            resolved_state: dict = {
                "ability_body": self.build_inline_ability_skills_section(record),
                "boons_body": self.build_inline_boons_section(record),
                "bonds_body": self.build_inline_bonds_section(record),
            }
            boons_state_in = dict(section_state.get("boons_state") or {})
            bonds_state_in = dict(section_state.get("bonds_state") or {})
            resolved_state["boons_show_manage_menu"] = bool(boons_state_in.get("show_manage_menu"))
            resolved_state["bonds_show_manage_menu"] = bool(bonds_state_in.get("show_manage_menu"))
            boons_mode = str(boons_state_in.get("mode", "") or "")
            if boons_mode in {"manage_outlooks", "manage_boons"}:
                management_body, management_state = self.build_inline_boons_management_section(record, boons_mode, boons_state_in)
                for key, value in management_state.items():
                    resolved_state[f"boons_{key}"] = value
                resolved_state["boons_mode"] = boons_mode
                resolved_state["boons_management_title"] = {
                    "manage_outlooks": "MANAGE OUTLOOKS",
                    "manage_boons": "MANAGE BOONS",
                }.get(boons_mode, "BOON MANAGER")
                resolved_state["boons_management_body"] = management_body
            bonds_mode = str(bonds_state_in.get("mode", "") or "")
            if bonds_mode in {"add_bond", "manage_bond", "delete_bond"}:
                management_body, management_state = self.build_inline_bonds_management_section(record, bonds_mode, bonds_state_in)
                for key, value in management_state.items():
                    resolved_state[f"bonds_{key}"] = value
                resolved_state["bonds_mode"] = bonds_mode
                resolved_state["bonds_management_title"] = {
                    "add_bond": "ADD A BOND",
                    "manage_bond": "MANAGE A BOND",
                    "delete_bond": "DELETE A BOND",
                }.get(bonds_mode, "BOND MANAGER")
                resolved_state["bonds_management_body"] = management_body
            resolved_state["boons_state"] = boons_state_in
            resolved_state["bonds_state"] = bonds_state_in
            return "UNSTRUCTURED PLAY", "", resolved_state
        if section_key == "boons":
            body = self.build_inline_boons_section(record)
            resolved_state = {"show_manage_menu": bool(section_state.get("show_manage_menu"))}
            mode = str(section_state.get("mode", "") or "")
            if mode in {"manage_outlooks", "manage_boons"}:
                management_body, management_state = self.build_inline_boons_management_section(record, mode, section_state)
                resolved_state.update(management_state)
                resolved_state["mode"] = mode
                resolved_state["management_title"] = {
                    "manage_outlooks": "MANAGE OUTLOOKS",
                    "manage_boons": "MANAGE BOONS",
                }.get(mode, "BOON MANAGER")
                resolved_state["management_body"] = management_body
            return "BOONS", body, resolved_state
        if section_key == "bonds":
            body = self.build_inline_bonds_section(record)
            resolved_state = {"show_manage_menu": bool(section_state.get("show_manage_menu"))}
            mode = str(section_state.get("mode", "") or "")
            if mode in {"add_bond", "manage_bond", "delete_bond"}:
                management_body, management_state = self.build_inline_bonds_management_section(record, mode, section_state)
                resolved_state.update(management_state)
                resolved_state["mode"] = mode
                resolved_state["management_title"] = {
                    "add_bond": "ADD A BOND",
                    "manage_bond": "MANAGE A BOND",
                    "delete_bond": "DELETE A BOND",
                }.get(mode, "BOND MANAGER")
                resolved_state["management_body"] = management_body
            return "BONDS", body, resolved_state
        if section_key == "advancements":
            return "ADVANCEMENTS", self.build_inline_advancements_section(record), section_state
        if section_key == "ability_skills":
            return "ABILITY & SKILLS", self.build_inline_ability_skills_section(record), section_state
        if section_key == "techniques":
            body, resolved_state = self.build_inline_techniques_section(record, section_state)
            mode = str(section_state.get("mode", "") or "")
            if mode in {"manage_archetypes", "add_technique", "modify_technique", "remove_technique"}:
                management_body, management_state = self.build_inline_techniques_management_section(record, mode, section_state)
                resolved_state.update(management_state)
                resolved_state["mode"] = mode
                resolved_state["management_title"] = {
                    "manage_archetypes": "MANAGE ARCHETYPES",
                    "add_technique": "ADD A TECHNIQUE",
                    "modify_technique": "MODIFY A TECHNIQUE",
                    "remove_technique": "REMOVE A TECHNIQUE",
                }.get(mode, "TECHNIQUE MANAGER")
                resolved_state["management_body"] = management_body
            return "TECHNIQUES", body, resolved_state
        return "", "", {}

    @commands.Cog.listener()
    async def on_interaction(self, interaction: nextcord.Interaction):
        if interaction.type != nextcord.InteractionType.component:
            return
        data = getattr(interaction, "data", None) or {}
        custom_id = str(data.get("custom_id", "") or "")
        if custom_id.startswith("character_v2:noop:archetype:"):
            await self.defer_component_interaction(interaction)
            return
        if custom_id.startswith("character_v2:noop:status:"):
            await self.defer_component_interaction(interaction)
            return
        if custom_id == "character_v2:status:select":
            message = getattr(interaction, "message", None)
            if message is None:
                await interaction.response.send_message("I couldn't resolve that character panel.", ephemeral=True)
                return
            stored = self.restore_detail_record(message.id)
            if not stored:
                await interaction.response.send_message(
                    "That character panel is no longer active. Open it again with /character-v2.",
                    ephemeral=True,
                )
                return
            if not self.can_access_panel(interaction, int(stored.get("requester_id", 0) or 0)):
                await interaction.response.send_message("This character panel is not for you.", ephemeral=True)
                return
            record = dict(stored.get("record", {}))
            current_section = str(stored.get("section", "") or "")
            current_state = dict(stored.get("section_state", {}) or {})
            if current_section != "techniques":
                await interaction.response.send_message("Open Structured Combat first.", ephemeral=True)
                return
            selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
            try:
                await self.defer_component_interaction(interaction)
                _body, resolved_state = self.build_inline_techniques_section(record, current_state)
                status_effects = [dict(entry) for entry in list(resolved_state.get("status_effects") or [])]
                selected_set = {value.casefold() for value in selected_values}
                for entry in status_effects:
                    entry["active"] = str(entry.get("name", "")).strip().casefold() in selected_set
                self.set_v2_status_effects(record, status_effects)
                next_state = dict(current_state)
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", next_state)
                attributes = self.get_v2_attributes(record)
                await self.patch_components_v2_message(
                    interaction,
                    components=build_character_v2_components(
                        record,
                        attributes,
                        section_key="techniques",
                        section_title=section_title,
                        section_body=section_body,
                        section_state=new_state,
                    ),
                )
                self._detail_records[message.id] = {
                    "requester_id": int(stored.get("requester_id", 0)),
                    "record": dict(record),
                    "section": "techniques",
                    "section_state": dict(new_state),
                }
                upsert_v2_panel_state_record(
                    message.id,
                    int(stored.get("requester_id", 0) or 0),
                    str(record.get("Name", "")).strip(),
                    section="techniques",
                    section_state=dict(new_state),
                )
            except Exception as exc:
                try:
                    await interaction.followup.send(f"I couldn't update Structured Combat: {exc}", ephemeral=True)
                except Exception:
                    pass
            return
        if custom_id.startswith("character_v2:technique:toggle:"):
            message = getattr(interaction, "message", None)
            if message is None:
                await interaction.response.send_message("I couldn't resolve that character panel.", ephemeral=True)
                return
            stored = self.restore_detail_record(message.id)
            if not stored:
                await interaction.response.send_message(
                    "That character panel is no longer active. Open it again with /character-v2.",
                    ephemeral=True,
                )
                return
            if not self.can_access_panel(interaction, int(stored.get("requester_id", 0) or 0)):
                await interaction.response.send_message("This character panel is not for you.", ephemeral=True)
                return
            record = dict(stored.get("record", {}))
            current_section = str(stored.get("section", "") or "")
            current_state = dict(stored.get("section_state", {}) or {})
            if current_section != "techniques":
                await interaction.response.send_message("Open the Techniques section first.", ephemeral=True)
                return
            try:
                index = int(custom_id.rsplit(":", 1)[-1])
            except Exception:
                await interaction.response.send_message("I couldn't resolve that technique button.", ephemeral=True)
                return
            try:
                await self.defer_component_interaction(interaction)
                body, resolved_state = self.build_inline_techniques_section(record, current_state)
                buttons = list(resolved_state.get("technique_buttons") or [])
                if index < 0 or index >= len(buttons):
                    await interaction.followup.send("That technique button is no longer valid.", ephemeral=True)
                    return
                selected_name = str(buttons[index].get("name", "")).strip()
                expanded_name = str(current_state.get("expanded_technique_name", "") or "").strip()
                next_state = dict(current_state)
                if selected_name.casefold() == expanded_name.casefold():
                    next_state.pop("expanded_technique_name", None)
                else:
                    next_state["expanded_technique_name"] = selected_name
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", next_state)
                attributes = self.get_v2_attributes(record)
                await self.patch_components_v2_message(
                    interaction,
                    components=build_character_v2_components(
                        record,
                        attributes,
                        section_key="techniques",
                        section_title=section_title,
                        section_body=section_body,
                        section_state=new_state,
                    ),
                )
                self._detail_records[message.id] = {
                    "requester_id": int(stored.get("requester_id", 0)),
                    "record": dict(record),
                    "section": "techniques",
                    "section_state": dict(new_state),
                }
                upsert_v2_panel_state_record(
                    message.id,
                    int(stored.get("requester_id", 0) or 0),
                    str(record.get("Name", "")).strip(),
                    section="techniques",
                    section_state=dict(new_state),
                )
            except Exception as exc:
                try:
                    await interaction.followup.send(f"I couldn't update Structured Combat: {exc}", ephemeral=True)
                except Exception:
                    pass
            return
        supported_ids = {
            "character_v2:advancements",
            "character_v2:unstructured",
            "character_v2:boons:manage",
            "character_v2:bonds:manage",
            "character_v2:archetypes:manage",
            "character_v2:techniques",
            "character_v2:techniques:manage",
            "character_v2:close",
            "character_v2:manage:boons",
            "character_v2:manage:bonds",
            "character_v2:manage:techniques",
            "character_v2:pick:boons",
            "character_v2:pick:bonds:target",
            "character_v2:pick:bonds:tag",
            "character_v2:pick:techniques:filter",
            "character_v2:pick:techniques:main",
            "character_v2:pick:techniques:level",
            "character_v2:boons:save",
            "character_v2:boons:back",
            "character_v2:bonds:save",
            "character_v2:bonds:back",
            "character_v2:bonds:rank_up",
            "character_v2:bonds:rank_down",
            "character_v2:techniques:save",
            "character_v2:techniques:back",
        }
        if custom_id not in supported_ids:
            return

        message = getattr(interaction, "message", None)
        if message is None:
            await interaction.response.send_message("I couldn't resolve that character panel.", ephemeral=True)
            return

        stored = self.restore_detail_record(message.id)
        if not stored:
            await interaction.response.send_message(
                "That character panel is no longer active. Open it again with /character-v2.",
                ephemeral=True,
            )
            return

        requester_id = int(stored.get("requester_id", 0))
        record = dict(stored.get("record", {}))
        current_section = str(stored.get("section", "") or "")
        current_state = dict(stored.get("section_state", {}) or {})
        if not self.can_access_panel(interaction, requester_id):
            await interaction.response.send_message("This character panel is not for you.", ephemeral=True)
            return

        if custom_id == "character_v2:close":
            await self.defer_component_interaction(interaction)
            try:
                await message.delete()
            except Exception:
                pass
            self._detail_records.pop(message.id, None)
            delete_v2_panel_state_record(message.id)
            return

        await self.defer_component_interaction(interaction)

        try:
            self.ensure_v2_profile(record)
            attributes = self.get_v2_attributes(record)
            new_section = ""
            section_title = ""
            section_body = ""
            new_state: dict = {}
            if custom_id == "character_v2:manage:boons":
                selected_values = [
                    str(value).strip()
                    for value in (data.get("values") or [])
                    if str(value).strip() and str(value).strip() != "__none__"
                ]
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                if not selected_values:
                    await interaction.followup.send("Choose a boon action first.", ephemeral=True)
                    return
                selected_action = selected_values[0]
                boons_state = dict(current_state.get("boons_state") or {})
                if selected_action in {"manage_outlooks", "manage_boons"}:
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "unstructured",
                        {**current_state, "boons_state": {"mode": selected_action, "show_manage_menu": False}},
                    )
                elif selected_action == "cancel_manage":
                    new_section = "unstructured"
                    boons_state = {}
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", {**current_state, "boons_state": boons_state})
                else:
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", current_state)
            elif custom_id == "character_v2:pick:boons":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                boons_state = dict(current_state.get("boons_state") or {})
                mode = str(boons_state.get("mode", "") or "")
                selected_values = [
                    str(value).strip()
                    for value in (data.get("values") or [])
                    if str(value).strip() and str(value).strip() != "__none__"
                ]
                if mode == "manage_outlooks":
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "unstructured",
                        {
                            **current_state,
                            "boons_state": {
                                **boons_state,
                                "mode": mode,
                                "selected_outlooks": self.normalize_name_list(selected_values, limit=3),
                            },
                        },
                    )
                elif mode == "manage_boons":
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "unstructured",
                        {
                            **current_state,
                            "boons_state": {
                                **boons_state,
                                "mode": mode,
                                "selected_boons": self.normalize_name_list(selected_values, limit=8),
                            },
                        },
                    )
                else:
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", current_state)
            elif custom_id == "character_v2:boons:save":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                boons_state = dict(current_state.get("boons_state") or {})
                mode = str(boons_state.get("mode", "") or "")
                if mode == "manage_outlooks":
                    selected_outlooks = self.normalize_name_list(
                        list(boons_state.get("selected_outlooks") or []),
                        limit=3,
                    )
                    self.set_outlooks_on_sheet(record, selected_outlooks)
                    new_section = "unstructured"
                    updated_state = dict(current_state)
                    updated_state["boons_state"] = {}
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", updated_state)
                elif mode == "manage_boons":
                    selected_boons = self.normalize_name_list(
                        list(boons_state.get("selected_boons") or []),
                        limit=8,
                    )
                    self.set_boons_on_sheet(record, selected_boons)
                    new_section = "unstructured"
                    updated_state = dict(current_state)
                    updated_state["boons_state"] = {}
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", updated_state)
                else:
                    await interaction.followup.send("Choose a boon action first.", ephemeral=True)
                    return
            elif custom_id == "character_v2:boons:back":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                new_section = "unstructured"
                updated_state = dict(current_state)
                updated_state["boons_state"] = {}
                section_title, section_body, new_state = self.build_section_payload(record, "unstructured", updated_state)
            elif custom_id == "character_v2:unstructured":
                if current_section != "unstructured":
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", {})
            elif custom_id == "character_v2:boons:manage":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                boons_state = dict(current_state.get("boons_state") or {})
                updated_state = dict(current_state)
                boons_state["show_manage_menu"] = not bool(boons_state.get("show_manage_menu"))
                if not boons_state["show_manage_menu"] and str(boons_state.get("mode", "") or "") not in {"manage_outlooks", "manage_boons"}:
                    boons_state.pop("show_manage_menu", None)
                updated_state["boons_state"] = boons_state
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(record, "unstructured", updated_state)
            elif custom_id == "character_v2:bonds:manage":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                bonds_state = dict(current_state.get("bonds_state") or {})
                updated_state = dict(current_state)
                bonds_state["show_manage_menu"] = not bool(bonds_state.get("show_manage_menu"))
                if not bonds_state["show_manage_menu"] and str(bonds_state.get("mode", "") or "") not in {"add_bond", "manage_bond", "delete_bond"}:
                    bonds_state.pop("show_manage_menu", None)
                updated_state["bonds_state"] = bonds_state
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(record, "unstructured", updated_state)
            elif custom_id == "character_v2:advancements":
                if current_section != "advancements":
                    new_section = "advancements"
                    section_title, section_body, new_state = self.build_section_payload(record, "advancements", {})
            elif custom_id == "character_v2:ability_skills":
                if current_section != "ability_skills":
                    new_section = "ability_skills"
                    section_title, section_body, new_state = self.build_section_payload(record, "ability_skills", {})
            elif custom_id == "character_v2:techniques":
                if current_section != "techniques":
                    new_section = "techniques"
                    section_title, section_body, new_state = self.build_section_payload(record, "techniques", {})
            elif custom_id == "character_v2:archetypes:manage":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                if str(current_state.get("mode", "") or "") == "manage_archetypes":
                    updated_state = {}
                else:
                    updated_state = {"mode": "manage_archetypes"}
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", updated_state)
            elif custom_id == "character_v2:techniques:manage":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                updated_state = dict(current_state)
                if str(updated_state.get("mode", "") or "") == "manage_archetypes":
                    updated_state.pop("mode", None)
                updated_state["show_manage_menu"] = not bool(current_state.get("show_manage_menu"))
                if not updated_state["show_manage_menu"] and str(updated_state.get("mode", "") or "") not in {"manage_archetypes", "add_technique", "modify_technique", "remove_technique"}:
                    updated_state.pop("show_manage_menu", None)
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", updated_state)
            elif custom_id == "character_v2:manage:bonds":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
                selected_action = selected_values[0] if selected_values else ""
                if selected_action in {"add_bond", "manage_bond", "delete_bond"}:
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "unstructured",
                        {**current_state, "bonds_state": {"mode": selected_action, "show_manage_menu": False}},
                    )
                elif selected_action == "cancel_manage":
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", {**current_state, "bonds_state": {}})
                else:
                    new_section = "unstructured"
                    section_title, section_body, new_state = self.build_section_payload(record, "unstructured", current_state)
            elif custom_id == "character_v2:pick:bonds:target":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                bonds_state = dict(current_state.get("bonds_state") or {})
                mode = str(bonds_state.get("mode", "") or "")
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip() and str(value).strip() != "__none__"]
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(
                    record,
                    "unstructured",
                    {
                        **current_state,
                        "bonds_state": {
                            **bonds_state,
                            "mode": mode,
                            "selected_target_name": selected_values[0] if selected_values else "",
                        },
                    },
                )
            elif custom_id == "character_v2:pick:bonds:tag":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
                bonds_state = dict(current_state.get("bonds_state") or {})
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(
                    record,
                    "unstructured",
                    {
                        **current_state,
                        "bonds_state": {
                            **bonds_state,
                            "selected_basic_tag": selected_values[0] if selected_values else "",
                        },
                    },
                )
            elif custom_id == "character_v2:bonds:rank_up":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                bonds_state = dict(current_state.get("bonds_state") or {})
                target_name = str(bonds_state.get("selected_target_name", "") or "").strip()
                if not target_name:
                    await interaction.followup.send("Choose a bond first.", ephemeral=True)
                    return
                bond = get_bond_record(str(record.get("Name", "")).strip(), target_name)
                if bond is None:
                    await interaction.followup.send("That bond no longer exists.", ephemeral=True)
                    return
                new_value = min(3, int(bond.get("bond_value", 0)) + 1)
                set_bond_value(str(record.get("Name", "")).strip(), target_name, new_value)
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(
                    record,
                    "unstructured",
                    {
                        **current_state,
                        "bonds_state": {
                            **bonds_state,
                            "mode": "manage_bond",
                            "selected_target_name": target_name,
                            "status_message": "Bond rank increased.",
                        },
                    },
                )
            elif custom_id == "character_v2:bonds:rank_down":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                bonds_state = dict(current_state.get("bonds_state") or {})
                target_name = str(bonds_state.get("selected_target_name", "") or "").strip()
                if not target_name:
                    await interaction.followup.send("Choose a bond first.", ephemeral=True)
                    return
                bond = get_bond_record(str(record.get("Name", "")).strip(), target_name)
                if bond is None:
                    await interaction.followup.send("That bond no longer exists.", ephemeral=True)
                    return
                new_value = max(0, int(bond.get("bond_value", 0)) - 1)
                set_bond_value(str(record.get("Name", "")).strip(), target_name, new_value)
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(
                    record,
                    "unstructured",
                    {
                        **current_state,
                        "bonds_state": {
                            **bonds_state,
                            "mode": "manage_bond",
                            "selected_target_name": target_name,
                            "status_message": "Bond rank decreased.",
                        },
                    },
                )
            elif custom_id == "character_v2:bonds:save":
                if current_section != "unstructured":
                    await interaction.followup.send("Open Unstructured Play first.", ephemeral=True)
                    return
                bonds_state = dict(current_state.get("bonds_state") or {})
                mode = str(bonds_state.get("mode", "") or "")
                if mode == "add_bond":
                    target_name = str(bonds_state.get("selected_target_name", "") or "").strip()
                    basic_tag = str(bonds_state.get("selected_basic_tag", "") or "").strip()
                    if not target_name or not basic_tag:
                        await interaction.followup.send("Choose a character and tag first.", ephemeral=True)
                        return
                    upsert_bond_record(str(record.get("Name", "")).strip(), target_name, 1, [basic_tag])
                elif mode == "delete_bond":
                    target_name = str(bonds_state.get("selected_target_name", "") or "").strip()
                    if not target_name:
                        await interaction.followup.send("Choose a bond first.", ephemeral=True)
                        return
                    delete_bond_record(str(record.get("Name", "")).strip(), target_name)
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(record, "unstructured", {**current_state, "bonds_state": {}})
            elif custom_id == "character_v2:bonds:back":
                new_section = "unstructured"
                section_title, section_body, new_state = self.build_section_payload(record, "unstructured", {**current_state, "bonds_state": {}})
            elif custom_id == "character_v2:manage:techniques":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
                selected_action = selected_values[0] if selected_values else ""
                if selected_action in {"add_technique", "modify_technique", "remove_technique"}:
                    next_state = {"mode": selected_action, "show_manage_menu": False}
                    if selected_action == "add_technique":
                        next_state["selected_level"] = ""
                    new_section = "techniques"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "techniques",
                        next_state,
                    )
                elif selected_action == "cancel_manage":
                    new_section = "techniques"
                    section_title, section_body, new_state = self.build_section_payload(
                        record,
                        "techniques",
                        {},
                    )
                else:
                    new_section = "techniques"
                    section_title, section_body, new_state = self.build_section_payload(record, "techniques", {})
            elif custom_id == "character_v2:pick:techniques:filter":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                if str(current_state.get("mode", "") or "") != "add_technique":
                    await interaction.followup.send("Open Add a Technique first.", ephemeral=True)
                    return
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip() and str(value).strip() != "__none__"]
                updated_state = dict(current_state)
                updated_state["selected_candidate_filter"] = selected_values[0] if selected_values else ""
                updated_state["selected_candidate_name"] = ""
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", updated_state)
            elif custom_id == "character_v2:pick:techniques:main":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                mode = str(current_state.get("mode", "") or "")
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip() and str(value).strip() != "__none__"]
                updated_state = dict(current_state)
                if mode == "manage_archetypes":
                    updated_state["pending_archetypes"] = self.normalize_name_list(selected_values, limit=3)
                elif mode == "add_technique":
                    updated_state["selected_candidate_name"] = selected_values[0] if selected_values else ""
                else:
                    updated_state["selected_existing_name"] = selected_values[0] if selected_values else ""
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", updated_state)
            elif custom_id == "character_v2:pick:techniques:level":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                selected_values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(
                    record,
                    "techniques",
                    {
                        **current_state,
                        "selected_level": selected_values[0] if selected_values else "",
                    },
                )
            elif custom_id == "character_v2:techniques:save":
                if current_section != "techniques":
                    await interaction.followup.send("Open the Techniques section first.", ephemeral=True)
                    return
                mode = str(current_state.get("mode", "") or "")
                if mode == "manage_archetypes":
                    pending_archetypes = self.normalize_name_list(list(current_state.get("pending_archetypes") or []), limit=3)
                    character_name = str(record.get("Name", "")).strip()
                    update_v2_profile_record(character_name, archetypes=pending_archetypes)
                    self.invalidate_profile_cache(character_name)
                elif mode == "add_technique":
                    technique_name = str(current_state.get("selected_candidate_name", "") or "").strip()
                    level_text = str(current_state.get("selected_level", "") or "").strip()
                    if not technique_name:
                        await interaction.followup.send("Choose a technique first.", ephemeral=True)
                        return
                    if not level_text:
                        await interaction.followup.send("Choose a level first.", ephemeral=True)
                        return
                    level = int(level_text)
                    self.set_technique_on_sheet(record, technique_name, level)
                elif mode == "modify_technique":
                    technique_name = str(current_state.get("selected_existing_name", "") or "").strip()
                    level = int(str(current_state.get("selected_level", "1") or "1"))
                    if not technique_name:
                        await interaction.followup.send("Choose a technique first.", ephemeral=True)
                        return
                    self.set_technique_on_sheet(record, technique_name, level)
                elif mode == "remove_technique":
                    technique_name = str(current_state.get("selected_existing_name", "") or "").strip()
                    if not technique_name:
                        await interaction.followup.send("Choose a technique first.", ephemeral=True)
                        return
                    self.remove_technique_from_sheet(record, technique_name)
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", {})
            elif custom_id == "character_v2:techniques:back":
                new_section = "techniques"
                section_title, section_body, new_state = self.build_section_payload(record, "techniques", {})
            else:
                if current_section != "techniques":
                    new_section = "techniques"
                    section_title, section_body, new_state = self.build_section_payload(record, "techniques", {})
        except Exception as exc:
            await interaction.followup.send(
                f"I couldn't load V2 character data: {exc}",
                ephemeral=True,
            )
            return

        try:
            await self.patch_components_v2_message(
                interaction,
                components=build_character_v2_components(
                    record,
                    attributes,
                    section_key=new_section,
                    section_title=section_title,
                    section_body=section_body,
                    section_state=new_state,
                ),
            )
            self._detail_records[message.id] = {
                "requester_id": requester_id,
                "record": dict(record),
                "section": new_section,
                "section_state": dict(new_state),
            }
            upsert_v2_panel_state_record(
                message.id,
                requester_id,
                str(record.get("Name", "")).strip(),
                section=new_section,
                section_state=dict(new_state),
            )
        except Exception as exc:
            await interaction.followup.send(f"I couldn't update that panel: {exc}", ephemeral=True)

    async def character_v2(
        self,
        interaction: nextcord.Interaction,
        action: str = nextcord.SlashOption(
            required=True,
            choices={
                "Create a new character": "create",
                "Edit an existing character": "edit",
                "Delete a character": "delete",
                "View a character file": "view",
            },
        ),
        name: str = nextcord.SlashOption(
            required=True,
            description="Name to create, or choose a character for edit/delete/view.",
            autocomplete=True,
        ),
    ):
        action = (action or "").strip().lower()
        name = (name or "").strip()

        if action == "view":
            row_number, record = find_character_row_for_actor(interaction.user, name)
            if not record:
                await interaction.response.send_message(
                    "I couldn't find a character with that name that you can access.",
                    ephemeral=True,
                )
                return
            try:
                await interaction.response.defer(ephemeral=False)
            except Exception:
                await interaction.response.send_message(
                    "I couldn't open that character panel right now.",
                    ephemeral=True,
                )
                return
            try:
                await self.patch_components_v2_message(
                    interaction,
                    components=build_character_v2_loading_components(record),
                )
                self.ensure_v2_profile(record)
                attributes = self.get_v2_attributes(record)
                await self.patch_components_v2_message(
                    interaction,
                    components=build_character_v2_components(record, attributes),
                )
                try:
                    message = await interaction.original_message()
                    self._detail_records[message.id] = {
                        "requester_id": interaction.user.id,
                        "record": dict(record),
                        "section": "",
                        "section_state": {},
                    }
                    upsert_v2_panel_state_record(
                        message.id,
                        interaction.user.id,
                        str(record.get("Name", "")).strip(),
                        section="",
                        section_state={},
                    )
                except Exception:
                    pass
            except Exception as exc:
                await interaction.followup.send(
                    f"I couldn't open that character panel: {exc}",
                    ephemeral=True,
                )
                try:
                    await interaction.channel.send(embed=nextcord.Embed(
                        title=f"CHARACTER // {record['Name']}",
                        description="Components v2 fallback triggered.",
                        color=parse_color(record.get("Embed Color", "#FF0000")),
                    ))
                except Exception:
                    pass
                return
            return

        await interaction.response.defer(ephemeral=True)

        if action == "create":
            ok, result = validate_name(name)
            if not ok:
                await interaction.followup.send(result, ephemeral=True)
                return

            existing_row, existing_record = find_owned_character_row(interaction.user.id, result)
            if existing_row or existing_record:
                await interaction.followup.send(
                    "You already own a character with that name.",
                    ephemeral=True,
                )
                return

            view = CharacterCreateView(self, interaction.user.id, interaction.channel.id, result)
            await view.hydrate_thread_display(interaction.guild)
            message = await interaction.followup.send(
                embed=view.build_embed(),
                view=view,
                ephemeral=True,
                wait=True,
            )
            view.message = message
            return

        row_number, record = find_character_row_for_actor(interaction.user, name)
        if action in {"edit", "delete"} and not record:
            await interaction.followup.send(
                "I couldn't find a character with that name that you can access.",
                ephemeral=True,
            )
            return

        if action == "edit":
            view = CharacterCreateView(
                self,
                interaction.user.id,
                interaction.channel.id,
                record["Name"],
                existing_record=record,
                original_name=record["Name"],
                target_row_number=row_number,
                can_edit_mission_details=True,
            )
            await view.hydrate_thread_display(interaction.guild)
            message = await interaction.followup.send(
                embed=view.build_embed(),
                view=view,
                ephemeral=True,
                wait=True,
            )
            view.message = message
            return

        embed = nextcord.Embed(
            title="Delete character?",
            description=f"This will permanently delete **{record['Name']}** from the Characters sheet.",
            color=EMBED_COLOR,
        )
        embed.add_field(name="Owner", value=owner_mention(record.get("Owner", "")), inline=True)
        embed.add_field(name="Classification", value=str(record.get("Classification", "N/A")) or "N/A", inline=True)
        embed.add_field(name="Status", value=str(record.get("Status", "N/A")) or "N/A", inline=True)
        delete_view = DeleteConfirmView(interaction.user.id, record["Name"], row_number)
        message = await interaction.followup.send(
            embed=embed,
            view=delete_view,
            ephemeral=True,
            wait=True,
        )
        delete_view.message = message

    async def character_v2_name_autocomplete(self, interaction: nextcord.Interaction, name: str):
        try:
            if not user_is_director(interaction.user):
                await interaction.response.send_autocomplete([])
                return

            action = ""
            if hasattr(interaction, "namespace"):
                action = str(getattr(interaction.namespace, "action", "") or "").strip().lower()
            current = (name or "").strip().lower()

            if action == "create":
                await interaction.response.send_autocomplete([])
                return

            manageable = get_manageable_characters(interaction.user)
            matches = []
            for record in manageable:
                character_name = str(record.get("Name", "")).strip()
                if not character_name:
                    continue
                if current and current not in character_name.lower():
                    continue
                matches.append(character_name)

            matches.sort(key=str.lower)
            await interaction.response.send_autocomplete(matches[:25])
        except Exception:
            try:
                await interaction.response.send_autocomplete([])
            except Exception:
                pass


class CharacterV2CloseView(nextcord.ui.View):
    def __init__(self, requester_id: int, close_label: str, close_row: int = 4):
        super().__init__(timeout=3600)
        self.requester_id = requester_id
        self.close_button.label = close_label
        self.close_button.row = close_row

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id and not user_is_director(interaction.user):
            await interaction.response.send_message("This panel is not for you.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Close", style=nextcord.ButtonStyle.danger)
    async def close_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except Exception:
            pass


class BoonActionSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2BoonsView"):
        super().__init__(
            placeholder="Choose a boon action...",
            min_values=1,
            max_values=1,
            options=[
                nextcord.SelectOption(label="Add an Outlook", value="add_outlook"),
                nextcord.SelectOption(label="Add a Boon", value="add_boon"),
                nextcord.SelectOption(label="Remove a Boon", value="remove_boon"),
                nextcord.SelectOption(label="Remove an Outlook", value="remove_outlook"),
            ],
            row=0,
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = str(self.values[0] or "").strip() or None
        self.manager_view.selected_outlook = None
        self.manager_view.selected_boon = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class OutlookSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2BoonsView", names: list[str], placeholder: str):
        options = [nextcord.SelectOption(label=name, value=name) for name in names[:25]]
        if not options:
            options = [nextcord.SelectOption(label="No options available", value="__none__")]
        super().__init__(placeholder=placeholder, min_values=1, max_values=1, options=options, row=1)
        self.manager_view = view
        if view.selected_outlook:
            for option in self.options:
                option.default = option.value == view.selected_outlook

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0] or "").strip()
        self.manager_view.selected_outlook = None if value == "__none__" else value
        if self.manager_view.mode == "add_boon":
            self.manager_view.selected_boon = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class BoonSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2BoonsView", options_data: list[tuple[str, str]], placeholder: str):
        options = [nextcord.SelectOption(label=label[:100], value=value) for label, value in options_data[:25]]
        if not options:
            options = [nextcord.SelectOption(label="No boons available", value="__none__")]
        super().__init__(placeholder=placeholder, min_values=1, max_values=1, options=options, row=2)
        self.manager_view = view
        if view.selected_boon:
            for option in self.options:
                option.default = option.value == view.selected_boon

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0] or "").strip()
        self.manager_view.selected_boon = None if value == "__none__" else value
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class CharacterV2BoonsView(CharacterV2CloseView):
    def __init__(self, cog: CharacterV2, requester_id: int, record: dict):
        super().__init__(requester_id, "Close Boons")
        self.cog = cog
        self.record = dict(record)
        self.mode: Optional[str] = None
        self.selected_outlook: Optional[str] = None
        self.selected_boon: Optional[str] = None
        self.rebuild()

    def load_data(self):
        profile = self.cog.ensure_v2_profile(self.record)
        outlooks = self.cog.get_v2_outlooks(self.record)
        boons = self.cog.get_v2_boons(self.record)
        return profile, outlooks, boons

    def build_embed(self) -> nextcord.Embed:
        _values, outlooks, boons = self.load_data()
        embed = self.cog.build_boons_embed(self.record, outlooks, boons)
        if self.mode:
            action_titles = {
                "add_outlook": "Add an Outlook",
                "add_boon": "Add a Boon",
                "remove_boon": "Remove a Boon",
                "remove_outlook": "Remove an Outlook",
            }
            lines = [f"**Action:** {action_titles.get(self.mode, self.mode)}"]
            lines.append(f"**Current Outlooks:** {', '.join(entry['name'] for entry in outlooks) or 'None'}")
            if self.mode in {"add_boon", "remove_boon"}:
                lines.append(f"**Current Boons:** {len(boons)}/8")
            if self.selected_outlook:
                lines.append(f"**Selected Outlook:** {self.selected_outlook}")
            if self.selected_boon:
                lines.append(f"**Selected Boon:** {self.selected_boon}")
            embed.add_field(name="Manage Boons", value="\n".join(lines), inline=False)
        return embed

    def available_add_outlooks(self) -> list[str]:
        _values, outlooks, _boons = self.load_data()
        current = {str(entry.get("name", "")).strip().lower() for entry in outlooks}
        return [name for name in self.cog.all_outlook_names() if name.lower() not in current]

    def available_remove_outlooks(self) -> list[str]:
        _values, outlooks, _boons = self.load_data()
        return [str(entry.get("name", "")).strip() for entry in outlooks if str(entry.get("name", "")).strip()]

    def available_add_boons(self) -> list[tuple[str, str]]:
        if not self.selected_outlook:
            return []
        _values, _outlooks, boons = self.load_data()
        current = {str(entry.get("name", "")).strip().lower() for entry in boons}
        grouped = self.cog.boon_lookup_by_outlook()
        result = []
        for entry in grouped.get(self.selected_outlook, []):
            boon_name = str(entry.get("boon", "")).strip()
            if boon_name.lower() in current:
                continue
            result.append((f"{self.selected_outlook} // {boon_name}", boon_name))
        return result

    def available_remove_boons(self) -> list[tuple[str, str]]:
        _values, _outlooks, boons = self.load_data()
        result = []
        for entry in boons:
            boon_name = str(entry.get("name", "")).strip()
            outlook_name = str(entry.get("outlook", "")).strip()
            if boon_name:
                result.append((f"{outlook_name} // {boon_name}", boon_name))
        return result

    def rebuild(self):
        self.clear_items()
        if not self.mode:
            self.add_item(BoonActionSelect(self))
        elif self.mode == "add_outlook":
            self.add_item(OutlookSelect(self, self.available_add_outlooks(), "Select an outlook to add..."))
            self.add_item(BoonOperationButton(self, "Add Outlook", "add_outlook", row=3))
            self.add_item(BoonBackButton(self, row=4))
        elif self.mode == "remove_outlook":
            self.add_item(OutlookSelect(self, self.available_remove_outlooks(), "Select an outlook to remove..."))
            self.add_item(BoonOperationButton(self, "Remove Outlook", "remove_outlook", row=3))
            self.add_item(BoonBackButton(self, row=4))
        elif self.mode == "add_boon":
            self.add_item(OutlookSelect(self, self.available_remove_outlooks(), "Select one of the current outlooks..."))
            self.add_item(BoonSelect(self, self.available_add_boons(), "Select a boon to add..."))
            self.add_item(BoonOperationButton(self, "Add Boon", "add_boon", row=3))
            self.add_item(BoonBackButton(self, row=4))
        elif self.mode == "remove_boon":
            self.add_item(BoonSelect(self, self.available_remove_boons(), "Select a boon to remove..."))
            self.add_item(BoonOperationButton(self, "Remove Boon", "remove_boon", row=3))
            self.add_item(BoonBackButton(self, row=4))
        self.add_item(self.close_button)

    async def redraw(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class BoonOperationButton(nextcord.ui.Button):
    def __init__(self, view: CharacterV2BoonsView, label: str, mode: str, row: int):
        disabled = False
        if mode in {"add_outlook", "remove_outlook"}:
            disabled = not bool(view.selected_outlook)
        elif mode in {"add_boon", "remove_boon"}:
            disabled = not bool(view.selected_boon)
        super().__init__(label=label, style=nextcord.ButtonStyle.success if "Add" in label else nextcord.ButtonStyle.danger, row=row, disabled=disabled)
        self.manager_view = view
        self.mode = mode

    async def callback(self, interaction: nextcord.Interaction):
        try:
            if self.mode == "add_outlook":
                self.manager_view.cog.add_outlook_to_sheet(self.manager_view.record, str(self.manager_view.selected_outlook or ""))
            elif self.mode == "remove_outlook":
                self.manager_view.cog.remove_outlook_from_sheet(self.manager_view.record, str(self.manager_view.selected_outlook or ""))
            elif self.mode == "add_boon":
                self.manager_view.cog.add_boon_to_sheet(self.manager_view.record, str(self.manager_view.selected_boon or ""))
            elif self.mode == "remove_boon":
                self.manager_view.cog.remove_boon_from_sheet(self.manager_view.record, str(self.manager_view.selected_boon or ""))
        except Exception as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        self.manager_view.mode = None
        self.manager_view.selected_outlook = None
        self.manager_view.selected_boon = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class BoonBackButton(nextcord.ui.Button):
    def __init__(self, view: CharacterV2BoonsView, row: int):
        super().__init__(label="Back", style=nextcord.ButtonStyle.secondary, row=row)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = None
        self.manager_view.selected_outlook = None
        self.manager_view.selected_boon = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniqueExpandButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView", technique: dict, row: int):
        archetype = str(technique.get("archetype", "")).strip()
        emoji = archetype_emoji(archetype)
        level = technique_rank(int(technique.get("level", 1) or 1))
        label = f"{emoji} {str(technique.get('name', '')).strip()} {level}"[:80]
        selected = str(view.expanded_technique_name or "").casefold() == str(technique.get("name", "")).strip().casefold()
        super().__init__(label=label, style=nextcord.ButtonStyle.secondary if selected else nextcord.ButtonStyle.primary, row=row)
        self.manager_view = view
        self.technique_name = str(technique.get("name", "")).strip()

    async def callback(self, interaction: nextcord.Interaction):
        if str(self.manager_view.expanded_technique_name or "").casefold() == self.technique_name.casefold():
            self.manager_view.expanded_technique_name = None
        else:
            self.manager_view.expanded_technique_name = self.technique_name
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class ArchetypeBadgeButton(nextcord.ui.Button):
    def __init__(self, label: str, row: int = 0):
        super().__init__(label=label[:80], style=nextcord.ButtonStyle.secondary, disabled=True, row=row)

    async def callback(self, interaction: nextcord.Interaction):
        return


class EditArchetypesButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__(label="Manage Archetypes", style=nextcord.ButtonStyle.secondary, row=0)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "archetypes"
        self.manager_view.pending_archetypes = list(self.manager_view.selected_archetypes)
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class ManageTechniquesButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__(label="Manage", style=nextcord.ButtonStyle.primary, row=0)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "manage_menu"
        self.manager_view.selected_candidate_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.selected_existing_name = None
        self.manager_view.technique_query = ""
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniquesBackButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView", row: int):
        super().__init__(label="Back", style=nextcord.ButtonStyle.secondary, row=row)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = None
        self.manager_view.selected_candidate_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.selected_existing_name = None
        self.manager_view.technique_query = ""
        self.manager_view.pending_archetypes = list(self.manager_view.selected_archetypes)
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniqueManageActionSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2TechniquesView"):
        options = []
        if len(view.selected_archetypes) < 3:
            options.append(nextcord.SelectOption(label="Add an Archetype", value="archetypes_add"))
        options.extend(
            [
                nextcord.SelectOption(label="Remove an Archetype", value="archetypes_remove"),
                nextcord.SelectOption(label="Add a Technique", value="techniques_add"),
                nextcord.SelectOption(label="Modify a Technique", value="techniques_modify"),
                nextcord.SelectOption(label="Remove a Technique", value="techniques_remove"),
            ]
        )
        super().__init__(
            placeholder="Choose a combat action...",
            min_values=1,
            max_values=1,
            options=options,
            row=4,
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0] or "").strip()
        mapping = {
            "archetypes_add": "archetypes",
            "archetypes_remove": "archetypes",
            "techniques_add": "techniques_add",
            "techniques_modify": "techniques_modify",
            "techniques_remove": "techniques_remove",
        }
        self.manager_view.mode = mapping.get(value, "manage_menu")
        self.manager_view.selected_candidate_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.selected_existing_name = None
        self.manager_view.technique_query = ""
        self.manager_view.pending_archetypes = list(self.manager_view.selected_archetypes)
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniqueSearchModal(nextcord.ui.Modal):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__("Search Techniques")
        self.manager_view = view
        self.query = nextcord.ui.TextInput(
            label="Technique Name",
            placeholder="Type part of a technique name...",
            required=False,
            default_value=str(view.technique_query or ""),
            max_length=100,
        )
        self.add_item(self.query)

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.technique_query = str(self.query.value or "").strip()
        self.manager_view.selected_candidate_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.rebuild()
        await interaction.response.edit_message(embed=self.manager_view.build_embed(), view=self.manager_view)


class TechniqueSearchButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__(label="Search Techniques", style=nextcord.ButtonStyle.secondary, row=1)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(TechniqueSearchModal(self.manager_view))


class ExistingTechniqueSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2TechniquesView", placeholder: str):
        options = []
        for technique in view.current_techniques():
            name = str(technique.get("name", "")).strip()
            archetype = str(technique.get("archetype", "")).strip()
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    emoji=archetype_emoji(archetype),
                    description=(f"{archetype} {technique_rank(int(technique.get('level', 1) or 1))}"[:100] or None),
                    default=str(view.selected_existing_name or "").casefold() == name.casefold(),
                )
            )
        if not options:
            options = [nextcord.SelectOption(label="No techniques assigned", value="__none__")]
        super().__init__(
            placeholder=placeholder,
            min_values=1,
            max_values=1,
            options=options,
            row=2,
            disabled=options[0].value == "__none__",
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0] or "").strip()
        self.manager_view.selected_existing_name = None if value == "__none__" else value
        technique = self.manager_view.get_existing_selected_technique()
        self.manager_view.selected_candidate_level = int(technique.get("level", 1) or 1) if technique else None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class ArchetypeMultiSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2TechniquesView"):
        current = {name.casefold() for name in view.pending_archetypes}
        options = [
            nextcord.SelectOption(
                label=name,
                value=name,
                emoji=archetype_emoji(name),
                default=name.casefold() in current,
            )
            for name in ARCHETYPE_ORDER
        ]
        super().__init__(
            placeholder="Choose up to 3 archetypes...",
            min_values=0,
            max_values=3,
            options=options,
            row=1,
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.pending_archetypes = list(self.values)
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class ApplyArchetypesButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__(label="Apply Archetypes", style=nextcord.ButtonStyle.success, row=2)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.selected_archetypes = list(self.manager_view.pending_archetypes[:3])
        update_v2_profile_record(
            str(self.manager_view.record.get("Name", "")).strip(),
            archetypes=self.manager_view.selected_archetypes,
        )
        self.manager_view.mode = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniqueCandidateSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2TechniquesView"):
        options = []
        for technique in view.available_candidate_techniques()[:25]:
            name = str(technique.get("name", "")).strip()
            archetype = str(technique.get("archetype", "")).strip()
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    emoji=archetype_emoji(archetype),
                    description=(archetype[:100] or None),
                    default=str(view.selected_candidate_name or "").casefold() == name.casefold(),
                )
            )
        if not options:
            label = "No matches found" if view.technique_query else "Search for a technique first"
            options = [nextcord.SelectOption(label=label, value="__none__")]
        super().__init__(
            placeholder="Choose a technique...",
            min_values=1,
            max_values=1,
            options=options,
            row=2,
            disabled=options[0].value == "__none__",
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0] or "").strip()
        self.manager_view.selected_candidate_name = None if value == "__none__" else value
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class TechniqueLevelSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "CharacterV2TechniquesView"):
        options = [
            nextcord.SelectOption(label="Level I", value="1", default=str(view.selected_candidate_level or "") == "1"),
            nextcord.SelectOption(label="Level II", value="2", default=str(view.selected_candidate_level or "") == "2"),
            nextcord.SelectOption(label="Level III", value="3", default=str(view.selected_candidate_level or "") == "3"),
        ]
        super().__init__(
            placeholder="Choose known levels...",
            min_values=1,
            max_values=1,
            options=options,
            row=3,
            disabled=not bool(view.selected_candidate_name),
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.selected_candidate_level = int(str(self.values[0] or "1"))
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class AddTechniqueButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        if view.mode == "techniques_modify":
            disabled = not bool(view.selected_existing_name) or not bool(view.selected_candidate_level)
            label = "Modify Technique"
        else:
            disabled = not bool(view.selected_candidate_name) or not bool(view.selected_candidate_level)
            label = "Add Technique"
        super().__init__(label=label, style=nextcord.ButtonStyle.success, row=4, disabled=disabled)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        if self.manager_view.mode == "techniques_modify":
            technique_name = str(self.manager_view.selected_existing_name or "").strip()
        else:
            technique_name = str(self.manager_view.selected_candidate_name or "").strip()
        level = int(self.manager_view.selected_candidate_level or 0)
        if not technique_name or not level:
            await interaction.response.send_message("Choose a technique and its known level first.", ephemeral=True)
            return
        try:
            self.manager_view.cog.set_technique_on_sheet(
                self.manager_view.record,
                technique_name,
                level,
            )
        except Exception as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        self.manager_view.mode = None
        self.manager_view.expanded_technique_name = technique_name
        self.manager_view.selected_candidate_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.selected_existing_name = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class RemoveTechniqueButton(nextcord.ui.Button):
    def __init__(self, view: "CharacterV2TechniquesView"):
        super().__init__(
            label="Remove Technique",
            style=nextcord.ButtonStyle.danger,
            row=4,
            disabled=not bool(view.selected_existing_name),
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        technique_name = str(self.manager_view.selected_existing_name or "").strip()
        if not technique_name:
            await interaction.response.send_message("Select a technique first.", ephemeral=True)
            return
        try:
            self.manager_view.cog.remove_technique_from_sheet(
                self.manager_view.record,
                technique_name,
            )
        except Exception as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if str(self.manager_view.expanded_technique_name or "").casefold() == technique_name.casefold():
            self.manager_view.expanded_technique_name = None
        self.manager_view.mode = None
        self.manager_view.selected_existing_name = None
        self.manager_view.selected_candidate_level = None
        self.manager_view.rebuild()
        await self.manager_view.redraw(interaction)


class CharacterV2TechniquesView(CharacterV2CloseView):
    def __init__(self, cog: CharacterV2, requester_id: int, record: dict):
        super().__init__(requester_id, "Close Combat")
        self.cog = cog
        self.record = dict(record)
        self.mode: Optional[str] = None
        self.expanded_technique_name: Optional[str] = None
        self.selected_candidate_name: Optional[str] = None
        self.selected_existing_name: Optional[str] = None
        self.selected_candidate_level: Optional[int] = None
        self.technique_query: str = ""
        self.pending_archetypes: list[str] = []
        self.selected_archetypes: list[str] = []
        _profile, techniques = self.load_data()
        self.selected_archetypes = self.cog.get_v2_archetypes(self.record)
        self.pending_archetypes = list(self.selected_archetypes)
        self.rebuild()

    def load_data(self):
        profile = self.cog.ensure_v2_profile(self.record)
        techniques = self.cog.get_v2_techniques(self.record)
        return profile, techniques

    def current_techniques(self) -> list[dict]:
        _values, techniques = self.load_data()
        return techniques

    def available_candidate_techniques(self) -> list[dict]:
        _values, techniques = self.load_data()
        current_names = {str(entry.get("name", "")).strip().casefold() for entry in techniques}
        allowed_archetypes = {name.casefold() for name in self.selected_archetypes}
        query = str(self.technique_query or "").strip().casefold()
        result = []
        for entry in self.cog.list_all_techniques():
            name = str(entry.get("name", "")).strip()
            archetype = str(entry.get("archetype", "")).strip()
            if not name or name.casefold() in current_names:
                continue
            if allowed_archetypes and archetype.casefold() not in allowed_archetypes:
                continue
            if query and query not in name.casefold():
                continue
            result.append(entry)
        return result

    def get_expanded_technique(self) -> Optional[dict]:
        _values, techniques = self.load_data()
        target = str(self.expanded_technique_name or "").strip().casefold()
        if not target:
            return None
        return next((entry for entry in techniques if str(entry.get("name", "")).strip().casefold() == target), None)

    def get_existing_selected_technique(self) -> Optional[dict]:
        target = str(self.selected_existing_name or "").strip().casefold()
        if not target:
            return None
        return next((entry for entry in self.current_techniques() if str(entry.get("name", "")).strip().casefold() == target), None)

    def build_technique_detail_text(self, technique: dict, up_to_level: int) -> str:
        parts = []
        for level in range(1, max(1, min(3, int(up_to_level or 1))) + 1):
            level_name = str(technique.get(f"level_{level}_name", "")).strip()
            level_description = str(technique.get(f"level_{level}_description", "")).strip()
            if not level_name and not level_description:
                continue
            parts.append(f"**{roman_level(level)}. {level_name or 'Unnamed Level'}**")
            if level_description:
                parts.append(level_description)
            parts.append("")
        return "\n".join(parts).strip() or "*No technique details are available for that level.*"

    def build_embed(self) -> nextcord.Embed:
        _profile, techniques = self.load_data()
        current_levels, max_levels = self.cog.get_v2_technique_limit(self.record, techniques)
        name = str(self.record.get("Name", "")).strip() or "Unnamed"
        embed = nextcord.Embed(
            title=f"STRUCTURED COMBAT // {name.upper()}",
            color=parse_color(self.record.get("Embed Color", "#FF0000")),
        )
        image = str(self.record.get("Image", "")).strip()
        if image:
            embed.set_thumbnail(url=image)
        archetype_text = "  ".join(
            f"{archetype_emoji(archetype)} **{archetype}**" for archetype in self.selected_archetypes
        ) or "*No archetypes selected.*"
        embed.description = f"**Archetypes:** {archetype_text}"
        embed.add_field(
            name=f"TECHNIQUES {current_levels}/{max_levels}",
            value="*Choose a technique button below to expand its details.*" if techniques else "*No techniques are currently assigned.*",
            inline=False,
        )

        if self.mode == "archetypes":
            current = ", ".join(self.selected_archetypes) or "None"
            pending = ", ".join(self.pending_archetypes) or "None"
            embed.add_field(
                name="Manage Archetypes",
                value=f"**Current:** {current}\n**Pending:** {pending}\nChoose up to 3 archetypes.",
                inline=False,
            )
        elif self.mode in {"techniques_add", "techniques_modify", "techniques_remove", "manage_menu"}:
            lines = [
                f"**Mode:** {self.mode.replace('_', ' ').title() if self.mode else 'None'}",
            ]
            if self.mode == "techniques_add":
                lines.extend(
                    [
                        f"**Allowed Archetypes:** {', '.join(self.selected_archetypes) or 'All'}",
                        f"**Search:** {self.technique_query or 'None'}",
                        f"**Selected Technique:** {self.selected_candidate_name or 'None'}",
                        f"**Known Level:** {roman_level(self.selected_candidate_level) if self.selected_candidate_level else 'None'}",
                    ]
                )
            elif self.mode in {"techniques_modify", "techniques_remove"}:
                lines.extend(
                    [
                        f"**Selected Technique:** {self.selected_existing_name or 'None'}",
                        f"**Known Level:** {roman_level(self.selected_candidate_level) if self.selected_candidate_level else 'None'}",
                    ]
                )
            if self.mode == "techniques_add" and self.selected_candidate_name and self.selected_candidate_level:
                entry = get_technique(self.selected_candidate_name) or {}
                lines.append("")
                lines.append(self.build_technique_detail_text(entry, self.selected_candidate_level))
            elif self.mode == "techniques_modify" and self.selected_existing_name and self.selected_candidate_level:
                entry = get_technique(self.selected_existing_name) or {}
                lines.append("")
                lines.append(self.build_technique_detail_text(entry, self.selected_candidate_level))
            embed.add_field(name="Manage Techniques", value="\n".join(lines).strip(), inline=False)

        expanded = self.get_expanded_technique()
        if expanded:
            archetype = str(expanded.get("archetype", "")).strip()
            label = f"{archetype_emoji(archetype)} {str(expanded.get('name', '')).upper()} {roman_level(int(expanded.get('level', 1) or 1))}"
            embed.add_field(
                name=label[:256],
                value=self.build_technique_detail_text(expanded, int(expanded.get("level", 1) or 1)),
                inline=False,
            )
        return embed

    def rebuild(self):
        self.clear_items()
        if self.mode == "archetypes":
            for archetype in self.selected_archetypes[:3]:
                self.add_item(ArchetypeBadgeButton(f"{archetype_emoji(archetype)} {archetype}", row=0))
            self.add_item(ManageTechniquesButton(self))
            self.add_item(ArchetypeMultiSelect(self))
            self.add_item(ApplyArchetypesButton(self))
            self.add_item(TechniquesBackButton(self, row=3))
            self.add_item(self.close_button)
            return

        if self.mode == "manage_menu":
            for archetype in self.selected_archetypes[:3]:
                self.add_item(ArchetypeBadgeButton(f"{archetype_emoji(archetype)} {archetype}", row=0))
            self.add_item(ManageTechniquesButton(self))
            for index, technique in enumerate(self.current_techniques()):
                row = 1 + (index // 5)
                if row > 3:
                    row = 3
                self.add_item(TechniqueExpandButton(self, technique, row=row))
            self.add_item(TechniqueManageActionSelect(self))
            self.add_item(self.close_button)
            return

        if self.mode == "techniques_add":
            for archetype in self.selected_archetypes[:3]:
                self.add_item(ArchetypeBadgeButton(f"{archetype_emoji(archetype)} {archetype}", row=0))
            self.add_item(ManageTechniquesButton(self))
            self.add_item(TechniqueSearchButton(self))
            self.add_item(TechniqueCandidateSelect(self))
            self.add_item(TechniqueLevelSelect(self))
            self.add_item(AddTechniqueButton(self))
            self.add_item(TechniquesBackButton(self, row=4))
            self.add_item(self.close_button)
            return

        if self.mode in {"techniques_modify", "techniques_remove"}:
            for archetype in self.selected_archetypes[:3]:
                self.add_item(ArchetypeBadgeButton(f"{archetype_emoji(archetype)} {archetype}", row=0))
            self.add_item(ManageTechniquesButton(self))
            placeholder = "Select a technique to modify..." if self.mode == "techniques_modify" else "Select a technique to remove..."
            self.add_item(ExistingTechniqueSelect(self, placeholder))
            if self.mode == "techniques_modify":
                self.add_item(TechniqueLevelSelect(self))
                self.add_item(AddTechniqueButton(self))
            else:
                self.add_item(RemoveTechniqueButton(self))
            self.add_item(TechniquesBackButton(self, row=4))
            self.add_item(self.close_button)
            return

        _values, techniques = self.load_data()
        for archetype in self.selected_archetypes[:3]:
            self.add_item(ArchetypeBadgeButton(f"{archetype_emoji(archetype)} {archetype}", row=0))
        self.add_item(ManageTechniquesButton(self))

        for index, technique in enumerate(techniques):
            row = 1 + (index // 5)
            if row > 4:
                row = 4
            self.add_item(TechniqueExpandButton(self, technique, row=row))

        self.add_item(ManageTechniquesButton(self))
        self.add_item(self.close_button)

    async def redraw(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

def setup(bot):
    bot.add_cog(CharacterV2(bot))

