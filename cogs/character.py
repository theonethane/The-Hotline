import os
import re
import tempfile
import time
import json
import asyncio
import urllib.error
import urllib.request
from datetime import datetime
from typing import Optional
import nextcord
from nextcord.ext import commands
from branding import fbc_logo
from character_storage import (
    CHARACTER_HEADERS as FULL_CHARACTER_HEADERS,
    delete_character_record as delete_character_record_local,
    get_character_private_profile as get_character_private_profile_local,
    list_character_records as list_character_records_local,
    rename_character_private_profile as rename_character_private_profile_local,
    upsert_character_record as upsert_character_record_local,
    upsert_character_private_profile as upsert_character_private_profile_local,
)
from character_repository import (
    get_character_core,
    init_character_repository,
    list_character_cores,
    list_owned_character_cores,
)
from config_storage import (
    get_class_configurations as get_config_class_configurations,
    get_current_group as get_config_current_group,
    get_tier_for_group as get_config_tier_for_group,
)
from cogs.post_storage import rename_source_character as rename_post_source_character
from gm_binder_storage import upsert_section as upsert_binder_section
from local_character_sheet import character_sheet
from utils.sheets import upload_to_imgur, SUPPORTED_FILE_TYPES, convert_webp_to_png

DEFAULT_CHARACTER_IMAGE_URL = "https://placehold.co/600x400/png?text=Character+Image"
MEMBER_ROLE_ID = 1488146586755272734     #Active Agents
DIRECTOR_ROLE_ID = 1488146586755272738
CHARACTER_DATABASE_FORUM_CHANNEL_ID = 1488146588458287221
EMBED_COLOR = 0xFF0000
CACHE_TTL_SECONDS = 30.0
METADATA_CACHE_TTL_SECONDS = 300.0
RUNTIME_OPENAI_ENV_PATH = r"C:\Control Bot\runtime\openai.env"

CLASSIFICATION_OPTIONS = [
    "Agent",
    "Civilian",
    "Contractor",
    "Researcher",
    "Security",
    "Detainee"]

STATUS_OPTIONS = ["Active", "Retired", "Deceased", "MIA"]

HEADERS = list(FULL_CHARACTER_HEADERS)

_CHARACTER_RECORDS_CACHE: list[dict] = []
_CHARACTER_RECORDS_CACHE_AT: float = 0.0
_DEFAULT_GROUP_CACHE: str = ""
_DEFAULT_GROUP_CACHE_AT: float = 0.0
_TIER_BY_GROUP_CACHE: dict[str, int] = {}
_TIER_BY_GROUP_CACHE_AT: float = 0.0
_THREAD_DISPLAY_CACHE: dict[str, tuple[float, str]] = {}


def invalidate_character_record_cache():
    global _CHARACTER_RECORDS_CACHE, _CHARACTER_RECORDS_CACHE_AT
    _CHARACTER_RECORDS_CACHE = []
    _CHARACTER_RECORDS_CACHE_AT = 0.0


def ensure_headers():
    row = character_sheet.row_values(1)
    if row != HEADERS:
        end_col = chr(64 + len(HEADERS))
        if len(HEADERS) > 26:
            end_col = ""
            index = len(HEADERS)
            while index > 0:
                index, remainder = divmod(index - 1, 26)
                end_col = chr(65 + remainder) + end_col
        character_sheet.update(
            f"A1:{end_col}1",
            [HEADERS],
            value_input_option="USER_ENTERED",
        )


def _selected_option_value(interaction: nextcord.Interaction, option_name: str) -> str:
    namespace_value = ""
    if hasattr(interaction, "namespace"):
        namespace_value = str(getattr(interaction.namespace, option_name, "") or "").strip()
        if namespace_value:
            return namespace_value

    data = getattr(interaction, "data", None) or {}
    for option in data.get("options", []) or []:
        if str(option.get("name", "")) == option_name:
            return str(option.get("value", "") or "").strip()
    return ""


def get_default_group() -> str:
    global _DEFAULT_GROUP_CACHE, _DEFAULT_GROUP_CACHE_AT
    now = time.time()
    if _DEFAULT_GROUP_CACHE and now - _DEFAULT_GROUP_CACHE_AT < METADATA_CACHE_TTL_SECONDS:
        return _DEFAULT_GROUP_CACHE
    _DEFAULT_GROUP_CACHE = get_config_current_group("A").strip() or "A"
    _DEFAULT_GROUP_CACHE_AT = now
    return _DEFAULT_GROUP_CACHE


def get_tier_for_group(group_name: str) -> int:
    global _TIER_BY_GROUP_CACHE, _TIER_BY_GROUP_CACHE_AT
    now = time.time()
    target = (group_name or "").strip().lower()
    if _TIER_BY_GROUP_CACHE and now - _TIER_BY_GROUP_CACHE_AT < METADATA_CACHE_TTL_SECONDS:
        return _TIER_BY_GROUP_CACHE.get(target, 1)

    tier_map: dict[str, int] = {}
    for entry in get_config_class_configurations().values():
        current_group = str((entry or {}).get("group_value", "")).strip()
        if not current_group:
            continue
        tier_map[current_group.casefold()] = get_config_tier_for_group(current_group, 1)
    if target and target not in tier_map:
        tier_map[target] = get_config_tier_for_group(group_name, 1)

    _TIER_BY_GROUP_CACHE = tier_map
    _TIER_BY_GROUP_CACHE_AT = now
    return _TIER_BY_GROUP_CACHE.get(target, 1)


def _legacy_character_record_map() -> dict[str, dict]:
    records = list_character_records_local()
    return {
        str(record.get("Name", "")).strip().casefold(): dict(record)
        for record in records
        if str(record.get("Name", "")).strip()
    }


def _core_to_character_record(core: dict, legacy_record: dict | None = None) -> dict:
    legacy = dict(legacy_record or {})
    today = datetime.now().date()
    group_value = str(core.get("group_value", "")).strip() or str(legacy.get("Group", "")).strip() or get_default_group()
    return {
        "Owner": str(core.get("owner_id", "")).strip() or str(legacy.get("Owner", "")).strip(),
        "Name": str(core.get("name", "")).strip() or str(legacy.get("Name", "")).strip(),
        "Codename": str(core.get("codename", "")).strip() or str(legacy.get("Codename", "N/A")).strip() or "N/A",
        "Age": str(core.get("age_text", "")).strip() or str(legacy.get("Age", "")).strip(),
        "Tier": int(core.get("tier", 1) or 1),
        "Classification": str(core.get("classification", "")).strip() or str(legacy.get("Classification", "Agent")).strip() or "Agent",
        "Status": str(core.get("status_text", "")).strip() or str(legacy.get("Status", "Active")).strip() or "Active",
        "Image": str(core.get("primary_portrait_url", "")).strip() or str(legacy.get("Image", DEFAULT_CHARACTER_IMAGE_URL)).strip() or DEFAULT_CHARACTER_IMAGE_URL,
        "Mission Count": legacy.get("Mission Count", 0),
        "Last Mission": legacy.get("Last Mission", today),
        "Group": group_value,
        "Character Sheet": str(legacy.get("Character Sheet", "")).strip(),
        "Character Thread": str(legacy.get("Character Thread", "")).strip(),
        "Embed Color": str(legacy.get("Embed Color", "#FF0000")).strip() or "#FF0000",
        "Influence": int(core.get("influence", 1) or 1),
        "Character ID": str(core.get("legacy_character_id", "")).strip() or str(legacy.get("Character ID", "")).strip(),
    }


def get_all_character_records() -> list[dict]:
    global _CHARACTER_RECORDS_CACHE, _CHARACTER_RECORDS_CACHE_AT
    init_character_repository()
    legacy_by_name = _legacy_character_record_map()
    records = [
        _core_to_character_record(core, legacy_by_name.get(str(core.get("name", "")).strip().casefold()))
        for core in list_character_cores()
    ]
    known_names = {str(record.get("Name", "")).strip().casefold() for record in records if str(record.get("Name", "")).strip()}
    for name_key, legacy in legacy_by_name.items():
        if name_key in known_names:
            continue
        records.append(dict(legacy))
    records.sort(key=lambda r: str(r.get("Name", "")).strip().lower())
    _CHARACTER_RECORDS_CACHE = [dict(record) for record in records]
    _CHARACTER_RECORDS_CACHE_AT = time.time()
    return [dict(record) for record in _CHARACTER_RECORDS_CACHE]


def get_owned_characters(user_id: int) -> list[dict]:
    init_character_repository()
    legacy_by_name = _legacy_character_record_map()
    owned = [
        _core_to_character_record(core, legacy_by_name.get(str(core.get("name", "")).strip().casefold()))
        for core in list_owned_character_cores(user_id)
    ]
    owned.sort(key=lambda r: str(r.get("Name", "")).strip().lower())
    return owned


def user_is_director(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(role.id == DIRECTOR_ROLE_ID for role in member.roles)


def user_has_command_access(member: nextcord.abc.User | nextcord.Member) -> bool:
    if not isinstance(member, nextcord.Member):
        return False
    return any(role.id in {MEMBER_ROLE_ID, DIRECTOR_ROLE_ID} for role in member.roles)


def get_manageable_characters(member: nextcord.abc.User | nextcord.Member) -> list[dict]:
    if user_is_director(member):
        return get_all_character_records()
    return get_owned_characters(member.id)


def find_character_row_for_actor(actor: nextcord.abc.User | nextcord.Member, name: str) -> tuple[int | None, dict | None]:
    if user_is_director(actor):
        return find_any_character_row(name)
    return find_owned_character_row(actor.id, name)


def get_all_character_names() -> list[str]:
    records = get_all_character_records()
    return [
        str(record.get("Name", "")).strip()
        for record in records
        if str(record.get("Name", "")).strip()
    ]


def is_valid_url(value: str) -> bool:
    return bool(re.match(r"^https?://", value.strip(), re.IGNORECASE))


def extract_character_thread_id(value: str) -> int | None:
    value = (value or "").strip()
    if not value:
        return None

    mention_match = re.fullmatch(r"<#(\d+)>", value)
    if mention_match:
        return int(mention_match.group(1))

    if value.isdigit():
        return int(value)

    url_match = re.match(r"^https?://(?:canary\.)?discord\.com/channels/(\d+)/(\d+)(?:/(\d+))?/?$", value, re.IGNORECASE)
    if url_match:
        return int(url_match.group(2))

    return None


def build_thread_url(guild_id: int, thread_id: int) -> str:
    return f"https://discord.com/channels/{guild_id}/{thread_id}"


async def resolve_character_thread(bot, guild: nextcord.Guild, value: str) -> tuple[bool, str, str]:
    thread_id = extract_character_thread_id(value)
    if not thread_id:
        return False, "Please send a valid thread ID, thread mention, or Discord thread link.", ""

    try:
        channel = guild.get_channel(thread_id) or await bot.fetch_channel(thread_id)
    except Exception:
        return False, "I couldn't find that thread.", ""

    if not isinstance(channel, nextcord.Thread):
        return False, "That link does not point to a thread.", ""

    if channel.parent_id != CHARACTER_DATABASE_FORUM_CHANNEL_ID:
        return False, "That thread must be from the character database forum channel.", ""

    return True, channel.name, build_thread_url(guild.id, channel.id)


def build_default_data(user_id: int, name: str) -> dict:
    today = datetime.now().date()
    group_name = get_default_group()
    tier_value = get_tier_for_group(group_name)

    return {
        "Owner": str(user_id),
        "Name": name.strip(),
        "Codename": "N/A",
        "Age": "",
        "Tier": tier_value,
        "Classification": "Agent",
        "Status": "Active",
        "Image": DEFAULT_CHARACTER_IMAGE_URL,
        "Mission Count": 0,
        "Last Mission": today,
        "Group": group_name,
        "Character Sheet": "",
        "Character Thread": "",
        "Embed Color": "#FF0000",
        "Influence": 1,
        "Character Thread Display": "Not set",
    }


def derive_character_tier(group_value: object) -> int:
    group_name = str(group_value or "").strip() or get_default_group()
    return int(get_tier_for_group(group_name) or 1)


def find_owned_character_row(user_id: int, name: str) -> tuple[int | None, dict | None]:
    target_owner = str(user_id).strip()
    target_name = (name or "").strip().lower()

    record = None
    for owned in get_owned_characters(user_id):
        row_name = str(owned.get("Name", "")).strip().lower()
        if row_name == target_name:
            record = dict(owned)
            break
    if record is not None:
        return None, record

    ensure_headers()
    try:
        records = character_sheet.get_all_records()
    except Exception:
        return None, None
    for index, sheet_record in enumerate(records, start=2):
        row_owner = str(sheet_record.get("Owner", "")).strip()
        row_name = str(sheet_record.get("Name", "")).strip().lower()
        if row_owner == target_owner and row_name == target_name:
            return index, (record or sheet_record)

    return None, record


def find_any_character_row(name: str) -> tuple[int | None, dict | None]:
    target_name = (name or "").strip().lower()

    record = None
    core = get_character_core(name)
    if core is not None:
        record = _core_to_character_record(core, _legacy_character_record_map().get(str(core.get("name", "")).strip().casefold()))
        return None, dict(record)

    ensure_headers()
    try:
        records = character_sheet.get_all_records()
    except Exception:
        return None, None
    for index, sheet_record in enumerate(records, start=2):
        row_name = str(sheet_record.get("Name", "")).strip().lower()
        if row_name == target_name:
            return index, (record or sheet_record)

    return None, record


def find_existing_edit_row(owner_id: str, original_name: str, data: dict) -> int | None:
    ensure_headers()
    target_owner = str(owner_id or "").strip()
    target_name = str(original_name or "").strip().lower()
    target_thread = str(data.get("Character Thread", "")).strip()
    target_sheet = str(data.get("Character Sheet", "")).strip()

    records = character_sheet.get_all_records()
    for index, sheet_record in enumerate(records, start=2):
        row_owner = str(sheet_record.get("Owner", "")).strip()
        row_name = str(sheet_record.get("Name", "")).strip().lower()
        row_thread = str(sheet_record.get("Character Thread", "")).strip()
        row_sheet = str(sheet_record.get("Character Sheet", "")).strip()

        if row_owner == target_owner and row_name == target_name:
            return index
        if row_owner == target_owner and target_thread and row_thread == target_thread:
            return index
        if row_owner == target_owner and target_sheet and row_sheet == target_sheet:
            return index

    for index, sheet_record in enumerate(records, start=2):
        row_name = str(sheet_record.get("Name", "")).strip().lower()
        if row_name == target_name:
            return index

    return None


def delete_character_row(row_number: int | None) -> bool:
    if not row_number:
        return False
    record = None
    try:
        record = character_sheet.row_values(row_number)
    except Exception:
        record = None
    character_sheet.delete_rows(row_number)
    if record and len(record) >= 2:
        delete_character_record_local(str(record[1]), delete_sheet=False)
    invalidate_character_record_cache()
    return True


def delete_owned_character_row(user_id: int, name: str) -> bool:
    row_number, _record = find_owned_character_row(user_id, name)
    if not row_number:
        return False
    character_sheet.delete_rows(row_number)
    delete_character_record_local(name, delete_sheet=False)
    invalidate_character_record_cache()
    return True


def upsert_character_row(
    data: dict,
    original_name: str | None = None,
    force_row_number: int | None = None,
) -> tuple[str, int]:
    """
    Update an existing row when force_row_number is supplied.
    Otherwise, update an existing owned row when original_name is supplied and found.
    Otherwise append a new row.
    Returns (mode, row_number).
    """
    ensure_headers()

    owner_id = str(data["Owner"]).strip()
    new_name = str(data["Name"]).strip()
    original_name_clean = str(original_name or "").strip()
    lookup_name = original_name if original_name is not None else data["Name"]
    row_number = force_row_number
    if row_number is None:
        row_number, _existing = find_owned_character_row(int(owner_id), lookup_name)
    if original_name is not None and row_number is None:
        row_number = find_existing_edit_row(owner_id, original_name_clean or lookup_name, data)

    row_values = [
        str(data["Owner"]),
        str(data["Name"]),
        str(data["Codename"]),
        str(data["Age"]),
        str(data["Tier"]),
        str(data["Classification"]),
        str(data["Status"]),
        str(data["Image"]),
        str(data["Mission Count"]),
        str(data["Last Mission"]),
        str(data["Group"]),
        str(data.get("Character Sheet", "")),
        str(data.get("Character Thread", "")),
        str(data.get("Embed Color", "#FF0000")),
        str(data.get("Influence", 1) or 1),
    ]

    if row_number:
        character_sheet.update(
            f"A{row_number}:O{row_number}",
            [row_values],
            value_input_option="USER_ENTERED",
        )
        if original_name_clean and original_name_clean.lower() != new_name.lower():
            delete_character_record_local(original_name_clean)
            rename_post_source_character(int(owner_id), original_name_clean, new_name)
        upsert_character_record_local(data)
        invalidate_character_record_cache()
        return "updated", row_number

    if original_name is not None:
        raise ValueError("I couldn't locate the existing character row to update.")

    character_sheet.append_row(row_values, value_input_option="USER_ENTERED")
    upsert_character_record_local(data)
    invalidate_character_record_cache()
    return "created", len(character_sheet.get_all_values())


def validate_name(value: str) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        return False, "Name is required."
    return True, value


def validate_codename(value: str) -> tuple[bool, str]:
    value = value.strip()
    return True, value or "N/A"


def validate_age(value) -> tuple[bool, int | str]:
    if value is None:
        return False, "Age is required."

    value = str(value).strip()

    if not value:
        return False, "Age is required."
    if not value.isdigit():
        return False, "Age must be a number."

    numeric = int(value)

    if numeric < 18:
        return False, "Character age must be at least 18."

    return True, numeric


def validate_tier(value) -> tuple[bool, int | str]:
    try:
        numeric = int(value)
    except (TypeError, ValueError):
        return False, "Tier must be a number."
    if numeric < 1 or numeric > 7:
        return False, "Tier must be between 1 and 7."
    return True, numeric


def validate_classification(value: str) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        return False, "Classification is required."
    return True, value


def validate_status(value: str) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        return False, "Status is required."
    return True, value


def validate_mission_count(value) -> tuple[bool, int | str]:
    value = str(value or "").strip()
    if not value:
        return False, "Mission Count is required."
    if not value.isdigit():
        return False, "Mission Count must be a number."
    numeric = int(value)
    if numeric < 0:
        return False, "Mission Count cannot be below 0."
    return True, numeric


def validate_image(value: str) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        return True, DEFAULT_CHARACTER_IMAGE_URL
    if not is_valid_url(value):
        return False, "Image must be a valid URL."
    return True, value


def validate_character_sheet(value: str, required: bool = False) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        if required:
            return False, "Character Sheet link is required."
        return True, ""
    if not is_valid_url(value):
        return False, "Character Sheet must be a valid URL."
    return True, value


def validate_character_thread(value: str, required: bool = False) -> tuple[bool, str]:
    value = value.strip()
    if not value:
        if required:
            return False, "Thread Link is required."
        return True, ""
    if not is_valid_url(value):
        return False, "Character Thread must be a valid Discord thread URL."
    return True, value


def owner_mention(owner_id: str) -> str:
    owner_id = str(owner_id).strip()
    return f"<@{owner_id}>" if owner_id.isdigit() else (owner_id or "Unknown")


class ExpiringMessageView(nextcord.ui.View):
    def __init__(self, *, timeout: float = 3600):
        super().__init__(timeout=timeout)
        self.message: Optional[nextcord.Message] = None

    async def on_timeout(self):
        if self.message is None:
            return
        try:
            await self.message.edit(view=None)
        except Exception:
            pass


def format_character_thread_display(value: str) -> str:
    value = str(value or "").strip()
    if not value:
        return "Not set"

    thread_id = extract_character_thread_id(value)
    display_name = f"Thread {thread_id}" if thread_id else "Database Entry"

    url_match = re.match(r"^https?://(?:canary\.)?discord\.com/channels/\d+/(\d+)(?:/\d+)?/?$", value, re.IGNORECASE)
    if url_match:
        display_name = f"Thread {url_match.group(1)}"

    return f"[{display_name}]({value})"


async def format_character_thread_display_with_name(bot, guild: nextcord.Guild | None, value: str) -> str:
    value = str(value or "").strip()
    if not value:
        return "Not set"

    cached = _THREAD_DISPLAY_CACHE.get(value)
    now = time.time()
    if cached and now - cached[0] < METADATA_CACHE_TTL_SECONDS:
        return cached[1]

    thread_id = extract_character_thread_id(value)
    if thread_id and guild is not None:
        try:
            channel = guild.get_channel(thread_id) or await bot.fetch_channel(thread_id)
            if isinstance(channel, nextcord.Thread):
                result = f"[{channel.name}]({value})"
                _THREAD_DISPLAY_CACHE[value] = (now, result)
                return result
        except Exception:
            pass

    result = format_character_thread_display(value)
    _THREAD_DISPLAY_CACHE[value] = (now, result)
    return result


def build_character_view_embed(record: dict) -> nextcord.Embed:
    name = str(record.get("Name", "")).strip() or "Unnamed"
    codename = str(record.get("Codename", "")).strip() or "N/A"
    age = str(record.get("Age", "")).strip() or "N/A"
    tier = str(record.get("Tier", "")).strip() or "N/A"
    classification = str(record.get("Classification", "")).strip() or "N/A"
    status = str(record.get("Status", "")).strip() or "N/A"
    mission_count = str(record.get("Mission Count", "")).strip() or "0"
    last_mission = str(record.get("Last Mission", "")).strip() or "N/A"
    group = str(record.get("Group", "")).strip() or "N/A"
    image_url = str(record.get("Image", "")).strip()
    owner = owner_mention(record.get("Owner", ""))

    embed = nextcord.Embed(
        color=EMBED_COLOR,
    )

    embed.set_author(
        name=f"⠀🗀⠀{name.upper()}",
        icon_url=fbc_logo,
    )

    embed.add_field(
        name="⠀‣⠀⠀FBC // PERSONNEL FILE",
        value=(
            "```ini\n"
            f"TIER     = {tier} {classification.upper()}\n"
            f"CODENAME = {codename.upper()}\n"
            f"GROUP    = {group}\n"
            f"AGE      = {age}\n"
            f"STATUS   = {status.upper()}\n"
            "```"
        ),
        inline=False,
    )

    divider = "━━━━━━━━━━━━━━━━━━"
    embed.add_field(name=" ", value=divider, inline=False)

    embed.add_field(
        name="⠀‣⠀SERVICE RECORD",
        value=(
            "```ini\n"
            f"MISSION_COUNT = {mission_count}\n"
            f"LAST_MISSION  = {last_mission}\n"
            "```"
        ),
        inline=False,
    )

    if image_url:
        embed.set_thumbnail(url=image_url)

    embed.add_field(
        name=" ",
        value=f"-# Registered to {owner}",
        inline=False,
    )

    return embed


def _clean_rp_fragment(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    value = re.sub(r"^[>\-\*\u2022\s]+", "", value).strip()
    value = re.sub(r"^\d+[\).\-\s]+", "", value).strip()
    value = re.sub(r"\s+", " ", value).strip(" -:\t")
    return value


def _extract_rp_answer_fragments(raw_responses: str) -> list[str]:
    raw = str(raw_responses or "").replace("\r", "\n")
    if not raw.strip():
        return []
    fragments: list[str] = []
    for raw_line in raw.splitlines():
        line = _clean_rp_fragment(raw_line)
        if not line:
            continue
        if ":" in line:
            left, right = [part.strip() for part in line.split(":", 1)]
            if right and len(left) <= 80 and len(right.split()) >= 3:
                fragments.append(right)
                continue
        if re.match(r"(?i)^(q(uestion)?|prompt)\b", line) and len(line.split()) <= 12:
            continue
        if line.endswith("?") and len(line.split()) <= 14:
            continue
        fragments.append(line)
    deduped: list[str] = []
    seen: set[str] = set()
    for fragment in fragments:
        normalized = re.sub(r"[^a-z0-9]+", " ", fragment.lower()).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(fragment)
    return deduped


def _finalize_summary_sentence(text: str) -> str:
    value = _clean_rp_fragment(text)
    if not value:
        return ""
    value = value.rstrip(" .;,:")
    if not value:
        return ""
    if value[-1] not in ".!?":
        value = f"{value}."
    return value


def _indefinite_article(text: str) -> str:
    value = str(text or "").strip().lower()
    if not value:
        return "a"
    return "an" if value[0] in {"a", "e", "i", "o", "u"} else "a"


def _load_runtime_key_values(path: str) -> dict[str, str]:
    target = str(path or "").strip()
    if not target or not os.path.exists(target):
        return {}
    values: dict[str, str] = {}
    try:
        with open(target, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = str(raw_line or "").strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                normalized_key = str(key or "").strip()
                normalized_value = str(value or "").strip().strip('"').strip("'")
                if normalized_key:
                    values[normalized_key] = normalized_value
    except Exception:
        return {}
    return values


def _runtime_setting(name: str, default: str = "") -> str:
    env_value = str(os.environ.get(name, "") or "").strip()
    if env_value:
        return env_value
    runtime_values = _load_runtime_key_values(RUNTIME_OPENAI_ENV_PATH)
    runtime_value = str(runtime_values.get(name, "") or "").strip()
    if runtime_value:
        return runtime_value
    return str(default or "")


def generate_character_summary(record: dict, rp_answers: dict) -> str:
    name = str(record.get("Name", "")).strip() or "This character"
    codename = str(record.get("Codename", "")).strip()
    classification = str(record.get("Classification", "")).strip()
    status = str(record.get("Status", "")).strip()
    raw_responses = str((rp_answers or {}).get("responses", "")).strip()

    intro_bits = [name]
    if codename and codename.upper() != "N/A":
        intro_bits.append(f"known as {codename}")
    if status and classification:
        status_phrase = f"{status.lower()} {classification.lower()}".strip()
        intro_bits.append(f"is {_indefinite_article(status_phrase)} {status_phrase}")
    elif status:
        intro_bits.append(f"is {status.lower()}")
    elif classification:
        intro_bits.append(f"is {_indefinite_article(classification)} {classification.lower()}")
    intro_sentence = _finalize_summary_sentence(", ".join(intro_bits[:2]) + (f" {intro_bits[2]}" if len(intro_bits) > 2 else ""))

    fragments = _extract_rp_answer_fragments(raw_responses)
    if not fragments:
        return intro_sentence or f"{name} is an operative with a story still taking shape."

    selected_fragments: list[str] = []
    total_chars = 0
    for fragment in fragments:
        cleaned = _clean_rp_fragment(fragment)
        if len(cleaned.split()) < 3:
            continue
        if total_chars >= 360:
            break
        selected_fragments.append(cleaned)
        total_chars += len(cleaned)
        if len(selected_fragments) >= 4:
            break

    if not selected_fragments:
        selected_fragments = fragments[:3]

    summary_body = " ".join(
        _finalize_summary_sentence(fragment)
        for fragment in selected_fragments
        if fragment
    ).strip()
    summary_body = re.sub(r"\s+", " ", summary_body).strip()
    if intro_sentence and summary_body:
        return f"{intro_sentence} {summary_body}".strip()
    if intro_sentence:
        return intro_sentence
    return summary_body or f"{name} is an operative with a story still taking shape."


def _extract_openai_output_text(payload: dict) -> str:
    direct_text = str(payload.get("output_text", "") or "").strip()
    if direct_text:
        return direct_text
    output_items = list(payload.get("output", []) or [])
    chunks: list[str] = []
    for item in output_items:
        if not isinstance(item, dict):
            continue
        for content in list(item.get("content", []) or []):
            if not isinstance(content, dict):
                continue
            text_value = str(content.get("text", "") or "").strip()
            if text_value:
                chunks.append(text_value)
    return " ".join(chunks).strip()


def _request_openai_character_summary(record: dict, rp_answers: dict) -> str:
    api_key = _runtime_setting("OPENAI_API_KEY")
    if not api_key:
        return ""

    model = _runtime_setting("OPENAI_CHARACTER_SUMMARY_MODEL", "gpt-4.1-mini")
    timeout_seconds = max(5, int(_runtime_setting("OPENAI_CHARACTER_SUMMARY_TIMEOUT", "30") or "30"))
    name = str(record.get("Name", "")).strip() or "Unknown Character"
    codename = str(record.get("Codename", "")).strip()
    classification = str(record.get("Classification", "")).strip()
    status = str(record.get("Status", "")).strip()
    raw_responses = str((rp_answers or {}).get("responses", "")).strip()
    if not raw_responses:
        return ""

    system_prompt = (
        "You summarize pasted RP questionnaires into a single short character profile paragraph for an internal GM binder. "
        "Write 3 to 5 concise sentences in plain text. Do not quote the questionnaire. Do not mention questionnaires, prompts, or that this is a summary. "
        "Focus on the character's core concept, personality, motivation, conflict, and notable interpersonal dynamic if present. "
        "Keep it clinical and readable for staff reference."
    )
    user_prompt = (
        f"Character name: {name}\n"
        f"Codename: {codename or 'N/A'}\n"
        f"Classification: {classification or 'N/A'}\n"
        f"Status: {status or 'N/A'}\n\n"
        f"Completed RP questions:\n{raw_responses}"
    )
    payload = {
        "model": model,
        "input": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_output_tokens": 220,
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        body = response.read().decode("utf-8")
    parsed = json.loads(body)
    return _extract_openai_output_text(parsed)


async def generate_character_summary_with_openai(record: dict, rp_answers: dict) -> str:
    try:
        generated = await asyncio.to_thread(_request_openai_character_summary, record, rp_answers)
    except Exception as exc:
        print(f"Character RP summary generation failed: {exc}")
        generated = ""
    cleaned = " ".join(str(generated or "").split()).strip()
    if cleaned:
        return cleaned
    return generate_character_summary(record, rp_answers)


class NameModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Set Name")
        self.parent_view = parent_view
        self.name_input = nextcord.ui.TextInput(
            label="Name",
            default_value=parent_view.data["Name"],
            required=True,
            max_length=100,
            placeholder="Enter character name",
        )
        self.add_item(self.name_input)

    async def callback(self, interaction: nextcord.Interaction):
        ok, result = validate_name(self.name_input.value)
        if not ok:
            await interaction.response.send_message(result, ephemeral=True)
            return
        self.parent_view.data["Name"] = result
        await self.parent_view.refresh(interaction)


class CodenameModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Set Codename")
        self.parent_view = parent_view
        current = "" if parent_view.data["Codename"] == "N/A" else parent_view.data["Codename"]
        self.codename_input = nextcord.ui.TextInput(
            label="Codename",
            default_value=current,
            required=False,
            max_length=100,
            placeholder="Optional. Defaults to N/A",
        )
        self.add_item(self.codename_input)

    async def callback(self, interaction: nextcord.Interaction):
        ok, result = validate_codename(self.codename_input.value)
        if not ok:
            await interaction.response.send_message(result, ephemeral=True)
            return
        self.parent_view.data["Codename"] = result
        await self.parent_view.refresh(interaction)


class AgeModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Set Age")
        self.parent_view = parent_view
        age_default = "" if parent_view.data["Age"] == "" else str(parent_view.data["Age"])
        self.age_input = nextcord.ui.TextInput(
            label="Age",
            default_value=age_default,
            required=True,
            max_length=3,
            placeholder="Must be at least 18",
        )
        self.add_item(self.age_input)

    async def callback(self, interaction: nextcord.Interaction):
        ok, result = validate_age(self.age_input.value)
        if not ok:
            await interaction.response.send_message(result, ephemeral=True)
            return
        self.parent_view.data["Age"] = result
        await self.parent_view.refresh(interaction)


class CharacterSheetModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Set Character Sheet Link")
        self.parent_view = parent_view
        self.url_input = nextcord.ui.TextInput(
            label="Character Sheet URL",
            default_value=parent_view.data.get("Character Sheet", ""),
            required=not parent_view.edit_mode,
            max_length=300,
            placeholder="Paste the character sheet link",
        )
        self.add_item(self.url_input)

    async def callback(self, interaction: nextcord.Interaction):
        ok, result = validate_character_sheet(self.url_input.value, required=not self.parent_view.edit_mode)
        if not ok:
            await interaction.response.send_message(result, ephemeral=True)
            return
        self.parent_view.data["Character Sheet"] = result
        await self.parent_view.refresh(interaction)


class RPQuestionsModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Character RP Questions")
        self.parent_view = parent_view
        current_answers = dict(parent_view.rp_answers or {})
        self.responses_input = nextcord.ui.TextInput(
            label="Completed RP Questions",
            placeholder="Paste the player's completed RP questions here.",
            required=True,
            style=nextcord.TextInputStyle.paragraph,
            default_value=str(current_answers.get("responses", ""))[:4000],
            max_length=4000,
        )
        self.add_item(self.responses_input)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.rp_answers = {
            "responses": str(self.responses_input.value or "").strip(),
        }
        await self.parent_view.refresh(interaction)


class MissionDetailsModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(title="Set Mission Details")
        self.parent_view = parent_view
        self.mission_count = nextcord.ui.TextInput(
            label="Mission Count",
            default_value=str(parent_view.data.get("Mission Count", "0") or "0"),
            required=True,
            max_length=6,
            placeholder="0",
        )
        self.last_mission = nextcord.ui.TextInput(
            label="Last Mission Date",
            default_value=str(parent_view.data.get("Last Mission", "") or ""),
            required=False,
            max_length=80,
            placeholder="YYYY-MM-DD or descriptive date",
        )
        self.add_item(self.mission_count)
        self.add_item(self.last_mission)

    async def callback(self, interaction: nextcord.Interaction):
        ok, mission_count_result = validate_mission_count(self.mission_count.value)
        if not ok:
            await interaction.response.send_message(mission_count_result, ephemeral=True)
            return
        self.parent_view.data["Mission Count"] = mission_count_result
        self.parent_view.data["Last Mission"] = str(self.last_mission.value or "").strip()
        await self.parent_view.refresh(interaction)


class CharacterOtherSettingsStatusSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "CharacterCreateView", status_value: str):
        options = [
            nextcord.SelectOption(
                label=value,
                value=value,
                default=(status_value == value),
            )
            for value in STATUS_OPTIONS
        ]
        super().__init__(
            placeholder="Choose a status",
            min_values=1,
            max_values=1,
            options=options,
        )
        self.parent_view = parent_view
        self.selected_status = status_value

    async def callback(self, interaction: nextcord.Interaction):
        view: "CharacterOtherSettingsView" = self.view
        view.status_value = self.values[0]
        view.refresh_components()
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class CharacterOtherSettingsClassificationSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "CharacterCreateView", classification_value: str):
        options = [
            nextcord.SelectOption(
                label=value,
                value=value,
                default=(classification_value == value),
            )
            for value in CLASSIFICATION_OPTIONS
        ]
        super().__init__(
            placeholder="Choose a classification",
            min_values=1,
            max_values=1,
            options=options,
        )
        self.parent_view = parent_view
        self.selected_classification = classification_value

    async def callback(self, interaction: nextcord.Interaction):
        view: "CharacterOtherSettingsView" = self.view
        view.classification_value = self.values[0]
        view.refresh_components()
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class CharacterOtherSettingsSubmitButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "CharacterOtherSettingsView" = self.view
        ok, status_result = validate_status(view.status_value)
        if not ok:
            await interaction.response.send_message(status_result, ephemeral=True)
            return
        ok, classification_result = validate_classification(view.classification_value)
        if not ok:
            await interaction.response.send_message(classification_result, ephemeral=True)
            return
        view.parent_view.data["Status"] = status_result
        view.parent_view.data["Classification"] = classification_result
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass
        if view.parent_view.message:
            await view.parent_view.message.edit(embed=view.parent_view.build_embed(), view=view.parent_view)


class CharacterOtherSettingsAbortButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Abort", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class CharacterOtherSettingsView(nextcord.ui.View):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(timeout=300)
        self.parent_view = parent_view
        self.owner_id = parent_view.owner_id
        self.status_value = str(parent_view.data.get("Status", "Active")).strip() or "Active"
        self.classification_value = str(parent_view.data.get("Classification", "Agent")).strip() or "Agent"
        self.refresh_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This menu is not for you.", ephemeral=True)
            return False
        return True

    def build_embed(self) -> nextcord.Embed:
        return nextcord.Embed(
            description=(
                "Choose from the below options, displaying the default values.\n\n"
                f"**Status:** {self.status_value}\n"
                f"**Classification:** {self.classification_value}"
            ),
            color=EMBED_COLOR,
        )

    def refresh_components(self):
        self.clear_items()
        self.add_item(CharacterOtherSettingsStatusSelect(self.parent_view, self.status_value))
        self.add_item(CharacterOtherSettingsClassificationSelect(self.parent_view, self.classification_value))
        self.add_item(CharacterOtherSettingsSubmitButton())
        self.add_item(CharacterOtherSettingsAbortButton())


class CancelConfirmView(ExpiringMessageView):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(timeout=3600)
        self.parent_view = parent_view

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.parent_view.owner_id:
            await interaction.response.send_message("This menu is not for you.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Yes, cancel", style=nextcord.ButtonStyle.danger)
    async def yes_cancel(self, _button, interaction: nextcord.Interaction):
        embed = nextcord.Embed(
            title="Character editing cancelled" if self.parent_view.edit_mode else "Character creation cancelled",
            description="No changes were saved.",
            color=EMBED_COLOR,
        )
        await interaction.response.edit_message(embed=embed, view=None)

    @nextcord.ui.button(label="Go back", style=nextcord.ButtonStyle.secondary)
    async def go_back(self, _button, interaction: nextcord.Interaction):
        await self.parent_view.refresh(interaction)


class SubmitConfirmView(ExpiringMessageView):
    def __init__(self, parent_view: "CharacterCreateView"):
        super().__init__(timeout=3600)
        self.parent_view = parent_view

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.parent_view.owner_id:
            await interaction.response.send_message("This menu is not for you.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Submit", style=nextcord.ButtonStyle.success)
    async def submit(self, _button, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            mode, _row_number = await self.parent_view.write_to_sheet()
        except Exception as exc:
            await interaction.edit_original_message(
                embed=nextcord.Embed(
                    title="Character update failed",
                    description=str(exc) or "I couldn't update that character entry.",
                    color=EMBED_COLOR,
                ),
                view=None,
            )
            return

        title = "Character updated" if mode == "updated" else "Character created"
        description = (
            f"**{self.parent_view.data['Name']}** has been updated in the Characters sheet."
            if mode == "updated"
            else f"**{self.parent_view.data['Name']}** has been added to the Characters sheet."
        )

        embed = nextcord.Embed(
            title=title,
            description=description,
            color=EMBED_COLOR,
        )
        if self.parent_view.data["Image"]:
            embed.set_thumbnail(url=self.parent_view.data["Image"])

        await interaction.edit_original_message(embed=embed, view=None)

    @nextcord.ui.button(label="Back", style=nextcord.ButtonStyle.secondary)
    async def back(self, _button, interaction: nextcord.Interaction):
        await self.parent_view.refresh(interaction)

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button, interaction: nextcord.Interaction):
        confirm_embed = nextcord.Embed(
            title="Cancel?",
            description="This will discard any unsaved changes.",
            color=EMBED_COLOR,
        )
        await interaction.response.edit_message(embed=confirm_embed, view=CancelConfirmView(self.parent_view))


class ViewCloseButton(nextcord.ui.Button):
    def __init__(self, requester_id: int):
        super().__init__(label="Close", style=nextcord.ButtonStyle.danger)
        self.requester_id = requester_id

    async def callback(self, interaction: nextcord.Interaction):
        if interaction.user.id != self.requester_id and not user_is_director(interaction.user):
            await interaction.response.send_message("Only the command user or a Director can close this.", ephemeral=True)
            return
        await interaction.message.delete()


class CharacterViewActions(ExpiringMessageView):
    def __init__(self, requester_id: int, character_thread_url: str | None = None, character_sheet_url: str | None = None):
        super().__init__(timeout=3600)

        thread_url = (character_thread_url or "").strip()
        if thread_url and is_valid_url(thread_url):
            self.add_item(
                nextcord.ui.Button(
                    label="Database Entry",
                    style=nextcord.ButtonStyle.link,
                    url=thread_url,
                )
            )
        else:
            unavailable_thread = nextcord.ui.Button(
                label="Database Entry",
                style=nextcord.ButtonStyle.secondary,
                disabled=True,
            )
            self.add_item(unavailable_thread)

        url = (character_sheet_url or "").strip()
        if url and is_valid_url(url):
            self.add_item(
                nextcord.ui.Button(
                    label="Character Sheet",
                    style=nextcord.ButtonStyle.link,
                    url=url,
                )
            )
        else:
            unavailable = nextcord.ui.Button(
                label="Character Sheet",
                style=nextcord.ButtonStyle.secondary,
                disabled=True,
            )
            self.add_item(unavailable)
        self.add_item(ViewCloseButton(requester_id))


class DeleteConfirmView(ExpiringMessageView):
    def __init__(self, actor_id: int, target_name: str, row_number: int | None):
        super().__init__(timeout=3600)
        self.actor_id = actor_id
        self.target_name = target_name
        self.row_number = row_number

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.actor_id:
            await interaction.response.send_message("This menu is not for you.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Delete Character", style=nextcord.ButtonStyle.danger)
    async def confirm_delete(self, _button, interaction: nextcord.Interaction):
        deleted = delete_character_row(self.row_number) if self.row_number else delete_character_record_local(self.target_name)
        if not deleted:
            await interaction.response.edit_message(
                embed=nextcord.Embed(
                    title="Delete failed",
                    description="I couldn't delete that character.",
                    color=EMBED_COLOR,
                ),
                view=None,
            )
            return

        await interaction.response.edit_message(
            embed=nextcord.Embed(
                title="Character deleted",
                description=f"**{self.target_name}** has been deleted from the Characters sheet.",
                color=EMBED_COLOR,
            ),
            view=None,
        )

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.secondary)
    async def cancel_delete(self, _button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                title="Deletion cancelled",
                description="No changes were made.",
                color=EMBED_COLOR,
            ),
            view=None,
        )


class CharacterCreateView(ExpiringMessageView):
    def __init__(
        self,
        cog: "Characters",
        owner_id: int,
        channel_id: int,
        default_name: str,
        existing_record: dict | None = None,
        original_name: str | None = None,
        target_row_number: int | None = None,
        can_edit_mission_details: bool = False,
    ):
        super().__init__(timeout=3600)
        self.cog = cog
        self.owner_id = owner_id
        self.channel_id = channel_id
        self.edit_mode = existing_record is not None
        self.can_edit_mission_details = can_edit_mission_details
        self.original_name = original_name or default_name
        self.target_row_number = target_row_number
        self.data = self._build_initial_data(owner_id, default_name, existing_record)
        existing_private = get_character_private_profile_local(self.data["Name"]) if existing_record else None
        self.rp_answers = dict((existing_private or {}).get("RP Answers", {}) or {})
        self.message: Optional[nextcord.Message] = None
        if not self.can_edit_mission_details or not self.edit_mode:
            self.remove_item(self.mission_fields)
        if not self.edit_mode:
            self.remove_item(self.delete_existing)

    async def hydrate_thread_display(self, guild: nextcord.Guild | None):
        self.data["Character Thread Display"] = await format_character_thread_display_with_name(
            self.cog.bot,
            guild,
            self.data.get("Character Thread", ""),
        )

    def _build_initial_data(self, owner_id: int, default_name: str, existing_record: dict | None) -> dict:
        if existing_record is None:
            return build_default_data(owner_id, default_name)

        record_owner = str(existing_record.get("Owner", owner_id)).strip() or str(owner_id)
        default_group = get_default_group()
        resolved_group = str(existing_record.get("Group") or default_group).strip() or default_group
        return {
            "Owner": record_owner,
            "Name": str(existing_record.get("Name", default_name)).strip() or default_name,
            "Codename": str(existing_record.get("Codename", "N/A")).strip() or "N/A",
            "Age": str(existing_record.get("Age", "")).strip(),
            "Tier": derive_character_tier(resolved_group),
            "Classification": str(existing_record.get("Classification", "Agent")).strip() or "Agent",
            "Status": str(existing_record.get("Status", "Active")).strip() or "Active",
            "Image": str(existing_record.get("Image", DEFAULT_CHARACTER_IMAGE_URL)).strip() or DEFAULT_CHARACTER_IMAGE_URL,
            "Mission Count": existing_record.get("Mission Count", 0),
            "Last Mission": existing_record.get("Last Mission", datetime.now().date()),
            "Group": resolved_group,
            "Character Sheet": str(existing_record.get("Character Sheet", "")).strip(),
            "Character Thread": str(existing_record.get("Character Thread", "")).strip(),
            "Embed Color": str(existing_record.get("Embed Color", "#FF0000")).strip() or "#FF0000",
            "Influence": int(str(existing_record.get("Influence", "1") or "1").strip() or "1"),
            "Character Thread Display": "Not set",
        }

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This menu is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if self.message:
            embed = nextcord.Embed(
                title="Character editor timed out",
                description="You took too long to respond. The process has been cancelled.",
                color=EMBED_COLOR,
            )
            try:
                await self.message.edit(embed=embed, view=None)
            except Exception:
                pass

    def build_embed(self) -> nextcord.Embed:
        tier_value = derive_character_tier(self.data.get("Group"))
        embed = nextcord.Embed(
            title="Edit Character" if self.edit_mode else "Create Character",
            description=(
                "Use the buttons and dropdown below to update the character, then confirm when ready."
                if self.edit_mode
                else "Use the buttons and dropdown below to fill out the character sheet, then confirm when ready."
            ),
            color=EMBED_COLOR,
        )
        embed.add_field(name="Name", value=self.data["Name"] or "Not set", inline=True)
        embed.add_field(name="Codename", value=self.data["Codename"] or "N/A", inline=True)
        embed.add_field(name="Age", value=self.data["Age"] if self.data["Age"] != "" else "Not set", inline=True)
        embed.add_field(name="Tier", value=str(tier_value or "Not set"), inline=True)
        embed.add_field(name="Classification", value=self.data["Classification"] or "Not set", inline=True)
        embed.add_field(name="Status", value=self.data["Status"] or "Not set", inline=True)
        embed.add_field(
            name="Mission Count",
            value=str(self.data.get("Mission Count", 0) or 0),
            inline=True,
        )
        embed.add_field(
            name="Last Mission",
            value=str(self.data.get("Last Mission", "") or "Not set"),
            inline=True,
        )
        embed.add_field(name="\u200b", value="\u200b", inline=True)
        embed.add_field(
            name="Thread Link",
            value=self.data.get("Character Thread Display", "Not set") or "Not set",
            inline=False,
        )
        embed.add_field(
            name="Character Sheet",
            value=self.data.get("Character Sheet", "") or "Not set",
            inline=False,
        )

        if self.data["Image"]:
            embed.set_thumbnail(url=self.data["Image"])

        return embed

    async def refresh(self, interaction: nextcord.Interaction):
        await self.hydrate_thread_display(interaction.guild)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    def validate_all_required(self) -> tuple[bool, str]:
        self.data["Group"] = get_default_group()
        self.data["Tier"] = derive_character_tier(self.data["Group"])

        checks = [
            ("Name", validate_name),
            ("Codename", validate_codename),
            ("Age", validate_age),
            ("Classification", validate_classification),
            ("Status", validate_status),
            ("Image", validate_image),
        ]

        for field, validator in checks:
            ok, result = validator(self.data[field])
            if not ok:
                return False, result
            self.data[field] = result

        ok, result = validate_character_sheet(
            self.data.get("Character Sheet", ""),
            required=not self.edit_mode,
        )
        if not ok:
            return False, result
        self.data["Character Sheet"] = result

        ok, result = validate_character_thread(
            self.data.get("Character Thread", ""),
            required=True,
        )
        if not ok:
            return False, result
        self.data["Character Thread"] = result

        rp_responses = str((self.rp_answers or {}).get("responses", "") or "").strip()
        if not rp_responses:
            return False, "RP Questions are required."

        return True, ""

    def build_submit_embed(self) -> nextcord.Embed:
        tier_value = derive_character_tier(self.data.get("Group"))
        embed = nextcord.Embed(
            title="Confirm Character Update" if self.edit_mode else "Confirm Character Submission",
            description=(
                "Review the values below. Submitting will update the existing row in the Characters sheet."
                if self.edit_mode
                else "Review the values below. Submitting will add the character to the Characters sheet."
            ),
            color=EMBED_COLOR,
        )
        embed.add_field(name="Name", value=self.data["Name"] or "Not set", inline=True)
        embed.add_field(name="Codename", value=self.data["Codename"] or "N/A", inline=True)
        embed.add_field(name="Age", value=self.data["Age"] if self.data["Age"] != "" else "Not set", inline=True)
        embed.add_field(name="Tier", value=str(tier_value or "Not set"), inline=True)
        embed.add_field(name="Classification", value=self.data["Classification"] or "Not set", inline=True)
        embed.add_field(name="Status", value=self.data["Status"] or "Not set", inline=True)
        embed.add_field(
            name="Mission Count",
            value=str(self.data.get("Mission Count", 0) or 0),
            inline=True,
        )
        embed.add_field(
            name="Last Mission",
            value=str(self.data.get("Last Mission", "") or "Not set"),
            inline=True,
        )
        embed.add_field(name="\u200b", value="\u200b", inline=True)
        embed.add_field(
            name="Thread Link",
            value=self.data.get("Character Thread Display", "Not set") or "Not set",
            inline=False,
        )
        embed.add_field(
            name="Character Sheet",
            value=self.data.get("Character Sheet", "") or "Not set",
            inline=False,
        )

        if self.data["Image"]:
            embed.set_thumbnail(url=self.data["Image"])

        return embed

    async def write_to_sheet(self) -> tuple[str, int]:
        old_name = str(self.original_name or self.data.get("Name", "")).strip()
        mode, row_number = upsert_character_row(
            self.data,
            self.original_name if self.edit_mode else None,
            force_row_number=self.target_row_number if self.edit_mode else None,
        )
        new_name = str(self.data.get("Name", "")).strip()
        if self.edit_mode and old_name and new_name and old_name.lower() != new_name.lower():
            rename_character_private_profile_local(old_name, new_name)
        if any(str(value or "").strip() for value in self.rp_answers.values()):
            generated_summary = await generate_character_summary_with_openai(self.data, self.rp_answers)
            upsert_character_private_profile_local(new_name, self.rp_answers, generated_summary)
            upsert_binder_section("character", new_name, "SUMMARY", generated_summary)
        return mode, row_number

    async def wait_for_thread_link(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prompt_message = await interaction.followup.send(
            "Send the character database thread link, mention, or ID in this channel within 5 minutes.",
            ephemeral=True,
            wait=True,
        )

        def check(message: nextcord.Message):
            return (
                message.author.id == self.owner_id
                and message.channel.id == self.channel_id
                and bool(message.content.strip())
            )

        try:
            message = await self.cog.bot.wait_for("message", timeout=300, check=check)
        except Exception:
            embed = nextcord.Embed(
                title="Thread link timed out",
                description="No thread link was received in time.",
                color=EMBED_COLOR,
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        try:
            ok, thread_name, thread_url = await resolve_character_thread(self.cog.bot, interaction.guild, message.content)
            if not ok:
                await interaction.followup.send(thread_name, ephemeral=True)
                return

            self.data["Character Thread"] = thread_url
            self.data["Character Thread Display"] = f"[{thread_name}]({thread_url})"

            if self.message:
                await self.message.edit(embed=self.build_embed(), view=self)
            try:
                await prompt_message.delete()
            except Exception:
                pass
        finally:
            try:
                await message.delete()
            except Exception:
                pass

    async def wait_for_image_input(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(
            "Upload one image or post an image URL (ending in `.png`, `.jpeg`, etc) in this channel within 5 minutes.",
            ephemeral=True,
        )

        def check(message: nextcord.Message):
            content = (message.content or "").strip()
            has_direct_image_url = bool(
                re.search(r"https?://\\S+\\.(?:png|jpe?g|gif|webp)(?:\\?\\S*)?$", content, re.IGNORECASE)
            )
            return (
                message.author.id == self.owner_id
                and message.channel.id == self.channel_id
                and (len(message.attachments) > 0 or has_direct_image_url)
            )

        try:
            message = await self.cog.bot.wait_for("message", timeout=300, check=check)
        except Exception:
            embed = nextcord.Embed(
                title="Image input timed out",
                description="No image or image URL was received in time.",
                color=EMBED_COLOR,
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        try:
            if len(message.attachments) > 1:
                await interaction.followup.send("Only one image can be used at a time.", ephemeral=True)
                return

            if message.attachments:
                attachment = message.attachments[0]

                if attachment.content_type not in SUPPORTED_FILE_TYPES:
                    await interaction.followup.send("Unsupported file type.", ephemeral=True)
                    return

                image_path = os.path.join(tempfile.gettempdir(), f"character_{attachment.filename}")
                await attachment.save(image_path)
                try:
                    if attachment.content_type == "image/webp":
                        image_path = convert_webp_to_png(image_path)

                    uploaded_url = upload_to_imgur(image_path)
                    if not uploaded_url:
                        await interaction.followup.send("Failed to upload the image.", ephemeral=True)
                        return
                    self.data["Image"] = uploaded_url
                finally:
                    try:
                        if os.path.exists(image_path):
                            os.remove(image_path)
                    except Exception:
                        pass
            else:
                url_match = re.search(
                    r"https?://\\S+\\.(?:png|jpe?g|gif|webp)(?:\\?\\S*)?$",
                    (message.content or "").strip(),
                    re.IGNORECASE,
                )
                if not url_match:
                    await interaction.followup.send("That message did not contain a valid direct image URL.", ephemeral=True)
                    return
                ok, result = validate_image(url_match.group(0))
                if not ok:
                    await interaction.followup.send(result, ephemeral=True)
                    return
                self.data["Image"] = result

            try:
                await message.delete()
            except Exception:
                pass

            if self.message:
                await self.message.edit(embed=self.build_embed(), view=self)

            await interaction.followup.send("Image saved.", ephemeral=True)
        finally:
            pass

    @nextcord.ui.button(label="Set Name", style=nextcord.ButtonStyle.primary, row=0)
    async def set_name(self, _button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(NameModal(self))

    @nextcord.ui.button(label="Set Codename", style=nextcord.ButtonStyle.primary, row=0)
    async def set_codename(self, _button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(CodenameModal(self))

    @nextcord.ui.button(label="Set Age", style=nextcord.ButtonStyle.primary, row=0)
    async def set_age(self, _button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(AgeModal(self))

    @nextcord.ui.button(label="Other Fields", style=nextcord.ButtonStyle.secondary, row=0)
    async def other_fields(self, _button, interaction: nextcord.Interaction):
        settings_view = CharacterOtherSettingsView(self)
        await interaction.response.send_message(
            embed=settings_view.build_embed(),
            view=settings_view,
            ephemeral=True,
        )

    @nextcord.ui.button(label="Mission", style=nextcord.ButtonStyle.secondary, row=0)
    async def mission_fields(self, _button, interaction: nextcord.Interaction):
        if not self.edit_mode or not user_is_director(interaction.user):
            await interaction.response.send_message("Only Directors editing an existing character can use this.", ephemeral=True)
            return
        await interaction.response.send_modal(MissionDetailsModal(self))

    @nextcord.ui.button(label="Set Image", style=nextcord.ButtonStyle.primary, row=1)
    async def set_image(self, _button, interaction: nextcord.Interaction):
        await self.wait_for_image_input(interaction)

    @nextcord.ui.button(label="Thread Link", style=nextcord.ButtonStyle.primary, row=1)
    async def set_thread_link(self, _button, interaction: nextcord.Interaction):
        await self.wait_for_thread_link(interaction)

    @nextcord.ui.button(label="Set Character Sheet", style=nextcord.ButtonStyle.primary, row=1)
    async def set_character_sheet(self, _button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(CharacterSheetModal(self))

    @nextcord.ui.button(label="RP Questions", style=nextcord.ButtonStyle.primary, row=1)
    async def set_rp_questions(self, _button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(RPQuestionsModal(self))

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success, row=2)
    async def confirm(self, _button, interaction: nextcord.Interaction):
        ok, error = self.validate_all_required()
        if not ok:
            await interaction.response.send_message(error, ephemeral=True)
            return

        submit_view = SubmitConfirmView(self)
        await interaction.response.edit_message(
            embed=self.build_submit_embed(),
            view=submit_view,
        )
        submit_view.message = interaction.message

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger, row=2)
    async def cancel(self, _button, interaction: nextcord.Interaction):
        confirm_embed = nextcord.Embed(
            title="Cancel?",
            description="This will discard any unsaved changes.",
            color=EMBED_COLOR,
        )
        cancel_view = CancelConfirmView(self)
        await interaction.response.edit_message(embed=confirm_embed, view=cancel_view)
        cancel_view.message = interaction.message

    @nextcord.ui.button(label="Delete Character", style=nextcord.ButtonStyle.danger, row=3)
    async def delete_existing(self, _button, interaction: nextcord.Interaction):
        if not self.edit_mode:
            await interaction.response.send_message("Delete is only available while editing an existing character.", ephemeral=True)
            return

        embed = nextcord.Embed(
            title="Delete character?",
            description=f"This will permanently delete **{self.data['Name']}** from the Characters sheet.",
            color=EMBED_COLOR,
        )
        embed.add_field(name="Owner", value=owner_mention(self.data.get("Owner", "")), inline=True)
        embed.add_field(name="Classification", value=str(self.data.get("Classification", "N/A")) or "N/A", inline=True)
        embed.add_field(name="Status", value=str(self.data.get("Status", "N/A")) or "N/A", inline=True)
        delete_view = DeleteConfirmView(self.owner_id, self.data["Name"], self.target_row_number)
        await interaction.response.edit_message(embed=embed, view=delete_view)
        delete_view.message = interaction.message


class Characters(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        try:
            init_character_repository()
        except Exception:
            pass

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if user_has_command_access(interaction.user):
            return True

        if not interaction.response.is_done():
            await interaction.response.send_message(
                "You do not have permission to use this command.",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                "You do not have permission to use this command.",
                ephemeral=True,
            )
        return False

    @nextcord.slash_command(name="character", description="Create, edit, or view characters.")
    async def character(
        self,
        interaction: nextcord.Interaction,
        action: str = nextcord.SlashOption(
            required=True,
            choices={
                "Create a new character": "create",
                "Edit an existing character": "edit",
                "View a character file": "view",
            },
        ),
        name: str = nextcord.SlashOption(
            required=True,
            description="Name to create, or choose a character for edit/view. Directors can target any character.",
            autocomplete=True,
        ),
    ):
        action = (action or "").strip().lower()
        name = (name or "").strip()

        if action == "view":
            await interaction.response.defer(ephemeral=False)
        else:
            await interaction.response.defer(ephemeral=True)

        if action == "create":
            ok, result = validate_name(name)
            if not ok:
                await interaction.followup.send(result, ephemeral=True)
                return

            existing_row, existing_record = find_owned_character_row(interaction.user.id, result)
            if existing_row or existing_record:
                await interaction.followup.send(
                    "You already own a character with that name.",
                    ephemeral=True,
                )
                return

            view = CharacterCreateView(self, interaction.user.id, interaction.channel.id, result)
            await view.hydrate_thread_display(interaction.guild)
            message = await interaction.followup.send(
                embed=view.build_embed(),
                view=view,
                ephemeral=True,
                wait=True,
            )
            view.message = message
            return

        row_number, record = find_character_row_for_actor(interaction.user, name)

        if action in {"edit", "view"} and not record:
            await interaction.followup.send(
                "I couldn't find a character with that name that you can access.",
                ephemeral=True,
            )
            return

        if action == "edit":
            view = CharacterCreateView(
                self,
                interaction.user.id,
                interaction.channel.id,
                record["Name"],
                existing_record=record,
                original_name=record["Name"],
                target_row_number=row_number,
                can_edit_mission_details=user_is_director(interaction.user),
            )
            await view.hydrate_thread_display(interaction.guild)
            message = await interaction.followup.send(
                embed=view.build_embed(),
                view=view,
                ephemeral=True,
                wait=True,
            )
            view.message = message
            return

        if action == "view":
            view = CharacterViewActions(
                requester_id=interaction.user.id,
                character_thread_url=str(record.get("Character Thread", "")).strip(),
                character_sheet_url=str(record.get("Character Sheet", "")).strip(),
            )
            message = await interaction.followup.send(
                embed=build_character_view_embed(record),
                view=view,
                ephemeral=False,
                wait=True,
            )
            view.message = message
            return

    @character.on_autocomplete("name")
    async def character_name_autocomplete(self, interaction: nextcord.Interaction, name: str):
        try:
            if not user_has_command_access(interaction.user):
                await interaction.response.send_autocomplete([])
                return

            action = _selected_option_value(interaction, "action").lower()
            current = (name or "").strip().lower()

            if action == "create":
                await interaction.response.send_autocomplete([])
                return

            manageable = get_manageable_characters(interaction.user)
            matches = []
            for record in manageable:
                character_name = str(record.get("Name", "")).strip()
                if not character_name:
                    continue
                if current and current not in character_name.lower():
                    continue
                matches.append(character_name)

            matches.sort(key=str.lower)
            await interaction.response.send_autocomplete(matches[:25])
        except Exception:
            try:
                await interaction.response.send_autocomplete([])
            except Exception:
                pass


def setup(bot):

    bot.add_cog(Characters(bot))
