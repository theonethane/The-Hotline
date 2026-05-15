from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Mapping


ACTION_KEYS = {
    "breathe",
    "block",
    "cast",
    "charge",
    "clash",
    "dodge",
    "duel",
    "finisher",
    "hide",
    "improvise",
    "interact",
    "investigate",
    "jab",
    "jump",
    "prep",
    "punish",
    "shove",
    "skirmish",
    "stride",
}

SPECIAL_TRIGGER_KEYS = {
    "take_strain",
    "receive_effect",
    "gain_effect",
    "increase_tension",
    "turn_start",
    "turn_end",
    "scene_start",
    "scene_end",
    "action",
}

EVENT_KEYS = ACTION_KEYS | SPECIAL_TRIGGER_KEYS

TARGET_KEYS = {
    "none",
    "self",
    "target",
    "affected_target",
    "primary_target",
    "selected_target",
    "one",
    "two",
    "ally",
    "enemy",
    "all_allies",
    "all_enemies",
    "adjacent_ally",
    "adjacent_enemy",
    "adjacent_allies",
    "adjacent_enemies",
    "empty_space",
    "obstacle",
    "board_edge",
    "barrier",
    "pillar",
    "trap",
    "spirit_flame",
    "talisman",
    "brand_host",
    "seal_host",
    "polygon",
}

FREQUENCY_KEYS = {
    "",
    "always",
    "1/turn",
    "2/turn",
    "first/turn",
    "1/scene",
}

SCOPE_KEYS = {
    "",
    "action",
    "self",
    "per_target",
    "followup",
    "scene",
}

DURATION_KEYS = {
    "",
    "instant",
    "this_action",
    "this_turn",
    "next_turn",
    "scene",
    "until_hit",
    "until_moved",
}

PLACEMENT_KEYS = {
    "",
    "hidden",
    "setup:auto",
    "setup:option",
    "setup:dropdown",
    "result:auto",
    "result:bullet",
    "result:followup",
}

CONDITION_KEYS = {
    "action",
    "counts_as",
    "distance_at_least",
    "distance_at_most",
    "distance_exact",
    "distance_from_actor_at_least",
    "distance_from_actor_at_most",
    "distance_from_actor_exact",
    "distance_from_origin_at_least",
    "distance_from_origin_at_most",
    "distance_from_origin_exact",
    "effect",
    "equipped_armament",
    "first_of_turn",
    "focus_spent_at_least",
    "has_choice",
    "has_clock",
    "in_combat",
    "is_transformed",
    "is_swift",
    "moved_at_least",
    "on_board_edge",
    "owned_technique",
    "per_target",
    "range_at_least",
    "range_at_most",
    "previous_action",
    "resource_at_least",
    "resource_at_most",
    "self_has",
    "self_lacks",
    "stance_active",
    "target_is",
    "target_count",
    "target_has",
    "target_lacks",
    "target_line_index",
    "target_was_directly_selected",
    "tracker_at_least",
    "tracker_full",
    "tension_at_least",
    "used_this_turn",
    "zone_contains",
}

STATUS_LIKE_KEYS = {
    "blinded",
    "blighted",
    "dazed",
    "disappeared",
    "feared",
    "hastened",
    "hidden",
    "immobile",
    "immobilized",
    "invisible",
    "imposed",
    "launched",
    "marked",
    "reinforced",
    "regenerating",
    "shredded",
    "silence",
    "slowed",
    "snared",
    "steady",
    "strengthened",
    "taunted",
    "weakened",
}

EVENT_PAYLOAD_KEYS = {
    "attacked",
    "focus",
} | STATUS_LIKE_KEYS

RESOURCE_KEYS = {
    "ap",
    "armor",
    "arsenal",
    "balance",
    "body",
    "bullet",
    "cards",
    "compassion",
    "corruption",
    "cunning_plan",
    "damage",
    "evasion",
    "flux",
    "focus",
    "forged_techniques",
    "health",
    "heat",
    "influence",
    "innovation",
    "insight",
    "material",
    "prep",
    "pride",
    "speed",
    "spirit",
    "static",
    "style",
    "strain",
    "talent",
    "tenacity",
    "transformed_bonus_technique",
    "transformed_weapon_technique",
    "vigilance",
    "void",
    "weapon",
    "weapons",
    "verse",
}


@dataclass(frozen=True)
class TriggerSpec:
    kind: str
    event: str = ""
    starter: str = ""
    finisher: str = ""
    count: int = 0


@dataclass(frozen=True)
class ConditionSpec:
    key: str
    value: str


@dataclass(frozen=True)
class CostSpec:
    resource_key: str
    amount: str
    tracker_key: str = ""


@dataclass(frozen=True)
class EffectSpec:
    op: str
    subject: str = ""
    value: str = ""
    value_2: str = ""


@dataclass(frozen=True)
class TargetSpec:
    kind: str
    size: str = ""
    anchor: str = ""


@dataclass(frozen=True)
class TargetContext:
    target_id: int = 0
    target_name: str = ""
    target_kind: str = ""
    target_relation: str = ""
    distance_from_actor: int | None = None
    distance_from_origin: int | None = None
    target_line_index: int | None = None
    is_primary_target: bool = False
    was_directly_selected: bool = False


@dataclass
class ParsedTechniqueStringRule:
    trigger: TriggerSpec
    conditions: list[ConditionSpec] = field(default_factory=list)
    target: TargetSpec = field(default_factory=lambda: TargetSpec(kind="none"))
    frequency: str = ""
    scope: str = ""
    cost: list[CostSpec] = field(default_factory=list)
    effect: list[EffectSpec] = field(default_factory=list)
    duration: str = ""
    placement: str = ""


def _split_multi(raw: str) -> list[str]:
    return [part.strip() for part in str(raw or "").split(";") if part.strip()]


def _parse_int(text: str) -> int:
    return int(str(text or "0").strip())


_SCALAR_FORMULA_PATTERN = re.compile(
    r"^[+\-]?(?:\d+|[a-z_][a-z0-9_]*)(?:/\d+)?$",
    re.IGNORECASE,
)


def _parse_amount(text: str) -> str:
    amount = str(text or "").strip().lower()
    if amount == "all":
        return amount
    if not amount or not _SCALAR_FORMULA_PATTERN.fullmatch(amount):
        raise ValueError(f"Unsupported amount `{text}`.")
    return amount


def parse_trigger(raw: str) -> TriggerSpec:
    text = str(raw or "").strip().lower()
    if not text:
        return TriggerSpec(kind="always")
    if text.startswith("repeat:"):
        repeat_text = text.removeprefix("repeat:").strip()
        event, _colon, count_text = repeat_text.partition(":")
        return TriggerSpec(kind="repeat", event=event.strip(), count=_parse_int(count_text))
    if text.startswith("combo:"):
        combo_text = text.removeprefix("combo:").strip()
        starter, _arrow, finisher = combo_text.partition("->")
        return TriggerSpec(kind="combo", starter=starter.strip(), finisher=finisher.strip())
    if text.startswith("on:"):
        event = text.removeprefix("on:").strip()
        return TriggerSpec(kind="event", event=event)
    if text in EVENT_KEYS:
        return TriggerSpec(kind="event", event=text)
    raise ValueError(f"Unknown trigger `{raw}`.")


def parse_conditions(raw: str) -> list[ConditionSpec]:
    specs: list[ConditionSpec] = []
    for part in _split_multi(raw):
        key, sep, value = part.partition("=")
        key = key.strip().lower()
        value = value.strip().lower()
        if not sep or not key or key not in CONDITION_KEYS:
            raise ValueError(f"Unknown condition `{part}`.")
        specs.append(ConditionSpec(key=key, value=value))
    return specs


def parse_target(raw: str) -> TargetSpec:
    text = str(raw or "").strip().lower()
    if not text:
        return TargetSpec(kind="none")
    if text in TARGET_KEYS:
        return TargetSpec(kind=text)
    if text.startswith("line:"):
        return TargetSpec(kind="line", size=text.removeprefix("line:").strip())
    if text.startswith("zone:"):
        zone_text = text.removeprefix("zone:").strip()
        size, _at, anchor = zone_text.partition("@")
        return TargetSpec(kind="zone", size=size.strip(), anchor=anchor.strip())
    raise ValueError(f"Unknown target `{raw}`.")


def parse_frequency(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if text not in FREQUENCY_KEYS:
        raise ValueError(f"Unknown frequency `{raw}`.")
    return text


def parse_scope(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if text not in SCOPE_KEYS:
        raise ValueError(f"Unknown scope `{raw}`.")
    return text


def parse_costs(raw: str) -> list[CostSpec]:
    specs: list[CostSpec] = []
    for part in _split_multi(raw):
        bits = [bit.strip().lower() for bit in part.split(":") if bit.strip()]
        if len(bits) == 2 and bits[0] in RESOURCE_KEYS:
            specs.append(CostSpec(resource_key=bits[0], amount=_parse_amount(bits[1])))
            continue
        if len(bits) == 3 and bits[0] == "tracker":
            specs.append(CostSpec(resource_key="tracker", tracker_key=bits[1], amount=_parse_amount(bits[2])))
            continue
        if len(bits) == 3 and bits[0] == "clock":
            specs.append(CostSpec(resource_key="clock", tracker_key=bits[1], amount=_parse_amount(bits[2])))
            continue
        raise ValueError(f"Unknown cost `{part}`.")
    return specs


def parse_effects(raw: str) -> list[EffectSpec]:
    specs: list[EffectSpec] = []
    for part in _split_multi(raw):
        text = str(part or "").strip().lower()
        if not text:
            continue
        if text.startswith("alt_resource:") and "->" in text:
            left, right = text.removeprefix("alt_resource:").split("->", 1)
            specs.append(EffectSpec(op="alt_resource", subject=left.strip(), value=right.strip()))
            continue
        if text.startswith("damage:"):
            _prefix, subject, value = text.split(":", 2)
            specs.append(EffectSpec(op="damage", subject=subject.strip(), value=value.strip()))
            continue
        if text.startswith("resource:"):
            _prefix, subject, resource_key, value = text.split(":", 3)
            specs.append(EffectSpec(op="resource", subject=subject.strip(), value=resource_key.strip(), value_2=value.strip()))
            continue
        if text.startswith("status:"):
            _prefix, subject, status_key = text.split(":", 2)
            specs.append(EffectSpec(op="status", subject=subject.strip(), value=status_key.strip()))
            continue
        if text.startswith("range:set:"):
            specs.append(EffectSpec(op="range_set", value=text.removeprefix("range:set:").strip()))
            continue
        if text.startswith("range:"):
            specs.append(EffectSpec(op="range_delta", value=text.removeprefix("range:").strip()))
            continue
        if text.startswith("ap_cost:"):
            specs.append(EffectSpec(op="ap_cost", value=text.removeprefix("ap_cost:").strip()))
            continue
        if text.startswith("advantage:"):
            specs.append(EffectSpec(op="advantage", value=text.removeprefix("advantage:").strip()))
            continue
        if text.startswith("disadvantage:"):
            specs.append(EffectSpec(op="disadvantage", value=text.removeprefix("disadvantage:").strip()))
            continue
        if text.startswith("hits:"):
            specs.append(EffectSpec(op="hits", value=text.removeprefix("hits:").strip()))
            continue
        if text.startswith("flat_damage:"):
            specs.append(EffectSpec(op="flat_damage", value=text.removeprefix("flat_damage:").strip()))
            continue
        if text.startswith("counts_as:"):
            specs.append(EffectSpec(op="counts_as", value=text.removeprefix("counts_as:").strip()))
            continue
        if text.startswith("target_limit:set:"):
            specs.append(EffectSpec(op="target_limit_set", value=text.removeprefix("target_limit:set:").strip()))
            continue
        if text.startswith("followup:"):
            specs.append(EffectSpec(op="followup", value=text.removeprefix("followup:").strip()))
            continue
        if text.startswith("clock:add:"):
            _prefix, _add, clock_key, maximum = text.split(":", 3)
            specs.append(EffectSpec(op="clock_add", subject=clock_key.strip(), value=maximum.strip()))
            continue
        if text.startswith("clock:fill:"):
            _prefix, _fill, clock_key, amount = text.split(":", 3)
            specs.append(EffectSpec(op="clock_fill", subject=clock_key.strip(), value=amount.strip()))
            continue
        if text.startswith("clock:empty:"):
            specs.append(EffectSpec(op="clock_empty", subject=text.removeprefix("clock:empty:").strip()))
            continue
        if text.startswith("clock:set:"):
            _prefix, _set, clock_key, amount = text.split(":", 3)
            specs.append(EffectSpec(op="clock_set", subject=clock_key.strip(), value=amount.strip()))
            continue
        if text.startswith("clock:remove:"):
            specs.append(EffectSpec(op="clock_remove", subject=text.removeprefix("clock:remove:").strip()))
            continue
        if text.startswith("stance:enter:"):
            specs.append(EffectSpec(op="stance_enter", value=text.removeprefix("stance:enter:").strip()))
            continue
        if text.startswith("stance:exit:"):
            specs.append(EffectSpec(op="stance_exit", value=text.removeprefix("stance:exit:").strip()))
            continue
        if text.startswith("transform:enter:"):
            specs.append(EffectSpec(op="transform_enter", value=text.removeprefix("transform:enter:").strip()))
            continue
        if text.startswith("transform:exit:"):
            specs.append(EffectSpec(op="transform_exit", value=text.removeprefix("transform:exit:").strip()))
            continue
        if text.startswith("move:self:"):
            specs.append(EffectSpec(op="move_self", value=text.removeprefix("move:self:").strip()))
            continue
        if text.startswith("move:target:"):
            specs.append(EffectSpec(op="move_target", value=text.removeprefix("move:target:").strip()))
            continue
        if text.startswith("teleport:self:"):
            specs.append(EffectSpec(op="teleport_self", value=text.removeprefix("teleport:self:").strip()))
            continue
        if text.startswith("teleport:target:"):
            specs.append(EffectSpec(op="teleport_target", value=text.removeprefix("teleport:target:").strip()))
            continue
        if text.startswith("grant_action:"):
            specs.append(EffectSpec(op="grant_action", value=text.removeprefix("grant_action:").strip()))
            continue
        if text.startswith("replace_action:"):
            specs.append(EffectSpec(op="replace_action", value=text.removeprefix("replace_action:").strip()))
            continue
        if text.startswith("attribute:use:"):
            specs.append(EffectSpec(op="attribute_use", value=text.removeprefix("attribute:use:").strip()))
            continue
        if text.startswith("object:add:"):
            _prefix, _add, object_key, value = text.split(":", 3)
            specs.append(EffectSpec(op="object_add", subject=object_key.strip(), value=value.strip()))
            continue
        if text.startswith("object:remove:"):
            specs.append(EffectSpec(op="object_remove", value=text.removeprefix("object:remove:").strip()))
            continue
        raise ValueError(f"Unknown effect `{part}`.")
    return specs


def parse_duration(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if text not in DURATION_KEYS:
        raise ValueError(f"Unknown duration `{raw}`.")
    return text


def parse_placement(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if text not in PLACEMENT_KEYS:
        raise ValueError(f"Unknown placement `{raw}`.")
    return text


def parse_rule_row(row: Mapping[str, object]) -> ParsedTechniqueStringRule:
    return ParsedTechniqueStringRule(
        trigger=parse_trigger(str(row.get("trigger", "") or "")),
        conditions=parse_conditions(str(row.get("conditions", "") or "")),
        target=parse_target(str(row.get("target", "") or "")),
        frequency=parse_frequency(str(row.get("frequency", "") or "")),
        scope=parse_scope(str(row.get("scope", "") or "")),
        cost=parse_costs(str(row.get("cost", "") or "")),
        effect=parse_effects(str(row.get("effect", row.get("value_applied", "")) or "")),
        duration=parse_duration(str(row.get("duration", "") or "")),
        placement=parse_placement(str(row.get("placement", "") or "")),
    )


def validate_rule_row(row: Mapping[str, object]) -> list[str]:
    errors: list[str] = []
    try:
        parsed = parse_rule_row(row)
    except ValueError as exc:
        return [str(exc)]
    trigger = parsed.trigger
    if trigger.kind == "event" and trigger.event and trigger.event not in EVENT_KEYS:
        errors.append(f"Unknown event `{trigger.event}`.")
    if trigger.kind == "repeat":
        if trigger.event and trigger.event not in ACTION_KEYS:
            errors.append(f"Unknown repeat action `{trigger.event}`.")
        if trigger.count < 2:
            errors.append(f"Repeat trigger counts must be 2 or more, got `{trigger.count}`.")
    if trigger.kind == "combo":
        if trigger.starter and trigger.starter not in ACTION_KEYS:
            errors.append(f"Unknown combo starter `{trigger.starter}`.")
        if trigger.finisher and trigger.finisher not in ACTION_KEYS:
            errors.append(f"Unknown combo finisher `{trigger.finisher}`.")
    for condition in parsed.conditions:
        if condition.key in {"action", "previous_action", "counts_as"} and condition.value not in ACTION_KEYS:
            errors.append(f"Unknown action value `{condition.value}` for `{condition.key}`.")
        if condition.key in {"self_has", "target_has"} and condition.value not in STATUS_LIKE_KEYS:
            errors.append(f"Unknown status/effect value `{condition.value}` for `{condition.key}`.")
        if condition.key == "effect" and condition.value not in EVENT_PAYLOAD_KEYS:
            errors.append(f"Unknown status/effect value `{condition.value}` for `{condition.key}`.")
        if condition.key == "target_is" and condition.value not in TARGET_KEYS | {"neutral"}:
            errors.append(f"Unsupported target_is `{condition.value}`.")
        if condition.key == "target_count" and condition.value not in {"1", "2", "3", "4", "5", "6"}:
            errors.append(f"Unsupported target_count `{condition.value}`.")
    for cost in parsed.cost:
        if cost.resource_key in {"tracker", "clock"} and not cost.tracker_key:
            errors.append(f"{cost.resource_key.title()} costs require a key.")
    if parsed.scope == "per_target" and parsed.target.kind == "self":
        errors.append("Per-target rules cannot use `self` as their target.")
    zone_size_pattern = re.compile(r"^\d+x\d+$")
    if parsed.target.kind == "zone" and parsed.target.size and not zone_size_pattern.fullmatch(parsed.target.size):
        errors.append(f"Unsupported zone size `{parsed.target.size}`.")
    if parsed.target.kind == "line" and parsed.target.size not in {"1", "2", "3", "4", "5", "6", "inf"}:
        errors.append(f"Unsupported line size `{parsed.target.size}`.")
    for effect in parsed.effect:
        if effect.op == "alt_resource":
            if effect.subject not in RESOURCE_KEYS or effect.value not in RESOURCE_KEYS:
                errors.append(f"Unknown alt-resource mapping `{effect.subject}->{effect.value}`.")
        elif effect.op == "status":
            if effect.value not in STATUS_LIKE_KEYS:
                errors.append(f"Unknown status `{effect.value}`.")
        elif effect.op == "counts_as" and effect.value not in ACTION_KEYS:
            errors.append(f"Unknown counts_as action `{effect.value}`.")
    return errors


def condition_matches_target_context(condition: ConditionSpec, target_context: TargetContext) -> bool:
    key = str(condition.key or "").strip().lower()
    value = str(condition.value or "").strip().lower()
    if key == "per_target":
        return value in {"1", "true", "yes"}
    if key == "target_is":
        normalized_relation = str(target_context.target_relation or "").strip().lower()
        normalized_kind = str(target_context.target_kind or "").strip().lower()
        return value in {normalized_relation, normalized_kind}
    if key == "distance_from_actor_at_least":
        return target_context.distance_from_actor is not None and int(target_context.distance_from_actor) >= _parse_int(value)
    if key == "distance_from_actor_at_most":
        return target_context.distance_from_actor is not None and int(target_context.distance_from_actor) <= _parse_int(value)
    if key == "distance_from_actor_exact":
        return target_context.distance_from_actor is not None and int(target_context.distance_from_actor) == _parse_int(value)
    if key == "distance_from_origin_at_least":
        return target_context.distance_from_origin is not None and int(target_context.distance_from_origin) >= _parse_int(value)
    if key == "distance_from_origin_at_most":
        return target_context.distance_from_origin is not None and int(target_context.distance_from_origin) <= _parse_int(value)
    if key == "distance_from_origin_exact":
        return target_context.distance_from_origin is not None and int(target_context.distance_from_origin) == _parse_int(value)
    if key == "target_line_index":
        return target_context.target_line_index is not None and int(target_context.target_line_index) == _parse_int(value)
    if key == "target_was_directly_selected":
        expected = value in {"1", "true", "yes"}
        return bool(target_context.was_directly_selected) is expected
    return True


def rule_matches_target_context(rule: ParsedTechniqueStringRule, target_context: TargetContext) -> bool:
    if str(rule.scope or "").strip().lower() != "per_target":
        return True
    target_kind = str(rule.target.kind or "").strip().lower()
    if target_kind == "primary_target" and not bool(target_context.is_primary_target):
        return False
    if target_kind == "selected_target" and not bool(target_context.was_directly_selected):
        return False
    return all(condition_matches_target_context(condition, target_context) for condition in list(rule.conditions or []))


EXAMPLE_RULE_ROWS: dict[str, dict[str, str]] = {
    "knife_juggler_throw": {
        "trigger": "on:skirmish",
        "conditions": "",
        "target": "one",
        "frequency": "always",
        "scope": "action",
        "cost": "focus:1",
        "effect": "ap_cost:-1;range:set:4;target_limit:set:1",
        "duration": "this_action",
        "placement": "setup:option",
    },
    "dual_wielder_flurry": {
        "trigger": "on:skirmish",
        "conditions": "target_count=1",
        "target": "one",
        "frequency": "always",
        "scope": "action",
        "cost": "",
        "effect": "target_limit:set:1;followup:flurry",
        "duration": "this_action",
        "placement": "setup:option",
    },
    "detective_dissect": {
        "trigger": "repeat:investigate:3",
        "conditions": "",
        "target": "target",
        "frequency": "1/turn",
        "scope": "action",
        "cost": "",
        "effect": "ap_cost:-1",
        "duration": "this_action",
        "placement": "setup:auto",
    },
    "mundane_silence_gate": {
        "trigger": "on:cast",
        "conditions": "self_has=silence",
        "target": "none",
        "frequency": "always",
        "scope": "action",
        "cost": "",
        "effect": "counts_as:cast",
        "duration": "this_action",
        "placement": "result:bullet",
    },
    "clock_example": {
        "trigger": "on:block",
        "conditions": "self_has=reinforced",
        "target": "self",
        "frequency": "always",
        "scope": "followup",
        "cost": "clock:vigil:4",
        "effect": "clock:empty:vigil;status:target:imposed",
        "duration": "instant",
        "placement": "result:followup",
    },
    "lancer_range_band": {
        "trigger": "on:finisher",
        "conditions": "distance_from_actor_at_least=3",
        "target": "affected_target",
        "frequency": "always",
        "scope": "per_target",
        "cost": "",
        "effect": "damage:target:+2",
        "duration": "this_action",
        "placement": "result:bullet",
    },
    "light_bender_zone_enemy": {
        "trigger": "on:finisher",
        "conditions": "target_is=enemy",
        "target": "affected_target",
        "frequency": "always",
        "scope": "per_target",
        "cost": "",
        "effect": "status:target:weakened",
        "duration": "instant",
        "placement": "result:bullet",
    },
    "sniper_deadeye_primary_target": {
        "trigger": "combo:hide->finisher",
        "conditions": "target_is=enemy;target_was_directly_selected=true",
        "target": "primary_target",
        "frequency": "always",
        "scope": "per_target",
        "cost": "",
        "effect": "damage:target:distance_from_actor;damage:target:crit_count",
        "duration": "this_action",
        "placement": "hidden",
    },
}
