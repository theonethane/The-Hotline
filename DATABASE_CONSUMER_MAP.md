# Database Consumer Map

This file maps the **live Hotline/DAWN bot + website** consumers that still matter during the database rebuild.

It is intentionally scoped to:

- the website
- the live Discord command stack
- the active character/reference/config storage paths

It explicitly ignores retired bot families and unrelated legacy code.

## Current Shared Stores

### `C:\Control Bot\databases\post_storage.db`

Primary legacy runtime store.

Important tables:

- `character_records`
- `character_private_profiles`
- `bond_records`
- `character_v2_profiles`
- `character_v2_panels`
- `mission_submissions`
- `mission_review_state`
- `keepalive_entries`
- `pending_thread_claims`

Important problem:

- `character_records` still stores `tier` and `influence`, even though those values are duplicated elsewhere and are a common source of drift.

### `C:\Control Bot\databases\altimit_site_storage.db`

Website cache/state store.

Important table:

- `site_profiles`

Important problem:

- `site_profiles.payload_json` still contains snapshot-like character truth in practice, especially for website rendering and previews.

### `C:\Control Bot\databases\config_storage.db`

Shared configuration store.

Important tables:

- `class_configurations`
- `config_documents`
- `server_settings`

Important note:

- this is already the correct canonical store for class and server configuration
- `tier` is present on `class_configurations`, but runtime logic now derives tier from `advancement_count`

### `C:\Control Bot\databases\character_v2_dawn_characters.db`

Best current candidate for canonical live character state.

Important tables:

- `dawn_characters`
- `dawn_character_advancements`
- `dawn_character_attributes`
- `dawn_character_boons`
- `dawn_character_outlooks`
- `dawn_character_skills`
- `dawn_character_techniques`
- `dawn_character_trackers`
- `dawn_character_statuses`

Important note:

- `dawn_characters` already has `tier`, `influence`, `group_value`, `portraits`, approval state, and a `legacy_character_id`
- this is the strongest foundation for the rebuild

## Existing Canonical Access Seam

### `C:\Control Bot\character_repository.py`

This file already looks like the intended bridge toward a unified character source.

Important public functions:

- `init_character_repository()`
- `backfill_character_cores()`
- `list_character_cores()`
- `list_owned_character_cores()`
- `get_character_core_by_legacy_id()`
- `get_character_core_by_name()`
- `get_character_core()`
- `sync_character_core_from_legacy()`
- `set_character_influence()`
- `adjust_character_influence()`
- `spend_character_influence()`

What it does now:

- reads `character_records`
- reads `site_profiles`
- writes/normalizes into `dawn_characters`

Why it matters:

- this is the best candidate to become the one shared character read/write seam for both the site and Discord commands

Current problem:

- most live consumers still do **not** read from this layer

## Live Consumer Map

## Website Character View

### File

`C:\Control Bot\cogs\altimit_site.py`

### Current reads

- selected dossier path still calls `get_character_record(...)`
  - examples:
    - line `40351`
    - line `40457`
    - line `44089`
- selected dossier path also loads `site_profiles`
  - examples:
    - line `36436`
    - line `39248`
    - line `40047`
    - line `42232`
- render still falls back to legacy record fields directly
  - `record.get("Influence"... )`
    - lines `37394`, `39694`, `40393`, `51355`
  - `record.get("Tier"... )`
    - lines `42262`, `42331`

### Current effective source of truth

Mixed:

- `character_records`
- `site_profiles.payload_json`
- class config fallbacks

### Risk

- website can render stale values even when DAWN core state is newer
- `tier`, `influence`, and preview metadata can drift independently

### Target

- selected dossier should read one `character_core`
- `site_profiles` should become cache/UI state only

## Directory Cards

### File

`C:\Control Bot\cogs\altimit_site.py`

### Current reads

- cards are built from `list_character_records()`
  - examples:
    - line `40898`
    - line `42472`
    - line `47083`
- lightweight preview payload is cached under `directory_preview`
  - examples:
    - line `40042`
    - lines `40114`, `40116`, `40197`
    - lines `42325`, `42326`, `42350`
    - line `43050`

### Current effective source of truth

Mixed:

- `character_records`
- `site_profiles.directory_preview`

### Risk

- directory speed path depends on preview cache that may not match canonical character state
- archetype/tier/influence display can drift from commands and dossier view

### Target

- cards should be generated from canonical core rows
- preview cache should be derived-only and disposable

## `/character`

### File

`C:\Control Bot\cogs\character.py`

### Current reads

- `list_character_records_local()`
  - line `135`
- `get_character_record_local(name)`
  - line `281`
- embed render still reads record fields directly
  - `record.get("Tier"... )`
    - line `570`
  - `record.get("Influence"... )`
    - line `1358`

### Important note

- this file now derives tier from group/class config in several creation/update paths
- but the command still fundamentally depends on the legacy record model

### Current effective source of truth

- `character_records`
- `config_storage` for class-derived tier logic

### Risk

- `/character` can stay out of sync with the website if site data moves forward first

### Target

- `/character` should read `character_repository.get_character_core(...)`
- `character_records` should become index/cache only

## Influence

### File

`C:\Control Bot\cogs\influence.py`

### Current reads

- `list_character_records()`
  - lines `806`, `871`, `970`, `1119`, `1132`, `1235`, `1261`, `1297`
- `get_character_record(...)`
  - lines `1022`, `1143`
- direct `record.get("Influence"... )`
  - line `74`

### Current writes

- `upsert_character_record(live_record)`
  - line `1021`

### Existing newer seam

- file already imports `character_repository`
  - line `17`

### Risk

- influence changes still mutate the legacy record store first
- website or DAWN core can drift if rebuild logic favors `dawn_characters.influence`

### Target

- influence write path should go through:
  - `set_character_influence()`
  - `adjust_character_influence()`
  - `spend_character_influence()`
- readers should come from `character_core`

## Advancements

### Website advancements

File:

- `C:\Control Bot\cogs\altimit_site.py`

Current reality:

- the advancement UI is rendered from the website-side dossier/editor snapshot path, not from `dawn_character_advancements`
- the shell is heavy on state embedded in HTML and `site_profiles`

Evidence:

- `data-advancement-shell` rendering around line `48462`
- advancement markup assembled from dossier/editor state around lines `48271` through `48484`

Risk:

- advancement selections can persist in website-owned state while Discord/structured systems read something else

### Discord V2 inline advancements

File:

- `C:\Control Bot\cogs\character_v2.py`

Current reads:

- `get_character_record(character_name)`
  - line `1161`
- inline section still uses legacy record tier/influence text
  - line `1859`
  - line `241`
  - line `245`

Current reality:

- V2 advancement display is still sheet/legacy-shaped

### Target

- canonical advancement state should live in DAWN tables
- website advancement shell should hydrate from DAWN-backed character core/editor state
- V2 inline advancement views should stop deriving display from `character_records`

## Recommendation: Canonical Repoint Order

### 1. Character core reads

Repoint these first:

- `cogs/character.py`
- `cogs/influence.py`
- selected dossier reads in `cogs/altimit_site.py`
- directory card list reads in `cogs/altimit_site.py`

Target seam:

- `character_repository.py`

### 2. Influence writes

Repoint:

- `cogs/influence.py`

Target seam:

- `set_character_influence()`
- `adjust_character_influence()`
- `spend_character_influence()`

### 3. Directory preview demotion

Keep:

- `site_profiles.directory_preview`

But only as:

- cached render payload
- never as source of truth

### 4. Website dossier/state cleanup

Demote `site_profiles.payload_json` to:

- render cache
- owner UI/editor state
- build-view cache

Not:

- canonical tier
- canonical influence
- canonical advancement truth

### 5. Advancement migration

Move canonical progression state into:

- `dawn_character_advancements`
- related DAWN character tables

Then repoint:

- website advancement shell
- `character_v2` inline advancement view

## Immediate High-Value Mismatch Checks

These should exist during the rebuild:

- website dossier tier == character core tier
- `/character` tier == character core tier
- website influence == `/influence` and core influence
- directory preview tier/influence == core tier/influence
- advancement used/available counts == DAWN progression state

## Bottom Line

Right now the main duplication we still need to remove is:

- `post_storage.character_records`
- `altimit_site_storage.site_profiles.payload_json`
- `character_v2_dawn_characters.dawn_characters`

The recommended end state is:

- `dawn_characters` and related DAWN tables are canonical
- `character_repository.py` is the only shared character access seam
- `character_records` becomes a lightweight index/compatibility layer
- `site_profiles` becomes cache/UI state only
