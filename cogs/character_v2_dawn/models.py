from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class CombatStatBlock:
    health_start: int
    speed_start: int
    focus_start: int
    armor_start: int = 0
    evasion_start: int = 0


@dataclass(slots=True)
class RollModifierContribution:
    source_name: str
    stat_key: str
    modifier_mode: str
    value: int | None = None
    formula_text: str = ""
    notes: str = ""


@dataclass(slots=True)
class RollModifierSummary:
    totals: dict[str, int | None] = field(default_factory=dict)
    sources: list[RollModifierContribution] = field(default_factory=list)
    annotations: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TechniqueActionOption:
    technique_key: str
    technique_name: str
    option_key: str
    label: str
    source_name: str
    action_key: str
    prompt: str
    brief: str
    resource_costs: list[dict]
    applied_modifiers: list[dict]
    counts_as_action_keys: list[str]
    counts_as_attribute_keys: list[str]
    replaces_action_keys: list[str]
    replaces_attribute_keys: list[str]
    condition_text: str
    condition_json: dict
    trigger_rows: list[dict]
    post_resolution: list[str]
