import asyncio
import json
import random
import re
import secrets
from typing import Optional
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands

from character_storage import get_character_record, list_character_records, list_owned_characters, upsert_character_record
from character_repository import spend_character_influence
try:
    from character_v2_storage import get_profile as get_v2_character_profile
except ImportError:
    get_v2_character_profile = None
try:
    from cogs.character_v2_dawn.combat_storage import get_active_character as get_active_dawn_character_row
except ImportError:
    try:
        from character_v2_dawn.combat_storage import get_active_character as get_active_dawn_character_row
    except ImportError:
        get_active_dawn_character_row = None


ROLL_ICON_URL = "https://cdn-icons-png.flaticon.com/512/1804/1804046.png"
ROLL_EMBED_COLOR = 0xFF7A00
INFLUENCE_ICON_URL = "https://i.imgur.com/wwOykDE.png"
INFLUENCE_EMBED_COLOR = 0x8B5CF6
SUPERVISOR_ROLE_ID = 1488146586755272736
DIRECTOR_ROLE_ID = 1488146586755272738
IS_COMPONENTS_V2 = 1 << 15
HIT_THRESHOLD = 4
ALL_OUT_HIT_THRESHOLD = 3
DEFAULT_CRIT_THRESHOLD = 6
ALL_OUT_CRIT_THRESHOLD = 5
ALL_OUT_INFLUENCE_COST = 1
GO_ALL_OUT_TIMEOUT = 86400
BONUS_CRIT_5_6 = "crit on 5-6"
NO_CRIT = "no crit"
RNG = random.SystemRandom()
EFFORT_TECHNIQUE_NAME = "Struggler"
ROLL_V2_CRIT_5_6 = "crit_5_6"
ROLL_V2_NO_CRIT = "no_crit"
ROLL_V2_BONUS_DAMAGE = "bonus_damage_from_crits"
ROLL_V2_TITANIC_HEAVE = "titanic_heave"

ROLL_V2_CRIT_5_OPTION_VALUES = {
    ROLL_V2_CRIT_5_6,
}
ROLL_V2_BONUS_DAMAGE_OPTION_VALUES = {
    ROLL_V2_BONUS_DAMAGE,
}
ROLL_PANEL_STATE_PATH = Path("runtime/roll_panel_states.json")
ROLL_PANEL_STATE_TTL_SECONDS = GO_ALL_OUT_TIMEOUT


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
    return {"type": 10, "content": text}


def build_separator() -> dict:
    return {"type": 14, "divider": True, "spacing": 1}


def build_thumbnail(url: str) -> dict:
    return {
        "type": 11,
        "media": {
            "url": str(url or "").strip(),
        },
    }


def user_is_roll_staff(member: nextcord.abc.User | nextcord.Member) -> bool:
    if not isinstance(member, nextcord.Member):
        return False
    return any(role.id in {SUPERVISOR_ROLE_ID, DIRECTOR_ROLE_ID} for role in member.roles)


def get_influence_value(record: dict) -> int:
    raw = str(record.get("Influence", "1") or "1").strip()
    try:
        return int(raw)
    except ValueError:
        return 1


def format_die_result(result: int, *, crit_threshold: int) -> str:
    if result >= crit_threshold:
        return f"**`{result}`**"
    return str(result)


def roll_v2_option_catalog() -> list[dict]:
    return [
        {
            "label": "Crit on 5-6",
            "value": ROLL_V2_CRIT_5_6,
            "description": "Crit on 5-6 instead of only 6.",
        },
        {
            "label": "Disable Crits",
            "value": ROLL_V2_NO_CRIT,
            "description": "Do not roll additional dice from crits",
        },
        {
            "label": "Deal additional damage equal to Crits Rolled",
            "value": ROLL_V2_BONUS_DAMAGE,
            "description": "Sniper 3 / Spellblade 2 / any other technique that lists this",
        },
        {
            "label": "Dragonslayer III // Titanic Heave",
            "value": ROLL_V2_TITANIC_HEAVE,
            "description": "Treat all rolled dice as Hits.",
            "technique_name": "Dragonslayer",
            "required_level": 3,
        },
    ]


def get_roll_v2_option_definition(value: str) -> Optional[dict]:
    target = str(value or "").strip()
    if not target:
        return None
    for option in roll_v2_option_catalog():
        if str(option.get("value", "")).strip() == target:
            return dict(option)
    return None


def roll_v2_option_labels(selected_values: list[str]) -> list[str]:
    selected_keys = {str(value) for value in list(selected_values or [])}
    labels: list[str] = []
    for option in roll_v2_option_catalog():
        if option["value"] in selected_keys:
            labels.append(str(option["label"]))
    return labels


def build_roll_v2_select_options(selected_values: list[str]) -> list[dict]:
    selected_keys = {str(value) for value in list(selected_values or [])}
    options: list[dict] = []
    for option in roll_v2_option_catalog():
        select_option = {
            "label": str(option.get("label", ""))[:100],
            "value": str(option.get("value", ""))[:100],
            "description": str(option.get("description", ""))[:100],
        }
        if select_option["value"] in selected_keys:
            select_option["default"] = True
        options.append(select_option)
    return options


def roll_v2_option_display_text(selected_value: str) -> str:
    value = str(selected_value or "").strip()
    if value == ROLL_V2_BONUS_DAMAGE:
        return "Deal additional damage equal to Crits Rolled (`Sniper 3`; `Spellblade 2`)"
    if value == ROLL_V2_TITANIC_HEAVE:
        return "`Dragonslayer III // Titanic Heave`"
    if value == ROLL_V2_CRIT_5_6:
        return "`Crit on 5-6`"
    if value == ROLL_V2_NO_CRIT:
        return "`Disable Crits`"
    return f"`{value}`"


def summarize_roll_v2_options(selected_values: list[str]) -> str:
    selected = list(selected_values or [])
    if not selected:
        return ""
    return "; ".join(roll_v2_option_display_text(value) for value in selected)


def normalize_roll_v2_options(selected_values: list[str]) -> tuple[Optional[list[str]], Optional[str]]:
    values = []
    seen: set[str] = set()
    for raw_value in list(selected_values or []):
        value = str(raw_value or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        values.append(value)
    selected = set(values)
    if ROLL_V2_NO_CRIT in selected and (selected & ROLL_V2_CRIT_5_OPTION_VALUES):
        return None, "You cannot select both `Disable Crits` and a `Crit on 5-6` option."
    return values, None


def resolve_active_dawn_character_name(guild_id: int, user_id: int) -> str:
    if get_active_dawn_character_row is None:
        return ""
    try:
        scoped = get_active_dawn_character_row(int(guild_id or 0), int(user_id or 0))
    except Exception:
        scoped = None
    if scoped and str((scoped or {}).get("character_name", "")).strip():
        return str(scoped.get("character_name", "")).strip()
    if int(guild_id or 0):
        try:
            fallback = get_active_dawn_character_row(0, int(user_id or 0))
        except Exception:
            fallback = None
        if fallback and str((fallback or {}).get("character_name", "")).strip():
            return str(fallback.get("character_name", "")).strip()
    return ""


def build_roll_v2_technique_status_message(*, guild_id: int, user_id: int, selected_values: list[str]) -> str:
    technique_options = []
    for value in list(selected_values or []):
        option = get_roll_v2_option_definition(str(value))
        if option and str(option.get("technique_name", "")).strip():
            technique_options.append(option)
    if not technique_options:
        return ""
    active_character_name = resolve_active_dawn_character_name(int(guild_id or 0), int(user_id or 0))
    if not active_character_name:
        lines = [
            "No active DAWN character is currently set.",
            "Groundwork only: these technique options are not enforced yet.",
        ]
        return "\n".join(lines)
    lines = [
        f"**Active DAWN Character:** `{active_character_name}`",
        "Groundwork only: these technique options are not enforced yet.",
        "",
    ]
    for option in technique_options:
        technique_name = str(option.get("technique_name", "")).strip()
        required_level = max(1, int(option.get("required_level", 1) or 1))
        current_level = get_character_technique_level(active_character_name, technique_name)
        status_text = "has it" if current_level >= required_level else "does not have it"
        lines.append(
            f"- {roll_v2_option_display_text(str(option.get('value', '')))}: {status_text} (`{current_level}/{required_level}`)"
        )
    return "\n".join(lines)


def count_roll_crits(results: list[int], *, crit_threshold: Optional[int]) -> int:
    if crit_threshold is None:
        return 0
    return sum(1 for result in list(results or []) if int(result) >= crit_threshold)


def get_character_technique_level(character_name: str, technique_name: str) -> int:
    if get_v2_character_profile is None:
        return 0
    try:
        profile = get_v2_character_profile(character_name)
    except Exception:
        return 0
    if not profile:
        return 0
    target = str(technique_name or "").strip().casefold()
    for entry in list(profile.get("techniques") or []):
        if str((entry or {}).get("name", "")).strip().casefold() != target:
            continue
        try:
            return max(0, int((entry or {}).get("level", 0) or 0))
        except Exception:
            return 0
    return 0


def get_effort_candidates(owner_user_id: int) -> list[dict]:
    candidates: list[dict] = []
    for record in list_owned_characters(owner_user_id):
        name = str(record.get("Name", "")).strip()
        if not name:
            continue
        if get_character_technique_level(name, EFFORT_TECHNIQUE_NAME) >= 1:
            candidates.append(dict(record))
    return candidates


def apply_effort_to_roll(
    results: list[int],
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
) -> tuple[list[int], int, int, Optional[dict]]:
    adjusted_results = [int(result) for result in list(results or [])]
    try:
        converted_index = adjusted_results.index(1)
    except ValueError:
        hits = sum(1 for result in adjusted_results if result >= hit_threshold)
        return adjusted_results, hits, 0, None

    adjusted_results[converted_index] = 6
    extra_results: list[int] = []
    pending = 1
    exploded_dice = 1
    while pending > 0:
        pending -= 1
        result = RNG.randint(1, 6)
        adjusted_results.append(result)
        extra_results.append(result)
        if crit_threshold is not None and result >= crit_threshold:
            pending += 1
            exploded_dice += 1
    hits = sum(1 for result in adjusted_results if result >= hit_threshold)
    conversion = {
        "index": converted_index,
        "from": 1,
        "to": 6,
        "extra_results": extra_results,
    }
    return adjusted_results, hits, exploded_dice, conversion


def format_roll_result_text(
    results: list[int],
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
    effort_conversion: Optional[dict] = None,
    all_hits: bool = False,
) -> str:
    parts: list[str] = []
    converted_index = int((effort_conversion or {}).get("index", -1))
    converted_to = int((effort_conversion or {}).get("to", 0)) if effort_conversion else 0
    for index, result in enumerate(results):
        if effort_conversion is not None and index == converted_index:
            if crit_threshold is not None and converted_to >= crit_threshold:
                parts.append(f"~~1~~ → **`{converted_to}`**")
            else:
                parts.append(f"~~1~~ → `{converted_to}`")
            continue
        if not all_hits and int(result) < hit_threshold:
            parts.append(f"~~{result}~~")
        elif crit_threshold is not None:
            parts.append(format_die_result(int(result), crit_threshold=crit_threshold))
        else:
            parts.append(str(result))
    return ", ".join(parts)


def roll_dawn_pool(dice_count: int, *, crit_threshold: int) -> tuple[list[int], int, int]:
    return roll_dawn_pool_with_hit_threshold(
        dice_count,
        crit_threshold=crit_threshold,
        hit_threshold=HIT_THRESHOLD,
    )


def roll_dawn_pool_with_hit_threshold(
    dice_count: int,
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
) -> tuple[list[int], int, int]:
    return roll_dawn_pool_with_options(
        dice_count,
        crit_threshold=crit_threshold,
        hit_threshold=hit_threshold,
        explode_crits=crit_threshold is not None,
        all_hits=False,
    )


def roll_dawn_pool_with_options(
    dice_count: int,
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
    explode_crits: bool,
    all_hits: bool,
) -> tuple[list[int], int, int]:
    pending = max(0, dice_count)
    results: list[int] = []
    hits = 0
    exploded_dice = 0

    while pending > 0:
        pending -= 1
        result = RNG.randint(1, 6)
        results.append(result)
        if all_hits or result >= hit_threshold:
            hits += 1
        if explode_crits and crit_threshold is not None and result >= crit_threshold:
            pending += 1
            exploded_dice += 1

    return results, hits, exploded_dice


def parse_thread_id(raw_value: str) -> Optional[int]:
    value = str(raw_value or "").strip()
    if not value:
        return None
    mention_match = re.fullmatch(r"<#(\d+)>", value)
    if mention_match:
        return int(mention_match.group(1))
    if value.isdigit():
        return int(value)
    link_match = re.search(r"discord\.com/channels/\d+/(\d+)", value, re.IGNORECASE)
    if link_match:
        return int(link_match.group(1))
    return None


def build_thread_url(raw_value: str) -> str:
    value = str(raw_value or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value
    thread_id = parse_thread_id(value)
    if thread_id:
        return f"https://discord.com/channels/@me/{thread_id}"
    return ""


def parse_roll_state_from_embed(embed: nextcord.Embed) -> Optional[tuple[int, int, int]]:
    description = str(embed.description or "")
    rolling_match = re.search(r"\*\*Rolling:\*\*\s*`(\d+)d6`(?:\s*([+-]\d+)\s+(?:advantage|disadvantage))?", description)
    total_match = re.search(r"\*\*Total:\*\*\s*`\d+`(?:\s*([+-]\d+)\s*=\s*`-?\d+`)?", description)
    if not rolling_match:
        return None
    requested_dice_count = int(rolling_match.group(1))
    dice_delta = int(rolling_match.group(2) or "0")
    rolled_dice_count = max(1, requested_dice_count + dice_delta)
    flat_modifier = int(total_match.group(1) or "0") if total_match else 0
    return requested_dice_count, rolled_dice_count, flat_modifier


def has_go_all_out_button(message: nextcord.Message) -> bool:
    return any(
        getattr(component, "custom_id", None) == "dawn_roll_go_all_out"
        for row in getattr(message, "components", [])
        for component in row.children
    )


def build_roll_embed(
    *,
    roller: nextcord.abc.User,
    requested_dice_count: int,
    rolled_dice_count: int,
    flat_modifier: int,
    crit_threshold: Optional[int],
    results: list[int],
    rolled_hits: int,
    exploded_dice: int,
    dice_modifier_label: Optional[str] = None,
    all_out_character: Optional[str] = None,
    all_out_remaining_influence: Optional[int] = None,
    all_out_record: Optional[dict] = None,
    effort_character: Optional[str] = None,
    effort_record: Optional[dict] = None,
    effort_conversion: Optional[dict] = None,
    hit_threshold: int = HIT_THRESHOLD,
) -> nextcord.Embed:
    final_hits = rolled_hits + flat_modifier
    result_text = format_roll_result_text(
        results,
        crit_threshold=crit_threshold,
        hit_threshold=hit_threshold,
        effort_conversion=effort_conversion,
        all_hits=False,
    )
    dice_delta = rolled_dice_count - requested_dice_count
    dice_modifier_text = ""
    if dice_delta > 0:
        dice_modifier_text = f" +{dice_delta} advantage"
    elif dice_delta < 0:
        dice_modifier_text = f" {dice_delta} disadvantage"

    total_text = f"**Total:** `{rolled_hits}`"
    if flat_modifier:
        total_text += f" {flat_modifier:+d} = `{final_hits}`"
    else:
        total_text += f" = `{final_hits}`"

    lines = []
    if all_out_character:
        all_out_name = f"**{all_out_character}**"
        if all_out_record is not None:
            thread_url = build_thread_url(str(all_out_record.get("Character Thread", "")).strip())
            if thread_url:
                all_out_name = f"[**{all_out_character}**]({thread_url})"
        lines.append(
            f"**All Out:** {all_out_name} spent **{ALL_OUT_INFLUENCE_COST}** Influence to reroll this pool."
        )
        if all_out_remaining_influence is not None:
            lines.append(f"**Influence Remaining:** `{all_out_remaining_influence}`")
        lines.append("")
    if effort_character:
        effort_name = f"**{effort_character}**"
        if effort_record is not None:
            thread_url = build_thread_url(str(effort_record.get("Character Thread", "")).strip())
            if thread_url:
                effort_name = f"[**{effort_character}**]({thread_url})"
        lines.append(f"**Struggler I // EFFORT:** {effort_name} treated one result of ~~1~~ as `6`.")
        lines.append("")
    lines.extend(
        [
            f"**Rolling:** `{requested_dice_count}d6`{dice_modifier_text} ({result_text})",
            total_text,
        ]
    )

    embed = nextcord.Embed(
        description="\n".join(lines),
        color=ROLL_EMBED_COLOR,
    )
    embed.set_author(
        name=str(getattr(roller, "display_name", None) or getattr(roller, "name", "Unknown User")),
        icon_url=getattr(getattr(roller, "display_avatar", None), "url", None),
    )
    embed.set_thumbnail(url=ROLL_ICON_URL)
    if crit_threshold is None:
        footer_text = f"Hits are {hit_threshold}+. Crits are disabled for this roll."
    else:
        footer_text = f"Hits are {hit_threshold}+."
    embed.set_footer(text=footer_text)
    return embed


def build_roll_components(
    *,
    roller: nextcord.abc.User,
    requested_dice_count: int,
    rolled_dice_count: int,
    flat_modifier: int,
    crit_threshold: Optional[int],
    results: list[int],
    rolled_hits: int,
    exploded_dice: int,
    dice_modifier_label: Optional[str] = None,
    all_out_character: Optional[str] = None,
    all_out_remaining_influence: Optional[int] = None,
    all_out_record: Optional[dict] = None,
    effort_character: Optional[str] = None,
    effort_record: Optional[dict] = None,
    effort_conversion: Optional[dict] = None,
    hit_threshold: int = HIT_THRESHOLD,
    roll_options_custom_id: Optional[str] = None,
    include_roll_options: bool = True,
    all_out_free: bool = False,
) -> list[dict]:
    final_hits = rolled_hits + flat_modifier
    result_text = format_roll_result_text(
        results,
        crit_threshold=crit_threshold,
        hit_threshold=hit_threshold,
        effort_conversion=effort_conversion,
        all_hits=False,
    )
    dice_delta = rolled_dice_count - requested_dice_count
    dice_modifier_text = ""
    if dice_delta > 0:
        dice_modifier_text = f" +{dice_delta} advantage"
    elif dice_delta < 0:
        dice_modifier_text = f" {dice_delta} disadvantage"

    total_text = f"**Total:** `{rolled_hits}`"
    if flat_modifier:
        total_text += f" {flat_modifier:+d} = `{final_hits}`"
    else:
        total_text += f" = `{final_hits}`"

    lines = [
        f"# DAWN // ROLL",
        f"**Roller:** {str(getattr(roller, 'display_name', None) or getattr(roller, 'name', 'Unknown User'))}",
        "",
    ]
    if all_out_character:
        if all_out_free:
            lines.append(f"**NPC Roll:** **{all_out_character}** rerolled this pool with **Crit on 5-6**.")
        else:
            all_out_name = f"**{all_out_character}**"
            if all_out_record is not None:
                thread_url = build_thread_url(str(all_out_record.get("Character Thread", "")).strip())
                if thread_url:
                    all_out_name = f"[**{all_out_character}**]({thread_url})"
            lines.append(
                f"**All Out:** {all_out_name} spent **{ALL_OUT_INFLUENCE_COST}** Influence to reroll this pool."
            )
            if all_out_remaining_influence is not None:
                lines.append(f"**Influence Remaining:** `{all_out_remaining_influence}`")
        lines.append("")
    if effort_character:
        effort_name = f"**{effort_character}**"
        if effort_record is not None:
            thread_url = build_thread_url(str(effort_record.get("Character Thread", "")).strip())
            if thread_url:
                effort_name = f"[**{effort_character}**]({thread_url})"
        lines.append(f"**Struggler I // EFFORT:** {effort_name} treated one result of ~~1~~ as `6`.")
        lines.append("")
    lines.extend(
        [
            f"**Rolling:** `{requested_dice_count}d6`{dice_modifier_text} ({result_text})",
            total_text,
        ]
    )
    if crit_threshold is None:
        footer_text = f"> Hits are {hit_threshold}+. Crits are disabled for this roll."
    else:
        footer_text = f"> Hits are {hit_threshold}+."
    lines.extend(["", footer_text])

    header_section = {
        "type": 9,
        "components": [build_text("\n".join(lines))],
    }
    if str(ROLL_ICON_URL).strip():
        header_section["accessory"] = build_thumbnail(ROLL_ICON_URL)
    children: list[dict] = [header_section]
    if include_roll_options and roll_options_custom_id:
        children.extend(
            [
                build_separator(),
                {
                    "type": 1,
                    "components": [
                        build_string_select(
                            roll_options_custom_id,
                            "Roll options...",
                            [
                                {
                                    "label": "Go All Out",
                                    "value": "go_all_out",
                                    "description": "Spend 1 Influence to reroll, treating 3+ as hits.",
                                },
                                {
                                    "label": "Struggler I // EFFORT",
                                    "value": "effort",
                                    "description": "Treat one result of 1 as a 6. Struggler only.",
                                }
                            ],
                        )
                    ],
                },
            ]
        )
    return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]


def build_roll_v2_preroll_components(panel_id: str, panel_state: dict) -> list[dict]:
    advantage = max(0, int(panel_state.get("advantage", 0) or 0))
    disadvantage = max(0, int(panel_state.get("disadvantage", 0) or 0))
    requested_dice_count = max(1, int(panel_state.get("requested_dice_count", 1) or 1))
    flat_damage = int(panel_state.get("flat_modifier", 0) or 0)
    selected_options = list(panel_state.get("selected_options", []) or [])
    option_set = {str(value) for value in selected_options}
    rolling_parts = [f"`{requested_dice_count}d6`"]
    if advantage:
        rolling_parts.append(f"+ `{advantage} advantage`")
    if disadvantage:
        rolling_parts.append(f"- `{disadvantage} disadvantage`")
    lines = [
        f"## Rolling: {' '.join(rolling_parts)}",
    ]
    if flat_damage:
        lines.append(f"**Damage:** `{flat_damage}`")
    options_summary = summarize_roll_v2_options(selected_options)
    if options_summary:
        lines.append(f"**Options:** {options_summary}")
    if ROLL_V2_TITANIC_HEAVE in option_set:
        lines.extend(["", "**`Dragonslayer III // Titanic Heave`:** All rolled dice will count as Hits."])
    children: list[dict] = [
        {
            "type": 9,
            "components": [build_text("\n".join(lines))],
            "accessory": build_thumbnail(ROLL_ICON_URL),
        },
        build_separator(),
        {
            "type": 1,
            "components": [
                build_string_select(
                    f"dawn_rollv2:options:{panel_id}",
                    "Crit and Damage Options...",
                    build_roll_v2_select_options(selected_options),
                    min_values=0,
                    max_values=len(roll_v2_option_catalog()),
                )
            ],
        },
        {
            "type": 1,
            "components": [
                build_interactive_button("Dice Rolled", f"dawn_rollv2:edit:dice:{panel_id}", 2),
                build_interactive_button("Advantage", f"dawn_rollv2:edit:advantage:{panel_id}", 2),
                build_interactive_button("Disadvantage", f"dawn_rollv2:edit:disadvantage:{panel_id}", 2),
                build_interactive_button("Damage", f"dawn_rollv2:edit:flat:{panel_id}", 2),
            ],
        },
        {
            "type": 1,
            "components": [
                build_interactive_button("Submit", f"dawn_rollv2:submit:{panel_id}", 3),
                build_interactive_button("Cancel", f"dawn_rollv2:cancel:{panel_id}", 4),
            ],
        },
    ]
    return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]


def build_roll_v2_result_components(
    *,
    roller: nextcord.abc.User,
    requested_dice_count: int,
    rolled_dice_count: int,
    advantage: int,
    disadvantage: int,
    flat_modifier: int,
    crit_threshold: Optional[int],
    results: list[int],
    rolled_hits: int,
    exploded_dice: int,
    crit_count: int,
    bonus_damage: int,
    selected_options: list[str],
    all_hits: bool,
    hit_threshold: int = HIT_THRESHOLD,
    roll_options_custom_id: Optional[str] = None,
) -> list[dict]:
    result_text = format_roll_result_text(
        results,
        crit_threshold=crit_threshold,
        hit_threshold=hit_threshold,
        all_hits=all_hits,
    )
    option_set = {str(value) for value in list(selected_options or [])}
    rolling_parts = [f"`{requested_dice_count}d6`"]
    if advantage or disadvantage:
        if advantage:
            rolling_parts.append(f"+ `{advantage} advantage`")
        if disadvantage:
            rolling_parts.append(f"- `{disadvantage} disadvantage`")
    rolled_suffix_parts: list[str] = []
    if flat_modifier:
        rolled_suffix_parts.append(f"+ `{flat_modifier} damage`")
    if bonus_damage:
        rolled_suffix_parts.append(f"+ `{bonus_damage} damage from crits`")
    rolled_line = f"## Rolled: ({result_text})"
    if rolled_suffix_parts:
        rolled_line += " " + " ".join(rolled_suffix_parts)
    rolled_line += f" = `{rolled_hits}` Hits"
    lines = [
        f"**Roller:** <@{int(getattr(roller, 'id', 0) or 0)}>",
        "",
        f"### Rolling: {' '.join(rolling_parts)}",
        rolled_line,
    ]
    options_summary = summarize_roll_v2_options(selected_options)
    if options_summary:
        lines.extend(["", f"**Options:** {options_summary}"])
    notes: list[str] = []
    if all_hits:
        notes.append("`Dragonslayer III // Titanic Heave` treated all rolled dice as Hits.")
    if crit_threshold is None:
        notes.append("Crits were disabled for this roll.")
    if notes:
        lines.extend(["", *[f"> {note}" for note in notes]])
    children: list[dict] = [
        {
            "type": 9,
            "components": [build_text("\n".join(lines))],
            "accessory": build_thumbnail(ROLL_ICON_URL),
        },
    ]
    if roll_options_custom_id:
        children.extend(
            [
                build_separator(),
                {
                    "type": 1,
                    "components": [
                        build_string_select(
                            roll_options_custom_id,
                            "Roll options...",
                            [
                                {
                                    "label": "Go All Out",
                                    "value": "go_all_out",
                                    "description": "Spend 1 Influence to reroll, treating 3+ as hits.",
                                },
                                {
                                    "label": "Struggler I // EFFORT",
                                    "value": "effort",
                                    "description": "Treat one result of 1 as a 6. Struggler only.",
                                },
                            ],
                        )
                    ],
                },
            ]
        )
    return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]


class RollV2ValueModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "DawnRollCog",
        panel_id: str,
        field_key: str,
        label: str,
        current_value: int,
        *,
        min_value: int,
        max_value: int,
    ):
        super().__init__(f"Adjust {label}")
        self.cog = cog
        self.panel_id = panel_id
        self.field_key = field_key
        self.min_value = int(min_value)
        self.max_value = int(max_value)
        self.value_input = nextcord.ui.TextInput(
            label=label,
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(int(current_value)),
            max_length=5,
            placeholder=str(int(current_value)),
        )
        self.add_item(self.value_input)

    async def callback(self, interaction: nextcord.Interaction):
        panel_state = self.cog._roll_v2_panel_states.get(self.panel_id)
        if not panel_state:
            await interaction.response.send_message("This roll setup is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can update this roll setup.", ephemeral=True)
            return
        raw_value = str(self.value_input.value or "").strip()
        try:
            parsed_value = int(raw_value)
        except ValueError:
            await interaction.response.send_message("Enter a whole number.", ephemeral=True)
            return
        if parsed_value < self.min_value or parsed_value > self.max_value:
            await interaction.response.send_message(
                f"{self.value_input.label} must be between {self.min_value} and {self.max_value}.",
                ephemeral=True,
            )
            return
        panel_state[self.field_key] = parsed_value
        self.cog._roll_v2_panel_states[self.panel_id] = panel_state
        await interaction.response.defer(ephemeral=True)
        await self.cog.refresh_roll_v2_panel_message(self.panel_id)


class AllOutCharacterSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "AllOutSpendView"):
        self.roll_view = view
        options: list[nextcord.SelectOption] = []
        for record in view.owned_characters[:25]:
            name = str(record.get("Name", "")).strip()
            influence = get_influence_value(record)
            if not name:
                continue
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    description=f"Influence: {influence}",
                )
            )
        super().__init__(
            placeholder="Select a character to spend Influence from",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        selected_name = str(self.values[0] or "").strip()
        self.roll_view.selected_name = selected_name
        record = self.roll_view.get_selected_record()
        if record is None:
            await interaction.response.send_message("That character could not be found.", ephemeral=True)
            return
        influence = get_influence_value(record)
        self.roll_view.confirm_button.disabled = influence < ALL_OUT_INFLUENCE_COST
        await interaction.response.edit_message(embed=self.roll_view.build_embed(), view=self.roll_view)


class AllOutSpendView(nextcord.ui.View):
    def __init__(
        self,
        cog: "DawnRollCog",
        requester_id: int,
        requested_dice_count: int,
        rolled_dice_count: int,
        flat_modifier: int,
        dice_modifier_label: Optional[str],
        crit_threshold: Optional[int],
    ):
        super().__init__(timeout=GO_ALL_OUT_TIMEOUT)
        self.cog = cog
        self.requester_id = requester_id
        self.requested_dice_count = requested_dice_count
        self.rolled_dice_count = rolled_dice_count
        self.flat_modifier = flat_modifier
        self.dice_modifier_label = dice_modifier_label
        self.crit_threshold = crit_threshold
        self.selected_name: Optional[str] = None
        self.owned_characters = [dict(record) for record in list_owned_characters(requester_id)]
        self.select = AllOutCharacterSelect(self)
        self.confirm_button = ConfirmAllOutButton()
        self.cancel_button = CancelAllOutButton()
        self.add_item(self.select)
        self.add_item(self.confirm_button)
        self.add_item(self.cancel_button)
        self.confirm_button.disabled = True

    def get_selected_record(self) -> Optional[dict]:
        if not self.selected_name:
            return None
        selected_key = self.selected_name.strip().lower()
        for record in self.owned_characters:
            if str(record.get("Name", "")).strip().lower() == selected_key:
                return dict(record)
        return None

    def build_embed(self) -> nextcord.Embed:
        lines = [
            "Choose which of your characters should spend **1** Influence to go all out.",
            "",
            "Going all out rerolls this same dice pool with **3+ as Hits** while keeping the original crit behavior.",
        ]
        record = self.get_selected_record()
        if record is not None:
            influence = get_influence_value(record)
            lines.extend(
                [
                    "",
                    f"**Selected Character:** **{record['Name']}**",
                    f"**Current Influence:** `{influence}`",
                ]
            )
            if influence < ALL_OUT_INFLUENCE_COST:
                lines.extend(
                    [
                        "",
                        "This character does not have enough Influence to go all out.",
                    ]
                )
        embed = nextcord.Embed(
            title="DAWN // GO ALL OUT",
            description="\n".join(lines),
            color=ROLL_EMBED_COLOR,
        )
        embed.set_thumbnail(url=ROLL_ICON_URL)
        embed.set_footer(text="Select a character, then confirm or cancel.")
        return embed

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("This reroll prompt is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.clear_items()


class ConfirmAllOutButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Confirm", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: AllOutSpendView = self.view
        record = view.get_selected_record()
        if record is None:
            await interaction.response.send_message("Select a character first.", ephemeral=True)
            return
        live_record = get_character_record(str(record.get("Name", "")).strip())
        if live_record is None:
            await interaction.response.send_message("That character could not be found.", ephemeral=True)
            return
        current_influence = get_influence_value(live_record)
        if current_influence < ALL_OUT_INFLUENCE_COST:
            await interaction.response.send_message(
                "That character does not have enough Influence to go all out.",
                ephemeral=True,
            )
            return

        new_influence = current_influence - ALL_OUT_INFLUENCE_COST
        character_id = str(live_record.get("Character ID", "")).strip()
        if character_id:
            spend_character_influence(character_id, ALL_OUT_INFLUENCE_COST)
        live_record["Influence"] = str(new_influence)
        upsert_character_record(live_record)
        view.cog.update_character_influence_in_sheet(str(live_record.get("Name", "")).strip(), new_influence)

        results, rolled_hits, exploded_dice = roll_dawn_pool_with_hit_threshold(
            view.rolled_dice_count,
            crit_threshold=view.crit_threshold,
            hit_threshold=ALL_OUT_HIT_THRESHOLD,
        )
        public_embed = build_roll_embed(
            roller=interaction.user,
            requested_dice_count=view.requested_dice_count,
            rolled_dice_count=view.rolled_dice_count,
            flat_modifier=view.flat_modifier,
            crit_threshold=view.crit_threshold,
            results=results,
            rolled_hits=rolled_hits,
            exploded_dice=exploded_dice,
            dice_modifier_label=view.dice_modifier_label,
            all_out_character=str(live_record.get("Name", "")).strip(),
            all_out_remaining_influence=new_influence,
            all_out_record=live_record,
            hit_threshold=ALL_OUT_HIT_THRESHOLD,
        )
        reroll_view = GoAllOutView(
            view.cog,
            interaction.user.id,
            view.requested_dice_count,
            view.rolled_dice_count,
            view.flat_modifier,
            view.dice_modifier_label,
            view.crit_threshold,
        )
        reroll_message = await interaction.channel.send(
            embed=public_embed,
            view=reroll_view,
        )
        reroll_view.message = reroll_message
        thread = await view.cog.resolve_character_thread(interaction.guild, live_record)
        if thread is not None:
            try:
                await thread.send(
                    embed=view.cog.build_all_out_thread_embed(
                        actor=interaction.user,
                        record=live_record,
                        remaining_influence=new_influence,
                    )
                )
            except Exception:
                pass
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class CancelAllOutButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class GoAllOutView(nextcord.ui.View):
    def __init__(
        self,
        cog: "DawnRollCog",
        requester_id: int,
        requested_dice_count: int,
        rolled_dice_count: int,
        flat_modifier: int,
        dice_modifier_label: Optional[str],
        crit_threshold: Optional[int],
        *,
        timeout_seconds: Optional[float] = GO_ALL_OUT_TIMEOUT,
    ):
        super().__init__(timeout=timeout_seconds)
        self.cog = cog
        self.requester_id = requester_id
        self.requested_dice_count = requested_dice_count
        self.rolled_dice_count = rolled_dice_count
        self.flat_modifier = flat_modifier
        self.dice_modifier_label = dice_modifier_label
        self.crit_threshold = crit_threshold
        self.message: Optional[nextcord.Message] = None

    @nextcord.ui.button(label="Go All Out", style=nextcord.ButtonStyle.success, custom_id="dawn_roll_go_all_out")
    async def go_all_out(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        try:
            if interaction.user.id != self.requester_id:
                await interaction.response.send_message("Only the original roller can go all out on this result.", ephemeral=True)
                return
            owned_characters = [dict(record) for record in list_owned_characters(interaction.user.id)]
            if not owned_characters:
                await interaction.response.send_message("You do not have any characters available to spend Influence from.", ephemeral=True)
                return
            if not any(get_influence_value(record) >= ALL_OUT_INFLUENCE_COST for record in owned_characters):
                await interaction.response.send_message("None of your characters have enough Influence to go all out.", ephemeral=True)
                return
            view = AllOutSpendView(
                self.cog,
                interaction.user.id,
                self.requested_dice_count,
                self.rolled_dice_count,
                self.flat_modifier,
                self.dice_modifier_label,
                self.crit_threshold,
            )
            await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)
        except Exception:
            try:
                await interaction.response.send_message(
                    "The Go All Out prompt couldn't be opened. Try rolling again.",
                    ephemeral=True,
                )
            except Exception:
                pass

    async def on_timeout(self):
        if self.message is None:
            return
        try:
            await self.message.edit(view=None)
        except Exception:
            pass


class DawnRollCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._registered_roll_views = False
        self._http_session: Optional[aiohttp.ClientSession] = None
        self._roll_panel_states: dict[str, dict] = {}
        self._all_out_panel_states: dict[str, dict] = {}
        self._load_persisted_panel_states()

    @staticmethod
    def _panel_state_now() -> float:
        return datetime.now(timezone.utc).timestamp()

    def _prune_panel_state_bucket(self, bucket: Optional[dict]) -> dict[str, dict]:
        source = bucket if isinstance(bucket, dict) else {}
        now = self._panel_state_now()
        pruned: dict[str, dict] = {}
        for key, value in source.items():
            if not isinstance(value, dict):
                continue
            created_at = float(value.get("created_at") or 0)
            if created_at <= 0:
                created_at = now
            if now - created_at > ROLL_PANEL_STATE_TTL_SECONDS:
                continue
            next_value = dict(value)
            next_value["created_at"] = created_at
            pruned[str(key)] = next_value
        return pruned

    def _persist_panel_states(self):
        try:
            ROLL_PANEL_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "roll": self._prune_panel_state_bucket(self._roll_panel_states),
                "all_out": self._prune_panel_state_bucket(self._all_out_panel_states),
            }
            self._roll_panel_states = dict(payload["roll"])
            self._all_out_panel_states = dict(payload["all_out"])
            ROLL_PANEL_STATE_PATH.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
        except Exception:
            pass

    def _load_persisted_panel_states(self):
        try:
            if not ROLL_PANEL_STATE_PATH.exists():
                return
            payload = json.loads(ROLL_PANEL_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            self._roll_panel_states = {}
            self._all_out_panel_states = {}
            return
        self._roll_panel_states = self._prune_panel_state_bucket((payload or {}).get("roll"))
        self._all_out_panel_states = self._prune_panel_state_bucket((payload or {}).get("all_out"))
        self._persist_panel_states()

    def _store_roll_panel_state(self, panel_id: str, panel_state: dict):
        next_state = dict(panel_state or {})
        next_state["created_at"] = float(next_state.get("created_at") or self._panel_state_now())
        self._roll_panel_states[str(panel_id)] = next_state
        self._persist_panel_states()

    def _store_all_out_panel_state(self, panel_id: str, panel_state: dict):
        next_state = dict(panel_state or {})
        next_state["created_at"] = float(next_state.get("created_at") or self._panel_state_now())
        self._all_out_panel_states[str(panel_id)] = next_state
        self._persist_panel_states()

    def _drop_roll_panel_state(self, panel_id: str):
        self._roll_panel_states.pop(str(panel_id), None)
        self._persist_panel_states()

    def _drop_all_out_panel_state(self, panel_id: str):
        self._all_out_panel_states.pop(str(panel_id), None)
        self._persist_panel_states()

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

    async def cog_load(self):
        await self._ensure_roll_views_registered()

    @commands.Cog.listener()
    async def on_ready(self):
        await self._ensure_roll_views_registered()

    async def _ensure_roll_views_registered(self):
        if self._registered_roll_views:
            return
        await self._register_recent_roll_views()
        self._registered_roll_views = True

    async def _register_recent_roll_views(self):
        return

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
                raise RuntimeError(f"Roll components v2 response failed: {response.status} {body}")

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
                raise RuntimeError(f"Roll components v2 update failed: {response.status} {body}")

    async def send_components_v2_followup(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
        ephemeral: bool = False,
    ) -> dict:
        application_id = getattr(interaction, "application_id", None)
        if not application_id:
            raise RuntimeError("Interaction application id was not available for roll follow-up.")
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction.token}"
        payload = {
            "flags": IS_COMPONENTS_V2 | (64 if ephemeral else 0),
            "components": components,
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            body = await response.json(content_type=None)
            if response.status not in {200, 204}:
                raise RuntimeError(f"Roll components v2 follow-up failed: {response.status} {body}")
            return body if isinstance(body, dict) else {}

    def new_panel_id(self, prefix: str) -> str:
        return f"{prefix}_{secrets.token_hex(4)}"

    def build_roll_message_components(
        self,
        *,
        roller: nextcord.abc.User,
        requested_dice_count: int,
        rolled_dice_count: int,
        flat_modifier: int,
        crit_threshold: Optional[int],
        results: list[int],
        rolled_hits: int,
        exploded_dice: int,
        dice_modifier_label: Optional[str],
        panel_id: str,
        all_out_character: Optional[str] = None,
        all_out_remaining_influence: Optional[int] = None,
        all_out_record: Optional[dict] = None,
        effort_character: Optional[str] = None,
        effort_record: Optional[dict] = None,
        effort_conversion: Optional[dict] = None,
        hit_threshold: int = HIT_THRESHOLD,
        all_out_free: bool = False,
    ) -> list[dict]:
        return build_roll_components(
            roller=roller,
            requested_dice_count=requested_dice_count,
            rolled_dice_count=rolled_dice_count,
            flat_modifier=flat_modifier,
            crit_threshold=crit_threshold,
            results=results,
            rolled_hits=rolled_hits,
            exploded_dice=exploded_dice,
            dice_modifier_label=dice_modifier_label,
            all_out_character=all_out_character,
            all_out_remaining_influence=all_out_remaining_influence,
            all_out_record=all_out_record,
            effort_character=effort_character,
            effort_record=effort_record,
            effort_conversion=effort_conversion,
            hit_threshold=hit_threshold,
            roll_options_custom_id=f"dawn_roll:options:{panel_id}",
            include_roll_options=True,
            all_out_free=all_out_free,
        )

    def build_all_out_prompt_components(self, panel_id: str, panel_state: dict) -> list[dict]:
        prompt_kind = str(panel_state.get("prompt_kind") or "go_all_out")
        selected_name = str(panel_state.get("selected_name") or "").strip()
        selected_mode = str(panel_state.get("selected_mode") or "").strip()
        owned_characters = list(panel_state.get("owned_characters", []) or [])
        if prompt_kind == "effort":
            lines = [
                "# DAWN // STRUGGLER I // EFFORT",
                "Choose which of your characters should use **Struggler I // EFFORT** on this roll.",
                "",
                "EFFORT treats one result of **1** as a **6**, then resolves the crit from that **6**.",
            ]
        else:
            lines = [
                "# DAWN // GO ALL OUT",
                "Choose which of your characters should spend **1** Influence to go all out.",
                "",
                "Going all out rerolls this same dice pool with **3+ as Hits** while keeping the original crit behavior.",
            ]
        options: list[dict] = []
        confirm_disabled = True
        selected_record = None
        for record in owned_characters[:25]:
            name = str(record.get("Name", "")).strip()
            influence = get_influence_value(record)
            if not name:
                continue
            options.append(
                {
                    "label": name[:100],
                    "value": f"char::{name}",
                    "description": f"Influence: {influence}"[:100],
                    **({"default": True} if selected_mode == "character" and selected_name.lower() == name.lower() else {}),
                }
            )
            if selected_mode == "character" and selected_name.lower() == name.lower():
                selected_record = dict(record)
        if prompt_kind != "effort" and panel_state.get("allow_npc_roll"):
            options.append(
                {
                    "label": "NPC Roll",
                    "value": "npc",
                    "description": "Reroll with 3+ as hits without spending Influence."[:100],
                    **({"default": True} if selected_mode == "npc" else {}),
                }
            )

        if selected_mode == "npc":
            confirm_disabled = False
            lines.extend(
                [
                    "",
                    "**Selected Character:** **NPC Roll**",
                    "**Influence Cost:** `0`",
                ]
            )
        elif selected_record is not None:
            influence = get_influence_value(selected_record)
            confirm_disabled = influence < ALL_OUT_INFLUENCE_COST if prompt_kind != "effort" else False
            lines.extend(
                [
                    "",
                    f"**Selected Character:** **{selected_record['Name']}**",
                    f"**Current Influence:** `{influence}`" if prompt_kind != "effort" else f"**Technique:** `Struggler I`",
                ]
            )
            if prompt_kind != "effort" and confirm_disabled:
                lines.extend(
                    [
                        "",
                        "This character does not have enough Influence to go all out.",
                    ]
                )

        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {
                "type": 1,
                "components": [
                    build_string_select(
                        f"dawn_roll:allout:select:{panel_id}",
                        "Select a Character...",
                        options or [{"label": "No Available Options", "value": "none", "description": "No characters available.", "default": True}],
                        disabled=not bool(options),
                    )
                ],
            },
            {
                "type": 1,
                "components": [
                    build_interactive_button("Confirm", f"dawn_roll:allout:confirm:{panel_id}", 3, disabled=confirm_disabled),
                    build_interactive_button("Cancel", f"dawn_roll:allout:cancel:{panel_id}", 4),
                ],
            },
        ]
        return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]

    def update_character_influence_in_sheet(self, character_name: str, influence: int):
        target_key = str(character_name or "").strip().lower()
        for record in list_character_records():
            row_name = str(record.get("Name", "")).strip().lower()
            if row_name != target_key:
                continue
            updated = dict(record)
            updated["Influence"] = str(int(influence or 0))
            upsert_character_record(updated)
            return

    async def resolve_character_thread(self, guild: Optional[nextcord.Guild], record: dict) -> Optional[nextcord.Thread]:
        if guild is None:
            return None
        thread_id = parse_thread_id(str(record.get("Character Thread", "")).strip())
        if not thread_id:
            return None
        thread = guild.get_thread(thread_id)
        if thread is not None:
            return thread
        try:
            fetched = await guild.fetch_channel(thread_id)
        except Exception:
            return None
        return fetched if isinstance(fetched, nextcord.Thread) else None

    def build_all_out_thread_embed(self, *, actor: nextcord.abc.User, record: dict, remaining_influence: int) -> nextcord.Embed:
        embed = nextcord.Embed(
            title="INFLUENCE SPENT",
            description=(
                f"**{record.get('Name', 'Unknown Character')}** spent **1** Influence to Go All Out on a roll.\n\n"
                f"**New Influence Total:** `{remaining_influence}`"
            ),
            color=INFLUENCE_EMBED_COLOR,
        )
        embed.set_thumbnail(url=INFLUENCE_ICON_URL)
        embed.set_footer(text="Federal Bureau of Control // Influence Tracking Division")
        return embed

    @commands.Cog.listener()
    async def on_interaction(self, interaction: nextcord.Interaction):
        data = getattr(interaction, "data", None) or {}
        custom_id = str(data.get("custom_id", "") or "")
        if not custom_id.startswith("dawn_roll:"):
            return

        try:
            if custom_id.startswith("dawn_roll:options:"):
                await self.handle_roll_options_component(interaction, custom_id, data)
                return
            if custom_id.startswith("dawn_roll:allout:"):
                await self.handle_all_out_component(interaction, custom_id, data)
                return
        except Exception as exc:
            try:
                if interaction.response.is_done():
                    await interaction.followup.send(str(exc), ephemeral=True)
                else:
                    await interaction.response.send_message(str(exc), ephemeral=True)
            except Exception:
                pass

    async def handle_roll_options_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        panel_id = custom_id.rsplit(":", 1)[-1]
        panel_state = self._roll_panel_states.get(panel_id)
        if not panel_state:
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("This roll panel is no longer active.")]}],
            )
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can use these roll options.", ephemeral=True)
            return
        values = [str(value) for value in data.get("values", [])]
        if not values:
            await interaction.response.send_message("Select a roll option first.", ephemeral=True)
            return
        selected = values[0]
        if selected not in {"go_all_out", "effort"}:
            await interaction.response.send_message("That roll option is not supported.", ephemeral=True)
            return

        if selected == "effort":
            existing_results = [int(result) for result in list(panel_state.get("results", []) or [])]
            if 1 not in existing_results:
                await interaction.response.send_message("This roll does not have a result of `1` to convert with EFFORT.", ephemeral=True)
                return
            eligible_characters = get_effort_candidates(interaction.user.id)
            if not eligible_characters:
                await interaction.response.send_message("None of your characters have Struggler I // EFFORT available.", ephemeral=True)
                return
            prompt_id = self.new_panel_id("allout")
            self._store_all_out_panel_state(prompt_id, {
                "prompt_kind": "effort",
                "requester_id": interaction.user.id,
                "requested_dice_count": int(panel_state.get("requested_dice_count", 1)),
                "rolled_dice_count": int(panel_state.get("rolled_dice_count", 1)),
                "flat_modifier": int(panel_state.get("flat_modifier", 0)),
                "dice_modifier_label": panel_state.get("dice_modifier_label"),
                "owned_characters": eligible_characters,
                "allow_npc_roll": False,
                "selected_name": "",
                "selected_mode": "",
                "results": existing_results,
                "rolled_hits": int(panel_state.get("rolled_hits", 0)),
                "exploded_dice": int(panel_state.get("exploded_dice", 0)),
                "crit_threshold": panel_state.get("crit_threshold"),
                "hit_threshold": int(panel_state.get("hit_threshold", HIT_THRESHOLD)),
            })
            components = self.build_all_out_prompt_components(prompt_id, self._all_out_panel_states[prompt_id])
            await self.send_components_v2_response(interaction, components=components, ephemeral=True)
            return

        owned_characters = [dict(record) for record in list_owned_characters(interaction.user.id)]
        allow_npc_roll = user_is_roll_staff(interaction.user)
        if not owned_characters and not allow_npc_roll:
            await interaction.response.send_message("You do not have any characters available to spend Influence from.", ephemeral=True)
            return
        if (
            not allow_npc_roll
            and not any(get_influence_value(record) >= ALL_OUT_INFLUENCE_COST for record in owned_characters)
        ):
            await interaction.response.send_message("None of your characters have enough Influence to go all out.", ephemeral=True)
            return

        prompt_id = self.new_panel_id("allout")
        self._store_all_out_panel_state(prompt_id, {
            "prompt_kind": "go_all_out",
            "requester_id": interaction.user.id,
            "requested_dice_count": int(panel_state.get("requested_dice_count", 1)),
            "rolled_dice_count": int(panel_state.get("rolled_dice_count", 1)),
            "flat_modifier": int(panel_state.get("flat_modifier", 0)),
            "dice_modifier_label": panel_state.get("dice_modifier_label"),
            "owned_characters": owned_characters,
            "allow_npc_roll": allow_npc_roll,
            "selected_name": "",
            "selected_mode": "",
            "results": list(panel_state.get("results", []) or []),
            "rolled_hits": int(panel_state.get("rolled_hits", 0)),
            "exploded_dice": int(panel_state.get("exploded_dice", 0)),
            "crit_threshold": panel_state.get("crit_threshold"),
            "hit_threshold": int(panel_state.get("hit_threshold", HIT_THRESHOLD)),
        })
        components = self.build_all_out_prompt_components(prompt_id, self._all_out_panel_states[prompt_id])
        await self.send_components_v2_response(interaction, components=components, ephemeral=True)

    async def handle_all_out_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        action = parts[2]
        panel_id = parts[3]
        panel_state = self._all_out_panel_states.get(panel_id)
        if not panel_state:
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("This Go All Out prompt is no longer active.")]}],
            )
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("This reroll prompt is not for you.", ephemeral=True)
            return

        if action == "select":
            values = [str(value) for value in data.get("values", [])]
            if not values:
                await interaction.response.send_message("Select a character first.", ephemeral=True)
                return
            value = values[0]
            if value == "npc":
                panel_state["selected_mode"] = "npc"
                panel_state["selected_name"] = "NPC Roll"
            elif value.startswith("char::"):
                panel_state["selected_mode"] = "character"
                panel_state["selected_name"] = value.split("::", 1)[1].strip()
            self._store_all_out_panel_state(panel_id, panel_state)
            await self.update_components_v2_message(
                interaction,
                components=self.build_all_out_prompt_components(panel_id, panel_state),
            )
            return

        if action == "cancel":
            self._drop_all_out_panel_state(panel_id)
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Go All Out canceled.")]}],
            )
            return

        if action != "confirm":
            return

        prompt_kind = str(panel_state.get("prompt_kind") or "go_all_out")
        selected_mode = str(panel_state.get("selected_mode") or "")
        selected_name = str(panel_state.get("selected_name") or "").strip()
        if not selected_mode or not selected_name:
            await interaction.response.send_message("Select a character first.", ephemeral=True)
            return

        live_record = None
        remaining_influence: Optional[int] = None
        all_out_character = selected_name
        all_out_free = selected_mode == "npc"
        effort_character: Optional[str] = None
        effort_record: Optional[dict] = None
        effort_conversion: Optional[dict] = None
        if prompt_kind == "effort":
            live_record = get_character_record(selected_name)
            if live_record is None:
                await interaction.response.send_message("That character could not be found.", ephemeral=True)
                return
            if get_character_technique_level(str(live_record.get("Name", "")).strip(), EFFORT_TECHNIQUE_NAME) < 1:
                await interaction.response.send_message("That character does not have Struggler I // EFFORT.", ephemeral=True)
                return
            if not any(int(result) == 1 for result in list(panel_state.get("results", []) or [])):
                await interaction.response.send_message("This roll does not have a result of `1` to convert with EFFORT.", ephemeral=True)
                return
            effort_character = str(live_record.get("Name", "")).strip()
            effort_record = live_record
            results, rolled_hits, exploded_dice, effort_conversion = apply_effort_to_roll(
                list(panel_state.get("results", []) or []),
                crit_threshold=panel_state.get("crit_threshold"),
                hit_threshold=int(panel_state.get("hit_threshold", HIT_THRESHOLD)),
            )
        elif not all_out_free:
            live_record = get_character_record(selected_name)
            if live_record is None:
                await interaction.response.send_message("That character could not be found.", ephemeral=True)
                return
            current_influence = get_influence_value(live_record)
            if current_influence < ALL_OUT_INFLUENCE_COST:
                await interaction.response.send_message(
                    "That character does not have enough Influence to go all out.",
                    ephemeral=True,
                )
                return
            remaining_influence = current_influence - ALL_OUT_INFLUENCE_COST
            character_id = str(live_record.get("Character ID", "")).strip()
            if character_id:
                spend_character_influence(character_id, ALL_OUT_INFLUENCE_COST)
            live_record["Influence"] = str(remaining_influence)
            upsert_character_record(live_record)
            self.update_character_influence_in_sheet(str(live_record.get("Name", "")).strip(), remaining_influence)
            all_out_character = str(live_record.get("Name", "")).strip()
            results, rolled_hits, exploded_dice = roll_dawn_pool_with_hit_threshold(
                int(panel_state.get("rolled_dice_count", 1)),
                crit_threshold=panel_state.get("crit_threshold"),
                hit_threshold=ALL_OUT_HIT_THRESHOLD,
            )
        else:
            results, rolled_hits, exploded_dice = roll_dawn_pool_with_hit_threshold(
                int(panel_state.get("rolled_dice_count", 1)),
                crit_threshold=panel_state.get("crit_threshold"),
                hit_threshold=ALL_OUT_HIT_THRESHOLD,
            )
        result_panel_id = self.new_panel_id("roll")
        self._store_roll_panel_state(result_panel_id, {
            "requester_id": interaction.user.id,
            "requested_dice_count": int(panel_state.get("requested_dice_count", 1)),
            "rolled_dice_count": int(panel_state.get("rolled_dice_count", 1)),
            "flat_modifier": int(panel_state.get("flat_modifier", 0)),
            "dice_modifier_label": panel_state.get("dice_modifier_label"),
            "results": list(results),
            "rolled_hits": int(rolled_hits),
            "exploded_dice": int(exploded_dice),
            "crit_threshold": panel_state.get("crit_threshold"),
            "hit_threshold": int(panel_state.get("hit_threshold", HIT_THRESHOLD)) if prompt_kind == "effort" else ALL_OUT_HIT_THRESHOLD,
        })
        result_crit_threshold = panel_state.get("crit_threshold")
        result_hit_threshold = int(panel_state.get("hit_threshold", HIT_THRESHOLD)) if prompt_kind == "effort" else ALL_OUT_HIT_THRESHOLD
        components = self.build_roll_message_components(
            roller=interaction.user,
            requested_dice_count=int(panel_state.get("requested_dice_count", 1)),
            rolled_dice_count=int(panel_state.get("rolled_dice_count", 1)),
            flat_modifier=int(panel_state.get("flat_modifier", 0)),
            crit_threshold=result_crit_threshold,
            results=results,
            rolled_hits=rolled_hits,
            exploded_dice=exploded_dice,
            dice_modifier_label=panel_state.get("dice_modifier_label"),
            panel_id=result_panel_id,
            all_out_character=all_out_character if prompt_kind != "effort" else None,
            all_out_remaining_influence=remaining_influence if prompt_kind != "effort" else None,
            all_out_record=live_record if prompt_kind != "effort" else None,
            effort_character=effort_character,
            effort_record=effort_record,
            effort_conversion=effort_conversion,
            hit_threshold=result_hit_threshold,
            all_out_free=all_out_free if prompt_kind != "effort" else False,
        )
        await self.update_components_v2_message(
            interaction,
            components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Go All Out resolved." if prompt_kind != "effort" else "Struggler I // EFFORT resolved.")]}],
        )
        await self.send_components_v2_followup(interaction, components=components, ephemeral=False)
        if live_record is not None and prompt_kind != "effort":
            thread = await self.resolve_character_thread(interaction.guild, live_record)
            if thread is not None:
                try:
                    await thread.send(
                        embed=self.build_all_out_thread_embed(
                            actor=interaction.user,
                            record=live_record,
                            remaining_influence=int(remaining_influence or 0),
                        )
                    )
                except Exception:
                    pass
        self._drop_all_out_panel_state(panel_id)

    @nextcord.slash_command(name="roll", description="Roll DAWN dice and count Hits.")
    async def roll(
        self,
        interaction: Interaction,
        dice_rolled: int = SlashOption(
            name="dice_rolled",
            description="How many d6 to roll.",
            required=True,
            min_value=1,
            max_value=200,
        ),
        advantage: int = SlashOption(
            name="advantage",
            description="Add dice to the roll.",
            required=False,
            default=0,
            min_value=0,
            max_value=50,
        ),
        disadvantage: int = SlashOption(
            name="disadvantage",
            description="Remove dice from the roll.",
            required=False,
            default=0,
            min_value=-50,
            max_value=50,
        ),
        flat_modifier: int = SlashOption(
            name="flat_modifier",
            description="Flat modifier added to Hits after the roll.",
            required=False,
            default=0,
            min_value=-100,
            max_value=100,
        ),
        crit_range: str = SlashOption(
            name="crit_range",
            description="Set crit range for this roll.",
            required=False,
            autocomplete=True,
        ),
    ):
        selected_bonus_crit = str(crit_range or "").strip().lower()
        if selected_bonus_crit == BONUS_CRIT_5_6:
            crit_threshold: Optional[int] = ALL_OUT_CRIT_THRESHOLD
        elif selected_bonus_crit == NO_CRIT:
            crit_threshold = None
        else:
            crit_threshold = DEFAULT_CRIT_THRESHOLD
        advantage_value = abs(int(advantage or 0))
        disadvantage_raw = int(disadvantage or 0)
        disadvantage_value = abs(disadvantage_raw)
        net_dice_modifier = advantage_value - disadvantage_value
        rolled_dice_count = max(1, int(dice_rolled) + net_dice_modifier)
        dice_modifier_label: Optional[str] = None
        results, rolled_hits, exploded_dice = roll_dawn_pool_with_hit_threshold(
            rolled_dice_count,
            crit_threshold=crit_threshold,
            hit_threshold=HIT_THRESHOLD,
        )
        panel_id = self.new_panel_id("roll")
        self._store_roll_panel_state(panel_id, {
            "requester_id": interaction.user.id,
            "requested_dice_count": int(dice_rolled),
            "rolled_dice_count": rolled_dice_count,
            "flat_modifier": int(flat_modifier or 0),
            "dice_modifier_label": dice_modifier_label,
            "results": list(results),
            "rolled_hits": int(rolled_hits),
            "exploded_dice": int(exploded_dice),
            "crit_threshold": crit_threshold,
            "hit_threshold": HIT_THRESHOLD,
        })
        components = self.build_roll_message_components(
            roller=interaction.user,
            requested_dice_count=int(dice_rolled),
            rolled_dice_count=rolled_dice_count,
            flat_modifier=int(flat_modifier or 0),
            crit_threshold=crit_threshold,
            results=results,
            rolled_hits=rolled_hits,
            exploded_dice=exploded_dice,
            dice_modifier_label=dice_modifier_label,
            panel_id=panel_id,
            hit_threshold=HIT_THRESHOLD,
        )
        await self.send_components_v2_response(interaction, components=components, ephemeral=False)

    @roll.on_autocomplete("crit_range")
    async def autocomplete_bonus_crit(self, interaction: Interaction, current: str):
        current_text = str(current or "").strip().lower()
        options = [
            BONUS_CRIT_5_6.title(),
            NO_CRIT.title(),
        ]
        matches = [label for label in options if not current_text or current_text in label.lower()]
        await interaction.response.send_autocomplete(matches[:25])


def setup(bot: commands.Bot):
    bot.add_cog(DawnRollCog(bot))
