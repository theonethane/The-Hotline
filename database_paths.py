from __future__ import annotations

import shutil
from pathlib import Path


def _resolve_base_dir() -> Path:
    candidates = [
        Path(r"C:\Control Bot"),
        Path(r"C:\ControlBot"),
        Path(__file__).resolve().parent,
    ]
    for candidate in candidates:
        if (candidate / "control-bot.py").exists() or (candidate / "altimit_preview_server.py").exists():
            return candidate
    return Path(__file__).resolve().parent


BASE_DIR = _resolve_base_dir()
DATABASES_DIR = BASE_DIR / "databases"
DATABASES_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_database(filename: str, *legacy_candidates: Path) -> str:
    target = DATABASES_DIR / filename
    if not target.exists():
        for candidate in legacy_candidates:
            try:
                legacy_path = Path(candidate)
            except TypeError:
                continue
            if not legacy_path.exists() or legacy_path.resolve() == target.resolve():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(legacy_path), str(target))
            break
    return str(target)


ALTIMIT_SITE_STORAGE_DB = _resolve_database(
    "altimit_site_storage.db",
    BASE_DIR / "altimit_site_storage.db",
)
POST_STORAGE_DB = _resolve_database(
    "post_storage.db",
    BASE_DIR / "post_storage.db",
)
GM_BINDER_DB = _resolve_database(
    "gm_binder.db",
    BASE_DIR / "gm_binder.db",
)
REFERENCE_DATA_DB = _resolve_database(
    "reference_data.db",
    BASE_DIR / "reference_data.db",
)
CONFIG_STORAGE_DB = _resolve_database(
    "config_storage.db",
)
LOCAL_SHEETS_DB = _resolve_database(
    "local_sheets.db",
)
STORY_ARC_STORAGE_DB = _resolve_database(
    "story_arc_storage.db",
    BASE_DIR / "story_arc_storage.db",
)
CHARACTER_V2_DAWN_CHARACTERS_DB = _resolve_database(
    "character_v2_dawn_characters.db",
    BASE_DIR / "cogs" / "character_v2_dawn" / "character_v2_dawn_characters.db",
)
CHARACTER_V2_DAWN_COMBAT_DB = _resolve_database(
    "character_v2_dawn_combat.db",
    BASE_DIR / "cogs" / "character_v2_dawn" / "character_v2_dawn_combat.db",
)
CHARACTER_V2_DAWN_NPCS_DB = _resolve_database(
    "character_v2_dawn_npcs.db",
    BASE_DIR / "cogs" / "character_v2_dawn" / "character_v2_dawn_npcs.db",
)
CHARACTER_V2_DAWN_TECHNIQUES_DB = _resolve_database(
    "character_v2_dawn_techniques.db",
    BASE_DIR / "cogs" / "character_v2_dawn" / "character_v2_dawn_techniques.db",
)

# Keep the repo tidy by relocating legacy/unused DB files too.
UNUSED_CHARACTERS_DB = _resolve_database(
    "characters.db",
    BASE_DIR / "characters.db",
)
UNUSED_CONTROL_DB = _resolve_database(
    "control.db",
    BASE_DIR / "control.db",
)
UNUSED_DAWN_TECHNIQUE_STORAGE_DB = _resolve_database(
    "technique_storage.db",
    BASE_DIR / "cogs" / "character_v2_dawn" / "technique_storage.db",
)
