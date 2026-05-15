# DAWN Character V2 Isolated Package

This folder is a net-new DAWN-facing storage and rules package that does not touch the live `character_v2.py` or `character_v2_storage.py` codepath.

It is shaped around the DAWN handbook sections that affect state and rolls:

- Character creation and default combat stats.
- Ranked features, Skills, Abilities, Bonds, Outlooks, and Boons.
- Structured combat Actions, Combos, Wounds/Stress, and alternative Focus resources.
- Technique-driven roll options like `Knife Juggler: Throw` and `Dual Wielder: Flurry`.

## Design Calls

Advancements should be stored as source rows, not baked directly into every stat column.

Why:

- You can always explain where a value came from.
- Rebuilding totals after house-rule changes stays easy.
- Technique or boon side effects can be layered without rewriting character history.

This package therefore stores:

- Persistent identity and choices in dedicated tables.
- Numeric state in `dawn_character_stats` with `base_value`, `starting_value`, `current_value`, `maximum_value`, and `misc_modifier`.
- Roll math in `dawn_character_modifiers`, so sources of advantage, disadvantage, crit range, range changes, damage riders, and AP or Focus changes stay attributable.
- Per-scene combo and marker state in `dawn_character_roll_state`, `dawn_character_trackers`, and `dawn_character_markers`.

## Database Split

This package now uses two separate SQLite files:

- `character_v2_dawn_characters.db`
  This holds per-character ownership, allocations, current and maximum values, advancements, selected techniques, scene trackers, bonds, and custom modifiers.
- `character_v2_dawn_techniques.db`
  This holds canonical action definitions, every technique pulled from the `Techniques` tab in `CONTROL Master Sheet.xlsx`, per-level text, flag templates with defaults, and optional action-mode rows like `Throw` and `Flurry`.

The goal is:

- Character DB answers "what does this specific character currently have and what state are they in?"
- Technique DB answers "what can this technique do, what flags can it set, and what action options can it expose?"

## House Rules Baked In

The default ruleset in `rules.py` currently assumes:

- Primary / Secondary / Tertiary allocation is `4 / 3 / 2 / 2`.
- Tier starts at `1`.
- Characters start with `10` Character Ranks instead of the handbook's `8`.
- Progression mode is `advancements`.
- `Strain` is the active resilience track, replacing both `Stress` and `Wounds`, with a max of `4`.
- Legacy `Stress` and `Wounds` fields are still retained so you can switch back later.

## File Map

- [rules.py](C:/Control%20Bot/cogs/character_v2_dawn/rules.py)
- [schema.py](C:/Control%20Bot/cogs/character_v2_dawn/schema.py)
- [storage.py](C:/Control%20Bot/cogs/character_v2_dawn/storage.py)
- [technique_schema.py](C:/Control%20Bot/cogs/character_v2_dawn/technique_schema.py)
- [technique_storage.py](C:/Control%20Bot/cogs/character_v2_dawn/technique_storage.py)
- [calculators.py](C:/Control%20Bot/cogs/character_v2_dawn/calculators.py)
- [reference_data.py](C:/Control%20Bot/cogs/character_v2_dawn/reference_data.py)

## Immediate Integration Use

If you want to start wiring commands against this right away, the safest first path is:

1. Create a DAWN-only cog that imports this package instead of `character_v2_storage.py`.
2. Build character creation around `create_character(...)`.
3. Use `get_character_snapshot(...)` to render panel data and action buttons.
4. Add more structured rows in the technique DB for techniques whose text should become flags, buttons, or combo state.

## Example Outcome

With `Knife Juggler` level 2 and `Dual Wielder` level 1 on a character, `get_character_snapshot(...)` already returns skirmish action options shaped for Discord prompts:

- `Throw`
- `Flurry`

Those options include:

- The prompt text to show the player.
- The resource cost to apply.
- The roll modifiers to add.
- The post-resolution annotations you can print under the roll result.

The snapshot also returns technique-side action flags, so you can inspect records like:

- `Skirmish Advantage = 1`
- `Breathe Swift = 0` by default, or a conditional value payload when a technique grants limited Swift uses
