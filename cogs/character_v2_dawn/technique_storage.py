from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

import openpyxl
from database_paths import CHARACTER_V2_DAWN_TECHNIQUES_DB

from .calculators import build_action_options
from .action_data import (
    REFERENCE_ACTION_CONDITION_DEFS,
    REFERENCE_ACTION_CONFLICT_GROUPS,
    REFERENCE_COMMAND_SURFACE_DEFINITIONS,
    REFERENCE_ACTION_DEFINITIONS,
    REFERENCE_ACTION_FRAMEWORK_DEFINITIONS,
    REFERENCE_GENERIC_FOLLOWUP_OP_DEFINITIONS,
    REFERENCE_ACTION_PROMPT_DEFS,
    REFERENCE_GRANTED_ACTION_DEFINITIONS,
    REFERENCE_TECHNIQUE_EFFECT_DEFINITIONS,
)
from .reference_data import (
    REFERENCE_ACTIONS,
    REFERENCE_RESOURCE_SYSTEMS,
    TECHNIQUE_ACTION_OPTION_SEEDS,
    TECHNIQUE_FLAG_TEMPLATES,
    TECHNIQUE_FLAG_VALUE_SEEDS,
    TECHNIQUE_TRIGGER_SEEDS,
)
from .technique_schema import TECHNIQUE_SCHEMA_STATEMENTS


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKBOOK_PATH = os.path.join(BASE_DIR, "CONTROL Master Sheet.xlsx")
TECHNIQUE_DB_PATH = CHARACTER_V2_DAWN_TECHNIQUES_DB
_DB_READY = False


@contextmanager
def get_connection():
    conn = sqlite3.connect(TECHNIQUE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_dump(value) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _json_load_list(raw_value: str) -> list:
    try:
        value = json.loads(str(raw_value or "[]"))
    except Exception:
        return []
    return value if isinstance(value, list) else []


def _json_load_dict(raw_value: str) -> dict:
    try:
        value = json.loads(str(raw_value or "{}"))
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _slugify(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower())
    return value.strip("_")


def _load_workbook_techniques() -> list[dict]:
    if not os.path.exists(WORKBOOK_PATH):
        return []
    workbook = openpyxl.load_workbook(WORKBOOK_PATH, data_only=False)
    if "Techniques" not in workbook.sheetnames:
        return []
    sheet = workbook["Techniques"]
    techniques: list[dict] = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        name = str(row[0] or "").strip()
        if not name:
            continue
        techniques.append(
            {
                "technique_key": _slugify(name),
                "display_name": name,
                "archetype": str(row[1] or "").strip(),
                "complexity": 0,
                "tags_json": _json_dump(
                    [item.strip() for item in str(row[2] or "").split(",") if item and str(item).strip()]
                ),
                "alt_resource_json": "{}",
                "source_name": "CONTROL Master Sheet.xlsx:Techniques",
                "levels": [
                    {
                        "level": 1,
                        "level_name": str(row[3] or "").strip(),
                        "rule_text": str(row[4] or "").strip(),
                    },
                    {
                        "level": 2,
                        "level_name": str(row[5] or "").strip(),
                        "rule_text": str(row[6] or "").strip(),
                    },
                    {
                        "level": 3,
                        "level_name": str(row[7] or "").strip(),
                        "rule_text": str(row[8] or "").strip(),
                    },
                ],
            }
        )
    return techniques


def _override_technique_alt_resources(technique_rows: list[dict]) -> None:
    overrides = {
        "knife_juggler": {
            "resource_key": "weapon",
            "display_name": "Weapons",
            "starting_value": 4,
            "maximum_value": 4,
            "replaces_resource_key": "focus",
        },
        "gunslinger": {
            "resource_key": "bullet",
            "display_name": "Bullets",
            "starting_value": 6,
            "maximum_value": 6,
            "replaces_resource_key": "focus",
        },
        "modified_meister": {
            "resource_key": "heat",
            "display_name": "Heat",
            "starting_value": 0,
            "maximum_value": 5,
            "replaces_resource_key": "focus",
        },
    }
    for row in technique_rows:
        technique_key = str(row.get("technique_key", "")).strip().lower()
        if technique_key in overrides:
            row["alt_resource_json"] = _json_dump(overrides[technique_key])


def _apply_known_technique_errata(technique_rows: list[dict]) -> None:
    for row in technique_rows:
        technique_key = str(row.get("technique_key", "")).strip().lower()
        if technique_key != "dual_wielder":
            continue
        for level_entry in list(row.get("levels", []) or []):
            if int(level_entry.get("level", 0) or 0) != 3:
                continue
            rule_text = str(level_entry.get("rule_text", "") or "").strip()
            if "Wave Seal" in rule_text or "Casts that target one empty space" in rule_text:
                level_entry["rule_text"] = ""
            break


def init_db() -> None:
    global _DB_READY
    if _DB_READY:
        return
    with get_connection() as conn:
        for statement in TECHNIQUE_SCHEMA_STATEMENTS:
            conn.execute(statement)
        _ensure_technique_schema_upgrades(conn)
        _seed_action_cost_profiles(conn)
        _seed_action_target_profiles(conn)
        _seed_action_roll_profiles(conn)
        _seed_action_result_profiles(conn)
        _seed_action_ui_profiles(conn)
        _seed_action_prompt_defs(conn)
        _seed_action_condition_defs(conn)
        _seed_effect_conflict_groups(conn)
        _seed_action_definitions(conn)
        _seed_action_framework_definitions(conn)
        _seed_command_surface_definitions(conn)
        _seed_generic_followup_op_definitions(conn)
        _seed_actions(conn)
        _seed_techniques(conn)
        _seed_granted_action_definitions(conn)
        _seed_resource_systems(conn)
        _seed_flag_templates(conn)
        _seed_flag_values(conn)
        _seed_action_triggers(conn)
        _seed_action_options(conn)
        _seed_technique_effects(conn)
        conn.commit()
    _DB_READY = True


def _ensure_technique_schema_upgrades(conn: sqlite3.Connection) -> None:
    option_columns = {
        str(row["name"]).strip().lower()
        for row in conn.execute("PRAGMA table_info(dawn_technique_action_options)").fetchall()
    }
    if "counts_as_action_keys_json" not in option_columns:
        conn.execute(
            "ALTER TABLE dawn_technique_action_options ADD COLUMN counts_as_action_keys_json TEXT NOT NULL DEFAULT '[]'"
        )
    if "counts_as_attribute_keys_json" not in option_columns:
        conn.execute(
            "ALTER TABLE dawn_technique_action_options ADD COLUMN counts_as_attribute_keys_json TEXT NOT NULL DEFAULT '[]'"
        )
    if "replaces_action_keys_json" not in option_columns:
        conn.execute(
            "ALTER TABLE dawn_technique_action_options ADD COLUMN replaces_action_keys_json TEXT NOT NULL DEFAULT '[]'"
        )
    if "replaces_attribute_keys_json" not in option_columns:
        conn.execute(
            "ALTER TABLE dawn_technique_action_options ADD COLUMN replaces_attribute_keys_json TEXT NOT NULL DEFAULT '[]'"
        )
    if "trigger_rows_json" not in option_columns:
        conn.execute(
            "ALTER TABLE dawn_technique_action_options ADD COLUMN trigger_rows_json TEXT NOT NULL DEFAULT '[]'"
        )
    command_surface_columns = {
        str(row["name"]).strip().lower()
        for row in conn.execute("PRAGMA table_info(dawn_command_surface_defs)").fetchall()
    }
    if command_surface_columns and "followup_keys_json" not in command_surface_columns:
        conn.execute(
            "ALTER TABLE dawn_command_surface_defs ADD COLUMN followup_keys_json TEXT NOT NULL DEFAULT '[]'"
        )


def _seed_actions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTIONS:
        conn.execute(
            """
            INSERT INTO dawn_reference_actions (
                action_key, display_name, category, base_cost, cost_kind,
                default_range, range_type, attribute_options_json, description, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(action_key) DO UPDATE SET
                display_name = excluded.display_name,
                category = excluded.category,
                base_cost = excluded.base_cost,
                cost_kind = excluded.cost_kind,
                default_range = excluded.default_range,
                range_type = excluded.range_type,
                attribute_options_json = excluded.attribute_options_json,
                description = excluded.description,
                updated_at = excluded.updated_at
            """,
            (
                row["action_key"],
                row["display_name"],
                row["category"],
                row["base_cost"],
                row["cost_kind"],
                row["default_range"],
                row["range_type"],
                _json_dump(row["attribute_options"]),
                row["description"],
                now,
            ),
        )


def _seed_action_cost_profiles(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_DEFINITIONS:
        profile = dict(row.get("cost_profile") or {})
        if not profile:
            continue
        conn.execute(
            """
            INSERT INTO dawn_action_cost_profiles (
                cost_profile_key, ap_cost, resource_cost_kind, resource_key_ref, resource_formula,
                alt_resource_policy, can_reduce_to_zero, spend_timing, preview_style, display_text, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cost_profile_key) DO UPDATE SET
                ap_cost = excluded.ap_cost,
                resource_cost_kind = excluded.resource_cost_kind,
                resource_key_ref = excluded.resource_key_ref,
                resource_formula = excluded.resource_formula,
                alt_resource_policy = excluded.alt_resource_policy,
                can_reduce_to_zero = excluded.can_reduce_to_zero,
                spend_timing = excluded.spend_timing,
                preview_style = excluded.preview_style,
                display_text = excluded.display_text,
                updated_at = excluded.updated_at
            """,
            (
                profile["profile_key"],
                int(profile.get("ap_cost", 0) or 0),
                str(profile.get("resource_cost_kind", "")).strip(),
                str(profile.get("resource_key_ref", "")).strip(),
                str(profile.get("resource_formula", "")).strip(),
                str(profile.get("alt_resource_policy", "inherit")).strip(),
                int(profile.get("can_reduce_to_zero", 0) or 0),
                str(profile.get("spend_timing", "")).strip(),
                str(profile.get("preview_style", "inline")).strip(),
                str(profile.get("display_text", "")).strip(),
                now,
            ),
        )


def _seed_action_target_profiles(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_DEFINITIONS:
        profile = dict(row.get("target_profile") or {})
        if not profile:
            continue
        conn.execute(
            """
            INSERT INTO dawn_action_target_profiles (
                target_profile_key, target_side, target_type, min_targets, max_targets,
                range_kind, range_formula, adjacency_required, line_of_sight, board_required,
                aoe_shape, aoe_size_formula, placement_rule, combat_only, multi_select,
                display_text, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(target_profile_key) DO UPDATE SET
                target_side = excluded.target_side,
                target_type = excluded.target_type,
                min_targets = excluded.min_targets,
                max_targets = excluded.max_targets,
                range_kind = excluded.range_kind,
                range_formula = excluded.range_formula,
                adjacency_required = excluded.adjacency_required,
                line_of_sight = excluded.line_of_sight,
                board_required = excluded.board_required,
                aoe_shape = excluded.aoe_shape,
                aoe_size_formula = excluded.aoe_size_formula,
                placement_rule = excluded.placement_rule,
                combat_only = excluded.combat_only,
                multi_select = excluded.multi_select,
                display_text = excluded.display_text,
                updated_at = excluded.updated_at
            """,
            (
                profile["profile_key"],
                str(profile.get("target_side", "")).strip(),
                str(profile.get("target_type", "")).strip(),
                int(profile.get("min_targets", 0) or 0),
                int(profile.get("max_targets", 0) or 0),
                str(profile.get("range_kind", "")).strip(),
                str(profile.get("range_formula", "")).strip(),
                int(profile.get("adjacency_required", 0) or 0),
                int(profile.get("line_of_sight", 0) or 0),
                int(profile.get("board_required", 1) or 0),
                str(profile.get("aoe_shape", "")).strip(),
                str(profile.get("aoe_size_formula", "")).strip(),
                str(profile.get("placement_rule", "")).strip(),
                int(profile.get("combat_only", 1) or 0),
                int(profile.get("multi_select", 0) or 0),
                str(profile.get("display_text", "")).strip(),
                now,
            ),
        )


def _seed_action_roll_profiles(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_DEFINITIONS:
        profile = dict(row.get("roll_profile") or {})
        if not profile:
            continue
        conn.execute(
            """
            INSERT INTO dawn_action_roll_profiles (
                roll_profile_key, roll_mode, attribute_options_json, attribute_choice_mode,
                hit_formula, crit_rule, damage_formula, evasion_formula, armor_formula,
                range_uses_attribute, minimum_result, display_text, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(roll_profile_key) DO UPDATE SET
                roll_mode = excluded.roll_mode,
                attribute_options_json = excluded.attribute_options_json,
                attribute_choice_mode = excluded.attribute_choice_mode,
                hit_formula = excluded.hit_formula,
                crit_rule = excluded.crit_rule,
                damage_formula = excluded.damage_formula,
                evasion_formula = excluded.evasion_formula,
                armor_formula = excluded.armor_formula,
                range_uses_attribute = excluded.range_uses_attribute,
                minimum_result = excluded.minimum_result,
                display_text = excluded.display_text,
                updated_at = excluded.updated_at
            """,
            (
                profile["profile_key"],
                str(profile.get("roll_mode", "")).strip(),
                _json_dump(profile.get("attribute_options", [])),
                str(profile.get("attribute_choice_mode", "fixed")).strip(),
                str(profile.get("hit_formula", "")).strip(),
                str(profile.get("crit_rule", "")).strip(),
                str(profile.get("damage_formula", "")).strip(),
                str(profile.get("evasion_formula", "")).strip(),
                str(profile.get("armor_formula", "")).strip(),
                int(profile.get("range_uses_attribute", 0) or 0),
                str(profile.get("minimum_result", "")).strip(),
                str(profile.get("display_text", "")).strip(),
                now,
            ),
        )


def _seed_action_result_profiles(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_DEFINITIONS:
        profile = dict(row.get("result_profile") or {})
        if not profile:
            continue
        conn.execute(
            """
            INSERT INTO dawn_action_result_profiles (
                result_profile_key, outcome_type, base_ops_json, summary_template,
                show_roll_block, show_damage_block, show_resource_block, show_followups_block,
                display_text, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(result_profile_key) DO UPDATE SET
                outcome_type = excluded.outcome_type,
                base_ops_json = excluded.base_ops_json,
                summary_template = excluded.summary_template,
                show_roll_block = excluded.show_roll_block,
                show_damage_block = excluded.show_damage_block,
                show_resource_block = excluded.show_resource_block,
                show_followups_block = excluded.show_followups_block,
                display_text = excluded.display_text,
                updated_at = excluded.updated_at
            """,
            (
                profile["profile_key"],
                str(profile.get("outcome_type", "")).strip(),
                _json_dump(profile.get("base_ops", [])),
                str(profile.get("summary_template", "")).strip(),
                int(profile.get("show_roll_block", 1) or 0),
                int(profile.get("show_damage_block", 1) or 0),
                int(profile.get("show_resource_block", 1) or 0),
                int(profile.get("show_followups_block", 1) or 0),
                str(profile.get("display_text", "")).strip(),
                now,
            ),
        )


def _seed_action_ui_profiles(conn: sqlite3.Connection) -> None:
    now = _now()
    seen: set[str] = set()
    for row in REFERENCE_ACTION_DEFINITIONS:
        for profile_name in ("setup_ui_profile", "result_ui_profile"):
            profile = dict(row.get(profile_name) or {})
            key = str(profile.get("profile_key", "")).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            conn.execute(
                """
                INSERT INTO dawn_action_ui_profiles (
                    ui_profile_key, layout_kind, show_attribute_selector, show_technique_selector,
                    show_target_selector, show_resource_preview, show_status_summary, show_conflict_picker,
                    prompt_types_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ui_profile_key) DO UPDATE SET
                    layout_kind = excluded.layout_kind,
                    show_attribute_selector = excluded.show_attribute_selector,
                    show_technique_selector = excluded.show_technique_selector,
                    show_target_selector = excluded.show_target_selector,
                    show_resource_preview = excluded.show_resource_preview,
                    show_status_summary = excluded.show_status_summary,
                    show_conflict_picker = excluded.show_conflict_picker,
                    prompt_types_json = excluded.prompt_types_json,
                    updated_at = excluded.updated_at
                """,
                (
                    key,
                    str(profile.get("layout_kind", "")).strip(),
                    int(profile.get("show_attribute_selector", 0) or 0),
                    int(profile.get("show_technique_selector", 0) or 0),
                    int(profile.get("show_target_selector", 0) or 0),
                    int(profile.get("show_resource_preview", 0) or 0),
                    int(profile.get("show_status_summary", 0) or 0),
                    int(profile.get("show_conflict_picker", 0) or 0),
                    _json_dump(profile.get("prompt_types", [])),
                    now,
                ),
            )


def _seed_action_prompt_defs(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_PROMPT_DEFS:
        conn.execute(
            """
            INSERT INTO dawn_action_prompt_defs (
                prompt_key, prompt_type, selection_scope, options_source, min_select, max_select,
                required, projection_targets_json, ui_label, help_text, validation_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(prompt_key) DO UPDATE SET
                prompt_type = excluded.prompt_type,
                selection_scope = excluded.selection_scope,
                options_source = excluded.options_source,
                min_select = excluded.min_select,
                max_select = excluded.max_select,
                required = excluded.required,
                projection_targets_json = excluded.projection_targets_json,
                ui_label = excluded.ui_label,
                help_text = excluded.help_text,
                validation_json = excluded.validation_json,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("prompt_key", "")).strip(),
                str(row.get("prompt_type", "")).strip(),
                str(row.get("selection_scope", "")).strip(),
                str(row.get("options_source", "")).strip(),
                int(row.get("min_select", 0) or 0),
                int(row.get("max_select", 1) or 0),
                int(row.get("required", 0) or 0),
                _json_dump(row.get("projection_targets", [])),
                str(row.get("ui_label", "")).strip(),
                str(row.get("help_text", "")).strip(),
                _json_dump(row.get("validation_json", {})),
                now,
            ),
        )


def _seed_action_condition_defs(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_CONDITION_DEFS:
        conn.execute(
            """
            INSERT INTO dawn_action_condition_defs (
                condition_key, display_name, condition_kind, scope, rules_json, prompt_key, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(condition_key) DO UPDATE SET
                display_name = excluded.display_name,
                condition_kind = excluded.condition_kind,
                scope = excluded.scope,
                rules_json = excluded.rules_json,
                prompt_key = excluded.prompt_key,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("condition_key", "")).strip(),
                str(row.get("display_name", "")).strip(),
                str(row.get("condition_kind", "")).strip(),
                str(row.get("scope", "")).strip(),
                _json_dump(row.get("rules_json", {})),
                str(row.get("prompt_key", "")).strip(),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_effect_conflict_groups(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_CONFLICT_GROUPS:
        conn.execute(
            """
            INSERT INTO dawn_effect_conflict_groups (
                conflict_group_key, group_type, resolution_mode, prompt_key, applies_during, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(conflict_group_key) DO UPDATE SET
                group_type = excluded.group_type,
                resolution_mode = excluded.resolution_mode,
                prompt_key = excluded.prompt_key,
                applies_during = excluded.applies_during,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("conflict_group_key", "")).strip(),
                str(row.get("group_type", "")).strip(),
                str(row.get("resolution_mode", "")).strip(),
                str(row.get("prompt_key", "")).strip(),
                str(row.get("applies_during", "")).strip(),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_action_definitions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_DEFINITIONS:
        conn.execute(
            """
            INSERT INTO dawn_action_definitions (
                action_key, display_name, timing, category, base_tags_json, identity_tags_json,
                counts_as_actions_json, counts_as_attributes_json, cost_profile_key, target_profile_key,
                roll_profile_key, result_profile_key, setup_ui_profile_key, result_ui_profile_key,
                clinical_summary, rules_text, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(action_key) DO UPDATE SET
                display_name = excluded.display_name,
                timing = excluded.timing,
                category = excluded.category,
                base_tags_json = excluded.base_tags_json,
                identity_tags_json = excluded.identity_tags_json,
                counts_as_actions_json = excluded.counts_as_actions_json,
                counts_as_attributes_json = excluded.counts_as_attributes_json,
                cost_profile_key = excluded.cost_profile_key,
                target_profile_key = excluded.target_profile_key,
                roll_profile_key = excluded.roll_profile_key,
                result_profile_key = excluded.result_profile_key,
                setup_ui_profile_key = excluded.setup_ui_profile_key,
                result_ui_profile_key = excluded.result_ui_profile_key,
                clinical_summary = excluded.clinical_summary,
                rules_text = excluded.rules_text,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("action_key", "")).strip().lower(),
                str(row.get("display_name", "")).strip(),
                str(row.get("timing", "")).strip().lower(),
                str(row.get("category", "")).strip().lower(),
                _json_dump(row.get("base_tags", [])),
                _json_dump(row.get("identity_tags", [])),
                _json_dump(row.get("counts_as_actions", [])),
                _json_dump(row.get("counts_as_attributes", [])),
                str((row.get("cost_profile") or {}).get("profile_key", "")).strip(),
                str((row.get("target_profile") or {}).get("profile_key", "")).strip(),
                str((row.get("roll_profile") or {}).get("profile_key", "")).strip(),
                str((row.get("result_profile") or {}).get("profile_key", "")).strip(),
                str((row.get("setup_ui_profile") or {}).get("profile_key", "")).strip(),
                str((row.get("result_ui_profile") or {}).get("profile_key", "")).strip(),
                str(row.get("clinical_summary", "")).strip(),
                str(row.get("rules_text", "")).strip(),
                now,
            ),
        )


def _seed_action_framework_definitions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_ACTION_FRAMEWORK_DEFINITIONS:
        conn.execute(
            """
            INSERT INTO dawn_action_framework_defs (
                action_key, action_family, base_trigger_key, setup_phases_json, resolution_phases_json,
                technique_hook_surfaces_json, state_inputs_json, result_channels_json, is_attack,
                is_reaction, rolls, supports_targeting_rewrite, supports_attribute_override,
                supports_alt_resource, supports_counts_as, supports_followups, supports_combo_entry,
                supports_combo_exit, supports_granted_variant, supports_board_targeting,
                supports_resource_preview, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(action_key) DO UPDATE SET
                action_family = excluded.action_family,
                base_trigger_key = excluded.base_trigger_key,
                setup_phases_json = excluded.setup_phases_json,
                resolution_phases_json = excluded.resolution_phases_json,
                technique_hook_surfaces_json = excluded.technique_hook_surfaces_json,
                state_inputs_json = excluded.state_inputs_json,
                result_channels_json = excluded.result_channels_json,
                is_attack = excluded.is_attack,
                is_reaction = excluded.is_reaction,
                rolls = excluded.rolls,
                supports_targeting_rewrite = excluded.supports_targeting_rewrite,
                supports_attribute_override = excluded.supports_attribute_override,
                supports_alt_resource = excluded.supports_alt_resource,
                supports_counts_as = excluded.supports_counts_as,
                supports_followups = excluded.supports_followups,
                supports_combo_entry = excluded.supports_combo_entry,
                supports_combo_exit = excluded.supports_combo_exit,
                supports_granted_variant = excluded.supports_granted_variant,
                supports_board_targeting = excluded.supports_board_targeting,
                supports_resource_preview = excluded.supports_resource_preview,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("action_key", "")).strip().lower(),
                str(row.get("action_family", "")).strip().lower(),
                str(row.get("base_trigger_key", "")).strip().lower(),
                _json_dump(row.get("setup_phases", [])),
                _json_dump(row.get("resolution_phases", [])),
                _json_dump(row.get("technique_hook_surfaces", [])),
                _json_dump(row.get("state_inputs", [])),
                _json_dump(row.get("result_channels", [])),
                int(row.get("is_attack", 0) or 0),
                int(row.get("is_reaction", 0) or 0),
                int(row.get("rolls", 0) or 0),
                int(row.get("supports_targeting_rewrite", 0) or 0),
                int(row.get("supports_attribute_override", 0) or 0),
                int(row.get("supports_alt_resource", 0) or 0),
                int(row.get("supports_counts_as", 0) or 0),
                int(row.get("supports_followups", 0) or 0),
                int(row.get("supports_combo_entry", 0) or 0),
                int(row.get("supports_combo_exit", 0) or 0),
                int(row.get("supports_granted_variant", 0) or 0),
                int(row.get("supports_board_targeting", 0) or 0),
                int(row.get("supports_resource_preview", 0) or 0),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_command_surface_definitions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_COMMAND_SURFACE_DEFINITIONS:
        conn.execute(
            """
            INSERT INTO dawn_command_surface_defs (
                command_key, display_name, command_type, source_action_key, source_technique_keys_json,
                trigger_keys_json, followup_keys_json, required_conditions_json, state_inputs_json, targeting_mode,
                resolution_mode, placement_hint, result_channels_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(command_key) DO UPDATE SET
                display_name = excluded.display_name,
                command_type = excluded.command_type,
                source_action_key = excluded.source_action_key,
                source_technique_keys_json = excluded.source_technique_keys_json,
                trigger_keys_json = excluded.trigger_keys_json,
                followup_keys_json = excluded.followup_keys_json,
                required_conditions_json = excluded.required_conditions_json,
                state_inputs_json = excluded.state_inputs_json,
                targeting_mode = excluded.targeting_mode,
                resolution_mode = excluded.resolution_mode,
                placement_hint = excluded.placement_hint,
                result_channels_json = excluded.result_channels_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("command_key", "")).strip().lower(),
                str(row.get("display_name", "")).strip(),
                str(row.get("command_type", "")).strip().lower(),
                str(row.get("source_action_key", "")).strip().lower(),
                _json_dump(row.get("source_technique_keys", [])),
                _json_dump(row.get("trigger_keys", [])),
                _json_dump(row.get("followup_keys", [])),
                _json_dump(row.get("required_conditions", [])),
                _json_dump(row.get("state_inputs", [])),
                str(row.get("targeting_mode", "")).strip().lower(),
                str(row.get("resolution_mode", "")).strip().lower(),
                str(row.get("placement_hint", "")).strip().lower(),
                _json_dump(row.get("result_channels", [])),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_generic_followup_op_definitions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_GENERIC_FOLLOWUP_OP_DEFINITIONS:
        conn.execute(
            """
            INSERT INTO dawn_generic_followup_op_defs (
                op_key, display_name, operation_type, followup_keys_json, source_action_key,
                source_technique_keys_json, trigger_keys_json, applies_to_actions_json, state_inputs_json,
                result_channels_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(op_key) DO UPDATE SET
                display_name = excluded.display_name,
                operation_type = excluded.operation_type,
                followup_keys_json = excluded.followup_keys_json,
                source_action_key = excluded.source_action_key,
                source_technique_keys_json = excluded.source_technique_keys_json,
                trigger_keys_json = excluded.trigger_keys_json,
                applies_to_actions_json = excluded.applies_to_actions_json,
                state_inputs_json = excluded.state_inputs_json,
                result_channels_json = excluded.result_channels_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("op_key", "")).strip().lower(),
                str(row.get("display_name", "")).strip(),
                str(row.get("operation_type", "")).strip().lower(),
                _json_dump(row.get("followup_keys", [])),
                str(row.get("source_action_key", "")).strip().lower(),
                _json_dump(row.get("source_technique_keys", [])),
                _json_dump(row.get("trigger_keys", [])),
                _json_dump(row.get("applies_to_actions", [])),
                _json_dump(row.get("state_inputs", [])),
                _json_dump(row.get("result_channels", [])),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_granted_action_definitions(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_GRANTED_ACTION_DEFINITIONS:
        grant_key = _slugify(str(row.get("grant_key", "")).strip()) or _slugify(
            f"{str(row.get('technique_key', '')).strip()}_{str(row.get('action_key', '')).strip()}_{str(row.get('source_name', '')).strip()}"
        )
        conn.execute(
            """
            INSERT INTO dawn_granted_action_defs (
                grant_key, action_key, technique_key, minimum_level, source_name, display_name, description,
                condition_json, counts_as_actions_json, counts_as_attributes_json, replaces_actions_json,
                replaces_attributes_json, blocked_stats_json, payload_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(grant_key) DO UPDATE SET
                action_key = excluded.action_key,
                technique_key = excluded.technique_key,
                minimum_level = excluded.minimum_level,
                source_name = excluded.source_name,
                display_name = excluded.display_name,
                description = excluded.description,
                condition_json = excluded.condition_json,
                counts_as_actions_json = excluded.counts_as_actions_json,
                counts_as_attributes_json = excluded.counts_as_attributes_json,
                replaces_actions_json = excluded.replaces_actions_json,
                replaces_attributes_json = excluded.replaces_attributes_json,
                blocked_stats_json = excluded.blocked_stats_json,
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (
                grant_key,
                str(row.get("action_key", "")).strip().lower(),
                str(row.get("technique_key", "")).strip().lower(),
                int(row.get("minimum_level", 1) or 1),
                str(row.get("source_name", "")).strip(),
                str(row.get("display_name", "")).strip(),
                str(row.get("description", "")).strip(),
                _json_dump(row.get("condition_json", {})),
                _json_dump(row.get("counts_as_actions", [])),
                _json_dump(row.get("counts_as_attributes", [])),
                _json_dump(row.get("replaces_actions", [])),
                _json_dump(row.get("replaces_attributes", [])),
                _json_dump(row.get("blocked_stats", [])),
                _json_dump(row.get("payload_json", {})),
                now,
            ),
        )


def _seed_technique_effects(conn: sqlite3.Connection) -> None:
    now = _now()
    for effect in REFERENCE_TECHNIQUE_EFFECT_DEFINITIONS:
        conn.execute(
            """
            INSERT INTO dawn_technique_effects (
                effect_key, technique_key, level, label, phase, selection_mode,
                applies_to_actions_json, applies_to_detail_json, condition_json, prompt_key,
                conflict_group_key, priority, stack_mode, visibility_mode, notes_template, enabled, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(effect_key) DO UPDATE SET
                technique_key = excluded.technique_key,
                level = excluded.level,
                label = excluded.label,
                phase = excluded.phase,
                selection_mode = excluded.selection_mode,
                applies_to_actions_json = excluded.applies_to_actions_json,
                applies_to_detail_json = excluded.applies_to_detail_json,
                condition_json = excluded.condition_json,
                prompt_key = excluded.prompt_key,
                conflict_group_key = excluded.conflict_group_key,
                priority = excluded.priority,
                stack_mode = excluded.stack_mode,
                visibility_mode = excluded.visibility_mode,
                notes_template = excluded.notes_template,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (
                str(effect.get("effect_key", "")).strip(),
                str(effect.get("technique_key", "")).strip().lower(),
                int(effect.get("level", 1) or 1),
                str(effect.get("label", "")).strip(),
                str(effect.get("phase", "")).strip(),
                str(effect.get("selection_mode", "")).strip(),
                _json_dump(effect.get("applies_to_actions", [])),
                _json_dump(effect.get("applies_to_detail_json", {})),
                _json_dump(effect.get("condition_json", {})),
                str(effect.get("prompt_key", "")).strip(),
                str(effect.get("conflict_group_key", "")).strip(),
                int(effect.get("priority", 100) or 100),
                str(effect.get("stack_mode", "stack")).strip(),
                str(effect.get("visibility_mode", "normal")).strip(),
                str(effect.get("notes_template", "")).strip(),
                int(effect.get("enabled", 1) or 0),
                now,
            ),
        )
        for op_index, op_row in enumerate(list(effect.get("operations", []) or []), start=1):
            conn.execute(
                """
                INSERT INTO dawn_technique_effect_ops (
                    effect_key, op_order, op_code, target_path, value_formula, value_json,
                    apply_scope, summary_text, description_impact, result_text, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(effect_key, op_order) DO UPDATE SET
                    op_code = excluded.op_code,
                    target_path = excluded.target_path,
                    value_formula = excluded.value_formula,
                    value_json = excluded.value_json,
                    apply_scope = excluded.apply_scope,
                    summary_text = excluded.summary_text,
                    description_impact = excluded.description_impact,
                    result_text = excluded.result_text,
                    updated_at = excluded.updated_at
                """,
                (
                    str(effect.get("effect_key", "")).strip(),
                    int(op_row.get("op_order", op_index) or op_index),
                    str(op_row.get("op_code", "")).strip(),
                    str(op_row.get("target_path", "")).strip(),
                    str(op_row.get("value_formula", "")).strip(),
                    _json_dump(op_row.get("value_json", {})),
                    str(op_row.get("apply_scope", "")).strip(),
                    str(op_row.get("summary_text", "")).strip(),
                    str(op_row.get("description_impact", "")).strip(),
                    str(op_row.get("result_text", "")).strip(),
                    now,
                ),
            )


def _seed_techniques(conn: sqlite3.Connection) -> None:
    now = _now()
    technique_rows = _load_workbook_techniques()
    _override_technique_alt_resources(technique_rows)
    _apply_known_technique_errata(technique_rows)
    for row in technique_rows:
        conn.execute(
            """
            INSERT INTO dawn_reference_techniques (
                technique_key, display_name, archetype, complexity, tags_json, alt_resource_json, source_name, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(technique_key) DO UPDATE SET
                display_name = excluded.display_name,
                archetype = excluded.archetype,
                complexity = excluded.complexity,
                tags_json = excluded.tags_json,
                alt_resource_json = excluded.alt_resource_json,
                source_name = excluded.source_name,
                updated_at = excluded.updated_at
            """,
            (
                row["technique_key"],
                row["display_name"],
                row["archetype"],
                row["complexity"],
                row["tags_json"],
                row["alt_resource_json"],
                row["source_name"],
                now,
            ),
        )
        for level_entry in row["levels"]:
            conn.execute(
                """
                INSERT INTO dawn_reference_technique_levels (
                    technique_key, level, level_name, rule_text, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(technique_key, level) DO UPDATE SET
                    level_name = excluded.level_name,
                    rule_text = excluded.rule_text,
                    updated_at = excluded.updated_at
                """,
                (
                    row["technique_key"],
                    level_entry["level"],
                    level_entry["level_name"],
                    level_entry["rule_text"],
                    now,
                ),
            )


def _seed_resource_systems(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in REFERENCE_RESOURCE_SYSTEMS:
        conn.execute(
            """
            INSERT INTO dawn_reference_resource_systems (
                technique_key, level, resource_key, display_name, resource_type,
                storage_kind, scope, replaces_resource_key, starting_value,
                starting_value_formula, maximum_value, maximum_value_formula,
                reset_timing, gain_rules, spend_rules, spend_timing, choice_rules,
                auto_provision, payload_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(technique_key, level, resource_key) DO UPDATE SET
                display_name = excluded.display_name,
                resource_type = excluded.resource_type,
                storage_kind = excluded.storage_kind,
                scope = excluded.scope,
                replaces_resource_key = excluded.replaces_resource_key,
                starting_value = excluded.starting_value,
                starting_value_formula = excluded.starting_value_formula,
                maximum_value = excluded.maximum_value,
                maximum_value_formula = excluded.maximum_value_formula,
                reset_timing = excluded.reset_timing,
                gain_rules = excluded.gain_rules,
                spend_rules = excluded.spend_rules,
                spend_timing = excluded.spend_timing,
                choice_rules = excluded.choice_rules,
                auto_provision = excluded.auto_provision,
                payload_json = excluded.payload_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                row["technique_key"],
                int(row.get("level", 1) or 1),
                row["resource_key"],
                row["display_name"],
                row["resource_type"],
                row["storage_kind"],
                row.get("scope", ""),
                row.get("replaces_resource_key", ""),
                row.get("starting_value"),
                row.get("starting_value_formula", ""),
                row.get("maximum_value"),
                row.get("maximum_value_formula", ""),
                row.get("reset_timing", ""),
                row.get("gain_rules", ""),
                row.get("spend_rules", ""),
                row.get("spend_timing", ""),
                row.get("choice_rules", ""),
                int(row.get("auto_provision", 0) or 0),
                row.get("payload_json", "{}"),
                row.get("notes", ""),
                now,
            ),
        )


def _seed_flag_templates(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in TECHNIQUE_FLAG_TEMPLATES:
        conn.execute(
            """
            INSERT INTO dawn_technique_flag_templates (
                flag_key, action_key, display_name, value_type, default_value_json,
                stat_key, modifier_mode, description, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(flag_key) DO UPDATE SET
                action_key = excluded.action_key,
                display_name = excluded.display_name,
                value_type = excluded.value_type,
                default_value_json = excluded.default_value_json,
                stat_key = excluded.stat_key,
                modifier_mode = excluded.modifier_mode,
                description = excluded.description,
                updated_at = excluded.updated_at
            """,
            (
                row["flag_key"],
                row["action_key"],
                row["display_name"],
                row["value_type"],
                row["default_value_json"],
                row["stat_key"],
                row["modifier_mode"],
                row["description"],
                now,
            ),
        )


def _seed_flag_values(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in TECHNIQUE_FLAG_VALUE_SEEDS:
        conn.execute(
            """
            INSERT INTO dawn_technique_flag_values (
                technique_key, level, flag_key, value_int, value_text, value_json,
                condition_text, condition_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(technique_key, level, flag_key, condition_text) DO UPDATE SET
                value_int = excluded.value_int,
                value_text = excluded.value_text,
                value_json = excluded.value_json,
                condition_json = excluded.condition_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                row["technique_key"],
                row["level"],
                row["flag_key"],
                row.get("value_int"),
                row.get("value_text", ""),
                row.get("value_json", "{}"),
                row.get("condition_text", ""),
                row.get("condition_json", "{}"),
                row.get("notes", ""),
                now,
            ),
        )


def _seed_action_triggers(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in TECHNIQUE_TRIGGER_SEEDS:
        conn.execute(
            """
            INSERT INTO dawn_technique_action_triggers (
                technique_key, level, trigger_key, action_key, timing, effect_type,
                target_scope, rules_text, helper_text, condition_text, condition_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(technique_key, level, trigger_key) DO UPDATE SET
                action_key = excluded.action_key,
                timing = excluded.timing,
                effect_type = excluded.effect_type,
                target_scope = excluded.target_scope,
                rules_text = excluded.rules_text,
                helper_text = excluded.helper_text,
                condition_text = excluded.condition_text,
                condition_json = excluded.condition_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                str(row.get("technique_key", "")).strip().lower(),
                int(row.get("level", 1) or 1),
                str(row.get("trigger_key", "")).strip(),
                str(row.get("action_key", "")).strip().lower(),
                str(row.get("timing", "")).strip().lower(),
                str(row.get("effect_type", "")).strip().lower(),
                str(row.get("target_scope", "")).strip().lower(),
                str(row.get("rules_text", "")).strip(),
                str(row.get("helper_text", "")).strip(),
                str(row.get("condition_text", "")).strip(),
                row.get("condition_json", "{}") if isinstance(row.get("condition_json"), str) else _json_dump(row.get("condition_json", {})),
                str(row.get("notes", "")).strip(),
                now,
            ),
        )


def _seed_action_options(conn: sqlite3.Connection) -> None:
    now = _now()
    for row in TECHNIQUE_ACTION_OPTION_SEEDS:
        conn.execute(
            """
            INSERT INTO dawn_technique_action_options (
                technique_key, level, option_key, action_key, label, prompt, brief,
                resource_costs_json, modifiers_json, counts_as_action_keys_json,
                counts_as_attribute_keys_json, replaces_action_keys_json, replaces_attribute_keys_json,
                condition_text, condition_json, trigger_rows_json, post_resolution_json, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(technique_key, level, option_key) DO UPDATE SET
                action_key = excluded.action_key,
                label = excluded.label,
                prompt = excluded.prompt,
                brief = excluded.brief,
                resource_costs_json = excluded.resource_costs_json,
                modifiers_json = excluded.modifiers_json,
                counts_as_action_keys_json = excluded.counts_as_action_keys_json,
                counts_as_attribute_keys_json = excluded.counts_as_attribute_keys_json,
                replaces_action_keys_json = excluded.replaces_action_keys_json,
                replaces_attribute_keys_json = excluded.replaces_attribute_keys_json,
                condition_text = excluded.condition_text,
                condition_json = excluded.condition_json,
                trigger_rows_json = excluded.trigger_rows_json,
                post_resolution_json = excluded.post_resolution_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                row["technique_key"],
                row["level"],
                row["option_key"],
                row["action_key"],
                row["label"],
                row["prompt"],
                row["brief"],
                row["resource_costs_json"],
                row["modifiers_json"],
                row.get("counts_as_action_keys_json", "[]"),
                row.get("counts_as_attribute_keys_json", "[]"),
                row.get("replaces_action_keys_json", "[]"),
                row.get("replaces_attribute_keys_json", "[]"),
                row["condition_text"],
                row["condition_json"],
                row.get("trigger_rows_json", "[]"),
                row["post_resolution_json"],
                row["notes"],
                now,
            ),
        )


def get_technique_definition(technique_key_or_name: str) -> dict:
    init_db()
    target = str(technique_key_or_name or "").strip()
    if not target:
        return {}
    with get_connection() as conn:
        technique = conn.execute(
            """
            SELECT * FROM dawn_reference_techniques
            WHERE lower(technique_key) = lower(?) OR lower(display_name) = lower(?)
            LIMIT 1
            """,
            (target, target),
        ).fetchone()
        if not technique:
            return {}
        levels = conn.execute(
            """
            SELECT * FROM dawn_reference_technique_levels
            WHERE technique_key = ?
            ORDER BY level ASC
            """,
            (technique["technique_key"],),
        ).fetchall()
        flags = conn.execute(
            """
            SELECT v.*, t.action_key AS template_action_key, t.display_name AS template_display_name,
                   t.value_type, t.default_value_json, t.stat_key, t.modifier_mode, t.description
            FROM dawn_technique_flag_values v
            JOIN dawn_technique_flag_templates t ON t.flag_key = v.flag_key
            WHERE v.technique_key = ?
            ORDER BY v.level ASC, v.flag_key ASC
            """,
            (technique["technique_key"],),
        ).fetchall()
        options = conn.execute(
            """
            SELECT * FROM dawn_technique_action_options
            WHERE technique_key = ?
            ORDER BY level ASC, option_key ASC
            """,
            (technique["technique_key"],),
        ).fetchall()
        resource_systems = conn.execute(
            """
            SELECT * FROM dawn_reference_resource_systems
            WHERE technique_key = ?
            ORDER BY level ASC, resource_key ASC
            """,
            (technique["technique_key"],),
        ).fetchall()
    return {
        **dict(technique),
        "tags": _json_load_list(technique["tags_json"]),
        "alt_resource": _json_load_dict(technique["alt_resource_json"]),
        "levels": [dict(row) for row in levels],
        "flags": [
            {
                **dict(row),
                "value_json": _json_load_dict(row["value_json"]),
                "condition_json": _json_load_dict(row["condition_json"]),
            }
            for row in flags
        ],
        "action_options": [
            {
                **dict(row),
                "resource_costs": _json_load_list(row["resource_costs_json"]),
                "modifiers": _json_load_list(row["modifiers_json"]),
                "counts_as_action_keys": _json_load_list(row["counts_as_action_keys_json"]),
                "counts_as_attribute_keys": _json_load_list(row["counts_as_attribute_keys_json"]),
                "replaces_action_keys": _json_load_list(row["replaces_action_keys_json"]),
                "replaces_attribute_keys": _json_load_list(row["replaces_attribute_keys_json"]),
                "condition_json": _json_load_dict(row["condition_json"]),
                "trigger_rows": _json_load_list(row["trigger_rows_json"]),
                "post_resolution": _json_load_list(row["post_resolution_json"]),
            }
            for row in options
        ],
        "resource_systems": [
            {
                **dict(row),
                "payload_json": _json_load_dict(row["payload_json"]),
            }
            for row in resource_systems
        ],
    }


def list_technique_definitions() -> list[dict]:
    init_db()
    results: list[dict] = []
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_reference_techniques
            ORDER BY display_name ASC, technique_key ASC
            """
        ).fetchall()
    for row in rows:
        results.append(
            {
                **dict(row),
                "tags": _json_load_list(row["tags_json"]),
                "alt_resource": _json_load_dict(row["alt_resource_json"]),
            }
        )
    return results


def list_flag_templates() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_technique_flag_templates
            ORDER BY action_key ASC, flag_key ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_action_condition_definitions() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_action_condition_defs
            ORDER BY display_name ASC, condition_key ASC
            """
        ).fetchall()
    return [
        {
            **dict(row),
            "rules_json": _json_load_dict(row["rules_json"]),
        }
        for row in rows
    ]


def get_action_framework_definition(action_key: str) -> dict:
    init_db()
    normalized_key = str(action_key or "").strip().lower()
    if not normalized_key:
        return {}
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_action_framework_defs
            WHERE action_key = ?
            LIMIT 1
            """,
            (normalized_key,),
        ).fetchone()
    if not row:
        return {}
    return {
        **dict(row),
        "setup_phases": _json_load_list(row["setup_phases_json"]),
        "resolution_phases": _json_load_list(row["resolution_phases_json"]),
        "technique_hook_surfaces": _json_load_list(row["technique_hook_surfaces_json"]),
        "state_inputs": _json_load_list(row["state_inputs_json"]),
        "result_channels": _json_load_list(row["result_channels_json"]),
    }


def list_command_surface_definitions(
    *,
    source_action_key: str = "",
    technique_key: str = "",
    followup_key: str = "",
) -> list[dict]:
    init_db()
    normalized_action_key = str(source_action_key or "").strip().lower()
    normalized_technique_key = str(technique_key or "").strip().lower()
    normalized_followup_key = str(followup_key or "").strip().lower()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_command_surface_defs
            ORDER BY source_action_key ASC, command_key ASC
            """
        ).fetchall()
    results: list[dict] = []
    for row in rows:
        parsed = {
            **dict(row),
            "source_technique_keys": _json_load_list(row["source_technique_keys_json"]),
            "trigger_keys": _json_load_list(row["trigger_keys_json"]),
            "followup_keys": _json_load_list(row["followup_keys_json"]),
            "required_conditions": _json_load_list(row["required_conditions_json"]),
            "state_inputs": _json_load_list(row["state_inputs_json"]),
            "result_channels": _json_load_list(row["result_channels_json"]),
        }
        if normalized_action_key and str(parsed.get("source_action_key", "")).strip().lower() != normalized_action_key:
            continue
        if normalized_technique_key and normalized_technique_key not in {
            str(item or "").strip().lower() for item in parsed.get("source_technique_keys", [])
        }:
            continue
        if normalized_followup_key and normalized_followup_key not in {
            str(item or "").strip().lower() for item in parsed.get("followup_keys", [])
        }:
            continue
        results.append(parsed)
    return results


def list_generic_followup_op_definitions(
    *,
    source_action_key: str = "",
    technique_key: str = "",
    followup_key: str = "",
) -> list[dict]:
    init_db()
    normalized_action_key = str(source_action_key or "").strip().lower()
    normalized_technique_key = str(technique_key or "").strip().lower()
    normalized_followup_key = str(followup_key or "").strip().lower()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_generic_followup_op_defs
            ORDER BY source_action_key ASC, op_key ASC
            """
        ).fetchall()
    results: list[dict] = []
    for row in rows:
        parsed = {
            **dict(row),
            "followup_keys": _json_load_list(row["followup_keys_json"]),
            "source_technique_keys": _json_load_list(row["source_technique_keys_json"]),
            "trigger_keys": _json_load_list(row["trigger_keys_json"]),
            "applies_to_actions": _json_load_list(row["applies_to_actions_json"]),
            "state_inputs": _json_load_list(row["state_inputs_json"]),
            "result_channels": _json_load_list(row["result_channels_json"]),
        }
        action_scope = {str(item or "").strip().lower() for item in parsed.get("applies_to_actions", [])}
        if normalized_action_key:
            row_action_key = str(parsed.get("source_action_key", "")).strip().lower()
            if row_action_key and row_action_key != normalized_action_key:
                continue
            if row_action_key == "" and action_scope and normalized_action_key not in action_scope:
                continue
        if normalized_technique_key and normalized_technique_key not in {
            str(item or "").strip().lower() for item in parsed.get("source_technique_keys", [])
        }:
            continue
        if normalized_followup_key and normalized_followup_key not in {
            str(item or "").strip().lower() for item in parsed.get("followup_keys", [])
        }:
            continue
        results.append(parsed)
    return results


def list_command_surface_definitions_for_character(
    character_techniques: list[dict],
    *,
    source_action_key: str = "",
    followup_key: str = "",
) -> list[dict]:
    init_db()
    technique_rows = {
        str(row.get("technique_key", "")).strip().lower(): dict(row)
        for row in character_techniques or []
        if str(row.get("technique_key", "")).strip()
    }
    if not technique_rows:
        return []
    results: list[dict] = []
    for row in list_command_surface_definitions(source_action_key=source_action_key, followup_key=followup_key):
        source_keys = {
            str(item or "").strip().lower() for item in row.get("source_technique_keys", [])
        }
        matching_keys = sorted(source_keys & set(technique_rows))
        if not matching_keys:
            continue
        resolved = dict(row)
        resolved["matched_technique_keys"] = matching_keys
        resolved["matched_technique_names"] = [
            str(
                (technique_rows.get(key, {}) or {}).get("technique_name")
                or (technique_rows.get(key, {}) or {}).get("display_name")
                or key
            ).strip()
            for key in matching_keys
        ]
        results.append(resolved)
    return results


def get_action_definition(action_key: str) -> dict:
    init_db()
    normalized_key = str(action_key or "").strip().lower()
    if not normalized_key:
        return {}
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM dawn_action_definitions
            WHERE action_key = ?
            LIMIT 1
            """,
            (normalized_key,),
        ).fetchone()
        if not row:
            return {}
        cost_profile = conn.execute(
            "SELECT * FROM dawn_action_cost_profiles WHERE cost_profile_key = ? LIMIT 1",
            (row["cost_profile_key"],),
        ).fetchone()
        target_profile = conn.execute(
            "SELECT * FROM dawn_action_target_profiles WHERE target_profile_key = ? LIMIT 1",
            (row["target_profile_key"],),
        ).fetchone()
        roll_profile = conn.execute(
            "SELECT * FROM dawn_action_roll_profiles WHERE roll_profile_key = ? LIMIT 1",
            (row["roll_profile_key"],),
        ).fetchone()
        result_profile = conn.execute(
            "SELECT * FROM dawn_action_result_profiles WHERE result_profile_key = ? LIMIT 1",
            (row["result_profile_key"],),
        ).fetchone()
        setup_ui = conn.execute(
            "SELECT * FROM dawn_action_ui_profiles WHERE ui_profile_key = ? LIMIT 1",
            (row["setup_ui_profile_key"],),
        ).fetchone()
        result_ui = conn.execute(
            "SELECT * FROM dawn_action_ui_profiles WHERE ui_profile_key = ? LIMIT 1",
            (row["result_ui_profile_key"],),
        ).fetchone()
        framework_profile = conn.execute(
            "SELECT * FROM dawn_action_framework_defs WHERE action_key = ? LIMIT 1",
            (normalized_key,),
        ).fetchone()
        command_surface_rows = conn.execute(
            "SELECT * FROM dawn_command_surface_defs WHERE source_action_key = ? ORDER BY command_key ASC",
            (normalized_key,),
        ).fetchall()
        generic_followup_rows = conn.execute(
            "SELECT * FROM dawn_generic_followup_op_defs ORDER BY source_action_key ASC, op_key ASC"
        ).fetchall()
    generic_followup_ops = []
    for generic_row in generic_followup_rows:
        parsed = {
            **dict(generic_row),
            "followup_keys": _json_load_list(generic_row["followup_keys_json"]),
            "source_technique_keys": _json_load_list(generic_row["source_technique_keys_json"]),
            "trigger_keys": _json_load_list(generic_row["trigger_keys_json"]),
            "applies_to_actions": _json_load_list(generic_row["applies_to_actions_json"]),
            "state_inputs": _json_load_list(generic_row["state_inputs_json"]),
            "result_channels": _json_load_list(generic_row["result_channels_json"]),
        }
        row_action_key = str(parsed.get("source_action_key", "")).strip().lower()
        action_scope = {str(item or "").strip().lower() for item in parsed.get("applies_to_actions", [])}
        if row_action_key and row_action_key != normalized_key:
            continue
        if not row_action_key and action_scope and normalized_key not in action_scope:
            continue
        generic_followup_ops.append(parsed)
    return {
        **dict(row),
        "base_tags": _json_load_list(row["base_tags_json"]),
        "identity_tags": _json_load_list(row["identity_tags_json"]),
        "counts_as_actions": _json_load_list(row["counts_as_actions_json"]),
        "counts_as_attributes": _json_load_list(row["counts_as_attributes_json"]),
        "cost_profile": dict(cost_profile) if cost_profile else {},
        "target_profile": dict(target_profile) if target_profile else {},
        "roll_profile": {
            **(dict(roll_profile) if roll_profile else {}),
            "attribute_options": _json_load_list(roll_profile["attribute_options_json"]) if roll_profile else [],
        },
        "result_profile": {
            **(dict(result_profile) if result_profile else {}),
            "base_ops": _json_load_list(result_profile["base_ops_json"]) if result_profile else [],
        },
        "setup_ui_profile": {
            **(dict(setup_ui) if setup_ui else {}),
            "prompt_types": _json_load_list(setup_ui["prompt_types_json"]) if setup_ui else [],
        },
        "result_ui_profile": {
            **(dict(result_ui) if result_ui else {}),
            "prompt_types": _json_load_list(result_ui["prompt_types_json"]) if result_ui else [],
        },
        "framework_profile": {
            **(dict(framework_profile) if framework_profile else {}),
            "setup_phases": _json_load_list(framework_profile["setup_phases_json"]) if framework_profile else [],
            "resolution_phases": _json_load_list(framework_profile["resolution_phases_json"]) if framework_profile else [],
            "technique_hook_surfaces": _json_load_list(framework_profile["technique_hook_surfaces_json"]) if framework_profile else [],
            "state_inputs": _json_load_list(framework_profile["state_inputs_json"]) if framework_profile else [],
            "result_channels": _json_load_list(framework_profile["result_channels_json"]) if framework_profile else [],
        },
        "command_surfaces": [
            {
                **dict(command_row),
                "source_technique_keys": _json_load_list(command_row["source_technique_keys_json"]),
                "trigger_keys": _json_load_list(command_row["trigger_keys_json"]),
                "followup_keys": _json_load_list(command_row["followup_keys_json"]),
                "required_conditions": _json_load_list(command_row["required_conditions_json"]),
                "state_inputs": _json_load_list(command_row["state_inputs_json"]),
                "result_channels": _json_load_list(command_row["result_channels_json"]),
            }
            for command_row in command_surface_rows
        ],
        "generic_followup_ops": generic_followup_ops,
    }


def list_action_definitions() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT action_key FROM dawn_action_definitions
            ORDER BY display_name ASC, action_key ASC
            """
        ).fetchall()
    return [get_action_definition(str(row["action_key"])) for row in rows]


def list_action_framework_definitions() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT action_key FROM dawn_action_framework_defs
            ORDER BY action_key ASC
            """
        ).fetchall()
    return [get_action_framework_definition(str(row["action_key"])) for row in rows]


def list_granted_action_definitions(action_key: str = "") -> list[dict]:
    init_db()
    normalized_action_key = str(action_key or "").strip().lower()
    with get_connection() as conn:
        if normalized_action_key:
            rows = conn.execute(
                """
                SELECT * FROM dawn_granted_action_defs
                WHERE action_key = ?
                ORDER BY action_key ASC, minimum_level ASC, source_name ASC, grant_key ASC
                """,
                (normalized_action_key,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM dawn_granted_action_defs
                ORDER BY action_key ASC, minimum_level ASC, source_name ASC, grant_key ASC
                """
            ).fetchall()
    return [
        {
            **dict(row),
            "condition_json": _json_load_dict(row["condition_json"]),
            "counts_as_actions": _json_load_list(row["counts_as_actions_json"]),
            "counts_as_attributes": _json_load_list(row["counts_as_attributes_json"]),
            "replaces_actions": _json_load_list(row["replaces_actions_json"]),
            "replaces_attributes": _json_load_list(row["replaces_attributes_json"]),
            "blocked_stats": _json_load_list(row["blocked_stats_json"]),
            "payload_json": _json_load_dict(row["payload_json"]),
        }
        for row in rows
    ]


def list_granted_action_definitions_for_character(character_techniques: list[dict], action_key: str = "") -> list[dict]:
    init_db()
    technique_rows = {
        str(row.get("technique_key", "")).strip().lower(): dict(row)
        for row in character_techniques or []
        if str(row.get("technique_key", "")).strip()
    }
    if not technique_rows:
        return []
    technique_levels = {
        technique_key: int(row.get("level", 0) or 0)
        for technique_key, row in technique_rows.items()
    }
    results: list[dict] = []
    for row in list_granted_action_definitions(action_key):
        technique_key = str(row.get("technique_key", "")).strip().lower()
        required_level = int(row.get("minimum_level", 1) or 1)
        if technique_levels.get(technique_key, 0) < required_level:
            continue
        row = dict(row)
        row["technique_name"] = str(
            (technique_rows.get(technique_key, {}) or {}).get("technique_name")
            or (technique_rows.get(technique_key, {}) or {}).get("display_name")
            or technique_key
        ).strip()
        results.append(row)
    return results


def list_technique_effect_definitions_for_character(character_techniques: list[dict]) -> list[dict]:
    init_db()
    technique_rows = {
        str(row.get("technique_key", "")).strip().lower(): dict(row)
        for row in character_techniques or []
        if str(row.get("technique_key", "")).strip()
    }
    technique_levels = {
        technique_key: int(row.get("level", 0) or 0)
        for technique_key, row in technique_rows.items()
    }
    if not technique_levels:
        return []
    results: list[dict] = []
    with get_connection() as conn:
        for technique_key, level in technique_levels.items():
            technique_name = str(
                (technique_rows.get(technique_key, {}) or {}).get("technique_name")
                or (technique_rows.get(technique_key, {}) or {}).get("display_name")
                or technique_key
            ).strip()
            rows = conn.execute(
                """
                SELECT * FROM dawn_technique_effects
                WHERE technique_key = ? AND level <= ? AND enabled = 1
                ORDER BY priority ASC, level ASC, effect_key ASC
                """,
                (technique_key, level),
            ).fetchall()
            for row in rows:
                op_rows = conn.execute(
                    """
                    SELECT * FROM dawn_technique_effect_ops
                    WHERE effect_key = ?
                    ORDER BY op_order ASC
                    """,
                    (row["effect_key"],),
                ).fetchall()
                results.append(
                    {
                        **dict(row),
                        "technique_name": technique_name,
                        "applies_to_actions": _json_load_list(row["applies_to_actions_json"]),
                        "applies_to_detail_json": _json_load_dict(row["applies_to_detail_json"]),
                        "condition_json": _json_load_dict(row["condition_json"]),
                        "operations": [
                            {
                                **dict(op_row),
                                "value_json": _json_load_dict(op_row["value_json"]),
                            }
                            for op_row in op_rows
                        ],
                    }
                )
    return results


def list_resource_systems() -> list[dict]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_reference_resource_systems
            ORDER BY technique_key ASC, level ASC, resource_key ASC
            """
        ).fetchall()
    return [
        {
            **dict(row),
            "payload_json": _json_load_dict(row["payload_json"]),
        }
        for row in rows
    ]


def list_resource_systems_for_technique(technique_key: str) -> list[dict]:
    init_db()
    target_key = str(technique_key or "").strip().lower()
    if not target_key:
        return []
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM dawn_reference_resource_systems
            WHERE lower(technique_key) = lower(?)
            ORDER BY level ASC, resource_key ASC
            """,
            (target_key,),
        ).fetchall()
    return [
        {
            **dict(row),
            "payload_json": _json_load_dict(row["payload_json"]),
        }
        for row in rows
    ]


def get_alt_resource_for_technique(technique_key: str) -> dict:
    systems = list_resource_systems_for_technique(technique_key)
    for row in systems:
        if str(row.get("resource_type", "")).strip().lower() != "alt_resource":
            continue
        return {
            "resource_key": str(row.get("resource_key", "")).strip().lower(),
            "display_name": str(row.get("display_name", "")).strip(),
            "starting_value": row.get("starting_value"),
            "starting_value_formula": str(row.get("starting_value_formula", "")).strip(),
            "maximum_value": row.get("maximum_value"),
            "maximum_value_formula": str(row.get("maximum_value_formula", "")).strip(),
            "replaces_resource_key": str(row.get("replaces_resource_key", "")).strip().lower(),
            "notes": str(row.get("notes", "")).strip(),
        }
    technique = get_technique_definition(technique_key)
    return dict(technique.get("alt_resource") or {})


def list_resource_systems_for_character_techniques(character_techniques: list[dict]) -> list[dict]:
    init_db()
    results: list[dict] = []
    with get_connection() as conn:
        for technique in character_techniques or []:
            technique_key = str(technique.get("technique_key", "")).strip().lower()
            unlocked_level = int(technique.get("level", 0) or 0)
            rows = conn.execute(
                """
                SELECT * FROM dawn_reference_resource_systems
                WHERE technique_key = ? AND level <= ?
                ORDER BY level ASC, resource_key ASC
                """,
                (technique_key, unlocked_level),
            ).fetchall()
            for row in rows:
                results.append(
                    {
                        **dict(row),
                        "technique_name": str(technique.get("technique_name", "")).strip(),
                        "payload_json": _json_load_dict(row["payload_json"]),
                    }
                )
    return results


def get_passive_modifier_rows(character_techniques: list[dict], *, action_key: str | None = None) -> list[dict]:
    init_db()
    rows: list[dict] = []
    with get_connection() as conn:
        for technique in character_techniques or []:
            technique_key = str(technique.get("technique_key", "")).strip().lower()
            unlocked_level = int(technique.get("level", 0) or 0)
            data = conn.execute(
                """
                SELECT v.*, t.action_key AS template_action_key, t.display_name AS template_display_name,
                       t.stat_key, t.modifier_mode
                FROM dawn_technique_flag_values v
                JOIN dawn_technique_flag_templates t ON t.flag_key = v.flag_key
                WHERE v.technique_key = ? AND v.level <= ?
                ORDER BY v.level ASC, v.flag_key ASC
                """,
                (technique_key, unlocked_level),
            ).fetchall()
            for row in data:
                template_action_key = str(row["template_action_key"] or "").strip().lower()
                if action_key and template_action_key and template_action_key != action_key.lower():
                    continue
                if str(row["stat_key"] or "").strip() == "":
                    continue
                if str(row["condition_text"] or "").strip():
                    # Keep conditional flags in the DB and snapshot, but don't auto-apply them as always-on modifiers.
                    continue
                value_int = row["value_int"]
                if value_int is None:
                    continue
                rows.append(
                    {
                        "source_type": "technique_flag",
                        "source_key": technique_key,
                        "source_name": f"{technique.get('technique_name') or technique_key} {row['level']}: {row['template_display_name']}",
                        "action_key": template_action_key,
                        "roll_attribute": "",
                        "toggle_key": "",
                        "stat_key": str(row["stat_key"]).strip().lower(),
                        "modifier_mode": str(row["modifier_mode"] or "flat").strip().lower(),
                        "value": int(value_int),
                        "formula_text": "",
                        "notes": str(row["notes"] or "").strip(),
                    }
                )
    return rows


def list_passive_trigger_rows(character_techniques: list[dict], *, action_key: str | None = None) -> list[dict]:
    init_db()
    rows: list[dict] = []
    with get_connection() as conn:
        for technique in character_techniques or []:
            technique_key = str(technique.get("technique_key", "")).strip().lower()
            unlocked_level = int(technique.get("level", 0) or 0)
            technique_name = str(technique.get("technique_name", technique.get("display_name", technique_key))).strip()
            data = conn.execute(
                """
                SELECT tr.*, l.level_name
                FROM dawn_technique_action_triggers tr
                LEFT JOIN dawn_reference_technique_levels l
                    ON l.technique_key = tr.technique_key AND l.level = tr.level
                WHERE tr.technique_key = ? AND tr.level <= ?
                ORDER BY tr.level ASC, tr.trigger_key ASC
                """,
                (technique_key, unlocked_level),
            ).fetchall()
            for row in data:
                row_action_key = str(row["action_key"] or "").strip().lower()
                if action_key and row_action_key and row_action_key != str(action_key).strip().lower():
                    continue
                level_number = int(row["level"] or 1)
                level_name = str(row["level_name"] or "").strip()
                source_name = technique_name
                if level_name:
                    source_name = f"{technique_name} {level_number}: {level_name}"
                else:
                    source_name = f"{technique_name} {level_number}"
                rows.append(
                    {
                        **dict(row),
                        "action_key": row_action_key,
                        "target_scope": str(row["target_scope"] or "").strip().lower(),
                        "condition_json": _json_load_dict(row["condition_json"]),
                        "source_name": source_name,
                    }
                )
    return rows


def list_action_flags_for_character_techniques(character_techniques: list[dict]) -> list[dict]:
    init_db()
    results: list[dict] = []
    with get_connection() as conn:
        for technique in character_techniques or []:
            technique_key = str(technique.get("technique_key", "")).strip().lower()
            unlocked_level = int(technique.get("level", 0) or 0)
            rows = conn.execute(
                """
                SELECT v.*, t.action_key AS template_action_key, t.display_name AS template_display_name,
                       t.value_type, t.default_value_json, t.stat_key, t.modifier_mode, t.description
                FROM dawn_technique_flag_values v
                JOIN dawn_technique_flag_templates t ON t.flag_key = v.flag_key
                WHERE v.technique_key = ? AND v.level <= ?
                ORDER BY v.level ASC, v.flag_key ASC
                """,
                (technique_key, unlocked_level),
            ).fetchall()
            for row in rows:
                results.append(
                    {
                        "technique_key": technique_key,
                        "technique_name": str(technique.get("technique_name", "")).strip(),
                        "level": int(row["level"]),
                        "flag_key": str(row["flag_key"]).strip(),
                        "action_key": str(row["template_action_key"] or "").strip(),
                        "display_name": str(row["template_display_name"] or "").strip(),
                        "value_int": row["value_int"],
                        "value_text": str(row["value_text"] or "").strip(),
                        "value_json": _json_load_dict(row["value_json"]),
                        "condition_text": str(row["condition_text"] or "").strip(),
                        "condition_json": _json_load_dict(row["condition_json"]),
                        "default_value_json": row["default_value_json"],
                        "stat_key": str(row["stat_key"] or "").strip(),
                        "modifier_mode": str(row["modifier_mode"] or "").strip(),
                        "description": str(row["description"] or "").strip(),
                        "notes": str(row["notes"] or "").strip(),
                    }
                )
    return results


def build_action_options_for_character_techniques(character_techniques: list[dict], *, action_key: str) -> list:
    init_db()
    technique_definitions: list[dict] = []
    for technique in character_techniques or []:
        technique_key = str(technique.get("technique_key", "")).strip().lower()
        definition = get_technique_definition(technique_key)
        if definition:
            technique_definitions.append(definition)
    return build_action_options(character_techniques, action_key=action_key, technique_definitions=technique_definitions)
