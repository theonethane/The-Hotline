from __future__ import annotations


TECHNIQUE_SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_actions (
        action_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        base_cost INTEGER NOT NULL DEFAULT 0,
        cost_kind TEXT NOT NULL DEFAULT '',
        default_range INTEGER NOT NULL DEFAULT 0,
        range_type TEXT NOT NULL DEFAULT '',
        attribute_options_json TEXT NOT NULL DEFAULT '[]',
        description TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_cost_profiles (
        cost_profile_key TEXT PRIMARY KEY,
        ap_cost INTEGER NOT NULL DEFAULT 0,
        resource_cost_kind TEXT NOT NULL DEFAULT '',
        resource_key_ref TEXT NOT NULL DEFAULT '',
        resource_formula TEXT NOT NULL DEFAULT '',
        alt_resource_policy TEXT NOT NULL DEFAULT 'inherit',
        can_reduce_to_zero INTEGER NOT NULL DEFAULT 0,
        spend_timing TEXT NOT NULL DEFAULT '',
        preview_style TEXT NOT NULL DEFAULT 'inline',
        display_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_target_profiles (
        target_profile_key TEXT PRIMARY KEY,
        target_side TEXT NOT NULL DEFAULT '',
        target_type TEXT NOT NULL DEFAULT '',
        min_targets INTEGER NOT NULL DEFAULT 0,
        max_targets INTEGER NOT NULL DEFAULT 0,
        range_kind TEXT NOT NULL DEFAULT '',
        range_formula TEXT NOT NULL DEFAULT '',
        adjacency_required INTEGER NOT NULL DEFAULT 0,
        line_of_sight INTEGER NOT NULL DEFAULT 0,
        board_required INTEGER NOT NULL DEFAULT 1,
        aoe_shape TEXT NOT NULL DEFAULT '',
        aoe_size_formula TEXT NOT NULL DEFAULT '',
        placement_rule TEXT NOT NULL DEFAULT '',
        combat_only INTEGER NOT NULL DEFAULT 1,
        multi_select INTEGER NOT NULL DEFAULT 0,
        display_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_roll_profiles (
        roll_profile_key TEXT PRIMARY KEY,
        roll_mode TEXT NOT NULL DEFAULT '',
        attribute_options_json TEXT NOT NULL DEFAULT '[]',
        attribute_choice_mode TEXT NOT NULL DEFAULT 'fixed',
        hit_formula TEXT NOT NULL DEFAULT '',
        crit_rule TEXT NOT NULL DEFAULT '',
        damage_formula TEXT NOT NULL DEFAULT '',
        evasion_formula TEXT NOT NULL DEFAULT '',
        armor_formula TEXT NOT NULL DEFAULT '',
        range_uses_attribute INTEGER NOT NULL DEFAULT 0,
        minimum_result TEXT NOT NULL DEFAULT '',
        display_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_result_profiles (
        result_profile_key TEXT PRIMARY KEY,
        outcome_type TEXT NOT NULL DEFAULT '',
        base_ops_json TEXT NOT NULL DEFAULT '[]',
        summary_template TEXT NOT NULL DEFAULT '',
        show_roll_block INTEGER NOT NULL DEFAULT 1,
        show_damage_block INTEGER NOT NULL DEFAULT 1,
        show_resource_block INTEGER NOT NULL DEFAULT 1,
        show_followups_block INTEGER NOT NULL DEFAULT 1,
        display_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_ui_profiles (
        ui_profile_key TEXT PRIMARY KEY,
        layout_kind TEXT NOT NULL DEFAULT '',
        show_attribute_selector INTEGER NOT NULL DEFAULT 0,
        show_technique_selector INTEGER NOT NULL DEFAULT 0,
        show_target_selector INTEGER NOT NULL DEFAULT 0,
        show_resource_preview INTEGER NOT NULL DEFAULT 0,
        show_status_summary INTEGER NOT NULL DEFAULT 0,
        show_conflict_picker INTEGER NOT NULL DEFAULT 0,
        prompt_types_json TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_prompt_defs (
        prompt_key TEXT PRIMARY KEY,
        prompt_type TEXT NOT NULL DEFAULT '',
        selection_scope TEXT NOT NULL DEFAULT '',
        options_source TEXT NOT NULL DEFAULT '',
        min_select INTEGER NOT NULL DEFAULT 0,
        max_select INTEGER NOT NULL DEFAULT 1,
        required INTEGER NOT NULL DEFAULT 0,
        projection_targets_json TEXT NOT NULL DEFAULT '[]',
        ui_label TEXT NOT NULL DEFAULT '',
        help_text TEXT NOT NULL DEFAULT '',
        validation_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_condition_defs (
        condition_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        condition_kind TEXT NOT NULL DEFAULT '',
        scope TEXT NOT NULL DEFAULT '',
        rules_json TEXT NOT NULL DEFAULT '{}',
        prompt_key TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (prompt_key) REFERENCES dawn_action_prompt_defs(prompt_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_effect_conflict_groups (
        conflict_group_key TEXT PRIMARY KEY,
        group_type TEXT NOT NULL DEFAULT '',
        resolution_mode TEXT NOT NULL DEFAULT '',
        prompt_key TEXT NOT NULL DEFAULT '',
        applies_during TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_definitions (
        action_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        timing TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        base_tags_json TEXT NOT NULL DEFAULT '[]',
        identity_tags_json TEXT NOT NULL DEFAULT '[]',
        counts_as_actions_json TEXT NOT NULL DEFAULT '[]',
        counts_as_attributes_json TEXT NOT NULL DEFAULT '[]',
        cost_profile_key TEXT NOT NULL DEFAULT '',
        target_profile_key TEXT NOT NULL DEFAULT '',
        roll_profile_key TEXT NOT NULL DEFAULT '',
        result_profile_key TEXT NOT NULL DEFAULT '',
        setup_ui_profile_key TEXT NOT NULL DEFAULT '',
        result_ui_profile_key TEXT NOT NULL DEFAULT '',
        clinical_summary TEXT NOT NULL DEFAULT '',
        rules_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (cost_profile_key) REFERENCES dawn_action_cost_profiles(cost_profile_key),
        FOREIGN KEY (target_profile_key) REFERENCES dawn_action_target_profiles(target_profile_key),
        FOREIGN KEY (roll_profile_key) REFERENCES dawn_action_roll_profiles(roll_profile_key),
        FOREIGN KEY (result_profile_key) REFERENCES dawn_action_result_profiles(result_profile_key),
        FOREIGN KEY (setup_ui_profile_key) REFERENCES dawn_action_ui_profiles(ui_profile_key),
        FOREIGN KEY (result_ui_profile_key) REFERENCES dawn_action_ui_profiles(ui_profile_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_action_framework_defs (
        action_key TEXT PRIMARY KEY,
        action_family TEXT NOT NULL DEFAULT '',
        base_trigger_key TEXT NOT NULL DEFAULT '',
        setup_phases_json TEXT NOT NULL DEFAULT '[]',
        resolution_phases_json TEXT NOT NULL DEFAULT '[]',
        technique_hook_surfaces_json TEXT NOT NULL DEFAULT '[]',
        state_inputs_json TEXT NOT NULL DEFAULT '[]',
        result_channels_json TEXT NOT NULL DEFAULT '[]',
        is_attack INTEGER NOT NULL DEFAULT 0,
        is_reaction INTEGER NOT NULL DEFAULT 0,
        rolls INTEGER NOT NULL DEFAULT 0,
        supports_targeting_rewrite INTEGER NOT NULL DEFAULT 0,
        supports_attribute_override INTEGER NOT NULL DEFAULT 0,
        supports_alt_resource INTEGER NOT NULL DEFAULT 0,
        supports_counts_as INTEGER NOT NULL DEFAULT 0,
        supports_followups INTEGER NOT NULL DEFAULT 0,
        supports_combo_entry INTEGER NOT NULL DEFAULT 0,
        supports_combo_exit INTEGER NOT NULL DEFAULT 0,
        supports_granted_variant INTEGER NOT NULL DEFAULT 0,
        supports_board_targeting INTEGER NOT NULL DEFAULT 0,
        supports_resource_preview INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (action_key) REFERENCES dawn_action_definitions(action_key) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_command_surface_defs (
        command_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        command_type TEXT NOT NULL DEFAULT '',
        source_action_key TEXT NOT NULL DEFAULT '',
        source_technique_keys_json TEXT NOT NULL DEFAULT '[]',
        trigger_keys_json TEXT NOT NULL DEFAULT '[]',
        followup_keys_json TEXT NOT NULL DEFAULT '[]',
        required_conditions_json TEXT NOT NULL DEFAULT '[]',
        state_inputs_json TEXT NOT NULL DEFAULT '[]',
        targeting_mode TEXT NOT NULL DEFAULT '',
        resolution_mode TEXT NOT NULL DEFAULT '',
        placement_hint TEXT NOT NULL DEFAULT '',
        result_channels_json TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (source_action_key) REFERENCES dawn_action_definitions(action_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_generic_followup_op_defs (
        op_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        operation_type TEXT NOT NULL DEFAULT '',
        followup_keys_json TEXT NOT NULL DEFAULT '[]',
        source_action_key TEXT NOT NULL DEFAULT '',
        source_technique_keys_json TEXT NOT NULL DEFAULT '[]',
        trigger_keys_json TEXT NOT NULL DEFAULT '[]',
        applies_to_actions_json TEXT NOT NULL DEFAULT '[]',
        state_inputs_json TEXT NOT NULL DEFAULT '[]',
        result_channels_json TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (source_action_key) REFERENCES dawn_action_definitions(action_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_granted_action_defs (
        grant_key TEXT PRIMARY KEY,
        action_key TEXT NOT NULL DEFAULT '',
        technique_key TEXT NOT NULL DEFAULT '',
        minimum_level INTEGER NOT NULL DEFAULT 1,
        source_name TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        condition_json TEXT NOT NULL DEFAULT '{}',
        counts_as_actions_json TEXT NOT NULL DEFAULT '[]',
        counts_as_attributes_json TEXT NOT NULL DEFAULT '[]',
        replaces_actions_json TEXT NOT NULL DEFAULT '[]',
        replaces_attributes_json TEXT NOT NULL DEFAULT '[]',
        blocked_stats_json TEXT NOT NULL DEFAULT '[]',
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (action_key) REFERENCES dawn_action_definitions(action_key),
        FOREIGN KEY (technique_key) REFERENCES dawn_reference_techniques(technique_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_effects (
        effect_key TEXT PRIMARY KEY,
        technique_key TEXT NOT NULL DEFAULT '',
        level INTEGER NOT NULL DEFAULT 1,
        label TEXT NOT NULL DEFAULT '',
        phase TEXT NOT NULL DEFAULT '',
        selection_mode TEXT NOT NULL DEFAULT '',
        applies_to_actions_json TEXT NOT NULL DEFAULT '[]',
        applies_to_detail_json TEXT NOT NULL DEFAULT '{}',
        condition_json TEXT NOT NULL DEFAULT '{}',
        prompt_key TEXT NOT NULL DEFAULT '',
        conflict_group_key TEXT NOT NULL DEFAULT '',
        priority INTEGER NOT NULL DEFAULT 100,
        stack_mode TEXT NOT NULL DEFAULT 'stack',
        visibility_mode TEXT NOT NULL DEFAULT 'normal',
        notes_template TEXT NOT NULL DEFAULT '',
        enabled INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (technique_key, level) REFERENCES dawn_reference_technique_levels(technique_key, level) ON DELETE CASCADE,
        FOREIGN KEY (prompt_key) REFERENCES dawn_action_prompt_defs(prompt_key),
        FOREIGN KEY (conflict_group_key) REFERENCES dawn_effect_conflict_groups(conflict_group_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_effect_ops (
        effect_key TEXT NOT NULL,
        op_order INTEGER NOT NULL DEFAULT 0,
        op_code TEXT NOT NULL DEFAULT '',
        target_path TEXT NOT NULL DEFAULT '',
        value_formula TEXT NOT NULL DEFAULT '',
        value_json TEXT NOT NULL DEFAULT '{}',
        apply_scope TEXT NOT NULL DEFAULT '',
        summary_text TEXT NOT NULL DEFAULT '',
        description_impact TEXT NOT NULL DEFAULT '',
        result_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (effect_key, op_order),
        FOREIGN KEY (effect_key) REFERENCES dawn_technique_effects(effect_key) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_techniques (
        technique_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        archetype TEXT NOT NULL DEFAULT '',
        complexity INTEGER NOT NULL DEFAULT 0,
        tags_json TEXT NOT NULL DEFAULT '[]',
        alt_resource_json TEXT NOT NULL DEFAULT '{}',
        source_name TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_technique_levels (
        technique_key TEXT NOT NULL,
        level INTEGER NOT NULL,
        level_name TEXT NOT NULL DEFAULT '',
        rule_text TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (technique_key, level),
        FOREIGN KEY (technique_key) REFERENCES dawn_reference_techniques(technique_key) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_resource_systems (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        technique_key TEXT NOT NULL,
        level INTEGER NOT NULL DEFAULT 1,
        resource_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        resource_type TEXT NOT NULL DEFAULT '',
        storage_kind TEXT NOT NULL DEFAULT '',
        scope TEXT NOT NULL DEFAULT '',
        replaces_resource_key TEXT NOT NULL DEFAULT '',
        starting_value INTEGER,
        starting_value_formula TEXT NOT NULL DEFAULT '',
        maximum_value INTEGER,
        maximum_value_formula TEXT NOT NULL DEFAULT '',
        reset_timing TEXT NOT NULL DEFAULT '',
        gain_rules TEXT NOT NULL DEFAULT '',
        spend_rules TEXT NOT NULL DEFAULT '',
        spend_timing TEXT NOT NULL DEFAULT '',
        choice_rules TEXT NOT NULL DEFAULT '',
        auto_provision INTEGER NOT NULL DEFAULT 0,
        payload_json TEXT NOT NULL DEFAULT '{}',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(technique_key, level, resource_key),
        FOREIGN KEY (technique_key, level) REFERENCES dawn_reference_technique_levels(technique_key, level) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_flag_templates (
        flag_key TEXT PRIMARY KEY,
        action_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        value_type TEXT NOT NULL DEFAULT 'integer',
        default_value_json TEXT NOT NULL DEFAULT '0',
        stat_key TEXT NOT NULL DEFAULT '',
        modifier_mode TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_flag_values (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        technique_key TEXT NOT NULL,
        level INTEGER NOT NULL,
        flag_key TEXT NOT NULL,
        value_int INTEGER,
        value_text TEXT NOT NULL DEFAULT '',
        value_json TEXT NOT NULL DEFAULT '{}',
        condition_text TEXT NOT NULL DEFAULT '',
        condition_json TEXT NOT NULL DEFAULT '{}',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(technique_key, level, flag_key, condition_text),
        FOREIGN KEY (technique_key, level) REFERENCES dawn_reference_technique_levels(technique_key, level) ON DELETE CASCADE,
        FOREIGN KEY (flag_key) REFERENCES dawn_technique_flag_templates(flag_key) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_action_triggers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        technique_key TEXT NOT NULL,
        level INTEGER NOT NULL,
        trigger_key TEXT NOT NULL,
        action_key TEXT NOT NULL DEFAULT '',
        timing TEXT NOT NULL DEFAULT '',
        effect_type TEXT NOT NULL DEFAULT '',
        target_scope TEXT NOT NULL DEFAULT '',
        rules_text TEXT NOT NULL DEFAULT '',
        helper_text TEXT NOT NULL DEFAULT '',
        condition_text TEXT NOT NULL DEFAULT '',
        condition_json TEXT NOT NULL DEFAULT '{}',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(technique_key, level, trigger_key),
        FOREIGN KEY (technique_key, level) REFERENCES dawn_reference_technique_levels(technique_key, level) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_technique_action_options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        technique_key TEXT NOT NULL,
        level INTEGER NOT NULL,
        option_key TEXT NOT NULL,
        action_key TEXT NOT NULL DEFAULT '',
        label TEXT NOT NULL DEFAULT '',
        prompt TEXT NOT NULL DEFAULT '',
        brief TEXT NOT NULL DEFAULT '',
        resource_costs_json TEXT NOT NULL DEFAULT '[]',
        modifiers_json TEXT NOT NULL DEFAULT '[]',
        counts_as_action_keys_json TEXT NOT NULL DEFAULT '[]',
        counts_as_attribute_keys_json TEXT NOT NULL DEFAULT '[]',
        replaces_action_keys_json TEXT NOT NULL DEFAULT '[]',
        replaces_attribute_keys_json TEXT NOT NULL DEFAULT '[]',
        condition_text TEXT NOT NULL DEFAULT '',
        condition_json TEXT NOT NULL DEFAULT '{}',
        trigger_rows_json TEXT NOT NULL DEFAULT '[]',
        post_resolution_json TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(technique_key, level, option_key),
        FOREIGN KEY (technique_key, level) REFERENCES dawn_reference_technique_levels(technique_key, level) ON DELETE CASCADE
    )
    """,
]
