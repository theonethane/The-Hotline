from __future__ import annotations


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS dawn_rulesets (
        ruleset_key TEXT PRIMARY KEY,
        title TEXT NOT NULL DEFAULT '',
        rules_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_characters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ruleset_key TEXT NOT NULL DEFAULT '',
        name TEXT NOT NULL DEFAULT '',
        owner_id INTEGER NOT NULL DEFAULT 0,
        player_name TEXT NOT NULL DEFAULT '',
        pronouns TEXT NOT NULL DEFAULT '',
        tier INTEGER NOT NULL DEFAULT 1,
        legacy_character_id TEXT NOT NULL DEFAULT '',
        codename TEXT NOT NULL DEFAULT '',
        age_text TEXT NOT NULL DEFAULT '',
        classification TEXT NOT NULL DEFAULT '',
        status_text TEXT NOT NULL DEFAULT '',
        influence INTEGER NOT NULL DEFAULT 1,
        group_value TEXT NOT NULL DEFAULT '',
        primary_portrait_url TEXT NOT NULL DEFAULT '',
        chat_portrait_url TEXT NOT NULL DEFAULT '',
        approval_state TEXT NOT NULL DEFAULT 'approved',
        source_name_aliases_json TEXT NOT NULL DEFAULT '[]',
        notes_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(name),
        FOREIGN KEY (ruleset_key) REFERENCES dawn_rulesets(ruleset_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_attributes (
        character_id INTEGER NOT NULL,
        attribute_key TEXT NOT NULL,
        allocation_key TEXT NOT NULL DEFAULT '',
        rank_order INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (character_id, attribute_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_stats (
        character_id INTEGER NOT NULL,
        stat_key TEXT NOT NULL,
        stat_group TEXT NOT NULL DEFAULT 'meta',
        display_name TEXT NOT NULL DEFAULT '',
        base_value INTEGER NOT NULL DEFAULT 0,
        starting_value INTEGER NOT NULL DEFAULT 0,
        current_value INTEGER NOT NULL DEFAULT 0,
        maximum_value INTEGER,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        temporary_modifier INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        formula_text TEXT NOT NULL DEFAULT '',
        source_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (character_id, stat_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_skills (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        skill_key TEXT NOT NULL DEFAULT '',
        attribute_key TEXT NOT NULL DEFAULT '',
        rank INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        temporary_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, skill_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_abilities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        display_name TEXT NOT NULL DEFAULT '',
        rank INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_ability_words (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        word_type TEXT NOT NULL DEFAULT '',
        word_text TEXT NOT NULL DEFAULT '',
        point_cost INTEGER NOT NULL DEFAULT 0,
        is_original INTEGER NOT NULL DEFAULT 0,
        is_default INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_outlooks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        outlook_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        is_primary INTEGER NOT NULL DEFAULT 0,
        slot_index INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, outlook_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_boons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        outlook_key TEXT NOT NULL DEFAULT '',
        boon_name TEXT NOT NULL DEFAULT '',
        is_inherent INTEGER NOT NULL DEFAULT 0,
        rank_bonus INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, outlook_key, boon_name),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_bonds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        target_name TEXT NOT NULL DEFAULT '',
        target_character_id INTEGER,
        rank INTEGER NOT NULL DEFAULT 1,
        tags_json TEXT NOT NULL DEFAULT '[]',
        is_quick INTEGER NOT NULL DEFAULT 0,
        can_generate_influence INTEGER NOT NULL DEFAULT 1,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_techniques (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        technique_key TEXT NOT NULL DEFAULT '',
        technique_name TEXT NOT NULL DEFAULT '',
        archetype TEXT NOT NULL DEFAULT '',
        level INTEGER NOT NULL DEFAULT 1,
        alt_resource_name TEXT NOT NULL DEFAULT '',
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        source_json TEXT NOT NULL DEFAULT '{}',
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, technique_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_advancements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        advancement_index INTEGER NOT NULL DEFAULT 0,
        category TEXT NOT NULL DEFAULT '',
        target_key TEXT NOT NULL DEFAULT '',
        amount INTEGER NOT NULL DEFAULT 0,
        choice_json TEXT NOT NULL DEFAULT '{}',
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_modifiers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        source_type TEXT NOT NULL DEFAULT '',
        source_key TEXT NOT NULL DEFAULT '',
        source_name TEXT NOT NULL DEFAULT '',
        action_key TEXT NOT NULL DEFAULT '',
        roll_attribute TEXT NOT NULL DEFAULT '',
        toggle_key TEXT NOT NULL DEFAULT '',
        stat_key TEXT NOT NULL DEFAULT '',
        modifier_mode TEXT NOT NULL DEFAULT 'flat',
        value INTEGER,
        formula_text TEXT NOT NULL DEFAULT '',
        condition_json TEXT NOT NULL DEFAULT '{}',
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_roll_state (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        scene_key TEXT NOT NULL DEFAULT '',
        state_key TEXT NOT NULL DEFAULT '',
        state_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, scene_key, state_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_trackers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        tracker_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        scope TEXT NOT NULL DEFAULT 'scene',
        current_value INTEGER NOT NULL DEFAULT 0,
        maximum_value INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        source_name TEXT NOT NULL DEFAULT '',
        resets_on TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, tracker_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_markers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        marker_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        board_space TEXT NOT NULL DEFAULT '',
        scene_key TEXT NOT NULL DEFAULT '',
        source_name TEXT NOT NULL DEFAULT '',
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_statuses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_id INTEGER NOT NULL,
        status_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        status_group TEXT NOT NULL DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 0,
        misc_modifier INTEGER NOT NULL DEFAULT 0,
        source_name TEXT NOT NULL DEFAULT '',
        rules_text TEXT NOT NULL DEFAULT '',
        apply_text TEXT NOT NULL DEFAULT '',
        remove_text TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_id, status_key),
        FOREIGN KEY (character_id) REFERENCES dawn_characters(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_character_external_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        character_name TEXT NOT NULL DEFAULT '',
        snapshot_key TEXT NOT NULL DEFAULT '',
        source_sheet_url TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT '',
        UNIQUE(character_name, snapshot_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_skills (
        skill_key TEXT PRIMARY KEY,
        attribute_key TEXT NOT NULL DEFAULT '',
        display_name TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_outlooks (
        outlook_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dawn_reference_status_effects (
        status_key TEXT PRIMARY KEY,
        display_name TEXT NOT NULL DEFAULT '',
        status_group TEXT NOT NULL DEFAULT '',
        rules_text TEXT NOT NULL DEFAULT '',
        apply_text TEXT NOT NULL DEFAULT '',
        remove_text TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """,
]
