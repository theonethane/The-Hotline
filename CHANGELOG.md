# CHANGELOG

This document tracks operational changes, recovery actions, and notable code/config updates for `C:\Control Bot`.

## How To Use This Log

- Add a new entry for any meaningful code change, config change, service change, recovery action, or hotfix.
- Prefer exact timestamps in Eastern Time when known.
- Include enough detail to answer: what changed, why it changed, what was touched, and how it was verified.
- Keep entries newest first.

## Entry Template

### YYYY-MM-DD HH:MM ET - Short Title
- Type: `code change` | `config change` | `service recovery` | `incident` | `maintenance`
- Summary: One-sentence description of what changed.
- Why: What problem, risk, or request led to the change.
- Touched:
  - `path/or/service`
- Verification:

## 2026-05-14 14:02 ET - Added shared database consumer map for live Hotline/DAWN stack

- Type: `maintenance`
- Summary: Added a repo-level consumer map that traces which live site and Discord paths still read legacy character/config state versus the newer DAWN/core stores.
- Why: The database rebuild needs a concrete repoint plan so we can stop guessing which runtime paths still depend on `character_records`, `site_profiles`, and other duplicate sources of truth.
- Touched:
  - `C:\Control Bot\DATABASE_CONSUMER_MAP.md`
- Verification:
  - inspected live consumer paths in `cogs/character.py`, `cogs/altimit_site.py`, `cogs/influence.py`, `cogs/character_v2.py`, `character_storage.py`, `config_storage.py`, and `character_repository.py`
  - inspected current table layouts in `post_storage.db`, `altimit_site_storage.db`, `config_storage.db`, and `character_v2_dawn_characters.db`

## 2026-05-14 13:35 ET - Added character-view shell regression gate after journal escape outage

- Type: `code change`
- Summary: Added a dedicated character-view shell syntax/binding check and tightened the UI regression suite so tab switches and owner-control popouts are explicitly verified before future character-view changes ship.
- Why: A malformed journal BBCode escape sequence corrupted the generated `altimit-shell.js`, which silently killed owner controls, tab switching, and Strain interactions on character sheets. This failure mode has recurred too often to leave unchecked.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
  - `C:\Control Bot\scripts\character_view_shell_check.py`
  - `C:\Control Bot\scripts\site_ui_regression_test.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - `C:\Python\python.exe C:\Control Bot\scripts\character_view_shell_check.py`
  - `C:\Python\python.exe C:\Control Bot\scripts\site_ui_regression_test.py`
  - restarted the preview site and confirmed `http://127.0.0.1:8788/` returned `200`

## 2026-05-13 16:20 ET - Added owner reminder for unspent advancements

- Type: `code change`
- Summary: Added an owner-only advancement reminder popup that appears on page open when a character still has unused normal advancements and/or bonus advancements to spend.
- Why: Character owners needed a clear prompt when they open a sheet with unspent progression resources remaining.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - restarted `AltimitSite`
  - verified local `http://127.0.0.1:8788/healthz`
  - verified public `https://dawn.blurple-waffle.space/healthz`
- Follow-up:
  - restyled the reminder into a board-flavored alert with a flashing `[!]` marker and stronger emphasis on the unspent counts

## 2026-05-13 16:36 ET - Added staggered character-sheet tab transitions

- Type: `code change`
- Summary: Added a panel-only tab transition for character sheets so the old tab rises and fades out, then the new tab’s main containers settle in with a short staggered drop-and-bob motion.
- Why: Character-sheet tab switches needed to feel intentional and kinetic without making the whole page look like it was reloading.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - restarted `AltimitSite`
  - verified local `http://127.0.0.1:8788/healthz`
  - verified public `https://dawn.blurple-waffle.space/healthz`
- Follow-up:
  - slowed the tab handoff, increased the vertical travel, and softened the stagger cap so the motion reads as a clearer lift-out and settle-in instead of a twitch

## 2026-05-13 16:09 ET - Switched onboarding age field to plain text input

- changed the Step 1 `Age` intake field from a numeric input to a plain text input so browser up/down steppers no longer appear

## 2026-05-13 16:02 ET - Simplified onboarding build header and removed duplicate helper copy

- moved `Previous Page` and `Next Page` into the top build header so they sit to the left of `Save Draft`
- removed the separate `Application Controls` panel from the bottom of the onboarding build flow
- removed the extra Operator Details helper copy for the page intro, legal-name note, and the profile-image crop sentence

## 2026-05-13 15:45 ET - Unified Personal Details editing and deferred technique-advancement commits

- moved editable Personal Details inputs and the character image update flow behind a single section-level pencil modal, and removed direct on-sheet text editing from that section
- removed advancement choice confirm popups, dropped the duplicate tier callout from the advancement tier modal, and stopped auto-spending technique-level advancements permanently until the technique editor actually submits
- changed technique-level cap handling so overspend is checked on submit instead of during each row change, and advancement-triggered technique edits now revert their pending advancement spend if the technique editor is cancelled

## 2026-05-13 15:20 ET - Replaced mojibake arrows in live change messages

- normalized live dossier/editor change strings from mixed Unicode and mojibake arrow characters to plain ASCII `->`
- removed the broken `â†’` output path so future change summaries render consistently across browsers and log views

## 2026-05-13 11:56 ET - Stopped legacy Ability Details placeholder from resurfacing

- added a site-level normalization guard so the old `Additional details about your ability go here...` placeholder is no longer treated as real Ability Details during save, load, snapshot rebuild, or render
- cleaned existing saved site profiles that still had that legacy placeholder stored in `character_editor` and `snapshot`, so refreshes no longer repopulate Ability Details with the stale prompt

## 2026-05-13 12:06 ET - Matched Personal Details program and quote fills to standard field styling

- removed the darker Personal Details value-box fill override so `PROGRAM` and `QUOTE` use the same default container background as the other Personal Details fields

## 2026-05-13 12:12 ET - Replaced shared topbar badge image

- swapped the shared topbar `brand-mark` image across the site to `https://i.imgur.com/TYcVN3N.png`
- updated the topbar badge image sizing to fill the existing header badge container without the old forced invert filter

## 2026-05-13 13:31 ET - Consolidated duplicate advancement rows into stacked tier slots

- combined the duplicate `+1 to an Attribute`, `+1 Character Rank`, and `+1 Technique Level or +1 to Highest Attribute (costs 2)` advancement rows into single shared rows with stacked tier-slot controls
- preserved the existing highest-attribute/technique disabling logic by keeping each stacked pip on its own slot key and source row under the shared row shell
- added attribute-color shell styling so selected attribute-boost advancements tint their diamond containers to the matching Body/Talent/Spirit/Mind theme

## 2026-05-13 14:04 ET - Rewired advancement choice overlays and bonus-button availability

- restored advancement-shell-local outlook/boon and highest-attribute helpers so `+1 Attribute`, `+1 Boon or +1 Outlook`, and `+1 Technique Level or +1 to Highest Attribute (costs 2)` markers can open their choice flows again without depending on out-of-scope sheet helpers
- added per-select attribute option payloads back onto advancement and bonus dropdown sources so the attribute-choice overlay can populate and stay deduplicated after sync passes
- changed bonus advancement availability to spend against the total earned bonus pool instead of only whichever rows were individually flagged `earned`, so all unchosen bonus options stay interactable while free bonus advancements remain
- added hover glow treatment to interactable advancement diamonds and auto-opened the Techniques editor after selecting technique-level advancement rewards

## 2026-05-13 14:12 ET - Flattened grouped advancement slot presentation

- removed the leftover visible main-grid `...` choice displays so the advancement summary column is the only visible summary surface for those rows
- flattened grouped advancement rows by stripping the extra inner slot shell styling and leaving only simple stacked buttons with dividers inside the shared tier cell
- moved attribute-color emphasis onto the advancement diamond buttons themselves so grouped rows no longer look like nested containers while still keeping Body/Talent/Spirit/Mind visual cues

## 2026-05-13 14:24 ET - Fixed dossier shell script parse failure after advancement overlay changes

- replaced the broken advancement boon-description newline formatter with a string-safe version so the main sheet script emits valid JavaScript again
- restored page-shell initialization for owner-only controls, character tab switching, and onboarding step switching, which had all been failing because the shared client script stopped parsing

## 2026-05-13 14:31 ET - Hid onboarding Previous button on the first build step

- changed the onboarding build footer so Step 1 no longer shows a `Previous Page` button
- applied the same rule in the live build-page sync logic so returning to the first step hides the button there too instead of only disabling it

  - Command, URL, or behavior checked after the change.
- Notes:
  - Any follow-up work, caveats, or remaining risk.

## Entries

### 2026-05-12 21:55 ET - Moved Program into Personal Details and added a double-width quote field
- Type: `code change`
- Summary: Moved `Program Class` out of the dossier meta strip and into the Personal Details grid as a non-editable `PROGRAM` field, then added a new double-width italic quote field that can wrap and grow vertically.
- Why: Personal Details needed to carry the program classification in the same visual language as the other personal fields, and the sheet needed a dedicated expandable quote area instead of forcing everything into fixed-height single-line boxes.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - rendered desktop and mobile owner-sheet Personal Details checks
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:48 ET - Simplified the Techniques summary header copy
- Type: `code change`
- Summary: Removed the standalone `Levels` label from the Techniques header and renamed the summary pill text to `Levels Learned`.
- Why: The extra `Levels` text was redundant once the pill itself carried the full `X Levels Learned` meaning.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - rendered Techniques header HTML check
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:47 ET - Synced the section pencils to the bond edit pencil across breakpoints
- Type: `code change`
- Summary: Kept the large sheet section pencils at the same compact size as the bond edit pencil and removed the mobile rule that was still widening the bond action buttons.
- Why: The intended reference was the pencil button inside each bond container, and an older narrow-layout override was making that control larger than expected.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:45 ET - Matched the large sheet pencils back to the bond button size
- Type: `code change`
- Summary: Reduced the oversized edit pencils in `Attributes`, `Unstructured`, and `Structured` so they now use the same `24px` button box and `14px` glyph size as the bond action pencil.
- Why: The previous scoped override made those three section pencils far too large compared with the rest of the sheet controls.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - rendered owner-sheet computed-style check comparing a section pencil to the bond manage pencil
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:43 ET - Shifted the Ability word containers onto the purple theme
- Type: `code change`
- Summary: Recolored the Ability keyword row containers to use the same purple treatment as the rest of the Ability section.
- Why: The Ability header and rank elements were already purple, but the per-word containers were still using the older silver styling.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - local rendered Ability block screenshot check
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:41 ET - Updated the Ability rank chip label and text size
- Type: `code change`
- Summary: Kept the Ability header chip on `Rank X` and increased its rendered text size by `2pt` so it reads more clearly.
- Why: The Ability section needed the full `Rank X` wording instead of a bare modifier-style value, and the chip text was still too small.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile "C:\Control Bot\cogs\altimit_site.py"`
  - local `http://127.0.0.1:8788/healthz`
  - public `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 21:36 ET - Restored the Influence rail to the left and swapped in the new symbol
- Type: `code change`
- Summary: Repaired the Influence attribute card so its black sidebar renders on the left again and replaced the old icon with the requested white inverted eight-pointed star symbol.
- Why: The live sheet still had an older conflicting Influence layout rule that pushed the rail to the right, and the existing symbol was too small and not the requested mark.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - rendered owner-sheet HTML/CSS check for the Influence card rail position and icon sizing
  - `http://127.0.0.1:8788/healthz`
  - `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 23:08 ET - Moved Bonus Advancements beside the advancement table
- Type: `code change`
- Summary: Split the advancement summary into a top pill row and a second inner table layout so the Bonus Advancements column now starts beside the advancement grid instead of beside the `Chosen / Total` pills.
- Why: The bonus column was still visually aligned with the summary pills instead of the advancement table itself.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - local rendered advancement HTML now nests `advancement-bonus-column` inside `advancement-table-layout`, after the `Chosen / Total` row
  - `http://127.0.0.1:8788/healthz`
  - `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 22:57 ET - Doubled the sheet section pencil buttons
- Type: `code change`
- Summary: Doubled the scoped edit-button box and glyph size for the `Attributes`, `Unstructured`, and `Structured` section pencils from `36px/20px` to `72px/40px`.
- Why: Those three header pencils were still reading far too small in the sheet view.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - local owner-view harness screenshot check after regenerating the sheet HTML
  - `http://127.0.0.1:8788/healthz`
  - `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 22:49 ET - Restyled the Ability rank chip and filled stars
- Type: `code change`
- Summary: Changed the Ability header chip from `+X` to `RANK X` and moved the chip text, chip border, and filled ability stars onto a bold purple treatment.
- Why: The previous silver `+X` pill was not the presentation you wanted for the Ability rank display.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - `http://127.0.0.1:8788/healthz`
  - `https://dawn.blurple-waffle.space/healthz`

### 2026-05-12 22:40 ET - Fixed mobile sheet regressions and restored tab script parsing
- Type: `code change`
- Summary: Repaired the broken inline site script caused by unescaped newline literals in the boon rich-text formatter, then tightened the mobile sheet layout for section-header controls, Character Ranks, ability markers, skill rows, basic-action rails, and bond note icons.
- Why: Mobile owner views had stopped switching tabs, header action buttons were wrapping badly, the status-pill tooltip could stick after deletion, skill rows were collapsing incorrectly, and several owner-view icons/markers were rendering in the wrong place.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - `node --check C:\Control Bot\runtime\mobile_debug\script_live.js`
  - `http://127.0.0.1:8788/healthz`
  - `https://dawn.blurple-waffle.space/healthz`
  - local owner-view mobile harness screenshots for `Unstructured`, `Structured`, and `Bonds`

### 2026-05-12 22:03 ET - Fixed duplicate and stale technique preview text in onboarding
- Type: `code change`
- Summary: Removed the duplicate technique description block from the character creation technique rows and added explicit inline-preview reset behavior when a technique row is cleared or removed.
- Why: The onboarding Techniques page was rendering the selected technique description twice and could leave stale preview text behind after the technique was unset.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - confirmed the old row-level `Technique Preview //` block is no longer emitted by the onboarding technique options renderer
  - confirmed the onboarding technique sync path now calls an inline preview reset helper for empty rows

### 2026-05-12 21:54 ET - Removed the live-assignment helper line from onboarding
- Type: `code change`
- Summary: Removed the `Finish one decision layer at a time...` helper paragraph from the character creation flow.
- Why: The user wanted that extra instructional text removed from onboarding.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - confirmed the exact helper sentence no longer exists in the onboarding template source

### 2026-05-12 21:49 ET - Removed the Starting Outlook / Boons helper paragraph
- Type: `code change`
- Summary: Removed the extra explanatory paragraph from the onboarding `Starting Outlook / Boons` page.
- Why: The user wanted that helper copy removed from the character creation flow.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - confirmed the exact helper sentence no longer exists in the onboarding template source

### 2026-05-12 21:42 ET - Rebuilt the onboarding attribute assignment rows to match the sheet shell
- Type: `code change`
- Summary: Reformatted the onboarding `Attribute Assignment` tab so each attribute row now uses the sheet-style sidebar/name/value layout with the role selector anchored at the end, and removed the extra explanatory paragraph above the grid.
- Why: The old onboarding attribute rows were cramped, the attribute name and value spacing was off, and the section no longer matched the main character sheet layout the user wanted mirrored there.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - confirmed the live attribute assignment template now renders the shared sidebar shell plus `onboard-assign-role-select`
  - confirmed the old `Assign one Primary attribute...` paragraph text no longer exists in the rendered source template

### 2026-05-12 21:29 ET - Moved the onboarding chat crop trigger and fixed portrait preview sourcing
- Type: `code change`
- Summary: Moved the `Crop Chat Portrait` button into the `Chat Portrait` field card, switched onboarding portrait previews to the proxied `/directory/portrait` source path, and changed the profile preview to use `contain` instead of hard cropping.
- Why: The crop trigger was living under the wrong field, and the Profile Image preview was still rendering through the raw source path with cover-cropping, which made the preview behave incorrectly.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - confirmed the onboarding markup now contains `data-onboard-image-crop-trigger="chat"` and no longer renders the old profile trigger
  - confirmed the onboarding preview resolver now routes explicit image sources through `normalizeCropSource(...)`

### 2026-05-12 21:18 ET - Hardened image drag-and-drop handling for portrait uploaders
- Type: `code change`
- Summary: Updated the onboarding portrait/chat uploader and the record-editor portrait upload zones to recognize file drags before `dataTransfer.files` is populated, prevent browser navigation on drag/drop, and accept image drops anywhere inside their editor host.
- Why: The `Drop image here` upload prompts were still failing because some browsers only expose dragged files in `dataTransfer.items`/`types` during `dragover`, so the page was not cancelling the default file-navigation behavior early enough.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - confirmed the updated uploader code now includes record-editor host capture handlers plus shared document-level drag/drop guards

### 2026-05-12 21:02 ET - Compacted the mobile Status Effects popout
- Type: `code change`
- Summary: Tightened the mobile Status Effects editor so the positive/negative/special status groups use smaller row sizing, less padding, and wrapped action buttons without colliding with neighboring popout elements.
- Why: On mobile-sized sheets, the Status Effects popout was still carrying desktop-scale spacing, making the positive-status block too large and causing the overall popout layout to crowd itself.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - generated before/after mobile harness renders for the Status Effects popout using the live reference status set
  - captured updated `390px` and `320px` wide screenshots to confirm the tighter mobile status rows and action wrapping

### 2026-05-12 20:43 ET - Tightened mobile sheet layout and restricted Journal visibility
- Type: `code change`
- Summary: Fixed the mobile Influence card layout, compacted the unstructured skill and ability stack, improved mobile header wrapping for bond-related sections, and hid the Journal tab from non-owners outside manage mode.
- Why: The mobile dossier view was wasting vertical space, misplacing the Influence sidebar, and exposing the Journal tab to users who should not see it.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - rendered owner and non-owner directory harness pages for mobile review
  - captured refreshed mobile screenshots after the CSS and tab-visibility changes

### 2026-05-12 20:24 ET - Reformatted boon descriptions with DAWN-style arrowed sub-lines
- Type: `code change`
- Summary: Added shared boon rich-text formatting so multi-entry boon descriptions now break cleanly and use small right-arrow markers for list-style entries.
- Why: Boon descriptions with embedded question lists or bullet-style copy were rendering as dense single paragraphs instead of following the DAWN presentation style.
- Touched:
  - `C:\Control Bot\cogs\altimit_site.py`
- Verification:
  - `C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`
  - rendered sample boon HTML for `Sick Ride`, `Technobabble`, `Eagle Eyed`, and `Not Today` to confirm paragraph/list splitting and `▸` markers
  - restarted `AltimitSite` and checked local/public health plus live served boon markup

### 2026-05-12 19:39 ET - Moved bonus advancements beside the normal advancement grid
- Type: `code change`
- Summary: Reworked the advancement summary layout so the normal advancement section now owns both the chosen/total pills and the advancement grid in the left column, while bonus advancements sit in the right column on desktop and only stack underneath at the mobile breakpoint.
- Why: Bonus advancements were still reading as a block above the normal advancement section instead of as a side column next to it.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the advancement markup now nests `advancement-grid-scroll` inside `advancement-primary-summary` before the bonus column is appended.
  - Confirmed `.advancement-summary-layout.is-bonusless` no longer collapses the no-bonus layout to a narrow `360px` width.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - Desktop now treats bonus advancements as the right-hand companion column to the normal advancement section, while the existing `max-width: 720px` breakpoint still stacks the bonus column underneath for mobile.

### 2026-05-12 19:36 ET - Removed the redundant Ability Rank summary pill from the Character Ranks popout
- Type: `code change`
- Summary: Removed the extra `Ability Rank` summary pill from the `Ability Creation` section in the Character Ranks editor, leaving the dedicated `Ability Rank` control row below it as the only rank display there.
- Why: The top pill duplicated information that is already clearly shown by the `Ability Rank` section immediately underneath it.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the Character Ranks popout render no longer outputs the `Ability Rank <strong data-rank-ability-rank>` summary pill inside the `Ability Creation` section.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - The `Ability Rank` stepper row and the `Rank Cost`, `Ability Spent`, and `Min Ability` summary pills remain unchanged.

### 2026-05-12 19:35 ET - Made blank chat portraits resolve to the main character portrait
- Type: `code change`
- Summary: Added a shared resolved-chat-portrait fallback so blank chat portrait values now automatically use the character’s main portrait in bond rails, manage-state previews, and onboarding chat portrait previews.
- Why: Characters without a dedicated chat portrait needed a stable automatic fallback to their normal character image so compact portrait displays do not run into blank-state issues later.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `_resolved_chat_portrait_url(...)` now backs `_chat_portrait_url_for_character(...)`.
  - Confirmed onboarding chat portrait previews now resolve to the profile image when the chat portrait field is blank.
  - Confirmed the live character-editor state now carries `chat_portrait_resolved_url` for owner/manage preview consumers while leaving the raw chat portrait field blank when unset.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This keeps the raw `Chat Portrait` field optional and blank when unset, while making the effective portrait follow future profile-image changes instead of storing a duplicated URL.

### 2026-05-12 19:29 ET - Prioritized portrait size over Personal Details field compression
- Type: `code change`
- Summary: Updated the responsive Personal Details layout so the portrait column keeps its size longer while the text fields compress first through tighter font sizing, padding, and label sizing.
- Why: The portrait was shrinking before the Personal Details fields had really used up their available space, which made the image give way too early.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the medium responsive `profile-inline` layout now keeps a fixed `var(--profile-art-width)` portrait column instead of shrinking it through the earlier clamp rule.
  - Confirmed the tighter responsive field sizing is now applied to `.sheet-record.personal-sheet-record .label`, `.value`, and editable input variants.
  - Confirmed the narrower mobile breakpoint now keeps a larger portrait clamp and raises the portrait shell cap from `160px` to `180px`.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This pass specifically changes the tradeoff in responsive Personal Details layout so text density yields before the portrait does.

### 2026-05-12 19:28 ET - Made Action Points collapse to a tighter single-line label in compressed structured layouts
- Type: `code change`
- Summary: Updated the compressed/mobile structured-attribute card styles so the `Action Points` label switches from its stacked two-line presentation to a tighter single-line version when that responsive layout is active.
- Why: In compressed structured layouts, `Action Points` was staying wrapped onto two lines and visually breaking the uniform card presentation compared with neighboring cards like Weapons and Armor.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the compressed-layout structured-card CSS now targets `data-structured-stat="action points"` with a single-line `nowrap` label treatment, smaller font sizing, and inline label-line display.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This only changes the compressed/mobile-style structured layout treatment, leaving the broader desktop presentation alone.

### 2026-05-12 19:26 ET - Kept bond role tags on a single meta row
- Type: `code change`
- Summary: Changed the main sheet bond meta row so the bond tag pills stay on one line, claim the remaining row width, and scroll horizontally if they ever truly run out of space instead of wrapping onto a new line.
- Why: Bond role tags were dropping to a second row during pane compression even though the bond card still had visible horizontal room.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `.bond-sheet-meta` now uses `flex-wrap: nowrap`.
  - Confirmed `.bond-sheet-tags` now grows with `flex: 1 1 auto` and hides overflow.
  - Confirmed `.bond-sheet-tags-list` now uses `flex-wrap: nowrap` with horizontal overflow instead of wrapping.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This keeps the tag pills on the same row as the bond rank/type metadata and only falls back to sideways scrolling inside the tag rail if the row genuinely becomes too narrow.

### 2026-05-12 19:25 ET - Rethemed the ability section to a silver palette
- Type: `code change`
- Summary: Reworked the main sheet ability section from the old purple accent treatment to a darker silver/steel palette across the title, rank chip, summary card, keyword rows, cost pills, superscripts, and ability details popout.
- Why: The ability section needed a more silver-toned visual identity instead of sharing the earlier purple styling.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the live ability CSS now serves silver palette tokens such as `--skill-accent: #c7d0da` and `--ability-metal-rgb: 199, 208, 218`.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
  - Confirmed local `http://127.0.0.1:8788/healthz` returns `200` after restart.
- Notes:
  - This pass changes the live sheet ability presentation and the matching ability details modal, while leaving the rest of the sheet theme untouched.

### 2026-05-12 19:23 ET - Increased the Ability Details button label size
- Type: `code change`
- Summary: Increased the `Ability Details` text size and weight inside the black ability details button so the label is easier to read.
- Why: The current button label was too small relative to the rest of the ability section.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `.ability-details-label` now serves `font-size: 15px` and `font-weight: 700`.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This pass changes only the button label styling, not the button height or surrounding ability keyword layout.

### 2026-05-12 19:22 ET - Increased the visible gap before ability word superscripts
- Type: `code change`
- Summary: Increased the rendered spacing between ability words and their appended superscript type letters so the suffix no longer reads flush against the word.
- Why: The earlier spacing tweak was too subtle in practice and the superscript still appeared attached directly to the end of the ability word.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the main sheet ability word styles now use a larger horizontal offset for `.ability-word-type-sup` plus an inline-block term wrapper.
  - Confirmed `python -m py_compile cogs/altimit_site.py` still passes aside from the same pre-existing escape-sequence warnings.
- Notes:
  - This pass specifically strengthens the live sheet render spacing, not just the editor input view.

### 2026-05-12 19:21 ET - Changed the Teacher bond tag icon to a graduation cap
- Type: `code change`
- Summary: Updated the shared bond tag emoji helper so `Teacher` now uses a graduation cap instead of the old brain icon, while leaving `Mentor` on its existing icon.
- Why: The teacher bond tag needed a clearer education-themed symbol.
- Touched:
  - `cogs/bond.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `tag_emoji('Teacher')` and `tag_emoji('teach')` now resolve to `\U0001f393`.
  - Confirmed `tag_emoji('mentor')` still resolves to `\U0001f9ed`.
  - Confirmed `python -m py_compile cogs/bond.py` passes cleanly.
- Notes:
  - This change applies anywhere the shared bond tag emoji helper is used, including bond-related bot UI and tag formatting paths.

### 2026-05-12 19:18 ET - Dropped the bonus advancements block below the advancement title row
- Type: `code change`
- Summary: Moved the inline Bonus Advancements column out of the `Advancement Summary` title row and into the summary content row beside the normal advancement pills.
- Why: The bonus advancement block was sitting on the title/header line instead of next to the normal advancement summary content where it belongs.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the advancement summary markup now closes the `section-title-row` before rendering `.advancement-summary-layout`.
  - Confirmed `.advancement-summary-layout` now aligns from the left on its own row instead of inheriting the old header-line right alignment.
- Notes:
  - This keeps the title line clean and makes the bonus column read as part of the advancement summary content rather than part of the heading.

### 2026-05-12 19:10 ET - Unified attribute container shell heights
- Type: `code change`
- Summary: Added a shared attribute shell-height rule for the Attributes section and fixed the missing `attribute-influence-clock-card` class on the live Influence card so Body, Talent, Spirit, Mind, Strain, Influence, and other nested attribute cards share the same visible outer box height.
- Why: The Influence container was still rendering at a visibly different height from the main attribute cards, and part of its dedicated layout CSS was not applying because the live card markup was missing its special class.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `attribute-entry` and `attribute-extra-card` now inherit the same `--attribute-shell-height` value.
  - Confirmed the rendered Influence card HTML now includes `attribute-influence-clock-card`.
  - Confirmed `py_compile` still passes aside from the same pre-existing escape-sequence warnings in the monolith.
- Notes:
  - The desktop shared height is `72px`, with the existing compressed mobile override now routed through the same shared shell-height variable.

### 2026-05-12 18:58 ET - Added named ability headers and numeric ability rank chips
- Type: `code change`
- Summary: Added an optional ability-name field to character creation and the Character Ranks editor, replaced the old top-right `Rank X` ability pill with a `+0/+1/+2/+3` style chip beside the stars, and updated the ability header to shrink then wrap longer custom names.
- Why: Ability sections needed to support custom named headers instead of a hardcoded `ABILITY` label while keeping the ability rank visible in the same numeric style used for skills.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the live sheet render now outputs `data-ability-name-display` plus a numeric `+rank` pill beside the `✦✧` cluster.
  - Confirmed the Character Ranks editor now includes an `Ability Name` text input and persists the value into the shared ability editor state.
  - Confirmed the onboarding build form now includes `name="ability_name"` so draft saves retain the custom ability name during character creation.
- Notes:
  - Custom ability names remain optional; leaving the field blank falls back to the default `Ability` header treatment.

### 2026-05-12 18:36 ET - Compacted the Personal Details panel layout
- Type: `code change`
- Summary: Tightened the Personal Details field styling into a denser two-column layout with smaller labels, smaller field text, reduced padding, and no extra outer card treatment per field.
- Why: The earlier Personal Details restyle made the section much taller than intended; it needed to stay closer to the Attributes panel height while keeping labels above each field.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the Personal Details record grid now uses two columns on larger widths and collapses back to one column at the smaller mobile breakpoint.
  - Confirmed the personal field rows no longer render with the extra outer boxed-row treatment, and the field value/input sizing is reduced.
- Notes:
  - The portrait sizing behavior was left alone in this pass so the section height is driven mainly by the denser field stack instead of a smaller image.

### 2026-05-12 18:27 ET - Routed empty bond slots to regular bond creation
- Type: `code change`
- Summary: Changed empty bond slots on the sheet to open a regular `Add Bond` search flow instead of dropping into quick-bond creation, and added a dedicated non-quick rank-1 bond create action on the bond update endpoint.
- Why: Empty bond slots are supposed to let owners add a normal bond and choose its starting rank-1 setup, while quick bonds should remain an explicit separate shortcut.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed empty bond slot buttons now open `bonds:add`.
  - Confirmed the bond editor exposes separate `Create Bond` and `Create Quick Bond` paths.
  - Confirmed the backend now accepts `action == "create"` and writes a non-quick rank-1 bond.
- Notes:
  - Regular bond creation currently starts at Rank 1 with one selected basic tag, matching the requested rank-1 setup behavior.

### 2026-05-12 18:12 ET - Added owner-controlled remembered accordion state for character sheets
- Type: `code change`
- Summary: Added persisted open and closed state memory for main-sheet boon, outlook, and technique accordions, while restricting writes to the character owner view and excluding admin `Manage` sessions from changing that saved layout.
- Why: Expandable sheet sections needed to remember the owner’s last chosen state without letting admin management sessions overwrite that preference.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the owner shell state now carries `accordionState` / `accordion_state` through both the client persistence path and the server-rendered editor state payload.
  - Confirmed boon, outlook, and technique cards now render stable `data-accordion-key` values for state restore after reloads.
- Notes:
  - The saved accordion layout is restored from the dossier-backed owner state, while admin `Manage` views can still open and close cards temporarily without rewriting that saved preference.

### 2026-05-12 17:55 ET - Recolored bond rank strips to the accent theme
- Type: `code change`
- Summary: Switched the bond `✦✧` rank pill container from the secondary theme treatment to the accent-color border/glow treatment while keeping the rank text and empty `✧` markers white.
- Why: The bond rank strip needed to visually match the accent-driven technique rank containers more closely without sacrificing readability for the text and empty markers.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the `.bond-sheet-rank` border, gradient, and glow now use `--theme-accent-rgb`.
  - Confirmed `.bond-sheet-rank-star.empty`, `.bond-sheet-rank-value`, `.bond-sheet-rank-separator`, and `.bond-sheet-rank-number` now render white text/marker tones.
- Notes:
  - The filled `✦` markers continue using the current skin accent color.

### 2026-05-12 17:52 ET - Enlarged the custom action edit pencil
- Type: `code change`
- Summary: Increased the dedicated `Custom Action` pencil trigger size by 50 percent so it is easier to see and click in the basic action list.
- Why: The custom action edit pencil was rendering much smaller than intended and needed a targeted size increase without changing the other sheet edit buttons.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the dedicated `.basic-action-edit-trigger` dimensions now use a `15px` box and a `10.5px` glyph size.
- Notes:
  - This only affects the small inline pencil used next to editable custom actions in the `Basic Actions` sidebar.

### 2026-05-12 17:48 ET - Removed boon and outlook accordion arrow glyphs
- Type: `code change`
- Summary: Removed the visible triangle expand/collapse arrows from boon and outlook cards so those accordions now rely on the glow treatment and hand cursor alone.
- Why: The explicit arrow glyphs were no longer wanted in the sheet UI because the interactive styling already communicated that the cards could open and close.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the accordion arrow CSS now resolves to empty content with the toggle copy hidden.
- Notes:
  - This affects both outlook cards and boon cards because they share the same `boon-card` accordion styling.

### 2026-05-12 17:44 ET - Tightened ability word type markers into true superscripts
- Type: `code change`
- Summary: Adjusted ability word type markers so `V`, `N`, `C`, and `L` render as true superscripts attached to the end of each ability word instead of sitting with visible spacing beside the term.
- Why: The word type marker was already wrapped in `<sup>`, but the surrounding layout still used flex flow and injected spacing, so it did not sit at the upper-right edge of the word as intended.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile` aside from the same pre-existing escape-sequence warnings in the monolith.
  - Confirmed the rendered directory sheet HTML now emits the type marker with no leading spacer before `<sup class="ability-word-type-sup">`.
- Notes:
  - This change affects both the server-rendered sheet markup and the client-side ability word renderer so the marker stays consistent after live edits.

### 2026-05-12 17:39 ET - Deployed owner sheet hotfix to live site service
- Type: `service recovery`
- Summary: Restarted the managed `AltimitSite` service after the owner-sheet hotfix so the live site now serves the corrected client bundle.
- Why: The code fix for the owner-sheet retry loop, boon outlook labels, `Journal` tab restoration, and inventory slot defaults had been written locally but was not yet active on the live `LocalSystem` service.
- Touched:
  - `AltimitSite`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `AltimitSite` restarted cleanly and is now running on PID `28948`.
  - Confirmed local `http://127.0.0.1:8788/healthz` returns `200`.
  - Confirmed local `http://127.0.0.1:8788/` returns `200` and now serves shell build `2026-05-12-owner-shell-fix-1`.
  - Confirmed public `https://dawn.blurple-waffle.space/healthz` returns `200`.
  - Confirmed public `https://dawn.blurple-waffle.space/` returns `200` and now serves shell build `2026-05-12-owner-shell-fix-1`.
- Notes:
  - Existing browser tabs that already had the old broken owner-sheet client loaded may still need one full refresh to pick up the new JS bundle.

### 2026-05-12 17:36 ET - Fixed owner sheet bootstrap regressions and restored boon/journal rendering
- Type: `code change`
- Summary: Removed the owner-sheet bootstrap crash, restored boon outlook labels and the `Journal` tab/view, cleared default inventory slot numbers, and bumped the client shell build version so stale cached JS stops serving the broken owner editor.
- Why: The live owner sheet was stuck in a retry loop after the split-era regression, owner click-controlled popouts were failing, boon cards had fallen back to `Chosen Boon`, the journal tab had reverted to `Chapters` and rendered blank, and inventory slot rows were repopulating their number column by default.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py`, `cogs/altimit_site_shared.py`, and `cogs/altimit_site_reference.py` pass `py_compile` aside from the same pre-existing escape-sequence warnings in `cogs/altimit_site.py`.
  - Regenerated an owner-style directory preview through `AltimitSiteCog._directory_html(...)` and confirmed the rendered state now includes `selected_boons` with outlook data, `Journal` labels, and blank inventory slot numbers.
  - Ran a timed headless Edge DOM dump of the fresh owner preview and confirmed `data-character-editor-bound="true"` with no `initCharacterEditorShell` bootstrap error remaining in `data-altimit-debug-errors`.
  - Confirmed the owner preview auto-opens `Manage Character` successfully through `?editor=manage-character`, which exercises the same record-editor path used by the pencil buttons.
- Notes:
  - The remaining debug noise in the static owner preview is only the expected `live-influence` `404` because the preview is served from a simple local file server rather than the live `/directory/live-state` route.

### 2026-05-12 16:59 ET - Fixed directory card render regression after site split
- Type: `code change`
- Summary: Restored character directory cards after the refactor pass by re-importing the moved basic-action description helper that the directory snapshot builder still depended on.
- Why: The directory page was showing `This record could not be rendered in the directory list.` for every character because `_directory_record_card()` still called `_basic_action_reference_description_from_entry()` after that helper had been moved into `altimit_site_reference.py`.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile` aside from the same pre-existing escape-sequence warnings.
  - Confirmed a direct Python render pass over all current global directory records completed with `FAILURES 0`.
  - Confirmed local `http://127.0.0.1:8788/` and public `https://dawn.blurple-waffle.space/` both return `200` with `FALLBACK_COUNT=0` for the directory render error text.
  - Confirmed local and public `/healthz` still return `200`.
- Notes:
  - This was a real regression from the split, not a temporary “expected while refactoring” state.

### 2026-05-12 16:56 ET - Extracted site reference catalogs into a dedicated module
- Type: `code change`
- Summary: Moved the large static reference/catalog block out of `altimit_site.py` into a new `altimit_site_reference.py` module so the monolith no longer owns basic action catalogs, theme maps, outlook blurbs, manual copy, or technique reference indexes directly.
- Why: Phase 2 of the site split targeted the remaining low-risk top-of-file constants and helper catalogs so future UI and route changes can touch smaller modules with less regression blast radius.
- Touched:
  - `cogs/altimit_site.py`
  - `cogs/altimit_site_reference.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py`, `cogs/altimit_site_shared.py`, and `cogs/altimit_site_reference.py` all pass `py_compile` aside from the same pre-existing escape-sequence warnings in `cogs/altimit_site.py`.
  - Compared the extracted reference exports and helper outputs against the pre-refactor backup under `C:\Python\python.exe` and got `COMPARE_OK`.
  - Confirmed both `cogs.altimit_site` and `cogs.altimit_site_reference` still import successfully under the live Python runtime.
  - Confirmed local `http://127.0.0.1:8788/healthz`, `/`, `/techniques`, `/manual?section=basic-rules`, `/manual?section=outlooks-boons`, public `/healthz`, public `/`, public `/techniques`, and public `/manual?section=basic-rules` all return `200`.
- Notes:
  - This pass reduced `cogs/altimit_site.py` to about `42,725` lines and moved `549` lines into `cogs/altimit_site_reference.py`.
  - The next safe refactor target is likely a renderer/template extraction pass rather than another static-data pass.

### 2026-05-12 16:41 ET - Extracted first shared site helper module
- Type: `code change`
- Summary: Moved the first low-risk slice of `altimit_site.py` into a new shared helper module so normalization helpers and static reference/config blocks no longer live only inside the monolith.
- Why: The site file had passed the size where even safe day-to-day edits were getting slower and harder to isolate, so the first refactor pass focused on pure helpers and static data with minimal route risk.
- Touched:
  - `cogs/altimit_site.py`
  - `cogs/altimit_site_shared.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed both files pass `py_compile` aside from the same pre-existing escape-sequence warnings in `cogs/altimit_site.py`.
  - Compared the extracted constants and helper outputs against the pre-refactor backup under `C:\Python\python.exe` and got `COMPARE_OK`.
  - Confirmed `cogs.altimit_site` still imports successfully under the live Python runtime.
  - Reloaded the live listener onto a new PID through the managed service path and confirmed local `/`, `/techniques`, `/manual?section=basic-rules`, `/manual?section=outlooks-boons`, public `/`, public `/techniques`, and public `/manual?section=basic-rules` all return `200`.
- Notes:
  - This pass reduced `cogs/altimit_site.py` to about `42,768` lines and moved `190` lines into `cogs/altimit_site_shared.py`.
  - The next safe extraction target is likely the reference-data and static catalog block that still sits near the top of `altimit_site.py`.

### 2026-05-12 16:32 ET - Captured pre-refactor backup of site monolith
- Type: `maintenance`
- Summary: Saved a dated fallback copy of the current `altimit_site.py` monolith before revisiting the site-splitting refactor.
- Why: The site file has grown large enough that any modularization pass should start with a clean rollback point.
- Touched:
  - `backups/site_split_prep_2026-05-12_163258/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the backup snapshot directory was created successfully.
- Notes:
  - The live monolith is currently about `42,929` lines and `2.1 MB`, which is well beyond the size where phased extraction starts paying for itself.

### 2026-05-12 16:32 ET - Installed Altimit site as an NSSM service
- Type: `config change`
- Summary: Installed and started the `AltimitSite` Windows service under NSSM so the site now launches from one managed, auto-starting path instead of ad-hoc shell calls.
- Why: The recurring `C:\Control` launch failure kept returning because the site still depended on caller-specific quoting behavior instead of a single service-managed startup path.
- Touched:
  - `AltimitSite` Windows service
  - `install-altimit-site-service.ps1`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `AltimitSite` is `Running` with `StartMode` set to `Auto`.
  - Confirmed NSSM is configured with `Application=C:\Python\python.exe`, `AppParameters=altimit_preview_server.py`, `AppDirectory=C:\ControlBot`, and `ALTIMIT_SITE_PORT=8788`.
  - Confirmed local `http://127.0.0.1:8788/healthz`, public `/healthz`, and the homepage all return `200`.
- Notes:
  - The installer now clears any stray process already listening on `8788` before restarting the service.
  - Day-to-day restarts should now go through the `AltimitSite` service, not manual `cmd` or PowerShell launchers.

### 2026-05-12 16:40 ET - Added canonical no-space site launch path
- Type: `code change`
- Summary: Added a canonical `C:\ControlBot` junction plus no-space launch helpers so the site can be started without ever passing a spaced script path through a brittle caller.
- Why: The recurring `C:\Control` split only happens because ad-hoc launchers keep feeding a spaced path through quoting-sensitive startup calls instead of using one canonical managed path.
- Touched:
  - `C:\ControlBot` junction to `C:\Control Bot`
  - `start-altimit-site.ps1`
  - `start-altimit-site.cmd`
  - `install-altimit-site-service.ps1`
  - `install-altimit-site-service.cmd`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the new no-space launch path exists at `C:\ControlBot`.
  - Confirmed the site still returns `200` locally and publicly after relaunch.
- Notes:
  - This removes the quoting failure mode for future callers that use `C:\ControlBot\...`.
  - The remaining final step for a truly stable startup path is installing the `AltimitSite` NSSM service as Administrator so ad-hoc launches can be retired entirely.

### 2026-05-12 16:25 ET - Added rank reallocation warning for boon and outlook edits
- Type: `code change`
- Summary: Updated the main-sheet `Outlooks / Boons` edit flow to warn when removing rank-granting boons would leave the character over their new Character Rank cap, including already-triggered one-time boon activations, and then routes confirmed updates straight into `Character Ranks`.
- Why: Removing a boon or an outlook that granted a boon could silently reduce the available Character Rank budget without guiding the user to clean up the now-invalid rank allocation.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile` aside from the same pre-existing escape-sequence warnings.
- Notes:
  - The main sheet editor now persists `boon_activations`, prunes orphaned activation entries when outlooks and boons change, and opens the `Character Ranks` editor immediately after a confirmed over-cap update so the user can reduce ranks or remove ability words.

### 2026-05-12 17:17 ET - Updated filled bond rank star color
- Type: `code change`
- Summary: Switched the filled `✦` bond rank icon to the active skin accent color while leaving the empty `✧` markers unchanged.
- Why: The filled bond icon needed to follow the current skin accent instead of the primary theme color.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
- Notes:
  - Only the filled bond rank star color changed; the empty bond markers still use their existing muted styling.

### 2026-05-12 17:16 ET - Widened manage character popout
- Type: `code change`
- Summary: Increased the `Manage` character popout width by 50% so its controls have more room.
- Why: The manage character editor was too narrow for its current layout.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
- Notes:
  - The dedicated `is-manage-character` editor shell now uses `480px` instead of `320px`, while still respecting the viewport width cap.

### 2026-05-12 17:29 ET - Hardened Altimit site startup path
- Type: `code change`
- Summary: Aligned the preview server's default port with production and added an NSSM installer for a dedicated `AltimitSite` Windows service so the site can run under a single managed startup path.
- Why: Site restarts were fragile because one launcher path was dropping quotes around `C:\Control Bot\start-altimit-site.ps1`, and any launch that missed `ALTIMIT_SITE_PORT` would start the site on `8789` instead of the production proxy port `8788`.
- Touched:
  - `altimit_preview_server.py`
  - `install-altimit-site-service.ps1`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `altimit_preview_server.py` passes `py_compile`.
  - Confirmed the current site is healthy on local `8788` and the public site returns `200`.
- Notes:
  - The current root cause is the caller path, not the body of `start-altimit-site.ps1`.
  - The next operational step is installing the dedicated `AltimitSite` service and using that as the only restart path.

### 2026-05-12 17:15 ET - Updated selected dossier header buttons
- Type: `code change`
- Summary: Added a `My Character` button between `Global Database` and the editor control on the selected dossier header, and shortened `Manage Character` to `Manage`.
- Why: The selected character sheet action row needed a direct return button for the owner view and a shorter management label.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
- Notes:
  - The selected dossier header now orders the actions as `Global Database`, `My Character`, then `Manage` when edit access is available.

### 2026-05-12 17:07 ET - Fixed bonus advancement admin totals and cap handling
- Type: `code change`
- Summary: Reworked the admin Bonus Advancements screen so the `- / +` controls update reliably, each row now shows `class (+assigned) = total`, and all bonus-advancement totals clamp to `6`.
- Why: The per-character bonus advancement adjusters were not behaving correctly, the helper copy was still showing floor/cap text instead of the actual assigned total, and stale class or override values could exceed the intended maximum.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the admin bonus advancement render/save path, class defaults, and live advancement summary now normalize bonus totals through the same `0..6` clamp.
- Notes:
  - The admin helper line now updates live as `base (+assigned) = total`.
  - The remaining verification gap is a manual browser click-through of the admin Bonus Advancements screen itself.

### 2026-05-12 16:49 ET - Repaired onboarding archetype and technique state retention
- Type: `code change`
- Summary: Fixed the onboarding technique planner so saved archetype selections persist, the live technique summary binds to the active character-creation page nodes, and failed submit redirects return to the first invalid build section instead of always jumping to RP Questions.
- Why: Saved techniques in character creation were falling out of sync with the visible archetype pills, level totals, and preview text after reload or blocked submit, which made the `Archetypes / Techniques` step unreliable.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the onboarding render path now emits selected archetype options explicitly and the client planner reads/writes `data-selected-archetype` while scoping technique summary nodes to the live techniques page.
- Notes:
  - Failed submissions now route back to the first invalid onboarding page based on the validation errors instead of hardcoding the return page to `narrative`.

### 2026-05-12 16:34 ET - Reworked onboarding ability-word controls and submit validation
- Type: `code change`
- Summary: Reworked the onboarding ability-word rows to use a shorter text field, a direct word-type dropdown, and typed cost entry, while also restoring red tab/page feedback for blocked application submits and flagging under-allocated technique levels.
- Why: The onboarding builder still used the old word-type menu icon, the word fields were too wide, cost editing still relied on spinner-style numeric controls, the technique level chip did not warn when levels were under-allocated, and blocked submits were no longer making the missing required sections obvious.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed onboarding ability-word rows now render a `Choose from...` dropdown plus typed cost input, and the build-progress buttons can enter an invalid/red state when submit is blocked by missing required fields.
- Notes:
  - The bond/editor-side ability word type menu was left in place; this pass changes the character-creation onboarding flow specifically.

### 2026-05-12 16:10 ET - Switched bond rank pill to primary theme styling
- Type: `code change`
- Summary: Updated the bond rank `✦✧` pill styling to use the primary theme color treatment instead of the accent color, while preserving readable star and number contrast.
- Why: The bond containers showing the `✦✧` rank strip were still using accent-color styling instead of the requested primary theme styling.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the `.bond-sheet-rank` and related star/value color rules now use `--theme-secondary-rgb` instead of `--theme-accent-rgb`.
- Notes:
  - This change was kept narrow to the bond rank pill so other bond controls and accent-driven UI elements stay unchanged.

### 2026-05-12 15:24 ET - Included status duration text in status descriptions
- Type: `code change`
- Summary: Updated the status-effect description pipeline so each status description now includes its duration or removal timing text anywhere the status rules are shown.
- Why: Status descriptions were only showing the effect text, which left out the timing rules for how long the status lasts unless someone separately checked the reference material.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the server and browser normalization paths now carry `remove_text` and compose it into `rules_text` as `Duration: ...`.
- Notes:
  - Existing hover and tooltip behavior for status pills was left unchanged; only the description content was expanded.

### 2026-05-12 15:56 ET - Shrunk Basic Actions attribute symbols
- Type: `code change`
- Summary: Reduced the Basic Actions attribute symbol size and tightened the symbol rail spacing so the icons no longer overlap inside their fixed-width column.
- Why: The attribute symbols next to Basic Actions were too large and were colliding with each other inside the action rail.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the Basic Actions symbol rail now clamps `.attribute-icon` sizing inside `.basic-action-attr-rail` without changing the parent rail width.
  - Confirmed `cogs/altimit_site.py` still passes `py_compile`.
- Notes:
  - This only changes the icon sizing and internal rail spacing; the action row layout footprint stays the same.

### 2026-05-12 15:49 ET - Increased Influence tile height in attributes
- Type: `code change`
- Summary: Increased the attribute-section Influence card height so it better matches the standard attribute tiles like Talent.
- Why: The Influence container under Attributes was rendering noticeably shorter than the surrounding attribute cards.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the Influence-specific attribute card CSS now uses a taller minimum height and matching shell height.
  - Confirmed `cogs/altimit_site.py` still passes `py_compile`.
- Notes:
  - This pass only adjusts the Influence tile sizing; it does not change its behavior or value display.

### 2026-05-12 15:42 ET - Tightened boon accordion copy and technique collapse behavior
- Type: `code change`
- Summary: Replaced visible "Click to expand" copy in the live outlook/boon accordions with state arrows, removed the same prompt from boon selection cards, made expanded technique cards collapse when their open body is clicked, and renamed bond-action `Stress` copy to `Strain`.
- Why: The character dossier UI still had placeholder expand/collapse text, technique cards only collapsed from the summary row, and bond-action terminology needed to match the current `Strain` wording.
- Touched:
  - `cogs/altimit_site.py`
  - `reference_storage.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the accordion CSS now renders arrow-only state indicators for boon/outlook cards.
  - Confirmed the technique renderer now binds click-to-collapse behavior on expanded `.tech-accordion` cards.
  - Confirmed bond-action reference strings now use `Strain` instead of `Stress`.
- Notes:
  - The earlier bond-action confirmation popout idea was intentionally not implemented in this pass.

### 2026-05-12 15:15 ET - Added bond shortcut to linked character entries
- Type: `code change`
- Summary: Added a white open-entry icon after the notebook button in Bonds cards. Selecting it opens the bonded character's associated site entry in a new tab.
- Why: Bonds needed a direct shortcut from the relationship card to the target character's dossier without leaving the current page.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the Bonds render path now emits `bond-sheet-open-entry` links with `target="_blank"` for bond targets that resolve to a character record.
- Notes:
  - The new icon only appears when the bonded target maps to an actual site character record, so placeholder or unresolved bond targets do not get a broken link button.

### 2026-05-12 15:11 ET - Fixed onboarding portrait preview and drop handling
- Type: `code change`
- Summary: Fixed the onboarding portrait widget so the preview always has a built-in inline fallback image, editing the URL field correctly retakes control of the preview, and dropping an image no longer lets the browser navigate away from the page.
- Why: The portrait preview area could appear blank when the remote placeholder failed, and dragging an image from another window could trigger the browser's default file-open behavior instead of staying inside the onboarding uploader.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the onboarding portrait preview now renders with an inline `data:` fallback and the drop guard intercepts image-file `dragover` and `drop` events at the document level.
- Notes:
  - Local file drops and file-picker selections remain preview-only; final submission still expects a direct image URL in the portrait field.

### 2026-05-12 15:01 ET - Reworked onboarding character builder interactions
- Type: `code change`
- Summary: Reworked the onboarding character creation flow so builder changes save in the background without full-page reloads, rank allocation uses stepper controls, technique archetype pills no longer show the hardcoded `Archetype //` prefix, and boon activation state can snapshot one-time rank grants like `Tainted Body`.
- Why: Character creation was reloading on value changes, skill and ability rank controls did not match the intended `- value +` interaction, technique preview/archetype display was still incorrect, and one-time boon rank grants needed a non-retroactive saved activation state.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed `cogs/altimit_site.py` passes `py_compile`.
  - Confirmed the onboarding autosave flow now posts with the `X-Altimit-Autosave` header instead of submitting through `requestSubmit`.
  - Confirmed the onboarding rank controls now render `data-rank-stepper` controls and the boon activation payload is persisted through `boon_activation_payload`.
- Notes:
  - `Tainted Body`-style bonus ranks are now stored as an activation snapshot so later tier changes do not retroactively inflate the granted rank bonus.
  - The last user note about `Perspective of a Lancer` was incomplete, so that rule was not changed in this pass.

### 2026-05-12 14:39 ET - Increased ability details modal text size
- Type: `code change`
- Summary: Increased the text size inside the ability details container so longer ability notes are easier to read.
- Why: The ability details container text was too small in the current site UI.
- Touched:
  - `cogs/altimit_site.py`
  - `CHANGELOG.md`
- Verification:
  - Confirmed the style hook for `.ability-details-body` now uses a larger font size.
- Notes:
  - Change was kept intentionally narrow to the ability details modal body so other ability card text stays unchanged.

### 2026-05-12 14:31 ET - Restored Altimit site after 502 Bad Gateway
- Type: `service recovery`
- Summary: Restored the site backend on `127.0.0.1:8788` so Caddy could proxy `https://dawn.blurple-waffle.space` successfully again.
- Why: Public requests were failing with `502 Bad Gateway` because the upstream site process behind Caddy was no longer listening on port `8788`.
- Touched:
  - `Caddyfile`
  - `caddy.log`
  - `runtime/altimit_preview.err.log`
  - `altimit_preview_server.py`
  - `start-altimit-site.ps1`
- Verification:
  - Confirmed `http://127.0.0.1:8788/healthz` returned a healthy JSON response.
  - Confirmed `https://dawn.blurple-waffle.space/healthz` returned a healthy JSON response.
  - Confirmed `https://dawn.blurple-waffle.space/` returned HTTP `200`.
  - Confirmed a process was listening on local port `8788`.
- Notes:
  - Evidence in `runtime/altimit_preview.err.log` showed a broken unquoted path attempt against `C:\Control`, which is consistent with a failed launcher.
  - Added `start-altimit-site.ps1` as a safe quoted launcher for the site on port `8788`.
  - This restores service now, but the long-term fix should be wiring the site launcher into a persistent Windows service or recovery path so the backend comes back automatically after crashes or reboots.
## 2026-05-12 18:24 ET - Hardened sheet shell lifecycle after split regressions

- bumped the site shell build version and prefetch cache version so browsers stop reusing stale sheet/router code after the split passes
- added route cleanup handling for soft navigation and wired the live influence poller to stop cleanly when leaving a character sheet
- stopped editor-button fallback retries from synthesizing `?editor=` redirects, and now clear lingering `editor` query params after auto-open attempts or successful popout opens
- initialized structured shells eagerly during page binding so Strain clock controls do not depend on visiting the Structured tab first
- moved Outlook/Boons collapse arrows inline with the title text and increased their size
## 2026-05-12 18:31 ET - Renamed My Characters button and reduced section edit pencils

- changed the dossier header button label from `My Character` to `My Characters`
- reduced the shared section-title edit pencil size by roughly 50 percent to restore the tighter pre-split look
- left the custom action pencil styling alone so only the container-title edit icons changed
## 2026-05-12 18:38 ET - Switched active technique editor rows to the primary theme color

- changed the selected technique row treatment in the Techniques edit popout from the secondary accent palette to the primary theme accent
- kept the row text on the existing neutral sheet colors so readability stays consistent across skins
## 2026-05-12 18:47 ET - Expanded technique editor previews to show all learned levels

- changed the Techniques edit popout sidebar preview to render every learned level from I through the selected rank instead of only the highest one
- reformatted those preview levels into stacked cards so the detail flow reads downward in the sidebar rather than as one flat text block
## 2026-05-12 18:57 ET - Corrected the 2-strain face state on the strain gauge

- remapped the `2 strain` state so it now uses the in-between expression instead of the neutral face
- redrew the old slash-mouth state into a split flat-to-frown mouth so it reads as uneasy rather than as a literal diagonal slash
## 2026-05-12 19:08 ET - Removed the leftover tall influence card height override

- removed the old `min-height: 72px` override from the nested Influence card under Attributes
- this lets the Influence tile fall back to the same shared card height behavior as the other nested attribute containers
## 2026-05-12 19:14 ET - Re-enlarged key sheet edit pencils in the Attributes, Unstructured, and Structured sections

- increased the section-title pencil buttons in the Attributes panel and the Unstructured and Structured tab sections by 50 percent
- kept the smaller shared trigger size in place elsewhere so bond and non-sheet controls stay unaffected
## 2026-05-12 19:23 ET - Moved bonus advancements into the advancement summary header

- removed the separate bonus advancement popout trigger in favor of an inline right-hand bonus column inside the advancement summary
- kept the existing bonus advancement markers and selectors live in place, with the earned counter anchored at the bottom-right of that new summary column
- rewired the earned counter lookup so it still updates even without the old modal wrapper
## 2026-05-12 19:33 ET - Restyled Personal Details fields to reduce horizontal squeeze

- converted the Personal Details rows into stacked field cards so the label and value layout behaves more like the other sheet containers
- kept the portrait column wider at the medium breakpoints so the image holds its size longer before shrinking
- switched the personal detail values to fill their card width instead of capping as wide right-aligned inline fields
## 2026-05-12 19:39 ET - Added more spacing before ability word type superscripts

- increased the gap between each ability word and its superscript type marker so the appended letter does not sit flush against the final character
## 2026-05-12 19:46 ET - Restored larger section pencils for the Attributes, Unstructured, and Structured headers

- increased those specific sheet-section edit pencils from the subtle `18px` override to the original larger `24px` treatment
- left the smaller shared trigger size in place elsewhere so only the targeted sheet headers changed
## 2026-05-12 19:03 ET - Restored bond action button sizing after the shared trigger shrink

- added a bond-specific size override so the bond note and open-entry buttons match the bond pencil again
- kept the smaller shared section-title pencil size everywhere else
## 2026-05-12 20:02 ET - Added bond portrait sidebars and scaffolded chat portrait support

- added a compact black portrait rail to the left side of every bond card, with contained image sizing and centered alignment
- bond cards now prefer a stored chat portrait URL when one exists, and fall back to the character's normal portrait otherwise
- added an optional Chat Portrait URL field to onboarding so future bond/chat portraits can be set independently from the main dossier image
## 2026-05-12 19:11 ET - Renamed portrait onboarding fields and repaired the profile-image crop flow

- renamed `Portrait URL` to `Profile Image`, moved it to the second-last Operator Details field, and kept `Chat Portrait` as the final optional field
- added paired preview, upload, and drag-drop handling for both Profile Image and Chat Portrait in onboarding
- wired Profile Image changes to open a square chat-portrait crop popup with a default `100 x 100` selection and fixed the crop stage sizing so uploads can be cropped cleanly into square output
## 2026-05-12 19:16 ET - Added default chat portrait controls to the Manage popout

- added a `Default Chat Portrait` section to the `Manage` popout with URL entry, drag-drop upload, and square preview
- wired a dedicated `update_chat_portrait` manage action so the default chat portrait saves into the character site profile without overwriting the main dossier portrait
- seeded the live editor state with the stored chat portrait value so uploaded data-URL portraits do not get wiped just because the visible URL field is blank
## 2026-05-12 19:17 ET - Increased the actual section-pencil button boxes in key sheet panels

- enlarged the scoped pencil button containers in `Attributes`, `Unstructured`, and `Structured` from `24px` to `36px`
- increased the matching icon size there as well so the visible pencil and its click target both grow together instead of only the glyph changing
## 2026-05-12 22:24 ET - Normalized legacy boon rank totals for imported characters

- split legacy imported character ranks back into a base pool plus live boon bonuses so passive boon rank grants no longer get counted twice
- corrected Dawn Miller and Daigo Tanimura from a stored editor base of `13` down to `10`, while keeping their rendered total cap at `13` through their boon bonuses
- hardened the site profile load/save path so future renders keep `snapshot` total ranks separate from the editor's internal base rank pool
## 2026-05-12 22:40 ET - Made Ability word pills promote long entries instead of collapsing

- kept the Ability word pill dimensions fixed while allowing the word text itself to scale down slightly when a single-column slot is only a little too tight
- added automatic double-width promotion for long Ability word entries that cannot fit cleanly in a single pill at the minimum text scale
- kept wrapped fallback behavior only for truly oversized entries, so normal and medium-length words stay on a single line whenever possible
## 2026-05-12 22:49 ET - Replaced the Ability sidebar glyph with a white rotary phone icon

- moved the Ability rail off the old text glyph path and onto the shared attribute icon renderer
- added a white rotary phone silhouette for the Ability sidebar so it reads as a real icon inside the black rail
## 2026-05-12 22:52 ET - Reduced the Ability Rank chip text slightly

- shrank the `Rank X` text in the Ability header chip by `1pt` so it sits a little less dominant beside the stars
## 2026-05-12 23:00 ET - Repaired the Character Ranks mobile header and unstructured Ability reflow

- rebuilt the `Character Ranks` title row so the title and pencil stay clustered together instead of separating across the mobile layout
- forced `Character Ranks` to stay on one line in that header while keeping the `Used` and `Total` pills underneath on narrow screens
- made the Ability summary box recalculate when the `Unstructured` tab becomes visible after a resize, fixing the stale-height case when the tab was hidden during the resize
## 2026-05-12 23:16 ET - Re-normalized legacy character rank pools across current site profiles

- hardened the site-profile loader to rebuild rendered Character Rank totals from the class starting pool plus live boon bonuses instead of trusting stale flattened legacy totals
- normalized the stored base rank pools for current characters like `Baby`, `George Rodriguez`, `Lucien Crown`, `Macey Sterling`, `Uriah Ogundayo`, and `Yakumo`
- confirmed live bonus-bearing profiles like `Lucien Crown` and `Noah Hale` now render their expected `13` total Character Ranks
## 2026-05-12 23:35 ET - Restored the server as the source of truth for character sheets on refresh

- stopped the main character-sheet shell from merging saved browser `localStorage` record data back over the server-rendered payload on page load
- stopped structured stats like Health and Strain from preferring stale browser-local values over the persisted sheet state
- forced advancement selections to initialize from the server-rendered markers and choices before rewriting the browser cache, preventing one device from showing a different build than another after refresh
## 2026-05-12 23:53 ET - Fixed owner-view character sheet rendering and forced a shell refresh boundary

- repaired an owner-only `NameError` in the character detail renderer where the sheet was trying to pass an undefined `source_record` into character-rank normalization
- bumped the shell build version so stale open pages stop soft-navigating across an older client bundle into the newer server render path
## 2026-05-13 00:09 ET - Refreshed hidden structured clock layouts after resize

- taught the shared tab shell to mark structured panels dirty during hidden resizes and rerun their display refresh plus clock-card fitting when the tab becomes visible
- expanded the global resize hook so the structured combat clocks remeasure on resize instead of only the unstructured Ability flow getting a rewrap pass
- bumped the shell build version again so already-open tabs pull the new structured reflow behavior on refresh
## 2026-05-13 00:18 ET - Forced mobile skill rows back to one column before labels wrap

- made unstructured skill names non-wrapping instead of allowing them to spill onto a second line
- taught the existing unstructured reflow pass to detect when the two-column mobile skill grid is too tight and flip the whole skill list back to one row per line
- kept the two-column mobile layout only when the skill labels actually fit cleanly at that width
## 2026-05-13 00:23 ET - Tightened the Personal Details quote styling

- reduced the `Quote` field text by `2pt` in both the read view and inline editor
- changed the quote text weight to bold while preserving the italic styling
- matched the smaller quote sizing across the narrower responsive breakpoints too
## 2026-05-13 00:29 ET - Removed the visible shell around the Current Speed transport icons

- stripped the border, fill, and shadow from the small speed control icon buttons inside the `Current Speed` metric
- kept the icons clickable and preserved their hover color lift without the circular button frame
## 2026-05-13 00:36 ET - Replaced the Ability sidebar phone icon with a clearer rotary silhouette

- swapped the old Ability sidebar SVG for a roomier rotary phone silhouette with a more obvious handset/receiver
- hardened the Ability sidebar icon wrapper so inline SVGs stay centered and do not clip the top of the icon
## 2026-05-13 00:43 ET - Tightened the shared tab button sizing

- reduced the shared tab button height and horizontal padding slightly so the tab strips feel less bulky
- shrank the tab label text a bit and set it bold across the shared tab button styles
- nudged the larger sheet-level tab buttons down in size too so they still match the smaller shared tab treatment
## 2026-05-13 08:27 ET - Fixed clustered mobile sheet regressions

- pinned the mobile `Structured Attributes` controls and `Techniques` title row more cleanly so the status manager and technique edit affordances stop wrapping awkwardly
- moved the Ability rank pill back to the opposite side of the stars, forced mobile skill lists back to one row per skill, and corrected the rendered/editor ability word type superscript placement
- hardened the mobile bond open-entry icon styling, cleared stuck status-effect tooltips when deleting active pills, and added touch-end tab activation so mobile tab changes work reliably again
## 2026-05-13 08:31 ET - Tightened structured metric label compaction on collapse

- gave structured stat cards a more aggressive fallback sizing path for the `Current` and `Starting` metric labels instead of leaving them clipped
- made metric-key letter-spacing part of the dynamic fitter so narrow structured cards can tighten both font size and tracking as the page collapses
- redeployed the live site and verified the new structured metric fitter is present in the served character page script
## 2026-05-13 08:32 ET - Tightened skill row spacing and restored the bottom divider

- reduced the horizontal gap between each skill name and its rank/marker section so the right-side `+X` and stars sit closer to the skill title
- tightened the inline gap between the skill name and the `+X` pill itself
- removed the old last-skill exception that was stripping the bottom divider under entries like `Menace`, `React`, `Luck`, and `Unveil`
## 2026-05-13 08:34 ET - Made expanded technique summaries fill the full card height

- changed the expanded unstructured Technique accordion to stretch its flex items instead of leaving the left summary column at content height
- made the opened technique summary explicitly stretch to the full expanded card height so the lower-left area keeps the same fill as the rest of the container
- redeployed and verified the live character page is serving the updated technique accordion layout rules
## 2026-05-13 08:35 ET - Put the Ability rank pill back before the stars

- flipped the Ability header rank cluster order so the `Rank X` pill renders before the `✦✧` markers again
- kept the existing Ability header spacing and styling intact while only changing the display order
- redeployed and verified the live character page is serving the updated Ability rank cluster order
## 2026-05-13 08:36 ET - Shifted skill rank/star groups left in unstructured rows

- reduced the reserved width of the unstructured skill-name column so the `+X` pill and star group sit materially farther left while staying aligned across rows
- tightened the inline gap between each skill name, its `+X` pill, and the star cluster for both the standard and compressed desktop layouts
- redeployed and verified the live character page is serving the updated skill row alignment rules
## 2026-05-13 08:43 ET - Replaced the Ability sidebar icon with the provided phone image

- embedded the supplied `phone.png` as a data URI in the shared Ability theme entry so the sidebar no longer depends on the old generated phone icon
- removed the stale Ability-only SVG override in the main site renderer that had been forcing the previous rotary phone silhouette back in
- redeployed the site and verified the theme data plus render path now point at the embedded phone image
## 2026-05-13 08:48 ET - Rebuilt unstructured skill row alignment

- converted each unstructured skill row to a `name | flexible metric lane` layout so the `+X ✧✧✧` cluster is treated as one centered unit instead of split across separate blocks
- biased the metric lane slightly toward the skill name while keeping the cluster centered in the remaining row space and removing skill-name ellipsis fallback entirely
- tightened the column-break logic so two-column skill groups drop to single-column sooner when the name-plus-metrics lane gets too cramped to stay clean
## 2026-05-13 08:49 ET - Enlarged Basic Actions attribute rail icons

- increased the Basic Actions attribute symbols from `10px` to `12px` so the rail reads about 20% larger without changing the icon artwork itself
- widened the left rail column and slightly increased its inner gap and padding so the larger icons keep clean spacing from one another and from the cell edges
- redeployed and verified the live site is serving the updated Basic Actions rail sizing rules
## 2026-05-13 08:51 ET - Matched Quote text size to Personal Details

- raised the Quote field text to the same size scale as the other Personal Details value fields instead of keeping it 2 points smaller at each breakpoint
- kept the Quote field's italic presentation and auto-expanding behavior intact while only aligning its text sizing
- redeployed and verified the live site is serving the updated Quote field typography
## 2026-05-13 08:53 ET - Moved Bonus Advancements into the table's right scroll lane

- wrapped the full advancement table and bonus panel in one shared horizontal scroll container so the bonus section stays to the right of the table instead of overlapping it
- removed the old desktop width cap on the advancement section and gave the bonus panel its own fixed right column inside the shared scrollable layout
- kept the mobile breakpoint stacked so bonus advancements still drop underneath the main advancement table on narrow screens
## 2026-05-13 08:58 ET - Replaced the Teach bond action sidebar icon

- swapped the Teach bond action's old text glyph for a white graduation-cap SVG silhouette that matches the provided reference image more closely
- added SVG sizing rules for bond action symbols so icon-based actions render cleanly inside the existing black sidebar box
- redeployed and verified the live site is serving the new Teach bond action icon markup
## 2026-05-13 09:02 ET - Returned Bonus Advancements to a popout button

- removed the inline right-column bonus advancements layout from the advancement table and restored a `Bonus Advancements` button in the advancement summary header
- moved the existing bonus advancement cards back into the existing modal workflow so earned bonus choices open in a dedicated popout again
- kept the earned counter and live advancement state hooks intact while removing the overlap-prone inline desktop layout

### 2026-05-13 09:00 ET - Tightened the narrow mobile sheet shell
- Type: code change`r
- Summary: Added a dedicated sub-560px responsive pass for the selected dossier header, Personal Details, module tabs, and skill-column collapse logic so the phone-width sheet stops clipping off the right edge and drops to single-column skills earlier when space gets tight.
- Why: A fresh mobile/compressed-width audit showed the live sheet still holding too much horizontal width at phone sizes, especially around the dossier header, portrait/details row, tab strip, and skill clusters.
- Touched:
  - C:\Control Bot\cogs\altimit_site.py`r
- Verification:
  - C:\Python\python.exe -m py_compile C:\Control Bot\cogs\altimit_site.py`r
  - live local/public sheet screenshot checks at compressed widths after restart
  - http://127.0.0.1:8788/healthz`r
  - https://dawn.blurple-waffle.space/healthz`r

## 2026-05-13 09:18 ET - Replaced the blank Ability sidebar raster with inline SVG

- removed the fragile base64 image path for the Ability sidebar icon and replaced it with an inline rotary-phone SVG silhouette based on the provided reference
- switched the Ability attribute theme over to `icon_svg`, which uses the site's existing guaranteed inline icon render path instead of a decoded `img` source
- redeployed and verified the live site is serving inline Ability icon markup again

## 2026-05-13 09:31 ET - Added padding for the Ability phone icon

- widened the Ability sidebar rail slightly and reduced the rendered phone icon size so the handset no longer clips against the left and right edges
- added extra horizontal breathing room inside the phone SVG's viewBox so the full silhouette stays visible at the live sidebar size

## 2026-05-13 09:48 ET - Swapped the Ability icon to a handset silhouette

- reverted the temporary widened Ability sidebar rail back to its normal width
- replaced the rotary-phone silhouette with a simpler white handset icon based on the new reference image so the icon reads cleanly without cropping

## 2026-05-13 09:56 ET - Made expanded Technique cards show a hand cursor

- updated the open Technique accordion state so the summary panel, level panels, and visible copy fields all use a hand cursor
- kept the existing click-anywhere collapse behavior intact while making the full expanded card read as interactable

## 2026-05-13 10:02 ET - Reduced the Strain icon size

- shrank the Strain attribute icon from `40px` to `32px`, which is a 20% reduction from the previous live size
- left the surrounding Strain container layout unchanged so only the glyph itself scales down

## 2026-05-13 10:29 ET - Fixed onboarding step navigation for the `Test` draft

- promoted the onboarding ability-word helpers into shared page scope so the build shell no longer crashes when binding Step 1
- replaced the brittle `CSS.escape(...)` dependency in the onboarding/build selector path with a safe shared fallback helper
- verified the rendered `Test` onboarding draft now switches from `details` to `attributes` in the jsdom harness with no captured page-script errors

## 2026-05-13 10:46 ET - Rebuilt skill rank alignment lanes

- changed unstructured skill rows to use a shared measured name column and a shared metric lane per skill group so the `+X ✦✦✧` clusters stay horizontally aligned instead of drifting per row
- updated the single-column fallback check to look at the widest skill name and metric cluster in each group before collapsing narrow layouts
- redeployed and verified the live local character page is serving the new skill alignment CSS variables and group-alignment script

## 2026-05-13 11:02 ET - Tightened narrow Personal Details and cleaned advancement tier lock labels

- moved the `Quote` field into its own full-width row beneath the Personal Details fields and portrait so narrow layouts can keep a smaller portrait in the right column instead of dropping it underneath the text stack
- adjusted the sub-560px Personal Details layout to preserve a right-side portrait column longer while shrinking the image instead of forcing a one-column portrait stack
- stopped unlocked advancement tiers from showing `Locked` during live sync, and forced tier lock state to key off the character's actual tier value for render-time headers and cells

## 2026-05-13 11:08 ET - Enlarged Strain clock segments outward

- increased the Strain clock wedge outer radius by roughly 10% so each segment reads larger without moving the center face
- applied the same geometry change to both the server-rendered SVG and the live client-side redraw path so the clock stays consistent after interaction

## 2026-05-13 11:34 ET - Derived Tier from normal advancement count

- removed manual Tier editing from the class configuration create/edit forms and replaced it with a live derived Tier display that updates from `Advancement Count`
- changed class configuration load/save paths so stored class Tier is always recalculated from `1 + floor(normal advancements / 7)` instead of trusting a manual value
- updated character snapshot, directory card, dossier meta, and advancement-tier lock logic to resolve Tier from normal advancement totals rather than `record["Tier"]`
- updated onboarding defaults and draft record creation so the visible Tier display and newly created application records both derive Tier from normal starting advancements only
- kept bonus advancements out of the Tier formula entirely

## 2026-05-13 11:47 ET - Combined Character Ranks used and total into one chip

- collapsed the `Used` and `Total` pills in the Character Ranks header into one combined `X/Y Used` chip
- kept the existing rank-breakdown tooltip attached to the same header position
- made the combined pill span the old two-slot header lane so the layout anchor stays in the same place

## 2026-05-13 11:56 ET - Returned Character Ranks chip to normal width

- removed the forced full-lane span from the combined `X/Y Used` chip so it renders as a normal single-width header pill again

## 2026-05-13 12:03 ET - Let collapsed bond tags use lower-right space

- changed the collapsed/mobile bond card grid so the action buttons only occupy the top-right cell
- let the bond meta and tag row span the full card width underneath the buttons instead of reserving the lower-right area as empty action-column space

## 2026-05-13 12:09 ET - Pinned Personal Details quote block to its grid area

- assigned the Personal Details quote shell directly to the `quote` grid area so it cannot auto-place into the top of the section and overlap the fields or portrait

## 2026-05-13 12:14 ET - Moved Personal Details quote out of the profile grid

- removed the Quote block from inside the `profile-inline` layout so it now renders as its own full-width row underneath the fields and portrait
- kept the existing quote styling while preventing it from overlapping the top Personal Details fields

## 2026-05-13 12:21 ET - Split quote placement by Personal Details breakpoint

- restored the Quote block to the `profile-inline` grid for normal/two-column Personal Details layouts
- placed Quote under the left-side text fields beside the portrait at wider widths
- kept Quote as a full-width row underneath the image only at the narrower breakpoint where the Personal Details fields collapse to a single column

## 2026-05-13 12:27 ET - Fixed quote shell being reassigned to the fields area

- overrode the generic `profile-inline > .sheet-record.personal-sheet-record` placement rule so the quote shell can only occupy the dedicated `quote` grid area

## 2026-05-13 12:33 ET - Tightened quote spacing under Personal Details fields

- reduced the vertical gap between the main Personal Details field block and the Quote row so it matches the field-grid rhythm more closely

## 2026-05-13 12:39 ET - Matched Advancement Summary panel to normal container width/style

- resized the Advancement Summary column to the width of two advancement columns
- changed the summary header and outer panel shell off the accent-tinted special treatment and onto the normal advancement container styling

## 2026-05-13 12:46 ET - Unified skill-rank alignment across the whole section

- changed the Unstructured skill layout to compute one shared name-column width and one shared `+X / star` lane alignment across the entire skill section instead of per attribute group
- matched the gap between the rank pill and the first star to the same spacing used between the stars themselves
- tightened the reflow threshold so the skill groups fall back to single-column earlier, before names or metric lanes can crowd or overlap

## 2026-05-13 12:53 ET - Added compact no-stars skill fallback before single-column

- added a cramped-layout fallback that hides skill `✦✧` stars first so the Unstructured skill groups can preserve two-per-row longer at narrow widths
- only falls back to true single-column once the no-stars compact mode is also too narrow to keep names and metric lanes clean

## 2026-05-13 13:00 ET - Made hidden Unstructured tab layouts reflow after resize

- added a deferred Unstructured tab layout refresh path so viewport-dependent layouts are marked dirty when the page is resized while that tab is hidden
- when Unstructured is opened afterward, ability summary sizing, ability word pill wrapping, and skill-flow layout now re-run against the current viewport instead of stale hidden-tab widths

## 2026-05-13 14:02 ET - Added initial Item List system resource archive

- added a new `Item List` option under `System Resources`
- created a three-column item archive route with `Consumables` and `Paranatural Items` category buttons, a searchable second-column entry list, and a placeholder detail panel wired to the selected record
- populated paranatural item entries from tagged entity-database forum threads where available, including basic subtype and inferred 1-3 rank star presentation

## 2026-05-13 13:39 ET - Made structured stat cards collapse earlier instead of shrinking numeric values

- stopped the structured stat fitter from shrinking the main numeric values inside current, starting, and max metrics
- shortened the metric-label fallback ladder so `Current / Starting / Max` do not get driven as tiny before layout changes kick in
- added an earlier single-column fallback for the structured stat grid when cards cannot fit cleanly at the current width

## 2026-05-13 13:24 ET - Fixed onboarding archetype reload and technique preview rendering

- backfilled saved primary, secondary, and tertiary archetype selections from chosen techniques when reopened drafts came back with sparse archetype fields
- updated the onboarding technique preview to render the same stacked level blocks as the main sheet through the currently selected technique level instead of showing a simplified single-description preview
- made archetype select restoration case-insensitive and preserved the row preview reset path when a technique is removed

## 2026-05-13 13:08 ET - Fixed Bonus Advancements modal clipping and grouped learned-technique bonuses

- portaled the Bonus Advancements modal to `document.body` at init so tab or panel boundaries cannot clip it
- grouped the two `+1 Learned Technique Level` bonus advancements into one shared card with two buttons, matching the grouped skill-rank bonus layout

## 2026-05-13 12:31 ET - Replaced inline advancement fillers with a live summary column

- added a dedicated `Summary` column to the end of the main advancement grid instead of relying on the old per-cell `...` choice fillers
- built a live advancement summary panel that rolls up attribute boosts, extra outlooks, boons learned, technique levels, and character ranks, including bonus advancement effects
- hid the old main-grid static choice displays so the live summary column is now the visible overview for advancement selections

## 2026-05-13 12:48 ET - Grouped tertiary-attribute and skill-rank bonus advancements

- added grouped double-pip bonus cards so `+1 to Tertiary Attribute` can spend two separate tertiary-attribute picks side by side
- changed bonus `+1 Skill Rank` to use two separate pips, each granting `+1 Character Rank` and `+1` to the minimum skill-rank spend requirement
- wired bonus skill-rank picks to open a skill-only `Character Ranks` editor so reallocation can happen without exposing the Ability editor in that flow

## 2026-05-13 13:11 ET - Added rank-0 Ability support across onboarding and the owned sheet editor

- restyled Attribute Assignment rows with dark role selectors, non-italic attribute names, and inline attribute descriptions for Body, Talent, Spirit, and Mind
- renamed Step 4 to `Character Ranks`, combined the onboarding spent-cap display, and updated Ability / Skill pool labels to reflect the new optional Ability flow
- added full rank-0 Ability handling for onboarding and the owned `Character Ranks` editor, including `Supernatural Deafness` lock behavior, disabled Ability fields, and a skill-minimum fallback that consumes the full rank pool when Ability is disabled
- fixed rank-0 persistence by removing old `|| 1` fallbacks that were silently converting saved `0` ability ranks back into Rank I
- hid the main sheet Ability block whenever the effective Ability rank is `0`, including when that state comes from `Supernatural Deafness`

## 2026-05-13 13:16 ET - Expanded Manage Character and split chat portrait editing into its own sub-popout

- widened the `Manage Character` popout by about 30 percent to give the settings sections more room
- removed the old rename helper copy, added a `Program Class` dropdown with a `Change Character Program` action, and wired that save path through the manage-character backend
- moved the chat portrait uploader and preview out of the main manage panel into a dedicated `Update Chat Portrait` sub-popout to free up space in the main control view

## 2026-05-13 13:44 ET - Repaired advancement choice flow, tier unlock rules, and boon/outlook hover summaries

- changed boon/outlook advancement hover text to live on the selected diamond itself, with compact `Learned Secondary Outlook ...` / `Learned Tertiary Outlook ...` / `Learned Boon ...` summaries instead of description copy
- made the boon/outlook root choice label say `Secondary` or `Tertiary` based on the character's current outlook count instead of the old hardcoded `Secondary/Tertiary` wording
- rebuilt `+1 Technique Level or +1 to Highest Attribute (costs 2)` so `Highest Attribute` is only available on the first pick in a pair, snapshots a tied highest-attribute choice when needed, disables the sibling slot after a highest-attribute pick, and stops reopening the same selected slot as a technique picker
- changed advancement tier unlock logic so only Tier I starts open and each later tier unlocks only after 7 points are spent in the previous tier, both in the rendered shell and in the live client-side lock state

## 2026-05-13 14:02 ET - Converted advancement popouts to staged submit flows

- changed advancement choice popouts so `+1 to an Attribute`, `+1 Character Rank`, and `+1 Technique Level or +1 to Highest Attribute (costs 2)` no longer auto-commit on button click and now require an explicit submit
- updated action ordering so first-step advancement popouts hide `Go Back`, keep `Cancel` last, and use `Submit` before `Cancel` on one-step flows
- rebuilt the `+1 Technique Level or +1 to Highest Attribute (costs 2)` overlay into a two-step flow with `Next` on the first page, `Go Back` before `Submit` on the second page, and a helper warning when the highest-attribute option is available
- added a confirmation popout for `+1 Character Rank` that warns the advancement cannot be refunded from that prompt after submit

## 2026-05-13 14:18 ET - Unified advancement popout controls and hardened row grouping

- added a top-right `X` close control to advancement popouts and made it behave exactly like `Cancel`, closing without spending or changing the advancement
- standardized advancement popout action order to `Next/Submit`, then `Go Back`, then `Cancel`, while keeping `Go Back` hidden on the first page of each flow
- kept advancement option clicks as staging-only actions so choices do not lock in until `Submit` is pressed
- hardened consolidated advancement row grouping so duplicate `+1 to an Attribute` entries merge into one stacked row even if their metadata differs slightly

## 2026-05-13 14:23 ET - Fixed stale advancement selected counts on live character sheets

- repaired a normalization bug that was writing the class advancement maximum into `advancement_summary.total`, which made untouched sheets like June Valentine display `14/14` selected even with no chosen advancement markers
- changed live sheet rendering to derive the selected advancement total from the actual advancement-row markers instead of trusting stale summary text
- disabled local advancement-shell storage on the main character sheet so refreshes stay server-first for advancement state
- ran a one-time database repair over existing site profiles to recompute stale advancement summary totals and tier-progress values from their saved advancement rows

## 2026-05-13 14:27 ET - Removed character-sheet tab handoff animation

- removed the custom tab enter/exit animation from the character sheet and restored direct tab switching so the sheet feels simpler again while motion patterns are reevaluated later

## 2026-05-13 14:31 ET - Disabled soft route transitions after live navigation freeze

- disabled the global soft page-transition interception for normal internal links after the site started getting stuck on exit-transition states from the main menu
- restored plain browser navigation for those routes so the board remains usable while the route-transition system is reevaluated

