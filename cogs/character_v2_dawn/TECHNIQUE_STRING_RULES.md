# Technique String Rule Universe

This file defines the compact tag vocabulary for a fully string-driven technique engine.

It is based on the current local DAWN technique set:

- `111` technique definitions
- alternate resources
- clocks/trackers
- granted actions
- stances
- transforms
- board objects such as barriers, pillars, flames, talismans, brands, traps, fog, and polygons

The goal is not to make one string say everything. The goal is to make one rule row say one precise mechanical thing.

## Core Fields

Each technique rule row should use these fields:

- `trigger`
- `conditions`
- `target`
- `frequency`
- `scope`
- `cost`
- `effect`
- `duration`
- `placement`

Blank fields are valid when they do not apply.

## Abstract Focus Rule

For compact technique rows, `focus` should be treated as an abstract cost/gain channel.

That means:

- use `focus` in `cost`
- use `resource:self:focus:+X` and `resource:self:focus:-X` in `effect`
- do not write concrete alt-focus costs like `weapons:1` or `tenacity:1` in ordinary technique rows

Concrete names like `Weapons`, `Tenacity`, `Compassion`, or `Heat` belong to:

- the character's active resource system
- alt-resource mapping rows
- final display text after resolution

So a rule row should describe the mechanic as `focus`, and the engine should resolve that into the currently active concrete resource for that character.

## Tag Universe

### `trigger`

One event per row.

Action events:

- `on:breathe`
- `on:block`
- `on:cast`
- `on:charge`
- `on:clash`
- `on:dodge`
- `on:duel`
- `on:finisher`
- `on:hide`
- `on:improvise`
- `on:interact`
- `on:investigate`
- `on:jab`
- `on:jump`
- `on:prep`
- `on:punish`
- `on:shove`
- `on:skirmish`
- `on:stride`

Special events:

- `on:take_strain`
- `on:receive_effect`
- `on:gain_effect`
- `on:increase_tension`
- `on:turn_start`
- `on:turn_end`
- `on:scene_start`
- `on:scene_end`
- `on:action`

Combo event:

- `combo:stride->jab`

Repeated-action combo event:

- `repeat:investigate:3`
- `repeat:cast:2`

Use `combo:` for ordered multi-action chains like `Charge -> Finisher`.
Use `repeat:` for threshold combos like `Investigate x3`.

### `conditions`

Multiple values are separated by `;`.

Action and identity:

- `action=skirmish`
- `counts_as=skirmish`
- `previous_action=stride`
- `owned_technique=skirmisher`
- `is_swift=true`

Combat state:

- `in_combat=true`
- `first_of_turn=true`
- `used_this_turn=false`

Target structure:

- `target_count=1`
- `target_count=2`
- `target_is=enemy`
- `target_is=ally`
- `target_has=blighted`
- `target_has=launched`
- `target_lacks=reinforced`

Self state:

- `self_has=reinforced`
- `self_has=silence`
- `self_lacks=dazed`
- `stance_active=flight`
- `is_transformed=true`
- `equipped_armament=chain`

Resource and tracker thresholds:

- `focus_spent_at_least=2`
- `resource_at_least=focus:1`
- `resource_at_most=focus:2`
- `tracker_at_least=icicle:1`
- `tracker_full=balance`
- `has_clock=silence`
- `tension_at_least=2`

Position and range:

- `distance_exact=4`
- `distance_at_least=2`
- `distance_at_most=1`
- `distance_from_actor_exact=4`
- `distance_from_actor_at_least=3`
- `distance_from_actor_at_most=1`
- `distance_from_origin_exact=2`
- `distance_from_origin_at_least=2`
- `distance_from_origin_at_most=1`
- `range_at_least=4`
- `range_at_most=4`
- `moved_at_least=3`
- `on_board_edge=true`
- `zone_contains=fog`

Per-target qualifiers:

- `per_target=true`
- `target_is=enemy`
- `target_is=ally`
- `target_is=self`
- `target_line_index=2`
- `target_was_directly_selected=true`

Effect filtering:

- `effect=silence`
- `effect=blighted`
- `effect=focus`
- `effect=attacked`

### `target`

This is the target shape of the rule itself, not necessarily the full action target profile.

Simple targets:

- `none`
- `self`
- `one`
- `two`
- `ally`
- `enemy`
- `all_allies`
- `all_enemies`

Adjacency targets:

- `adjacent_ally`
- `adjacent_enemy`
- `adjacent_allies`
- `adjacent_enemies`

Board / object targets:

- `empty_space`
- `obstacle`
- `board_edge`
- `barrier`
- `pillar`
- `trap`
- `spirit_flame`
- `talisman`
- `brand_host`
- `seal_host`
- `polygon`

Shapes:

- `line:3`
- `line:inf`
- `zone:2x2`
- `zone:4x4`
- `zone:2x2@self`
- `zone:2x2@target`

Per-target selectors:

- `affected_target`
- `primary_target`
- `selected_target`

### `frequency`

- `always`
- `1/turn`
- `2/turn`
- `first/turn`
- `1/scene`

### `scope`

This decides when the rule is evaluated.

- `action`
- `self`
- `per_target`
- `followup`
- `scene`

Use:

- `action` for one-time action-wide changes like range, targeting, AP, or counts-as
- `self` for effects that only mutate the acting character
- `per_target` for effects that must be checked separately for each affected target
- `followup` for triggered resolution layers after the main action lands
- `scene` for broad state creation/reset rows

For `per_target` rules, the target context should carry:

- `target_relation` such as `enemy`, `ally`, or `self`
- `distance_from_actor`
- `distance_from_origin`
- `target_line_index`
- `target_was_directly_selected`

### `cost`

Multiple values are separated by `;`.

Core costs:

- `ap:1`
- `focus:2`
- `focus:all`
- `health:2`
- `health:tier`
- `strain:1`
- `influence:1`

Technique-specific non-focus resource costs:

- `bullet:1`
- `material:1`
- `innovation:1`
- `insight:1`
- `vigilance:1`
- `void:1`
- `verse:1`
- `prep:1`
- `heat:1`
- `corruption:1`
- `balance:1`
- `static:1`
- `transformed_weapon_technique:1`
- `transformed_bonus_technique:1`
- `flux:1`
- `pride:1`
- `cunning_plan:1`
- `cards:1`

Tracker and clock costs:

- `tracker:innovation:1`
- `tracker:icicle:2`
- `clock:silence:4`

### `effect`

Multiple values are separated by `;`.

#### Resource effects

- `resource:self:focus:+2`
- `resource:self:focus:-2`
- `resource:self:health:+2`
- `resource:self:health:-2`

When a character's active focus resource is replaced, these `focus` effects should resolve into that concrete resource at runtime.

Use `focus:all` when a rule spends the character's entire current Focus-like resource instead of a chosen amount.

#### Damage and healing

- `damage:target:tier/2`
- `damage:self:2`
- `damage:line:spirit`
- `damage:zone:mind`

#### Modifier effects

- `ap_cost:-1`
- `range:+2`
- `range:set:4`
- `advantage:+2`
- `disadvantage:+1`
- `hits:+1`
- `flat_damage:+2`
- `target_limit:set:1`
- `attribute:use:speed`
- `counts_as:skirmish`

#### Alt-resource effects

- `alt_resource:focus->weapons`
- `alt_resource:focus->tenacity`
- `alt_resource:focus->compassion`
- `alt_resource:focus->heat`

Use alt-resource effects to rewrite a default focus-based interaction into a concrete active resource system.
Those concrete resources should not appear as ordinary technique costs when the intent is simply "spend focus using the current focus replacement."
Transform-scoped resource systems can still be named directly when the rule is explicitly entering or using that transformed mode.

#### Status effects

- `status:self:strengthened`
- `status:self:reinforced`
- `status:target:blighted`
- `status:target:launched`
- `status:target:dazed`
- `status:target:imposed`

#### Follow-up and action identity

- `followup:flurry`
- `followup:frenzied_barrage`
- `grant_action:jab`
- `grant_action:prep`
- `replace_action:charge`

#### Movement and position

- `move:self:3`
- `move:target:2`
- `teleport:self:tier`
- `teleport:target:4`

#### Stance / transform / form

- `stance:enter:flight`
- `stance:exit:flight`
- `transform:enter:warring`
- `transform:exit:warring`

#### Clocks

- `clock:add:silence:4`
- `clock:fill:silence:+1`
- `clock:fill:icicle:+2`
- `clock:empty:silence`
- `clock:set:solar:0`
- `clock:remove:silence`

#### Board objects

- `object:add:barrier:line`
- `object:add:pillar:1`
- `object:add:spirit_flame:blanketing`
- `object:add:talisman:red`
- `object:add:trap:small`
- `object:add:fog:1`
- `object:remove:barrier`

### `duration`

- `instant`
- `this_action`
- `this_turn`
- `next_turn`
- `scene`
- `until_hit`
- `until_moved`

### `placement`

- `hidden`
- `setup:auto`
- `setup:option`
- `setup:dropdown`
- `result:auto`
- `result:bullet`
- `result:followup`

## Why Multiple Rows Matter

Use multiple rows for multi-part techniques.

Example for clocks:

1. create the clock
2. fill the clock
3. empty/spend the clock

Do not collapse that into one row.

The same applies to:

- granted actions
- stance entry vs stance bonus vs stance exit
- transform entry vs transformed bonuses
- setup option availability vs actual result effect

## Example Rows

### Knife Juggler: Throw

```text
trigger   = on:skirmish
conditions=
target    = one
frequency = always
scope     = action
cost      = focus:1
effect    = ap_cost:-1;range:set:4;target_limit:set:1
duration  = this_action
placement = setup:option
```

### Dual Wielder: Flurry

```text
trigger   = on:skirmish
conditions= target_count=1
target    = one
frequency = always
scope     = action
cost      =
effect    = target_limit:set:1;followup:flurry
duration  = this_action
placement = setup:option
```

### Creator: mandatory full Material spend

```text
trigger   = on:cast
conditions= resource_at_least=focus:1
target    = self
frequency = always
scope     = self
cost      = focus:all
effect    =
duration  = this_action
placement = hidden
```

Then branch the rider by current resource bucket:

```text
trigger   = on:cast
conditions= resource_at_least=focus:1;resource_at_most=focus:2
target    = line:3
frequency = always
scope     = action
cost      =
effect    = followup:crossing_nails
duration  = this_action
placement = setup:dropdown
```

### Silence Clock

Create:

```text
trigger   = on:scene_start
conditions= self_has=silence
target    = self
frequency = 1/scene
scope     = scene
cost      =
effect    = clock:add:silence:4
duration  = scene
placement = result:bullet
```

Fill:

```text
trigger   = on:cast
conditions= self_has=silence
target    = self
frequency = always
scope     = self
cost      =
effect    = clock:fill:silence:+1
duration  = instant
placement = result:bullet
```

Spend:

```text
trigger   = on:block
conditions= self_has=reinforced
target    = target
frequency = always
scope     = followup
cost      = clock:silence:4
effect    = clock:empty:silence;status:target:imposed
duration  = instant
placement = result:followup
```

### Range-Dependent Per-Target Rule

Use `scope=per_target` when the same action can affect multiple targets differently.

Example for a `Lancer`-style bonus that only applies to targets hit at long range:

```text
trigger   = on:finisher
conditions= distance_from_actor_at_least=3
target    = affected_target
frequency = always
scope     = per_target
cost      =
effect    = damage:target:+2
duration  = this_action
placement = result:bullet
```

That means:

- resolve the action's final geometry first
- build target context for each affected target
- check this row separately for each target
- only apply the bonus to targets whose actor distance is `3+`

Useful per-target context keys the resolver should provide:

- `distance_from_actor`
- `distance_from_origin`
- `is_primary_target`
- `target_line_index`
- `target_relation`

Example for a hostile-only zone effect:

```text
trigger   = on:finisher
conditions= target_is=enemy
target    = affected_target
frequency = always
scope     = per_target
cost      =
effect    = status:target:weakened
duration  = instant
placement = result:bullet
```
- `target_was_directly_selected`

## Prototype

The parser/validator prototype is in [technique_string_rules.py](/C:/Control%20Bot/cogs/character_v2_dawn/technique_string_rules.py).

It currently:

- parses rows into normalized objects
- validates canonical keys
- supports clock syntax
- supports setup/result placement tags
- supports the current compact examples
