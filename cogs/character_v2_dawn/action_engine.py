from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from typing import Iterable, Optional

from openpyxl import load_workbook

from .technique_storage import (
    get_action_definition,
    list_command_surface_definitions_for_character,
    list_generic_followup_op_definitions,
    list_granted_action_definitions_for_character,
    list_technique_effect_definitions_for_character,
)


WORKBOOK_PATH = Path(r"C:\Control Bot\CONTROL Master Sheet.xlsx")
TECHNIQUE_MATRIX_SHEET = "Technique Matrix"


def _split_multi(value: object, *, delimiters: tuple[str, ...] = (";",)) -> tuple[str, ...]:
    text = str(value or "").strip()
    if not text:
        return ()
    values = [text]
    for delimiter in delimiters:
        expanded: list[str] = []
        for item in values:
            expanded.extend(item.split(delimiter))
        values = expanded
    cleaned = []
    for item in values:
        normalized = str(item or "").strip()
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return tuple(cleaned)


def _split_action_values(value: object) -> tuple[str, ...]:
    return tuple(
        item.strip().lower()
        for item in _split_multi(value)
        if str(item or "").strip()
    )


def _boolish(value: object) -> bool:
    return str(value or "").strip().lower() in {"y", "yes", "true", "1"}


def _normalize_statuses(value: object) -> tuple[str, ...]:
    return tuple(
        item.strip()
        for item in _split_multi(value)
        if str(item or "").strip()
    )


def _normalize_resource_key(value: object) -> str:
    return str(value or "").strip().lower().replace(" ", "_")


def _normalize_label_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").strip().lower()).strip()


@dataclass(slots=True)
class TechniqueMatrixEffect:
    technique_name: str
    technique_key: str
    level: int
    feature_name: str
    rule_text: str
    category: str
    category_tags: tuple[str, ...]
    engine_apply_mode: str
    ui_surface: str
    lookup_button_visibility: str
    action_keys: tuple[str, ...]
    action_mentions: tuple[str, ...]
    modifier_applies_to: tuple[str, ...]
    previous_action_requirement: str
    requires_self_status: tuple[str, ...]
    requires_target_status: tuple[str, ...]
    requires_resource_threshold: str
    requires_focus_spend: str
    requires_full_clock: str
    targeting_requirement: tuple[str, ...]
    aoe_shape: str
    aoe_size: str
    aoe_placement: str
    aoe_target_scope: str
    aoe_target_count: str
    attribute_handling: str
    attribute_choice_options: str
    attribute_counts_as_override: str
    counts_as_action: tuple[str, ...]
    counts_as_attribute: tuple[str, ...]
    structured_counts_as_action: tuple[str, ...]
    structured_counts_as_attribute: tuple[str, ...]
    resource_preview_relevant: bool
    resource_preview_keys: tuple[str, ...]
    resource_change_timing: tuple[str, ...]
    advantage_kind: str
    advantage_formula: str
    advantage_cap: str
    disadvantage_kind: str
    disadvantage_formula: str
    bonus_damage_kind: str
    bonus_damage_formula: str
    bonus_damage_timing: tuple[str, ...]
    bonus_damage_applies_to: tuple[str, ...]
    extra_hits_kind: str
    extra_hits_formula: str
    extra_hits_timing: tuple[str, ...]
    healing_kind: str
    healing_formula: str
    healing_applies_to: tuple[str, ...]
    armor_gain_kind: str
    armor_gain_formula: str
    armor_gain_applies_to: tuple[str, ...]
    evasion_gain_kind: str
    evasion_gain_formula: str
    evasion_gain_applies_to: tuple[str, ...]
    fills_clock_tracker: str
    empties_clock_tracker: str
    clock_tracker_preview_keys: tuple[str, ...]
    alt_resource: bool
    alt_resource_name: str
    alt_resource_replaces: str
    clock_names: tuple[str, ...]
    other_resource_names: tuple[str, ...]
    structured_resource_keys: tuple[str, ...]
    structured_gain_rules: tuple[str, ...]
    structured_spend_rules: tuple[str, ...]
    structured_trigger_keys: tuple[str, ...]
    structured_trigger_timing: tuple[str, ...]
    structured_trigger_effects: tuple[str, ...]
    structured_trigger_target_scope: tuple[str, ...]
    structured_trigger_rules: tuple[str, ...]
    structured_option_labels: tuple[str, ...]
    structured_option_action: tuple[str, ...]
    structured_option_costs: tuple[str, ...]
    structured_option_conditions: tuple[str, ...]
    structured_option_brief: tuple[str, ...]
    requires_player_choice: bool
    selection_rule: str
    selection_prompt: str
    compatibility_type: tuple[str, ...]
    conflicts_with: tuple[str, ...]
    parse_notes: tuple[str, ...]
    effect_variant: str = "base"
    effect_label: str = ""
    raw: dict = field(default_factory=dict)


@dataclass(slots=True)
class ActionContext:
    action_key: str
    character_id: int = 0
    character_name: str = ""
    attribute_key: str = ""
    effective_action_keys: set[str] = field(default_factory=set)
    effective_attribute_keys: set[str] = field(default_factory=set)
    previous_action_keys: list[str] = field(default_factory=list)
    active_statuses: set[str] = field(default_factory=set)
    target_statuses: set[str] = field(default_factory=set)
    active_resource_keys: set[str] = field(default_factory=set)
    active_clock_keys: set[str] = field(default_factory=set)
    full_clock_keys: set[str] = field(default_factory=set)
    named_conditions: set[str] = field(default_factory=set)
    granted_action_sources: set[str] = field(default_factory=set)
    target_count: int = 0
    focus_spent: int = 0
    in_combat: bool = False

    def __post_init__(self) -> None:
        self.action_key = str(self.action_key or "").strip().lower()
        self.attribute_key = str(self.attribute_key or "").strip().lower()
        if not self.effective_action_keys:
            self.effective_action_keys = {self.action_key} if self.action_key else set()
        self.effective_action_keys = {str(value).strip().lower() for value in self.effective_action_keys if str(value).strip()}
        self.effective_attribute_keys = {str(value).strip().lower() for value in self.effective_attribute_keys if str(value).strip()}
        if self.attribute_key and not self.effective_attribute_keys:
            self.effective_attribute_keys = {self.attribute_key}
        self.previous_action_keys = [str(value).strip().lower() for value in self.previous_action_keys if str(value).strip()]
        self.active_statuses = {str(value).strip() for value in self.active_statuses if str(value).strip()}
        self.target_statuses = {str(value).strip() for value in self.target_statuses if str(value).strip()}
        self.active_resource_keys = {str(value).strip().lower() for value in self.active_resource_keys if str(value).strip()}
        self.active_clock_keys = {str(value).strip().lower() for value in self.active_clock_keys if str(value).strip()}
        self.full_clock_keys = {str(value).strip().lower() for value in self.full_clock_keys if str(value).strip()}
        self.named_conditions = {str(value).strip().lower() for value in self.named_conditions if str(value).strip()}
        self.granted_action_sources = {str(value).strip().lower() for value in self.granted_action_sources if str(value).strip()}
        self.target_count = max(0, int(self.target_count or 0))
        self.focus_spent = max(0, int(self.focus_spent or 0))


@dataclass(slots=True)
class ResolvedEffect:
    effect: TechniqueMatrixEffect
    state: str
    reasons: tuple[str, ...] = ()


@dataclass(slots=True)
class ActionDescriptionState:
    targeting_text: str
    roll_text: str = ""
    resolution_text: str = ""
    cost_text: str = ""
    clinical_text: str = ""
    extra_clauses: list[str] = field(default_factory=list)
    summary_bullets: list[str] = field(default_factory=list)
    advantage_total: int = 0
    disadvantage_total: int = 0
    bonus_damage_total: int = 0
    extra_hits_total: int = 0

    def append_clause(self, text: str) -> None:
        clause = str(text or "").strip()
        if not clause:
            return
        normalized = clause.casefold().rstrip(".")
        existing = {str(value or "").strip().casefold().rstrip(".") for value in self.extra_clauses}
        if normalized in existing:
            return
        if not clause.endswith("."):
            clause = f"{clause}."
        self.extra_clauses.append(clause)

    def add_advantage(self, value: str) -> None:
        parsed = _parse_int_formula(value)
        if parsed is not None:
            self.advantage_total += parsed
            return
        self.append_summary(f"{value} Advantage")

    def add_disadvantage(self, value: str) -> None:
        parsed = _parse_int_formula(value)
        if parsed is not None:
            self.disadvantage_total += parsed
            return
        self.append_summary(f"{value} Disadvantage")

    def add_bonus_damage(self, value: str) -> None:
        parsed = _parse_int_formula(value)
        if parsed is not None:
            self.bonus_damage_total += parsed
            return
        self.append_summary(f"{value} bonus damage")

    def add_extra_hits(self, value: str) -> None:
        parsed = _parse_int_formula(value)
        if parsed is not None:
            self.extra_hits_total += parsed
            return
        self.append_summary(f"{value} extra hits")

    def append_summary(self, text: str) -> None:
        bullet = str(text or "").strip()
        if not bullet:
            return
        normalized = bullet.casefold().rstrip(".")
        existing = {str(value or "").strip().casefold().rstrip(".") for value in self.summary_bullets}
        if normalized in existing:
            return
        self.summary_bullets.append(bullet)

    def render(self) -> str:
        body_text = self.clinical_text.strip()
        if not body_text:
            body_parts = [part for part in [self.targeting_text, self.roll_text, self.resolution_text] if part]
            body_text = " ".join(body_parts).strip()
        bullet_lines: list[str] = []
        if self.advantage_total:
            bullet_lines.append(f"+{self.advantage_total} Advantage")
        if self.disadvantage_total:
            bullet_lines.append(f"+{self.disadvantage_total} Disadvantage")
        if self.bonus_damage_total:
            bullet_lines.append(f"+{self.bonus_damage_total} bonus damage")
        if self.extra_hits_total:
            bullet_lines.append(f"+{self.extra_hits_total} extra hits")
        bullet_lines.extend([bullet for bullet in self.summary_bullets if bullet])
        bullet_lines.extend([clause for clause in self.extra_clauses if clause])
        parts = [part for part in [self.cost_text, body_text] if part]
        if bullet_lines:
            parts.append("\n".join(f"- {line.rstrip('.')}" for line in bullet_lines))
        return "\n".join(parts).strip()


@dataclass(slots=True)
class ActionRenderDraft:
    context: ActionContext
    description: str
    action_definition: dict = field(default_factory=dict)
    cost_line: str = ""
    clinical_summary: str = ""
    summary_bullets: list[str] = field(default_factory=list)
    granted_action_sources: list[dict] = field(default_factory=list)
    command_surfaces: list[dict] = field(default_factory=list)
    generic_followup_ops: list[dict] = field(default_factory=list)
    canonical_effects: list[dict] = field(default_factory=list)
    canonical_optional_effects: list[dict] = field(default_factory=list)
    automatic_effects: list[ResolvedEffect] = field(default_factory=list)
    optional_effects: list[ResolvedEffect] = field(default_factory=list)
    triggered_effects: list[ResolvedEffect] = field(default_factory=list)
    stateful_effects: list[ResolvedEffect] = field(default_factory=list)
    lookup_button_effects: list[TechniqueMatrixEffect] = field(default_factory=list)


_MATRIX_CACHE: dict[str, object] = {"mtime": None, "effects": []}


BASE_ACTION_TEMPLATES: dict[str, ActionDescriptionState] = {
    "skirmish": ActionDescriptionState(
        targeting_text="Choose up to two adjacent targets,",
        roll_text="roll **Body** or **Talent**,",
        resolution_text="then deal damage equal to Hits.",
        cost_text="Cost: 1 AP.",
    ),
    "cast": ActionDescriptionState(
        targeting_text="Choose a target within 5 range,",
        roll_text="roll **Spirit**,",
        resolution_text="then deal damage equal to Hits.",
        cost_text="Cost: 1 AP.",
    ),
    "finisher": ActionDescriptionState(
        targeting_text="Choose target(s) based on the selected Finisher mode,",
        roll_text="roll the selected attribute,",
        resolution_text="then deal damage equal to Hits plus the spent Focus resource.",
        cost_text="Cost: 2 AP and up to current Tension from your Focus resource.",
    ),
    "breathe": ActionDescriptionState(
        targeting_text="",
        resolution_text="Gain 1 of your current Focus resource.",
        cost_text="Cost: 1 AP.",
    ),
    "charge": ActionDescriptionState(
        targeting_text="",
        roll_text="roll **Spirit**,",
        resolution_text="gain your current Focus resource equal to Hits, minimum 2.",
        cost_text="Cost: 2 AP.",
    ),
    "block": ActionDescriptionState(
        targeting_text="Use this in response to an incoming attack,",
        resolution_text="gain Armor equal to **Body**, then move 1 space away from the attacker.",
        cost_text="Cost: 2 of your current Focus resource.",
    ),
    "dodge": ActionDescriptionState(
        targeting_text="Use this in response to an incoming attack,",
        roll_text="using the chosen attribute,",
        resolution_text="gain Evasion equal to half the chosen attribute, move 1 or 2 spaces, and ignore forced movement from that attack.",
        cost_text="Cost: 2 of your current Focus resource.",
    ),
    "clash": ActionDescriptionState(
        targeting_text="Use this in response to an incoming attack,",
        roll_text="roll **Spirit**,",
        resolution_text="then compare the result against the opposing action.",
        cost_text="Cost: 2 of your current Focus resource.",
    ),
    "punish": ActionDescriptionState(
        targeting_text="Use this when a target leaves adjacency with you,",
        roll_text="roll **Body** or **Talent**,",
        resolution_text="then deal damage equal to Hits. This counts as a **Skirmish**.",
        cost_text="Cost: 2 of your current Focus resource.",
    ),
    "duel": ActionDescriptionState(
        targeting_text="Choose an adjacent enemy.",
        resolution_text="Remove yourself and that enemy from the board and resolve Duel-specific rules.",
        cost_text="Cost: Influence reduced by current Tension, minimum 1.",
    ),
    "jump": ActionDescriptionState(
        targeting_text="Move up to **Talent** spaces in a line, ignoring opponents and difficult terrain.",
        cost_text="Cost: 1 AP.",
    ),
    "stride": ActionDescriptionState(
        targeting_text="Move up to **Speed** spaces. This movement may be saved and used after other actions.",
        cost_text="Cost: 1 AP.",
    ),
    "hide": ActionDescriptionState(
        targeting_text="Resolve Hide according to its active technique effects.",
        cost_text="Cost: 1 AP.",
    ),
    "shove": ActionDescriptionState(
        targeting_text="Choose an adjacent target and resolve forced movement according to the active effect set.",
        cost_text="Cost: 1 AP.",
    ),
    "investigate": ActionDescriptionState(
        targeting_text="Choose a target and resolve the active Investigate effects.",
        cost_text="Cost: 1 AP.",
    ),
    "interact": ActionDescriptionState(
        targeting_text="Choose a character, object, or scene element and resolve the selected interaction.",
        cost_text="Cost: 1 AP.",
    ),
    "improvise": ActionDescriptionState(
        targeting_text="Resolve the selected improvisation effect.",
        cost_text="Cost: 1 AP.",
    ),
    "jab": ActionDescriptionState(
        targeting_text="Target one adjacent character,",
        resolution_text="then deal fixed damage. This counts as a **Swift Skirmish**.",
        cost_text="Cost: 0 AP when its source condition is met.",
    ),
    "prep": ActionDescriptionState(
        targeting_text="Resolve the preparation effect granted by the source technique.",
        resolution_text="Gain the relevant preparation resource or state.",
        cost_text="Cost: 1 AP.",
    ),
}


def _parse_effect_row(row: dict[str, object]) -> TechniqueMatrixEffect:
    action_mentions = _split_action_values(row.get("Mentions Actions"))
    modifier_applies_to = _split_action_values(row.get("Modifier Applies To"))
    action_keys = tuple(dict.fromkeys(action_mentions + modifier_applies_to))
    return TechniqueMatrixEffect(
        technique_name=str(row.get("Technique Name", "") or "").strip(),
        technique_key=str(row.get("Technique Key", "") or "").strip().lower(),
        level=int(row.get("Level", 0) or 0),
        feature_name=str(row.get("Feature Name", "") or "").strip(),
        rule_text=str(row.get("Rule Text", "") or "").strip(),
        category=str(row.get("Category", "") or "").strip().lower(),
        category_tags=_split_action_values(row.get("Category Tags")),
        engine_apply_mode=str(row.get("Engine Apply Mode", "") or "").strip().lower(),
        ui_surface=str(row.get("UI Surface", "") or "").strip().lower(),
        lookup_button_visibility=str(row.get("Lookup Button Visibility", "") or "").strip().lower(),
        action_keys=action_keys,
        action_mentions=action_mentions,
        modifier_applies_to=modifier_applies_to,
        previous_action_requirement=str(row.get("Previous Action Requirement", "") or "").strip().lower(),
        requires_self_status=_normalize_statuses(row.get("Requires Self Status")),
        requires_target_status=_normalize_statuses(row.get("Requires Target Status")),
        requires_resource_threshold=str(row.get("Requires Resource Threshold", "") or "").strip(),
        requires_focus_spend=str(row.get("Requires Focus Spend", "") or "").strip(),
        requires_full_clock=str(row.get("Requires Full Clock", "") or "").strip().lower(),
        targeting_requirement=_split_action_values(row.get("Targeting Requirement")),
        aoe_shape=str(row.get("AOE Shape", "") or "").strip(),
        aoe_size=str(row.get("AOE Size", "") or "").strip(),
        aoe_placement=str(row.get("AOE Placement", "") or "").strip(),
        aoe_target_scope=str(row.get("AOE Target Scope", "") or "").strip(),
        aoe_target_count=str(row.get("AOE Target Count", "") or "").strip(),
        attribute_handling=str(row.get("Attribute Handling", "") or "").strip().lower(),
        attribute_choice_options=str(row.get("Attribute Choice Options", "") or "").strip(),
        attribute_counts_as_override=str(row.get("Attribute Counts As / Override", "") or "").strip(),
        counts_as_action=_split_action_values(row.get("Counts As Action")),
        counts_as_attribute=_split_action_values(row.get("Counts As Attribute")),
        structured_counts_as_action=_split_action_values(row.get("Structured Counts As Action")),
        structured_counts_as_attribute=_split_action_values(row.get("Structured Counts As Attribute")),
        resource_preview_relevant=_boolish(row.get("Resource Preview Relevant")),
        resource_preview_keys=_split_action_values(row.get("Resource Preview Keys")),
        resource_change_timing=_split_action_values(row.get("Resource Change Timing")),
        advantage_kind=str(row.get("Advantage Kind", "") or "").strip(),
        advantage_formula=str(row.get("Advantage Formula / Amount", "") or "").strip(),
        advantage_cap=str(row.get("Advantage Cap", "") or "").strip(),
        disadvantage_kind=str(row.get("Disadvantage Kind", "") or "").strip(),
        disadvantage_formula=str(row.get("Disadvantage Formula / Amount", "") or "").strip(),
        bonus_damage_kind=str(row.get("Bonus Damage Kind", "") or "").strip(),
        bonus_damage_formula=str(row.get("Bonus Damage Formula / Amount", "") or "").strip(),
        bonus_damage_timing=_split_action_values(row.get("Bonus Damage Timing")),
        bonus_damage_applies_to=_split_action_values(row.get("Bonus Damage Applies To")),
        extra_hits_kind=str(row.get("Extra Hits Kind", "") or "").strip(),
        extra_hits_formula=str(row.get("Extra Hits Formula / Amount", "") or "").strip(),
        extra_hits_timing=_split_action_values(row.get("Extra Hits Timing")),
        healing_kind=str(row.get("Healing Kind", "") or "").strip(),
        healing_formula=str(row.get("Healing Formula / Amount", "") or "").strip(),
        healing_applies_to=_split_action_values(row.get("Healing Applies To")),
        armor_gain_kind=str(row.get("Armor Gain Kind", "") or "").strip(),
        armor_gain_formula=str(row.get("Armor Gain Formula / Amount", "") or "").strip(),
        armor_gain_applies_to=_split_action_values(row.get("Armor Gain Applies To")),
        evasion_gain_kind=str(row.get("Evasion Gain Kind", "") or "").strip(),
        evasion_gain_formula=str(row.get("Evasion Gain Formula / Amount", "") or "").strip(),
        evasion_gain_applies_to=_split_action_values(row.get("Evasion Gain Applies To")),
        fills_clock_tracker=str(row.get("Fills Clock / Tracker", "") or "").strip(),
        empties_clock_tracker=str(row.get("Empties Clock / Tracker", "") or "").strip(),
        clock_tracker_preview_keys=_split_action_values(row.get("Clock / Tracker Preview Keys")),
        alt_resource=_boolish(row.get("Alt Resource")),
        alt_resource_name=str(row.get("Alt Resource Name", "") or "").strip(),
        alt_resource_replaces=str(row.get("Alt Resource Replaces", "") or "").strip().lower(),
        clock_names=_normalize_statuses(row.get("Clock Names")),
        other_resource_names=_normalize_statuses(row.get("Other Resource / Tracker Names")),
        structured_resource_keys=_split_action_values(row.get("Structured Resource Keys")),
        structured_gain_rules=_normalize_statuses(row.get("Structured Gain Rules")),
        structured_spend_rules=_normalize_statuses(row.get("Structured Spend Rules")),
        structured_trigger_keys=_split_action_values(row.get("Structured Trigger Keys")),
        structured_trigger_timing=_split_action_values(row.get("Structured Trigger Timing")),
        structured_trigger_effects=_split_action_values(row.get("Structured Trigger Effects")),
        structured_trigger_target_scope=_split_action_values(row.get("Structured Trigger Target Scope")),
        structured_trigger_rules=_normalize_statuses(row.get("Structured Trigger Rules")),
        structured_option_labels=_normalize_statuses(row.get("Structured Option Labels")),
        structured_option_action=_split_action_values(row.get("Structured Option Action")),
        structured_option_costs=_normalize_statuses(row.get("Structured Option Costs")),
        structured_option_conditions=_normalize_statuses(row.get("Structured Option Conditions")),
        structured_option_brief=_normalize_statuses(row.get("Structured Option Brief")),
        requires_player_choice=_boolish(row.get("Requires Player Choice")),
        selection_rule=str(row.get("Selection Rule", "") or "").strip(),
        selection_prompt=str(row.get("Selection Prompt", "") or "").strip(),
        compatibility_type=_split_action_values(row.get("Compatibility Type")),
        conflicts_with=_split_action_values(row.get("Conflicts With")),
        parse_notes=_split_action_values(row.get("Parse Notes")),
        effect_variant="base",
        effect_label=str(row.get("Feature Name", "") or row.get("Technique Name", "") or "").strip(),
        raw=dict(row),
    )


def _clean_tuple(values: Iterable[str]) -> tuple[str, ...]:
    cleaned: list[str] = []
    for value in values:
        normalized = str(value or "").strip()
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return tuple(cleaned)


def _row_has_base_state(effect: TechniqueMatrixEffect) -> bool:
    if effect.alt_resource or effect.clock_names or effect.fills_clock_tracker or effect.empties_clock_tracker:
        return True
    if effect.structured_resource_keys or effect.structured_gain_rules or effect.structured_spend_rules:
        return True
    if effect.engine_apply_mode in {"stateful_system", "passive_always_on"}:
        return True
    if effect.category in {"alt_resource", "clock_rule", "tracker_rule", "loadout_choice", "status_rule"}:
        return True
    if (
        effect.advantage_formula
        or effect.disadvantage_formula
        or effect.bonus_damage_formula
        or effect.extra_hits_formula
        or effect.healing_formula
        or effect.armor_gain_formula
        or effect.evasion_gain_formula
        or effect.counts_as_action
        or effect.counts_as_attribute
        or effect.structured_counts_as_action
        or effect.structured_counts_as_attribute
    ) and not effect.structured_option_labels:
        return True
    return False


def _expand_effect_row(effect: TechniqueMatrixEffect) -> list[TechniqueMatrixEffect]:
    expanded: list[TechniqueMatrixEffect] = []

    if _row_has_base_state(effect):
        base_feature_name = effect.feature_name
        base_effect_label = effect.effect_label
        if effect.category == "alt_resource" and effect.alt_resource_name:
            base_feature_name = f"{effect.alt_resource_name} Resource"
            base_effect_label = base_feature_name
        expanded.append(effect)
        if base_feature_name != effect.feature_name or base_effect_label != effect.effect_label:
            expanded[-1] = replace(expanded[-1], feature_name=base_feature_name, effect_label=base_effect_label)

    option_count = max(
        len(effect.structured_option_labels),
        len(effect.structured_option_brief),
        len(effect.structured_option_conditions),
        len(effect.structured_option_costs),
        len(effect.structured_option_action),
    )
    if option_count > 0:
        action_defaults = effect.structured_option_action or effect.modifier_applies_to or effect.action_mentions or effect.action_keys
        for index in range(option_count):
            label = effect.structured_option_labels[index] if index < len(effect.structured_option_labels) else effect.feature_name or effect.technique_name
            brief = effect.structured_option_brief[index] if index < len(effect.structured_option_brief) else effect.rule_text
            condition = effect.structured_option_conditions[index] if index < len(effect.structured_option_conditions) else ""
            cost = effect.structured_option_costs[index] if index < len(effect.structured_option_costs) else ""
            action_value = action_defaults[index] if index < len(action_defaults) else (action_defaults[0] if action_defaults else "")
            expanded.append(
                replace(
                    effect,
                    feature_name=str(label or effect.feature_name or effect.technique_name).strip(),
                    rule_text=str(brief or effect.rule_text).strip(),
                    engine_apply_mode="optional_selection",
                    ui_surface="setup_dropdown",
                    action_keys=_clean_tuple([action_value] if action_value else effect.action_keys),
                    action_mentions=_clean_tuple([action_value] if action_value else effect.action_mentions),
                    modifier_applies_to=_clean_tuple([action_value] if action_value else effect.modifier_applies_to),
                    requires_player_choice=True,
                    selection_prompt=effect.selection_prompt or "Choose techniques to apply...",
                    requires_resource_threshold=cost or effect.requires_resource_threshold,
                    targeting_requirement=_clean_tuple([condition] if condition else effect.targeting_requirement),
                    effect_variant="option",
                    effect_label=str(label or effect.feature_name or effect.technique_name).strip(),
                )
            )

    trigger_count = max(
        len(effect.structured_trigger_keys),
        len(effect.structured_trigger_timing),
        len(effect.structured_trigger_effects),
        len(effect.structured_trigger_target_scope),
        len(effect.structured_trigger_rules),
    )
    if trigger_count > 0:
        for index in range(trigger_count):
            trigger_key = effect.structured_trigger_keys[index] if index < len(effect.structured_trigger_keys) else ""
            trigger_timing = effect.structured_trigger_timing[index] if index < len(effect.structured_trigger_timing) else ""
            trigger_effect = effect.structured_trigger_effects[index] if index < len(effect.structured_trigger_effects) else ""
            trigger_scope = effect.structured_trigger_target_scope[index] if index < len(effect.structured_trigger_target_scope) else ""
            trigger_rule = effect.structured_trigger_rules[index] if index < len(effect.structured_trigger_rules) else effect.rule_text
            expanded.append(
                replace(
                    effect,
                    feature_name=str(trigger_key or effect.feature_name or effect.technique_name).strip(),
                    rule_text=str(trigger_rule or effect.rule_text).strip(),
                    engine_apply_mode="triggered_resolution",
                    ui_surface="result_or_trigger_notice",
                    selection_prompt="",
                    effect_variant="trigger",
                    effect_label=str(trigger_key or trigger_effect or effect.feature_name or effect.technique_name).strip(),
                    targeting_requirement=_clean_tuple([trigger_scope] if trigger_scope else effect.targeting_requirement),
                    parse_notes=_clean_tuple(
                        list(effect.parse_notes)
                        + ([trigger_timing] if trigger_timing else [])
                        + ([trigger_effect] if trigger_effect else [])
                    ),
                )
            )

    if not expanded:
        expanded.append(effect)

    deduped: list[TechniqueMatrixEffect] = []
    seen: set[tuple[str, int, str, str, str]] = set()
    for row in expanded:
        key = (
            row.technique_key,
            int(row.level or 0),
            str(row.effect_variant or "").strip().lower(),
            str(row.effect_label or row.feature_name or "").strip().lower(),
            str(row.engine_apply_mode or "").strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)
    return deduped


def load_technique_matrix_effects(*, workbook_path: Path = WORKBOOK_PATH) -> list[TechniqueMatrixEffect]:
    target_path = Path(workbook_path)
    mtime = target_path.stat().st_mtime if target_path.exists() else None
    if _MATRIX_CACHE["mtime"] == mtime and _MATRIX_CACHE["effects"]:
        return list(_MATRIX_CACHE["effects"])
    workbook = load_workbook(target_path, read_only=True, data_only=True)
    if TECHNIQUE_MATRIX_SHEET not in workbook.sheetnames:
        raise ValueError(f"{TECHNIQUE_MATRIX_SHEET} sheet not found in {target_path}")
    sheet = workbook[TECHNIQUE_MATRIX_SHEET]
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(value or "").strip() for value in rows[0]]
    effects: list[TechniqueMatrixEffect] = []
    for values in rows[1:]:
        if not any(values):
            continue
        row = {headers[index]: values[index] for index in range(min(len(headers), len(values)))}
        technique_name = str(row.get("Technique Name", "") or "").strip()
        if not technique_name:
            continue
        effects.extend(_expand_effect_row(_parse_effect_row(row)))
    _MATRIX_CACHE["mtime"] = mtime
    _MATRIX_CACHE["effects"] = effects
    return list(effects)


def effects_for_character_techniques(
    character_techniques: Iterable[dict],
    *,
    workbook_path: Path = WORKBOOK_PATH,
) -> list[TechniqueMatrixEffect]:
    unlocked = {
        str(row.get("technique_key", "")).strip().lower(): int(row.get("level", 0) or 0)
        for row in character_techniques or []
        if str(row.get("technique_key", "")).strip()
    }
    rows = []
    for effect in load_technique_matrix_effects(workbook_path=workbook_path):
        owned_level = int(unlocked.get(effect.technique_key, 0) or 0)
        if owned_level >= effect.level:
            rows.append(effect)
    return rows


def _effect_matches_action(effect: TechniqueMatrixEffect, context: ActionContext) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if effect.category == "alt_resource" and effect.effect_variant == "base":
        candidate_keys = {
            _normalize_resource_key(effect.alt_resource_name),
            *[_normalize_resource_key(value) for value in effect.structured_resource_keys],
        }
        candidate_keys = {value for value in candidate_keys if value}
        if candidate_keys and context.active_resource_keys and not (candidate_keys & context.active_resource_keys):
            return False, reasons
        reasons.append("alt_resource_global")
    else:
        action_pool = set(effect.action_keys) | set(effect.action_mentions) | set(effect.modifier_applies_to)
        if not action_pool:
            return False, reasons
        if action_pool and not (action_pool & context.effective_action_keys):
            return False, reasons
        if action_pool:
            reasons.append("action_match")
    if effect.previous_action_requirement:
        if effect.previous_action_requirement not in context.previous_action_keys:
            return False, reasons
        reasons.append("previous_action")
    if effect.requires_self_status and not set(effect.requires_self_status).issubset(context.active_statuses):
        return False, reasons
    if effect.requires_self_status:
        reasons.append("self_status")
    if effect.requires_target_status and not set(effect.requires_target_status).issubset(context.target_statuses):
        return False, reasons
    if effect.requires_target_status:
        reasons.append("target_status")
    if effect.requires_full_clock:
        if str(effect.requires_full_clock).strip().lower() not in context.full_clock_keys:
            return False, reasons
        reasons.append("full_clock")
    if effect.alt_resource and effect.alt_resource_name:
        reasons.append("resource_system")
    return True, reasons


def _effect_has_passive_payload(effect: TechniqueMatrixEffect) -> bool:
    return bool(
        effect.advantage_formula
        or effect.disadvantage_formula
        or effect.bonus_damage_formula
        or effect.extra_hits_formula
        or effect.healing_formula
        or effect.armor_gain_formula
        or effect.evasion_gain_formula
        or effect.counts_as_action
        or effect.counts_as_attribute
        or effect.structured_counts_as_action
        or effect.structured_counts_as_attribute
        or effect.alt_resource
        or effect.clock_names
        or effect.fills_clock_tracker
        or effect.empties_clock_tracker
    )


def _granted_action_label_tokens(row: dict) -> set[str]:
    values = {
        _normalize_label_key(row.get("source_name", "")),
        _normalize_label_key(row.get("display_name", "")),
    }
    source_name = str(row.get("source_name", "") or "").strip()
    if ":" in source_name:
        values.add(_normalize_label_key(source_name.split(":", 1)[-1]))
    payload = dict(row.get("payload_json") or {})
    values.add(_normalize_label_key(payload.get("label", "")))
    return {value for value in values if value}


def _is_granted_action_matrix_effect(effect: TechniqueMatrixEffect, granted_action_sources: list[dict]) -> bool:
    technique_key = str(getattr(effect, "technique_key", "") or "").strip().lower()
    feature_name = _normalize_label_key(getattr(effect, "feature_name", "") or getattr(effect, "effect_label", "") or "")
    if not technique_key or not feature_name:
        return False
    for row in granted_action_sources or []:
        if str(row.get("technique_key", "")).strip().lower() != technique_key:
            continue
        if feature_name in _granted_action_label_tokens(row):
            return True
    return False


def _condition_matches_context(condition_json: dict, context: ActionContext) -> bool:
    condition = dict(condition_json or {})
    if not condition:
        return True
    all_conditions = list(condition.get("all") or [])
    if all_conditions and not all(_condition_matches_context(dict(item or {}), context) for item in all_conditions):
        return False
    any_conditions = list(condition.get("any") or [])
    if any_conditions and not any(_condition_matches_context(dict(item or {}), context) for item in any_conditions):
        return False
    negated = condition.get("not")
    if isinstance(negated, dict) and _condition_matches_context(negated, context):
        return False
    kind = str(condition.get("kind", "") or "").strip().lower()
    if kind == "named_condition":
        required_name = str(condition.get("condition_key", "") or condition.get("name", "")).strip().lower()
        return bool(required_name) and required_name in context.named_conditions
    if kind == "granted_action_source":
        required_source = str(condition.get("grant_key", "") or condition.get("source_key", "")).strip().lower()
        return bool(required_source) and required_source in context.granted_action_sources
    if kind == "target_limit":
        exact_value = condition.get("value")
        if exact_value is not None:
            return context.target_count == max(0, int(exact_value or 0))
        min_value = condition.get("min")
        if min_value is not None and context.target_count < max(0, int(min_value or 0)):
            return False
        max_value = condition.get("max")
        if max_value is not None and context.target_count > max(0, int(max_value or 0)):
            return False
        return True
    if kind == "focus_spent":
        min_value = condition.get("min")
        if min_value is not None and context.focus_spent < max(0, int(min_value or 0)):
            return False
        max_value = condition.get("max")
        if max_value is not None and context.focus_spent > max(0, int(max_value or 0)):
            return False
        return True
    if kind == "combat_state":
        return bool(context.in_combat) is bool(condition.get("value"))
    if kind == "previous_action":
        required_action = str(condition.get("action_key", "") or "").strip().lower()
        return bool(required_action) and required_action in context.previous_action_keys
    required_self_status = {
        str(value).strip()
        for value in list(condition.get("requires_self_status") or [])
        if str(value).strip()
    }
    if required_self_status and not required_self_status.issubset(context.active_statuses):
        return False
    required_target_status = {
        str(value).strip()
        for value in list(condition.get("requires_target_status") or [])
        if str(value).strip()
    }
    if required_target_status and not required_target_status.issubset(context.target_statuses):
        return False
    required_previous_action = str(condition.get("previous_action", "") or "").strip().lower()
    if required_previous_action and required_previous_action not in context.previous_action_keys:
        return False
    any_previous_actions = {
        str(value).strip().lower()
        for value in list(condition.get("any_previous_action") or [])
        if str(value).strip()
    }
    if any_previous_actions and not any_previous_actions.intersection(context.previous_action_keys):
        return False
    required_named_conditions = {
        str(value).strip().lower()
        for value in list(condition.get("requires_named_condition") or [])
        if str(value).strip()
    }
    if required_named_conditions and not required_named_conditions.issubset(context.named_conditions):
        return False
    any_named_conditions = {
        str(value).strip().lower()
        for value in list(condition.get("any_named_condition") or [])
        if str(value).strip()
    }
    if any_named_conditions and not any_named_conditions.intersection(context.named_conditions):
        return False
    forbidden_named_conditions = {
        str(value).strip().lower()
        for value in list(condition.get("forbids_named_condition") or [])
        if str(value).strip()
    }
    if forbidden_named_conditions and forbidden_named_conditions.intersection(context.named_conditions):
        return False
    required_grant_sources = {
        str(value).strip().lower()
        for value in list(condition.get("requires_granted_action_source") or [])
        if str(value).strip()
    }
    if required_grant_sources and not required_grant_sources.issubset(context.granted_action_sources):
        return False
    any_grant_sources = {
        str(value).strip().lower()
        for value in list(condition.get("any_granted_action_source") or [])
        if str(value).strip()
    }
    if any_grant_sources and not any_grant_sources.intersection(context.granted_action_sources):
        return False
    target_limit = condition.get("target_limit")
    if target_limit is not None and context.target_count != max(0, int(target_limit or 0)):
        return False
    min_focus_spent = condition.get("min_focus_spent")
    if min_focus_spent is not None and context.focus_spent < max(0, int(min_focus_spent or 0)):
        return False
    requires_combat = condition.get("requires_combat")
    if requires_combat is not None and bool(context.in_combat) is not bool(requires_combat):
        return False
    required_attribute = str(condition.get("requires_attribute", "") or "").strip().lower()
    if required_attribute and required_attribute not in context.effective_attribute_keys:
        return False
    return True


def _canonical_effect_matches_action(effect: dict, context: ActionContext) -> bool:
    applies_to_actions = {
        str(value).strip().lower()
        for value in list(effect.get("applies_to_actions") or [])
        if str(value).strip()
    }
    if applies_to_actions and not (applies_to_actions & context.effective_action_keys):
        return False
    return _condition_matches_context(dict(effect.get("condition_json") or {}), context)


def _replace_focus_terms(text: str, replacement: str) -> str:
    updated = str(text or "")
    updated = updated.replace("current Focus resource", replacement)
    updated = updated.replace("Focus resource", replacement)
    updated = updated.replace("Focus", replacement)
    return updated


def _apply_canonical_effect_to_description(state: ActionDescriptionState, effect: dict) -> None:
    for op in list(effect.get("operations") or []):
        op_code = str(op.get("op_code", "") or "").strip().lower()
        value_formula = str(op.get("value_formula", "") or "").strip()
        value_json = dict(op.get("value_json") or {})
        summary_text = str(op.get("summary_text", "") or "").strip()
        result_text = str(op.get("result_text", "") or "").strip()
        if op_code == "modify.cost.resource":
            replacement = str(value_json.get("display_name", "") or value_formula or "").strip()
            if replacement:
                state.cost_text = _rewrite_focus_gain_text(state.cost_text, replacement)
                state.clinical_text = _rewrite_focus_gain_text(state.clinical_text, replacement)
                state.targeting_text = _rewrite_focus_gain_text(state.targeting_text, replacement)
                state.roll_text = _rewrite_focus_gain_text(state.roll_text, replacement)
                state.resolution_text = _rewrite_focus_gain_text(state.resolution_text, replacement)
                state.cost_text = _replace_focus_terms(state.cost_text, replacement)
                state.clinical_text = _replace_focus_terms(state.clinical_text, replacement)
                state.targeting_text = _replace_focus_terms(state.targeting_text, replacement)
                state.roll_text = _replace_focus_terms(state.roll_text, replacement)
                state.resolution_text = _replace_focus_terms(state.resolution_text, replacement)
            continue
        elif op_code == "modify.roll.advantage":
            state.add_advantage(value_formula)
        elif op_code == "modify.roll.disadvantage":
            state.add_disadvantage(value_formula)
        elif op_code == "modify.payload.damage":
            state.add_bonus_damage(value_formula)
        elif op_code == "modify.payload.hits":
            state.add_extra_hits(value_formula)
        elif op_code.startswith("modify.target."):
            target_path = str(op.get("target_path", "") or "").strip()
            if target_path:
                state.append_summary(f"{target_path}: {value_formula or value_json}")
        elif op_code in {"set_state", "apply_status", "gain_resource", "spend_resource"} and summary_text:
            state.append_summary(summary_text)
        if summary_text and op_code not in {"set_state", "apply_status", "gain_resource", "spend_resource"}:
            state.append_summary(summary_text)
        if result_text:
            state.append_summary(result_text)


def _canonical_effect_resource_keys(effect: dict) -> set[str]:
    keys: set[str] = set()
    for op in list(effect.get("operations") or []):
        if str(op.get("op_code", "") or "").strip().lower() != "modify.cost.resource":
            continue
        value_formula = str(op.get("value_formula", "") or "").strip().lower()
        if value_formula:
            keys.add(value_formula)
        value_json = dict(op.get("value_json") or {})
        display_name = str(value_json.get("display_name", "") or "").strip().lower()
        if display_name:
            keys.add(display_name.rstrip("s"))
            keys.add(display_name)
    return {key for key in keys if key}


def _resolve_canonical_effect_conflicts(effects: list[dict], context: ActionContext) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    passthrough: list[dict] = []
    for effect in list(effects or []):
        group_key = str(effect.get("conflict_group_key", "") or "").strip().lower()
        if not group_key:
            passthrough.append(effect)
            continue
        grouped.setdefault(group_key, []).append(effect)
    resolved = list(passthrough)
    for group_key, group_rows in grouped.items():
        if len(group_rows) <= 1:
            resolved.extend(group_rows)
            continue
        if group_key == "alt_focus_resource":
            active_keys = {str(value).strip().lower() for value in context.active_resource_keys if str(value).strip()}
            matching = [row for row in group_rows if _canonical_effect_resource_keys(row) & active_keys]
            if matching:
                resolved.extend(matching[:1])
                continue
        group_rows = sorted(
            group_rows,
            key=lambda row: (int(row.get("priority", 100) or 100), str(row.get("effect_key", "")).strip().lower()),
        )
        resolved.append(group_rows[0])
    return resolved


def _parse_int_formula(value: str) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    if re.fullmatch(r"[+-]?\d+", text):
        try:
            return int(text)
        except ValueError:
            return None
    return None


def _alt_focus_gain_label(name: str) -> str:
    normalized = str(name or "").strip()
    lowered = normalized.casefold()
    explicit = {
        "weapons": "Weapon",
        "bullets": "Bullet",
        "cards": "Card",
        "verses": "Verse",
    }
    if lowered in explicit:
        return explicit[lowered]
    if lowered.endswith("s") and len(normalized) > 1:
        return normalized[:-1]
    return normalized or "Focus"


def _rewrite_focus_gain_text(text: str, replacement: str) -> str:
    updated = str(text or "")
    singular = _alt_focus_gain_label(replacement)
    direct_replacements = {
        "Gain 1 of your current Focus resource.": f"Gain `1 {singular}`.",
        "gain 1 of your current Focus resource.": f"gain `1 {singular}`.",
        "Gain your current Focus resource equal to Hits, minimum 2.": f"Gain `{replacement}` equal to Hits, minimum `2`.",
        "gain your current Focus resource equal to Hits, minimum 2.": f"gain `{replacement}` equal to Hits, minimum `2`.",
    }
    for needle, value in direct_replacements.items():
        updated = updated.replace(needle, value)
    return updated


def resolve_action_effects(
    character_techniques: Iterable[dict],
    context: ActionContext,
    *,
    workbook_path: Path = WORKBOOK_PATH,
) -> list[ResolvedEffect]:
    resolved: list[ResolvedEffect] = []
    for effect in effects_for_character_techniques(character_techniques, workbook_path=workbook_path):
        matches, reasons = _effect_matches_action(effect, context)
        if not matches:
            continue
        base_passive_override = (
            effect.effect_variant == "base"
            and not effect.structured_option_labels
            and _effect_has_passive_payload(effect)
        )
        if effect.effect_variant == "option":
            state = "optional"
        elif effect.effect_variant == "trigger":
            state = "triggered"
        elif effect.engine_apply_mode in {"stateful_system"}:
            state = "stateful"
        elif effect.engine_apply_mode in {"triggered_resolution", "combo_triggered"}:
            state = "triggered"
        elif effect.engine_apply_mode == "optional_selection" and not base_passive_override and (
            effect.requires_player_choice
            or effect.structured_option_labels
            or effect.ui_surface in {"setup_dropdown", "setup_dropdown_or_followup"}
        ):
            state = "optional"
        else:
            state = "automatic"
        resolved.append(ResolvedEffect(effect=effect, state=state, reasons=tuple(reasons)))
    return resolved


def _attribute_text_for_context(context: ActionContext) -> str:
    if context.action_key == "skirmish":
        return "**Body** or **Talent**"
    if context.action_key == "cast":
        return "**Spirit**"
    if context.action_key == "finisher":
        if context.attribute_key:
            return f"**{context.attribute_key.title()}**"
        return "the chosen attribute"
    if context.action_key == "dodge":
        return "**Talent** or **Mind**"
    if context.action_key == "punish":
        return "**Body** or **Talent**"
    if context.attribute_key:
        return f"**{context.attribute_key.title()}**"
    return ""


def _build_base_description(context: ActionContext) -> ActionDescriptionState:
    action_definition = get_action_definition(context.action_key)
    if action_definition:
        cost_display = str((action_definition.get("cost_profile") or {}).get("display_text", "") or "").strip()
        clinical_summary = str(action_definition.get("clinical_summary", "") or "").strip()
        target_text = str((action_definition.get("target_profile") or {}).get("display_text", "") or "").strip()
        roll_text = str((action_definition.get("roll_profile") or {}).get("display_text", "") or "").strip()
        result_text = str((action_definition.get("result_profile") or {}).get("display_text", "") or "").strip()
        state = ActionDescriptionState(
            targeting_text=target_text,
            roll_text=roll_text,
            resolution_text=result_text,
            cost_text=f"Cost: {cost_display}." if cost_display else "",
            clinical_text=clinical_summary,
        )
        attribute_text = _attribute_text_for_context(context)
        if attribute_text:
            state.roll_text = state.roll_text.replace("Body or Talent", attribute_text.replace("**", ""))
            state.roll_text = state.roll_text.replace("Spirit", attribute_text.replace("**", ""))
            state.roll_text = state.roll_text.replace("the selected attribute", attribute_text.replace("**", ""))
            state.clinical_text = state.clinical_text.replace("Body or Talent", attribute_text)
            state.clinical_text = state.clinical_text.replace("Spirit", attribute_text)
            state.clinical_text = state.clinical_text.replace("the selected attribute", attribute_text)
        return state
    base = BASE_ACTION_TEMPLATES.get(context.action_key) or ActionDescriptionState(
        targeting_text=f"Resolve `{context.action_key}` according to its base rules."
    )
    state = ActionDescriptionState(
        targeting_text=base.targeting_text,
        roll_text=base.roll_text,
        resolution_text=base.resolution_text,
        cost_text=base.cost_text,
        clinical_text=base.clinical_text,
        extra_clauses=list(base.extra_clauses),
        summary_bullets=list(base.summary_bullets),
    )
    attribute_text = _attribute_text_for_context(context)
    if attribute_text:
        state.roll_text = state.roll_text.replace("**Body** or **Talent**", attribute_text)
        state.roll_text = state.roll_text.replace("**Spirit**", attribute_text)
        state.roll_text = state.roll_text.replace("the selected attribute", attribute_text)
        state.clinical_text = state.clinical_text.replace("**Body** or **Talent**", attribute_text)
        state.clinical_text = state.clinical_text.replace("**Spirit**", attribute_text)
        state.clinical_text = state.clinical_text.replace("the selected attribute", attribute_text)
    return state


def _apply_effect_to_description(
    state: ActionDescriptionState,
    effect: TechniqueMatrixEffect,
    *,
    stateful_only: bool = False,
) -> None:
    if (
        not stateful_only
        and effect.effect_variant == "base"
        and effect.engine_apply_mode == "optional_selection"
    ):
        # Legacy matrix rows in this bucket often describe available mode choices,
        # granted actions, or conditional branches. Their actual math is already
        # handled elsewhere; pushing their prose directly into the setup draft
        # creates false "already applied" bullets.
        return
    if effect.alt_resource and effect.alt_resource_name:
        replacement = effect.alt_resource_name
        state.cost_text = _rewrite_focus_gain_text(state.cost_text, replacement)
        state.clinical_text = _rewrite_focus_gain_text(state.clinical_text, replacement)
        state.resolution_text = _rewrite_focus_gain_text(state.resolution_text, replacement)
        state.cost_text = state.cost_text.replace("current Focus resource", replacement)
        state.cost_text = state.cost_text.replace("Focus resource", replacement)
        state.cost_text = state.cost_text.replace("Focus", replacement)
        state.clinical_text = state.clinical_text.replace("current Focus resource", replacement)
        state.clinical_text = state.clinical_text.replace("Focus resource", replacement)
        state.clinical_text = state.clinical_text.replace("Focus", replacement)
        state.resolution_text = state.resolution_text.replace("current Focus resource", replacement)
        state.resolution_text = state.resolution_text.replace("Focus resource", replacement)
        state.clinical_text = state.clinical_text.replace("current Focus resource", replacement)
        state.clinical_text = state.clinical_text.replace("Focus resource", replacement)
    if stateful_only:
        return
    if effect.effect_variant == "option":
        if effect.aoe_target_count in {"1", "single_target"}:
            if effect.aoe_size and "range" in effect.aoe_size:
                range_text = effect.aoe_size.replace("_", " ")
                state.append_summary(f"Targeting becomes one target within {range_text.split()[-1]} range")
            else:
                state.append_summary("Targeting becomes one target")
        elif effect.aoe_shape == "line":
            size_text = f" {effect.aoe_size}" if effect.aoe_size else ""
            state.append_summary(f"Targeting becomes a{size_text} line")
        elif effect.aoe_shape == "zone":
            size_text = effect.aoe_size or "zone"
            state.append_summary(f"Targeting becomes a {size_text} zone")
        elif effect.aoe_shape == "adjacent" and "adjacent" not in state.targeting_text.lower():
            state.append_summary("Targeting becomes adjacent target(s)")
    if effect.advantage_formula:
        state.add_advantage(effect.advantage_formula)
    if effect.disadvantage_formula:
        state.add_disadvantage(effect.disadvantage_formula)
    if effect.bonus_damage_formula:
        state.add_bonus_damage(effect.bonus_damage_formula)
    if effect.extra_hits_formula:
        state.add_extra_hits(effect.extra_hits_formula)
    if effect.healing_formula:
        state.append_summary(f"Healing: {effect.healing_formula}")
    if effect.armor_gain_formula:
        state.append_summary(f"Armor gain: {effect.armor_gain_formula}")
    if effect.evasion_gain_formula:
        state.append_summary(f"Evasion gain: {effect.evasion_gain_formula}")
    counts_as = list(effect.structured_counts_as_action or effect.counts_as_action)
    if counts_as:
        pretty = ", ".join(f"**{value.replace('_', ' ').title()}**" for value in counts_as)
        state.append_summary(f"Counts as {pretty}")
    if effect.rule_text and effect.engine_apply_mode in {"triggered_resolution", "combo_triggered"}:
        state.append_summary(effect.rule_text)


def build_action_render_draft(
    character_techniques: Iterable[dict],
    context: ActionContext,
    *,
    workbook_path: Path = WORKBOOK_PATH,
) -> ActionRenderDraft:
    technique_rows = list(character_techniques or [])
    all_granted_action_sources = list_granted_action_definitions_for_character(technique_rows)
    granted_action_sources = [
        row
        for row in all_granted_action_sources
        if str(row.get("action_key", "")).strip().lower() == context.action_key
    ]
    if all_granted_action_sources:
        context = replace(
            context,
            granted_action_sources={
                *context.granted_action_sources,
                *{
                    str(row.get("grant_key", "")).strip().lower()
                    for row in all_granted_action_sources
                    if str(row.get("grant_key", "")).strip()
                },
                *{
                    str(row.get("technique_key", "")).strip().lower()
                    for row in all_granted_action_sources
                    if str(row.get("technique_key", "")).strip()
                },
            },
        )
    action_definition = get_action_definition(context.action_key)
    command_surfaces = list_command_surface_definitions_for_character(
        technique_rows,
        source_action_key=context.action_key,
    )
    owned_technique_keys = {
        str(row.get("technique_key", "")).strip().lower()
        for row in technique_rows
        if str(row.get("technique_key", "")).strip()
    }
    generic_followup_ops = [
        row
        for row in list_generic_followup_op_definitions(source_action_key=context.action_key)
        if not row.get("source_technique_keys")
        or bool(
            {
                str(item or "").strip().lower()
                for item in list(row.get("source_technique_keys", []) or [])
                if str(item or "").strip()
            }
            & owned_technique_keys
        )
    ]
    canonical_effects = _resolve_canonical_effect_conflicts([
        effect
        for effect in list_technique_effect_definitions_for_character(technique_rows)
        if _canonical_effect_matches_action(effect, context)
    ], context)
    canonical_optional_effects = [
        effect
        for effect in canonical_effects
        if str(effect.get("selection_mode", "") or "").strip().lower() in {"optional", "selected"}
    ]
    resolved = [
        row
        for row in resolve_action_effects(technique_rows, context, workbook_path=workbook_path)
        if not _is_granted_action_matrix_effect(row.effect, all_granted_action_sources)
    ]
    automatic = [row for row in resolved if row.state == "automatic"]
    optional = [row for row in resolved if row.state == "optional"]
    triggered = [row for row in resolved if row.state == "triggered"]
    stateful = [row for row in resolved if row.state == "stateful"]
    description_state = _build_base_description(context)
    for effect in canonical_effects:
        selection_mode = str(effect.get("selection_mode", "") or "").strip().lower()
        phase = str(effect.get("phase", "") or "").strip().lower()
        if selection_mode not in {"automatic", "auto", ""}:
            continue
        if phase not in {"passive_precheck", "setup_auto", "pre_roll", ""}:
            continue
        _apply_canonical_effect_to_description(description_state, effect)
    for row in stateful:
        _apply_effect_to_description(description_state, row.effect, stateful_only=True)
    for row in automatic:
        _apply_effect_to_description(description_state, row.effect)
    lookup_effects: list[TechniqueMatrixEffect] = []
    for row in resolved:
        effect = row.effect
        if effect.lookup_button_visibility not in {"when_applied", "passive_if_applied_or_selected_if_optional", "auto_apply_with_lookup_button"}:
            continue
        if effect.category == "alt_resource" and effect.effect_variant == "base":
            continue
        if row.state == "optional":
            continue
        if effect.engine_apply_mode == "optional_selection":
            continue
        if not _effect_has_passive_payload(effect):
            continue
        lookup_effects.append(effect)
    return ActionRenderDraft(
        context=context,
        description=description_state.render(),
        action_definition=action_definition,
        cost_line=description_state.cost_text.rstrip("."),
        clinical_summary=(description_state.clinical_text or " ".join(
            part for part in [description_state.targeting_text, description_state.roll_text, description_state.resolution_text] if part
        )).strip(),
        summary_bullets=list(description_state.summary_bullets),
        granted_action_sources=granted_action_sources,
        command_surfaces=command_surfaces,
        generic_followup_ops=generic_followup_ops,
        canonical_effects=canonical_effects,
        canonical_optional_effects=canonical_optional_effects,
        automatic_effects=automatic,
        optional_effects=optional,
        triggered_effects=triggered,
        stateful_effects=stateful,
        lookup_button_effects=lookup_effects,
    )
