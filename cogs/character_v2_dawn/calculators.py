from __future__ import annotations

import math
from collections import defaultdict

from .models import CombatStatBlock, RollModifierContribution, RollModifierSummary, TechniqueActionOption
from .rules import ATTRIBUTE_KEYS, DEFAULT_HOUSE_RULES, DawnHouseRules, allocation_base_value


def calculate_total_attributes(
    allocations: dict[str, str],
    advancement_rows: list[dict] | None = None,
    misc_stat_rows: list[dict] | None = None,
) -> dict[str, int]:
    totals = {attribute_key: allocation_base_value(allocations.get(attribute_key, "")) for attribute_key in ATTRIBUTE_KEYS}
    for row in advancement_rows or []:
        category = str(row.get("category", "")).strip().lower()
        target_key = str(row.get("target_key", "")).strip().lower()
        amount = int(row.get("amount", 0) or 0)
        if category == "attribute_increase" and target_key in totals:
            totals[target_key] += amount
        elif category == "highest_attribute_increase":
            highest_value = max(totals.values())
            for attribute_key in ATTRIBUTE_KEYS:
                if totals[attribute_key] == highest_value:
                    totals[attribute_key] += amount
                    break
    misc_rows_by_key = defaultdict(int)
    for row in misc_stat_rows or []:
        if str(row.get("stat_group", "")).strip().lower() != "attribute":
            continue
        stat_key = str(row.get("stat_key", "")).strip().lower()
        misc_rows_by_key[stat_key] += int(row.get("misc_modifier", 0) or 0)
        misc_rows_by_key[stat_key] += int(row.get("temporary_modifier", 0) or 0)
    for attribute_key in ATTRIBUTE_KEYS:
        totals[attribute_key] += misc_rows_by_key[attribute_key]
    return totals


def calculate_combat_stats(
    attribute_totals: dict[str, int],
    *,
    tier: int,
    rules: DawnHouseRules = DEFAULT_HOUSE_RULES,
) -> CombatStatBlock:
    body = int(attribute_totals.get("body", 0) or 0)
    talent = int(attribute_totals.get("talent", 0) or 0)
    spirit = int(attribute_totals.get("spirit", 0) or 0)
    return CombatStatBlock(
        health_start=10 + body + (tier * 2),
        speed_start=2 + math.ceil(talent / 2),
        focus_start=1 + math.ceil(spirit / 2),
    )


def calculate_character_rank_budget(
    advancement_rows: list[dict] | None = None,
    boon_rows: list[dict] | None = None,
    *,
    rules: DawnHouseRules = DEFAULT_HOUSE_RULES,
) -> int:
    total = rules.starting_character_ranks
    for row in advancement_rows or []:
        category = str(row.get("category", "")).strip().lower()
        if category == "skill_rank":
            total += 0
        elif category == "ability_rank":
            total += 0
        elif category == "custom" and str(row.get("target_key", "")).strip().lower() == "character_ranks":
            total += int(row.get("amount", 0) or 0)
    for row in boon_rows or []:
        total += int(row.get("rank_bonus", 0) or 0)
    return total


def calculate_technique_level_budget(
    advancement_rows: list[dict] | None = None,
    *,
    rules: DawnHouseRules = DEFAULT_HOUSE_RULES,
) -> int:
    total = rules.starting_technique_levels
    for row in advancement_rows or []:
        category = str(row.get("category", "")).strip().lower()
        if category == "technique_level":
            total += int(row.get("amount", 0) or 0)
    return total


def aggregate_roll_modifiers(
    modifier_rows: list[dict],
    *,
    action_key: str,
    roll_attribute: str | None = None,
    toggles: set[str] | None = None,
    effective_action_keys: set[str] | None = None,
    effective_attribute_keys: set[str] | None = None,
    blocked_stat_keys: set[str] | None = None,
) -> RollModifierSummary:
    summary = RollModifierSummary(totals={})
    toggles = toggles or set()
    effective_action_keys = {str(value).strip().lower() for value in (effective_action_keys or set()) if str(value).strip()}
    if not effective_action_keys:
        effective_action_keys = {str(action_key or "").strip().lower()}
    effective_attribute_keys = {str(value).strip().lower() for value in (effective_attribute_keys or set()) if str(value).strip()}
    if not effective_attribute_keys and roll_attribute:
        effective_attribute_keys = {str(roll_attribute or "").strip().lower()}
    blocked_stat_keys = {str(value).strip().lower() for value in (blocked_stat_keys or set()) if str(value).strip()}
    totals: dict[str, int | None] = {
        "advantage": 0,
        "disadvantage": 0,
        "crit_range_min": None,
        "flat_damage": 0,
        "bonus_hits": 0,
        "range_delta": 0,
        "range_override": None,
        "focus_cost_delta": 0,
        "ap_cost_delta": 0,
        "influence_cost_delta": 0,
        "swift": 0,
        "ignore_armor": 0,
        "post_action_damage": 0,
        "target_limit_delta": None,
        "armor_delta": 0,
        "evasion_delta": 0,
        "move_delta": 0,
        "focus_gain_delta": 0,
        "tracker_delta": 0,
    }
    for row in modifier_rows or []:
        row_action = str(row.get("action_key", "")).strip().lower()
        row_attribute = str(row.get("roll_attribute", "")).strip().lower()
        toggle_key = str(row.get("toggle_key", "")).strip().lower()
        if row_action and row_action not in effective_action_keys:
            continue
        if row_attribute and effective_attribute_keys and row_attribute not in effective_attribute_keys:
            continue
        if toggle_key and toggle_key not in toggles:
            continue
        stat_key = str(row.get("stat_key", "")).strip().lower()
        if stat_key in blocked_stat_keys:
            continue
        mode = str(row.get("modifier_mode", "flat")).strip().lower()
        raw_value = row.get("value", 0)
        value = None if raw_value is None else int(raw_value or 0)
        formula_text = str(row.get("formula_text", "") or "").strip()
        notes = str(row.get("notes", "") or "").strip()
        source_name = str(row.get("source_name", "") or "Unknown Source").strip()
        if stat_key not in totals:
            continue
        if mode == "set":
            totals[stat_key] = _resolve_set_modifier_total(stat_key, totals.get(stat_key), value)
        elif mode == "flat":
            current_total = totals.get(stat_key) or 0
            totals[stat_key] = current_total + (value or 0)
        elif mode == "annotation":
            summary.annotations.append(notes or source_name)
        elif mode == "formula":
            summary.annotations.append(f"{source_name}: {formula_text or notes}")
        summary.sources.append(
            RollModifierContribution(
                source_name=source_name,
                stat_key=stat_key,
                modifier_mode=mode,
                value=value,
                formula_text=formula_text,
                notes=notes,
            )
        )
    summary.totals = totals
    return summary


def _resolve_set_modifier_total(stat_key: str, current_value: int | None, new_value: int | None) -> int | None:
    if new_value is None:
        return current_value
    if current_value is None:
        return new_value
    key = str(stat_key or "").strip().lower()
    if key in {"target_limit_delta", "range_override"}:
        return min(int(current_value), int(new_value))
    if key == "crit_range_min":
        return min(int(current_value), int(new_value))
    if key in {"swift", "ignore_armor"}:
        return max(int(current_value), int(new_value))
    return new_value


def build_action_options(
    character_techniques: list[dict],
    *,
    action_key: str,
    technique_definitions: list[dict] | None = None,
) -> list[TechniqueActionOption]:
    technique_levels = {
        str(row.get("technique_key", "")).strip().lower(): int(row.get("level", 0) or 0)
        for row in character_techniques or []
    }
    options: list[TechniqueActionOption] = []
    for technique in technique_definitions or []:
        technique_key = str(technique.get("technique_key", "")).strip().lower()
        unlocked_level = technique_levels.get(technique_key, 0)
        if unlocked_level <= 0:
            continue
        levels_by_number = {
            int(level_entry.get("level", 0) or 0): dict(level_entry)
            for level_entry in technique.get("levels", [])
        }
        options_by_level = defaultdict(list)
        for option in technique.get("action_options", []):
            level = int(option.get("level", 0) or 0)
            options_by_level[level].append(dict(option))
        for level_number in sorted(levels_by_number.keys()):
            level_entry = levels_by_number[level_number]
            if level_number > unlocked_level:
                continue
            for option in options_by_level.get(level_number, []):
                if str(option.get("action_key", "")).strip().lower() != action_key.lower():
                    continue
                options.append(
                    TechniqueActionOption(
                        technique_key=technique_key,
                        technique_name=str(technique.get("display_name", technique_key)).strip(),
                        option_key=str(option.get("option_key", "")).strip(),
                        label=str(option.get("label", "")).strip(),
                        source_name=f"{technique.get('display_name')} {level_number}: {level_entry.get('level_name')}",
                        action_key=action_key,
                        prompt=str(option.get("prompt", "")).strip(),
                        brief=str(option.get("brief", "")).strip(),
                        resource_costs=list(option.get("resource_costs", []) or []),
                        applied_modifiers=list(option.get("modifiers", []) or option.get("applied_modifiers", []) or []),
                        counts_as_action_keys=[
                            str(value).strip().lower()
                            for value in list(option.get("counts_as_action_keys", []) or [])
                            if str(value).strip()
                        ],
                        counts_as_attribute_keys=[
                            str(value).strip().lower()
                            for value in list(option.get("counts_as_attribute_keys", []) or [])
                            if str(value).strip()
                        ],
                        replaces_action_keys=[
                            str(value).strip().lower()
                            for value in list(option.get("replaces_action_keys", []) or [])
                            if str(value).strip()
                        ],
                        replaces_attribute_keys=[
                            str(value).strip().lower()
                            for value in list(option.get("replaces_attribute_keys", []) or [])
                            if str(value).strip()
                        ],
                        condition_text=str(option.get("condition_text", "")).strip(),
                        condition_json=dict(option.get("condition_json", {}) or {}),
                        trigger_rows=[dict(row) for row in list(option.get("trigger_rows", []) or []) if isinstance(row, dict)],
                        post_resolution=list(option.get("post_resolution", []) or []),
                    )
                )
    return options
