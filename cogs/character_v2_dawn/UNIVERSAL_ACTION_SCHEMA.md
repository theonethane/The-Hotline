# Universal Action Schema

This package now has a normalized action/effect model intended to replace hardcoded base-action templates and ad hoc technique exceptions.

## Core tables

- `dawn_action_definitions`
  - One row per base action.
  - Stores action identity, timing, category, tags, and links to child profiles.

- `dawn_action_framework_defs`
  - One row per base action describing the universal engine contract for that action.
  - Stores:
    - action family
    - base trigger key
    - setup phases
    - resolution phases
    - technique hook surfaces
    - required state inputs
    - result channels
    - booleans for counts-as, alt-resource, granted-variant, follow-up, board-targeting, and combo support
  - This is the base "how techniques may interact with this action" truth layer.

- `dawn_command_surface_defs`
  - One row per manual command or follow-up surface that should exist even when the underlying gameplay cannot be fully auto-procced from board state alone.
  - Examples:
    - `Prepare` as a technique-granted command action
    - `Place Wave Seal` as a board-object follow-up after an empty-space Cast
    - `Release Wave Seal` as a manual trigger choice
    - `Flash Strike` as a movement-path trigger resolution surface
  - Stores:
    - source action
    - source techniques
    - trigger keys
    - linked followup keys
    - required conditions
    - state inputs
    - targeting mode
    - resolution mode
    - placement hint
    - result channels

- `dawn_generic_followup_op_defs`
  - One row per reusable follow-up token that should resolve through generic engine behavior instead of a manual command surface.
  - Examples:
    - `crit_on_5_or_6`
    - `half_damage`
    - `remove_reinforced`
    - `ignore_finisher_targeting_for_snared`
  - Stores:
    - linked followup keys
    - source action, if action-specific
    - source techniques
    - trigger keys
    - applies-to action scope
    - state inputs
    - result channels
    - generic operation type

- `dawn_action_cost_profiles`
  - AP cost, resource cost kind, formula, alt-resource policy, preview style.

- `dawn_action_target_profiles`
  - Target side/type, min/max targets, range, adjacency, LOS, AOE shape, combat restrictions.

- `dawn_action_roll_profiles`
  - Whether the action rolls, which attributes are legal, how hits/results are interpreted.

- `dawn_action_result_profiles`
  - Base result operations and which result blocks the UI should show.

- `dawn_action_ui_profiles`
  - Which selectors/previews a setup or result view should expose.

- `dawn_action_prompt_defs`
  - Generic prompt definitions such as attribute choice, target selector, and optional effect selector.

- `dawn_action_condition_defs`
  - Canonical named-condition metadata for unique action gates and stateful hooks such as Silence, Imposed, transforms, stances, and scene-specific permissions.

- `dawn_effect_conflict_groups`
  - Shared conflict resolution groups for targeting rewrites, attribute rewrites, alt resources, and similar mutually exclusive systems.

- `dawn_granted_action_defs`
  - Technique-granted action sources such as Jab, Prepare, and future special actions like Impose.
  - Carries counts-as, replaces, blocked-stat, payload, and condition metadata.

- `dawn_technique_effects`
  - One row per technique effect record.
  - Intended runtime shape:
    - phase
    - selection mode
    - applies-to actions
    - applies-to detail json
    - condition json
    - prompt/conflict group
    - priority/stack/visibility

- `dawn_technique_effect_ops`
  - One row per typed operation belonging to a technique effect.
  - Examples:
    - `modify.cost.resource`
    - `modify.target.max_targets`
    - `modify.roll.advantage`
    - `deal_bonus_damage`
    - `gain_resource`
    - `apply_status`
    - `set_state`
    - `add_result_note`

## Engine flow

1. Load the base action definition from `dawn_action_definitions`.
2. Load the action framework contract from `dawn_action_framework_defs`.
3. Load the actor state snapshot:
   - stats
   - statuses
   - trackers
   - alt resources
   - named conditions
   - persistent technique state
   - recent action history
4. Resolve base action identity and current resource substitution.
5. Load candidate granted actions, command surfaces, generic follow-up ops, and technique effects for owned techniques.
6. Filter technique effects, granted actions, command surfaces, and generic follow-up ops by:
   - action identity
   - action framework hook surfaces
   - applies-to detail
   - current actor/target state
   - named conditions
   - turn/scene history
   - clock/resource requirements
7. Partition effects into:
   - automatic
   - granted
   - command-surface
   - generic-followup-op
   - optional
   - triggered
   - stateful
8. Resolve conflict groups before setup UI is finalized.
9. Build a universal setup draft:
   - cost line
   - clinical description
   - summary bullets
   - prompt/selector metadata
   - resource preview metadata
   - manual command surface metadata
10. Revalidate selections on confirm.
11. Execute result operations in fixed order:
    - identity
    - cost
    - attribute
    - targeting
    - roll modifiers
    - base result
    - bonus payload
    - state/resource/status writes
    - triggers/follow-ups
    - generic follow-up ops
12. Build a universal result draft from the resolved operation log.

## Migration note

`action_engine.py` now reads base action truth from the normalized action tables. Technique effect resolution is still bridged through the existing matrix-compatible layer until technique rows are migrated into `dawn_technique_effects` plus `dawn_technique_effect_ops`.
