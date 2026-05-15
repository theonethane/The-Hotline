from __future__ import annotations

from dataclasses import asdict, dataclass


ATTRIBUTE_KEYS = ("body", "talent", "spirit", "mind")
ATTRIBUTE_BASE_VALUES = {
    "primary": 4,
    "secondary": 3,
    "tertiary": 2,
}

SKILL_ATTRIBUTE_MAP = {
    "break": "body",
    "endure": "body",
    "menace": "body",
    "defend": "body",
    "finesse": "talent",
    "lurk": "talent",
    "move": "talent",
    "react": "talent",
    "absorb": "spirit",
    "intuit": "spirit",
    "connect": "spirit",
    "luck": "spirit",
    "deceive": "mind",
    "command": "mind",
    "unveil": "mind",
    "tinker": "mind",
}

ACTION_KEYS = (
    "jump",
    "stride",
    "cast",
    "skirmish",
    "finisher",
    "duel",
    "block",
    "dodge",
    "clash",
    "punish",
    "breathe",
    "charge",
    "hide",
    "shove",
    "investigate",
    "interact",
    "improvise",
)

MODIFIER_STAT_KEYS = (
    "advantage",
    "disadvantage",
    "crit_range_min",
    "flat_damage",
    "bonus_hits",
    "range_delta",
    "range_override",
    "focus_cost_delta",
    "ap_cost_delta",
    "influence_cost_delta",
    "swift",
    "ignore_armor",
    "post_action_damage",
    "target_limit_delta",
)

STAT_GROUPS = (
    "attribute",
    "combat",
    "resilience",
    "economy",
    "progression",
    "roll",
    "meta",
)

ADVANCEMENT_CATEGORIES = (
    "attribute_increase",
    "skill_rank",
    "ability_rank",
    "ability_word",
    "boon",
    "outlook",
    "technique_level",
    "highest_attribute_increase",
    "custom",
)


@dataclass(frozen=True)
class DawnHouseRules:
    key: str = "dawn_house_default"
    title: str = "DAWN House Rules"
    progression_mode: str = "advancements"
    starting_tier: int = 1
    max_tier: int = 6
    starting_character_ranks: int = 10
    min_creation_skill_ranks: int = 4
    starting_technique_levels: int = 5
    default_crit_range_min: int = 6
    default_influence_start: int = 0
    use_strain: bool = True
    strain_max: int = 4

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_HOUSE_RULES = DawnHouseRules()


def allocation_base_value(allocation_key: str) -> int:
    return ATTRIBUTE_BASE_VALUES.get(str(allocation_key or "").strip().lower(), 0)
