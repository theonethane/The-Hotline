import re
import time
from typing import Optional, List, Dict, Tuple

import nextcord
from nextcord.ext import commands
from nextcord import SlashOption
from story_arc_storage import (
    bootstrap_story_arc_data,
    delete_story_arc_record,
    get_story_arc_record_by_dev_thread_id,
    get_story_arc_record_by_id,
    get_story_arc_record_by_name,
    list_story_arc_choices,
    list_story_arc_records,
    row_map_to_values,
    row_values_to_map,
    save_story_arc_record,
)

DIRECTOR_ROLE_ID = 1488146586755272738
ACTIVE_AGENTS_ROLE_ID = 1488146586755272734
FORUM_CHANNEL_ID = 1491173449413038274
DEV_FORUM_CHANNEL_ID = 1494452847150891088
ACTIVE_TAG_ID = 1494388585057488896
COMPLETE_TAG_ID = 1494388637859840100
PROGRESSION_ALERT_CHANNEL_ID = 1489420379431899306
PROGRESSION_ALERT_ICON_URL = "https://i.imgur.com/TYcVN3N.png"


DEFAULT_STORY_ARC_IMAGE_URL = "https://i.imgur.com/z5XSVLX.png"
DEFAULT_PROGRESS_TEXT = "As story-centric missions are completed, progress toward the goalposts below will begin to fill. This will cause all characters to gradually accumulate ADVANCEMENTS and eventually move on past the current goalpost."
DEFAULT_EMBED_COLOR = "#FF0000"
PROGRESS_SCALING = 15
DEFAULT_MISSION_VALUE = 1
DEFAULT_THREAD_VALUE = 1
DEFAULT_VOICE_VALUE = 1
MAX_GOALPOSTS = 7

STATUS_SUFFIX_RE = re.compile(r"\s*\[(?:ACTIVE|INACTIVE|COMPLETE)\]\s*$", re.IGNORECASE)
VALID_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{6})$")

from story_arc_storage import STORY_ARC_HEADERS, LEGACY_STORY_ARC_HEADER_COUNT


def is_director(member: nextcord.Member) -> bool:
    return any(role.id == DIRECTOR_ROLE_ID for role in member.roles)


def column_index_to_letter(index: int) -> str:
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def ensure_story_arc_headers():
    bootstrap_story_arc_data()


def normalize_story_arc_row_values(row_values: List[str]) -> List[str]:
    values = list(row_values)

    current_without_message_ids = LEGACY_STORY_ARC_HEADER_COUNT - 2
    legacy_without_dev_and_progression = current_without_message_ids - 3
    legacy_without_dev_only = current_without_message_ids - 1
    legacy_without_progression_only = current_without_message_ids - 2

    if len(values) == legacy_without_dev_and_progression:
        values.insert(STORY_ARC_HEADERS.index("Dev Thread ID"), "")
        insert_at = STORY_ARC_HEADERS.index("Mission Value")
        values[insert_at:insert_at] = [str(DEFAULT_MISSION_VALUE), str(DEFAULT_THREAD_VALUE), str(DEFAULT_VOICE_VALUE)]
    elif len(values) == legacy_without_dev_only:
        values.insert(STORY_ARC_HEADERS.index("Dev Thread ID"), "")
    elif len(values) == legacy_without_progression_only:
        insert_at = STORY_ARC_HEADERS.index("Mission Value")
        values[insert_at:insert_at] = [str(DEFAULT_MISSION_VALUE), str(DEFAULT_THREAD_VALUE), str(DEFAULT_VOICE_VALUE)]

    if len(values) == LEGACY_STORY_ARC_HEADER_COUNT:
        values += ["", ""]

    if len(values) < len(STORY_ARC_HEADERS):
        values += [""] * (len(STORY_ARC_HEADERS) - len(values))
    else:
        values = values[:len(STORY_ARC_HEADERS)]

    return values


def normalize_arc_name(name: str) -> str:
    return STATUS_SUFFIX_RE.sub("", (name or "").strip()).strip()


def parse_hex_color(value: str) -> int:
    value = (value or DEFAULT_EMBED_COLOR).strip()
    if not VALID_HEX_RE.match(value):
        value = DEFAULT_EMBED_COLOR
    return int(value.lstrip("#"), 16)


def parse_id_list(raw_value) -> List[int]:
    if isinstance(raw_value, (list, tuple, set)):
        values = raw_value
    else:
        values = str(raw_value or "").replace(";", ",").split(",")
    parsed: List[int] = []
    seen: set[int] = set()
    for value in values:
        text = str(value or "").strip()
        if not text:
            continue
        try:
            user_id = int(text)
        except Exception:
            continue
        if user_id in seen:
            continue
        seen.add(user_id)
        parsed.append(user_id)
    return parsed


def build_user_mentions(guild: Optional[nextcord.Guild], user_ids: List[int]) -> List[str]:
    mentions: List[str] = []
    seen: set[int] = set()
    for user_id in parse_id_list(user_ids):
        if user_id in seen:
            continue
        seen.add(user_id)
        member = guild.get_member(user_id) if guild is not None else None
        mentions.append(member.mention if member is not None else f"<@{user_id}>")
    return mentions


def quote_block(text: str) -> str:
    if not text.strip():
        return "> ..."
    lines = text.splitlines()
    return "\n".join(f"> {line}" if line.strip() else "> \u200b" for line in lines)


def topic_block(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return "> * ..."
    return "\n".join(f"> * {line}" for line in lines)


def progress_bar(filled: int, length: int = 5) -> str:
    filled = max(0, min(length, int(filled)))
    return "✦" * filled + "✧" * (length - filled)


def goalpost_progress_bar(draft: "StoryArcDraft", goalpost_number: int, length: int = 10) -> str:
    current = max(0, int(draft.current_progress or 0))
    current_threshold = as_int(draft.goalposts[goalpost_number]["progress"], goalpost_number * draft.progress_scaling)
    previous_threshold = 0 if goalpost_number == 1 else as_int(
        draft.goalposts[goalpost_number - 1]["progress"],
        (goalpost_number - 1) * draft.progress_scaling,
    )
    segment_size = max(1, current_threshold - previous_threshold)
    segment_progress = current - previous_threshold
    ratio = max(0.0, min(1.0, segment_progress / segment_size))
    filled = int(ratio * length)
    if ratio > 0 and filled == 0:
        filled = 1
    return progress_bar(filled, length)

def as_bool(value) -> bool:
    return str(value).strip().lower() == "true"


def as_int(value, default=0) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return default


def status_display(status: str) -> str:
    status = (status or "INACTIVE").strip().upper()
    return status if status in {"INACTIVE", "ACTIVE", "COMPLETE"} else "INACTIVE"


def find_arc_row_by_name(name: str) -> Optional[int]:
    record = get_story_arc_record_by_name(normalize_arc_name(name))
    return int(record.get("__row_id", 0)) if record else None


def find_arc_row_by_dev_thread_id(dev_thread_id: str) -> Optional[int]:
    record = get_story_arc_record_by_dev_thread_id(dev_thread_id)
    return int(record.get("__row_id", 0)) if record else None


def get_arc_row_dict(row_index: int) -> Dict[str, str]:
    record = get_story_arc_record_by_id(int(row_index))
    if not record:
        return {}
    return {header: str(record.get(header, "")) for header in STORY_ARC_HEADERS}

def delete_arc_row(row_index: int) -> bool:
    if not row_index:
        return False
    return delete_story_arc_record(int(row_index))


def get_all_arc_choices() -> List[Tuple[str, str, int]]:
    out = []
    for name, status, row_id in list_story_arc_choices():
        if not str(name).strip():
            continue
        out.append((str(name).strip(), status_display(str(status)), int(row_id)))
    return out


def sort_arc_choices(rows: List[Tuple[str, str, int]]) -> List[Tuple[str, str, int]]:
    active = [r for r in rows if r[1] == "ACTIVE"]
    others = [r for r in rows if r[1] != "ACTIVE"]
    active.sort(key=lambda x: x[0].lower())
    others.sort(key=lambda x: x[0].lower(), reverse=True)
    return active + others


class StoryArcDraft:
    def __init__(self, name: str):
        self.name = normalize_arc_name(name)
        self.creator_id = ""
        self.alert_user_ids: List[int] = []
        self.dev_thread_id = "Placeholder"
        self.thread_id = "Placeholder"
        self.dev_thread_message_id = "Placeholder"
        self.thread_message_id = "Placeholder"
        self.description = "Placeholder"
        self.arc_status = "INACTIVE"
        self.progress_text = DEFAULT_PROGRESS_TEXT
        self.thread_topics = "Placeholder"
        self.icon = DEFAULT_STORY_ARC_IMAGE_URL
        self.embed_color = DEFAULT_EMBED_COLOR
        self.current_progress = 0
        self.max_progress = 100
        self.current_goalpost = 1
        self.progress_scaling = PROGRESS_SCALING
        self.mission_value = DEFAULT_MISSION_VALUE
        self.thread_value = DEFAULT_THREAD_VALUE
        self.voice_value = DEFAULT_VOICE_VALUE
        self.max_goalpost = 3
        self.ending_name = "Placeholder"
        self.ending_message = "Placeholder"
        self.pending_goalpost_announcement = 0
        self.pending_goalpost_alert_message_id = ""
        self.goalposts = {}
        for i in range(1, MAX_GOALPOSTS + 1):
            self.goalposts[i] = {
                "name": "Placeholder",
                "description": "Description goes here",
                "active": False,
                "progress": i * PROGRESS_SCALING,
                "complete": False,
            }
        self.sync_goalpost_states()

    @classmethod
    def from_sheet_row(cls, row_map: Dict[str, str]):
        draft = cls(row_map.get("Name", ""))
        draft.creator_id = str(row_map.get("Creator", "") or "").strip()
        draft.alert_user_ids = parse_id_list(row_map.get("Alert User IDs", ""))
        draft.dev_thread_id = str(row_map.get("Dev Thread ID", "Placeholder") or "Placeholder")
        draft.thread_id = str(row_map.get("Thread ID", "Placeholder") or "Placeholder")
        draft.dev_thread_message_id = str(row_map.get("Dev Thread Message ID", "Placeholder") or "Placeholder")
        draft.thread_message_id = str(row_map.get("Thread Message ID", "Placeholder") or "Placeholder")
        draft.description = str(row_map.get("Description", "Placeholder") or "Placeholder")
        draft.arc_status = status_display(str(row_map.get("Arc Status", "INACTIVE") or "INACTIVE"))
        draft.progress_text = str(row_map.get("Progress Text", DEFAULT_PROGRESS_TEXT) or DEFAULT_PROGRESS_TEXT)
        draft.thread_topics = str(row_map.get("Thread Topics", "Placeholder") or "Placeholder")
        draft.icon = str(row_map.get("Icon", "") or DEFAULT_STORY_ARC_IMAGE_URL)
        draft.embed_color = str(row_map.get("Embed Color", DEFAULT_EMBED_COLOR) or DEFAULT_EMBED_COLOR)
        draft.current_progress = as_int(row_map.get("Current Progress", 0), 0)
        draft.max_progress = as_int(row_map.get("Max Progress", 100), 100)
        draft.current_goalpost = as_int(row_map.get("Current Goalpost", 1), 1)
        draft.progress_scaling = as_int(row_map.get("Progress Scaling", PROGRESS_SCALING), PROGRESS_SCALING)
        draft.mission_value = as_int(row_map.get("Mission Value", DEFAULT_MISSION_VALUE), DEFAULT_MISSION_VALUE)
        draft.thread_value = as_int(row_map.get("Thread Value", DEFAULT_THREAD_VALUE), DEFAULT_THREAD_VALUE)
        draft.voice_value = as_int(row_map.get("Voice Value", DEFAULT_VOICE_VALUE), DEFAULT_VOICE_VALUE)
        draft.max_goalpost = as_int(row_map.get("Max Goalpost", 3), 3)
        draft.ending_name = str(row_map.get("Ending Name", "Placeholder") or "Placeholder")
        draft.ending_message = str(row_map.get("Ending Message", "Placeholder") or "Placeholder")
        draft.pending_goalpost_announcement = as_int(row_map.get("Pending Goalpost Announcement", 0), 0)
        draft.pending_goalpost_alert_message_id = str(row_map.get("Pending Goalpost Alert Message ID", "") or "")
        for i in range(1, MAX_GOALPOSTS + 1):
            draft.goalposts[i] = {
                "name": str(row_map.get(f"Goalpost {i} Name", "") or "Placeholder"),
                "description": str(row_map.get(f"Goalpost {i} Description", "Placeholder") or "Placeholder"),
                "active": as_bool(row_map.get(f"Goalpost {i} Active", False)),
                "progress": as_int(row_map.get(f"Goalpost {i} Progress", i * draft.progress_scaling), i * draft.progress_scaling),
                "complete": as_bool(row_map.get(f"Goalpost {i} Complete", False)),
            }
        draft.normalize()
        return draft

    def normalize(self):
        self.name = normalize_arc_name(self.name)
        self.creator_id = str(self.creator_id or "").strip()
        self.alert_user_ids = parse_id_list(self.alert_user_ids)
        self.arc_status = status_display(self.arc_status)
        self.dev_thread_id = str(self.dev_thread_id).strip() or "Placeholder"
        self.thread_id = str(self.thread_id).strip() or "Placeholder"
        self.dev_thread_message_id = str(self.dev_thread_message_id).strip() or "Placeholder"
        self.thread_message_id = str(self.thread_message_id).strip() or "Placeholder"
        self.embed_color = self.embed_color.strip() or DEFAULT_EMBED_COLOR
        if not VALID_HEX_RE.match(self.embed_color):
            self.embed_color = DEFAULT_EMBED_COLOR
        self.max_goalpost = max(1, min(MAX_GOALPOSTS, int(self.max_goalpost)))
        self.progress_scaling = max(1, as_int(self.progress_scaling, PROGRESS_SCALING))
        self.mission_value = max(0, as_int(self.mission_value, DEFAULT_MISSION_VALUE))
        self.thread_value = max(0, as_int(self.thread_value, DEFAULT_THREAD_VALUE))
        self.voice_value = max(0, as_int(self.voice_value, DEFAULT_VOICE_VALUE))
        self.max_progress = max(1, as_int(self.max_progress, 100))
        self.current_progress = max(0, as_int(self.current_progress, 0))
        self.current_progress = min(self.current_progress, self.max_progress)
        self.current_goalpost = self.determine_current_goalpost()
        self.sync_goalpost_states()
        self.pending_goalpost_announcement = max(0, min(MAX_GOALPOSTS, as_int(self.pending_goalpost_announcement, 0)))
        self.pending_goalpost_alert_message_id = str(self.pending_goalpost_alert_message_id or "").strip()
        self.description = self.description.strip() or "Placeholder"
        self.progress_text = self.progress_text.strip() or DEFAULT_PROGRESS_TEXT
        self.thread_topics = self.thread_topics.strip() or "Placeholder"
        self.ending_name = self.ending_name.strip() or "Placeholder"
        self.ending_message = self.ending_message.strip() or "Placeholder"
        for i in range(1, MAX_GOALPOSTS + 1):
            self.goalposts[i]["name"] = str(self.goalposts[i].get("name", "")).strip() or "Placeholder"
            self.goalposts[i]["description"] = str(self.goalposts[i].get("description", "")).strip() or "Placeholder"

    def determine_current_goalpost(self) -> int:
        visible = 1
        for i in range(1, self.max_goalpost):
            threshold = as_int(self.goalposts[i]["progress"], i * self.progress_scaling)
            if self.current_progress >= threshold:
                visible = i + 1
        return max(1, min(self.max_goalpost, visible))

    def sync_goalpost_states(self):
        for i in range(1, MAX_GOALPOSTS + 1):
            self.goalposts[i]["active"] = i <= self.current_goalpost

    def to_row(self) -> List[str]:
        self.normalize()
        row_map = {
            "Name": self.name,
            "Creator": self.creator_id,
            "Alert User IDs": ",".join(str(user_id) for user_id in self.alert_user_ids),
            "Dev Thread ID": self.dev_thread_id,
            "Thread ID": self.thread_id,
            "Description": self.description,
            "Dev Thread Message ID": self.dev_thread_message_id,
            "Thread Message ID": self.thread_message_id,
            "Arc Status": self.arc_status,
            "Progress Text": self.progress_text,
            "Thread Topics": self.thread_topics,
            "Icon": self.icon,
            "Embed Color": self.embed_color,
            "Current Progress": self.current_progress,
            "Max Progress": self.max_progress,
            "Current Goalpost": self.current_goalpost,
            "Progress Scaling": self.progress_scaling,
            "Mission Value": self.mission_value,
            "Thread Value": self.thread_value,
            "Voice Value": self.voice_value,
            "Max Goalpost": self.max_goalpost,
            "Ending Name": self.ending_name,
            "Ending Message": self.ending_message,
            "Pending Goalpost Announcement": self.pending_goalpost_announcement,
            "Pending Goalpost Alert Message ID": self.pending_goalpost_alert_message_id,
        }
        for i in range(1, MAX_GOALPOSTS + 1):
            gp = self.goalposts[i]
            row_map[f"Goalpost {i} Name"] = gp["name"]
            row_map[f"Goalpost {i} Description"] = gp["description"]
            row_map[f"Goalpost {i} Active"] = str(gp["active"])
            row_map[f"Goalpost {i} Progress"] = gp["progress"]
            row_map[f"Goalpost {i} Complete"] = str(gp["complete"])
        return [str(row_map.get(header, "")) for header in STORY_ARC_HEADERS]


def build_story_arc_embed(draft: StoryArcDraft, public: bool = False) -> nextcord.Embed:
    draft.normalize()
    desc = [
        f"# {draft.name.upper()}",
        "",
        quote_block(draft.description),
        "",
        "### PROGRESSION",
        quote_block(draft.progress_text),
        "> ​",
        topic_block(draft.thread_topics),
        "> ⠀",
        "``` ```",
    ]
    embed = nextcord.Embed(
        title="",
        description="\n".join(desc),
        color=parse_hex_color(draft.embed_color),
    )
    if draft.icon.strip():
        embed.set_thumbnail(url=draft.icon.strip())

    max_fields = draft.current_goalpost if public else draft.max_goalpost
    for i in range(1, max_fields + 1):
        gp = draft.goalposts[i]
        if not gp["name"].strip():
            continue
        field_value = "\n".join([
            f"> `PROGRESS:` {goalpost_progress_bar(draft, i)}",
            quote_block(gp["description"]),
            "_ _",
        ])
        embed.add_field(name=f"GOALPOST {i} - `{gp['name'].upper()}`", value=field_value, inline=False)

    show_epilogue = (
        (draft.ending_name.strip() or draft.ending_message.strip())
        and (
            not public
            or draft.arc_status == "COMPLETE"
            or draft.current_progress >= draft.max_progress
        )
    )
    if show_epilogue:
        embed.add_field(
            name=f"EPILOGUE - `{(draft.ending_name.strip() or 'EPILOGUE').upper()}`",
            value=quote_block(draft.ending_message),
            inline=False,
        )

    if not public:
        visible_goalpost_limit = min(MAX_GOALPOSTS, draft.max_goalpost)
        goalpost_progress_values = " → ".join(["0"] + [str(as_int(draft.goalposts[i]["progress"], i * draft.progress_scaling)) for i in range(1, visible_goalpost_limit + 1)])
        embed.add_field(
            name="Story Arc Settings",
            value="\n".join([
                f"> `ARC STATUS:` {draft.arc_status}",
                f"> `CURRENT PROGRESS:` {draft.current_progress}",
                f"> `MAX PROGRESS:` {draft.max_progress}",
                f"> `GOALPOST COUNT:` {draft.max_goalpost}",
                f"> `PROGRESS SCALING:` {draft.progress_scaling}",
                f"> `MISSION VALUE:` {draft.mission_value}",
                f"> `THREAD VALUE:` {draft.thread_value}",
                f"> `VOICE VALUE:` {draft.voice_value}",
                f"> `EMBED COLOR:` {draft.embed_color}",
                f"> `CREATOR:` {draft.creator_id or 'Unassigned'}",
                f"> `ALERT USERS:` {', '.join(str(user_id) for user_id in draft.alert_user_ids) or 'None'}",
                f"> `DEV THREAD ID:` {draft.dev_thread_id or 'Placeholder'}",
                f"> `THREAD ID:` {draft.thread_id or 'Placeholder'}",
                f"> `DEV THREAD MESSAGE ID:` {draft.dev_thread_message_id or 'Placeholder'}",
                f"> `THREAD MESSAGE ID:` {draft.thread_message_id or 'Placeholder'}",
                f"> `GOALPOST PROGRESS:` {goalpost_progress_values}",
            ]),
            inline=False,
        )
    return embed


def error_embed(message: str) -> nextcord.Embed:
    return nextcord.Embed(description=message, color=nextcord.Color.red())


async def _resolve_story_arc_starter_message(channel, stored_message_id: str):
    candidate_ids = []
    raw_message_id = str(stored_message_id or "").strip()
    if raw_message_id and raw_message_id.lower() != "placeholder":
        try:
            candidate_ids.append(int(raw_message_id))
        except Exception:
            pass

    try:
        thread_id = int(channel.id)
        if thread_id not in candidate_ids:
            candidate_ids.append(thread_id)
    except Exception:
        pass

    for message_id in candidate_ids:
        try:
            return await channel.fetch_message(message_id)
        except Exception:
            continue

    first_message = None
    try:
        async for msg in channel.history(limit=1, oldest_first=True):
            first_message = msg
            break
    except Exception:
        return None
    return first_message


async def _refresh_story_arc_thread(bot, thread_id: str, message_id: str, draft: StoryArcDraft, public: bool):
    draft.normalize()
    if not thread_id or str(thread_id).strip().lower() == "placeholder":
        return False
    try:
        channel = await bot.fetch_channel(int(thread_id))
    except Exception:
        return False
    try:
        starter_message = await _resolve_story_arc_starter_message(channel, message_id)
        if starter_message is None:
            return False
        await starter_message.edit(embed=build_story_arc_embed(draft, public=public))
        new_name = draft.name
        if public and draft.arc_status == "COMPLETE" and not new_name.endswith(" [COMPLETE]"):
            new_name = f"{new_name} [COMPLETE]"
        elif public and draft.arc_status != "COMPLETE":
            new_name = re.sub(r"\s*\[COMPLETE\]$", "", new_name)
        if getattr(channel, "name", None) != new_name:
            await channel.edit(name=new_name)
        return True
    except Exception:
        return False


async def refresh_public_thread_post(bot, draft: StoryArcDraft):
    await _refresh_story_arc_thread(bot, draft.thread_id, draft.thread_message_id, draft, public=True)


async def refresh_dev_thread_post(bot, draft: StoryArcDraft):
    await _refresh_story_arc_thread(bot, draft.dev_thread_id, draft.dev_thread_message_id, draft, public=False)


async def create_story_arc_thread(forum, draft: StoryArcDraft, public: bool, applied_tags=None):
    create_kwargs = {
        "name": draft.name,
        "embed": build_story_arc_embed(draft, public=public),
    }
    if applied_tags is not None:
        create_kwargs["applied_tags"] = applied_tags

    thread = await forum.create_thread(**create_kwargs)
    thread_obj = getattr(thread, "thread", thread)
    message_obj = getattr(thread, "message", None)

    thread_id = str(getattr(thread_obj, "id", "") or "Placeholder")
    message_id = ""

    if message_obj is not None and getattr(message_obj, "id", None):
        message_id = str(message_obj.id)
    elif getattr(thread_obj, "id", None):
        try:
            fetched_message = await thread_obj.fetch_message(thread_obj.id)
            if fetched_message is not None:
                message_id = str(fetched_message.id)
        except Exception:
            message_id = str(thread_obj.id)

    if not message_id and thread_id and thread_id.lower() != "placeholder":
        message_id = thread_id

    return thread_obj, (message_id or "Placeholder")


async def ping_story_arc_alert_users(channel, user_ids: List[int]):
    guild = getattr(channel, "guild", None)
    mentions = build_user_mentions(guild, user_ids)
    if not mentions:
        return
    try:
        message = await channel.send(
            " ".join(mentions),
            allowed_mentions=nextcord.AllowedMentions(users=True, roles=False, everyone=False),
        )
    except Exception:
        return
    try:
        await message.delete()
    except Exception:
        pass


async def ping_active_agents_role(channel):
    guild = getattr(channel, "guild", None)
    if guild is None:
        return
    active_agents_role = guild.get_role(ACTIVE_AGENTS_ROLE_ID)
    if active_agents_role is None:
        return
    try:
        message = await channel.send(
            active_agents_role.mention,
            allowed_mentions=nextcord.AllowedMentions(users=False, roles=True, everyone=False),
        )
    except Exception:
        return
    try:
        await message.delete()
    except Exception:
        pass


async def resolve_story_arc_thread_channel(bot, raw_value: str):
    value = str(raw_value or "").strip()
    if not value or value.lower() == "placeholder":
        return None
    try:
        thread_id = int(value)
    except Exception:
        return None
    channel = bot.get_channel(thread_id)
    if channel is not None:
        return channel
    try:
        return await bot.fetch_channel(thread_id)
    except Exception:
        return None



def build_story_arc_thread_url(guild_id: int, thread_id: str) -> str:
    return f"https://discord.com/channels/{guild_id}/{thread_id}"


async def resolve_progression_alert_channel(bot):
    channel = bot.get_channel(PROGRESSION_ALERT_CHANNEL_ID)
    if channel is not None:
        return channel
    try:
        return await bot.fetch_channel(PROGRESSION_ALERT_CHANNEL_ID)
    except Exception:
        return None


def get_reached_goalpost_numbers(previous_goalpost: int, new_goalpost: int, max_goalpost: int) -> List[int]:
    if new_goalpost <= previous_goalpost:
        return []
    upper_bound = min(new_goalpost, max_goalpost, MAX_GOALPOSTS)
    return list(range(max(1, previous_goalpost + 1), upper_bound + 1))


async def post_goalpost_reached_alert(bot, draft: "StoryArcDraft", goalpost_number: int):
    draft.normalize()
    if not draft.thread_id or str(draft.thread_id).strip().lower() == "placeholder":
        return False

    alert_channel = await resolve_progression_alert_channel(bot)
    if alert_channel is None:
        return False

    gp = draft.goalposts.get(goalpost_number)
    if not gp:
        return False

    goalpost_name = str(gp.get("name", "")).strip() or f"Goalpost {goalpost_number}"
    thread_url = build_story_arc_thread_url(alert_channel.guild.id, draft.thread_id)

    embed = nextcord.Embed(
        title="PROGRESSION NOTICE // GOALPOST REACHED",
        description=(
            "**ATTENTION ALL FBC AGENTS**\n\n"
            f'Case progression has advanced for **"{draft.name}."** Personnel are advised to review the updated file and remain alert for related operational changes.'
        ),
        color=parse_hex_color(draft.embed_color),
    )
    embed.set_thumbnail(url=PROGRESSION_ALERT_ICON_URL)
    embed.add_field(
        name="FILE ACCESS",
        value=f"[GOALPOST {goalpost_number} - {goalpost_name}]({thread_url})",
        inline=False,
    )
    embed.set_footer(text="FBC Records & Review // Automated Progression Alert")

    try:
        await alert_channel.send(embed=embed)
        return True
    except Exception:
        return False


class GoalpostAnnouncementConfirmView(nextcord.ui.View):
    def __init__(self, bot, dev_thread_id: str, goalpost_number: int):
        super().__init__(timeout=None)
        self.bot = bot
        self.dev_thread_id = str(dev_thread_id or "").strip()
        self.goalpost_number = int(goalpost_number)

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        member = interaction.user if isinstance(interaction.user, nextcord.Member) else None
        if member is None or not is_director(member):
            await interaction.response.send_message("Only Directors can use this control.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Post Announcement", style=nextcord.ButtonStyle.success, custom_id="storyarc:postannouncement")
    async def post_announcement(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        row_index = find_arc_row_by_dev_thread_id(self.dev_thread_id)
        if not row_index:
            await interaction.response.send_message(embed=error_embed("That story arc could not be found."), ephemeral=True)
            return

        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        if draft.pending_goalpost_announcement != self.goalpost_number:
            await interaction.response.edit_message(
                embed=nextcord.Embed(description="That goalpost announcement is no longer pending.", color=nextcord.Color.red()),
                view=None,
                content=None,
            )
            return

        posted = await post_goalpost_reached_alert(self.bot, draft, self.goalpost_number)
        if not posted:
            await interaction.response.send_message(embed=error_embed("Failed to post the progression announcement."), ephemeral=True)
            return

        draft.pending_goalpost_announcement = 0
        draft.pending_goalpost_alert_message_id = ""
        save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)

        cog = self.bot.get_cog("StoryArcCog")
        if cog and hasattr(cog, "invalidate_arc_choice_cache"):
            cog.invalidate_arc_choice_cache()

        await refresh_dev_thread_post(self.bot, draft)
        await refresh_public_thread_post(self.bot, draft)
        await interaction.response.edit_message(
            content=None,
            embed=nextcord.Embed(description=f"Goalpost {self.goalpost_number} announcement posted.", color=nextcord.Color.green()),
            view=None,
        )


async def queue_goalpost_reached_alert(bot, draft: "StoryArcDraft", goalpost_number: int) -> bool:
    draft.normalize()
    if not draft.dev_thread_id or str(draft.dev_thread_id).strip().lower() == "placeholder":
        return False
    if draft.pending_goalpost_announcement:
        return False

    dev_thread = await resolve_story_arc_thread_channel(bot, draft.dev_thread_id)
    if not isinstance(dev_thread, nextcord.Thread):
        return False

    gp = draft.goalposts.get(goalpost_number)
    if not gp:
        return False

    goalpost_name = str(gp.get("name", "")).strip() or f"Goalpost {goalpost_number}"
    embed = nextcord.Embed(
        title=f"Goalpost {goalpost_number} reached!",
        description=(
            f"**{draft.name}** has reached **GOALPOST {goalpost_number} - {goalpost_name}**.\n\n"
            "Press the button below when you want to post the public announcement."
        ),
        color=parse_hex_color(draft.embed_color),
    )
    embed.set_thumbnail(url=PROGRESSION_ALERT_ICON_URL)

    mention_targets = [f"<@&{DIRECTOR_ROLE_ID}>", *build_user_mentions(dev_thread.guild, draft.alert_user_ids)]
    mention_text = " ".join(dict.fromkeys([target for target in mention_targets if target]))

    try:
        message = await dev_thread.send(
            content=mention_text or None,
            embed=embed,
            view=GoalpostAnnouncementConfirmView(bot, draft.dev_thread_id, goalpost_number),
            allowed_mentions=nextcord.AllowedMentions(users=True, roles=True, everyone=False),
        )
        draft.pending_goalpost_announcement = goalpost_number
        draft.pending_goalpost_alert_message_id = str(message.id)
        return True
    except Exception:
        return False


async def post_arc_started_alert(bot, draft: "StoryArcDraft"):
    draft.normalize()
    if not draft.thread_id or str(draft.thread_id).strip().lower() == "placeholder":
        return False

    alert_channel = await resolve_progression_alert_channel(bot)
    if alert_channel is None:
        return False

    thread_url = build_story_arc_thread_url(alert_channel.guild.id, draft.thread_id)

    embed = nextcord.Embed(
        title="PROGRESSION NOTICE // NEW CASE FILE OPENED",
        description=(
            "**ATTENTION ALL FBC AGENTS**\n\n"
            f'A new case file, **"{draft.name}"**, has been opened. Personnel are advised to review the updated file and remain alert for related operational developments.'
        ),
        color=parse_hex_color(draft.embed_color),
    )
    embed.set_thumbnail(url=PROGRESSION_ALERT_ICON_URL)
    embed.add_field(
        name="FILE ACCESS",
        value=f"[VIEW CASE FILE]({thread_url})",
        inline=False,
    )
    embed.set_footer(text="FBC Records & Review // Case Initialization Notice")

    try:
        await alert_channel.send(embed=embed)
        return True
    except Exception:
        return False


async def post_arc_completed_alert(bot, draft: "StoryArcDraft"):
    draft.normalize()
    if not draft.thread_id or str(draft.thread_id).strip().lower() == "placeholder":
        return False

    alert_channel = await resolve_progression_alert_channel(bot)
    if alert_channel is None:
        return False

    thread_url = build_story_arc_thread_url(alert_channel.guild.id, draft.thread_id)
    ending_name = (draft.ending_name or "").strip() or "Epilogue"

    embed = nextcord.Embed(
        title="PROGRESSION NOTICE // CASE FILE CLOSED",
        description=(
            "**ATTENTION ALL FBC AGENTS**\n\n"
            f'Case progression for **"{draft.name}"** has concluded. Final review materials are now available, and personnel are advised to consult the updated file for closure details and any resulting operational changes.'
        ),
        color=parse_hex_color(draft.embed_color),
    )
    embed.set_thumbnail(url=PROGRESSION_ALERT_ICON_URL)
    embed.add_field(
        name="FILE ACCESS",
        value=f"[EPILOGUE - {ending_name}]({thread_url})",
        inline=False,
    )
    embed.set_footer(text="FBC Records & Review // Case Closure Notice")

    try:
        await alert_channel.send(embed=embed)
        return True
    except Exception:
        return False


async def post_dev_progress_update(bot, draft: StoryArcDraft, amount: int, source_name: str, source_url: str, title: str = "MISSION REPORT", participants_text: str = ""):
    draft.normalize()
    if not draft.dev_thread_id or str(draft.dev_thread_id).strip().lower() == "placeholder" or amount <= 0:
        return False

    channel = await resolve_story_arc_thread_channel(bot, draft.dev_thread_id)
    if channel is None:
        return False

    original_progress = max(0, draft.current_progress - amount)
    new_progress = draft.current_progress

    next_goalpost_threshold = None
    for i in range(1, min(draft.max_goalpost, MAX_GOALPOSTS) + 1):
        threshold = as_int(draft.goalposts[i]["progress"], i * draft.progress_scaling)
        if new_progress < threshold:
            next_goalpost_threshold = threshold
            break

    if next_goalpost_threshold is None:
        next_goalpost_threshold = draft.max_progress

    remaining_to_next_goalpost = max(0, next_goalpost_threshold - new_progress)

    source_label = (source_name or draft.name).strip() or draft.name
    description_lines = [f"## [{source_label}]({source_url})" if str(source_url or "").strip() else f"## {source_label}"]
    if participants_text:
        description_lines.append(f"Participants: {participants_text}")
    description_lines.append(f"**Progress:** {original_progress} → {new_progress} (+{amount})")
    description_lines.append(f"Amount to Reach Next Goalpost: **{remaining_to_next_goalpost}({next_goalpost_threshold})**")

    embed = nextcord.Embed(
        title=title,
        description="\n".join(description_lines),
        color=parse_hex_color(draft.embed_color),
    )

    if title in {"THREAD CLAIM", "VOICE CLAIM"}:
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3767/3767084.png")
    else:
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1317/1317755.png")

    try:
        await channel.send(embed=embed)
        return True
    except Exception:
        return False


class NameModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Arc Name")
        self.view_ref = view
        self.arc_name = nextcord.ui.TextInput(
            label="Arc Name",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=view.draft.name or None,
            max_length=100,
        )
        self.add_item(self.arc_name)

    async def callback(self, interaction: nextcord.Interaction):
        new_name = normalize_arc_name(str(self.arc_name.value).strip())
        if not new_name:
            await interaction.response.send_message(embed=error_embed("Arc name cannot be blank."), ephemeral=True)
            return
        existing = find_arc_row_by_name(new_name)
        if existing and (self.view_ref.row_index is None or existing != self.view_ref.row_index):
            await interaction.response.send_message(embed=error_embed(f'A story arc named "{new_name}" already exists.'), ephemeral=True)
            return
        self.view_ref.draft.name = new_name
        await self.view_ref.refresh_editor(interaction)


class ArcDescriptionModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Arc Description")
        self.view_ref = view
        self.arc_description = nextcord.ui.TextInput(
            label="Arc Description",
            style=nextcord.TextInputStyle.paragraph,
            required=True,
            default_value=view.draft.description or None,
            max_length=4000,
        )
        self.add_item(self.arc_description)

    async def callback(self, interaction: nextcord.Interaction):
        self.view_ref.draft.description = str(self.arc_description.value).strip() or "Placeholder"
        await self.view_ref.refresh_editor(interaction)


class ProgressTextModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Progress Text")
        self.view_ref = view
        self.progress_text = nextcord.ui.TextInput(
            label="Progress Text",
            style=nextcord.TextInputStyle.paragraph,
            required=True,
            default_value=view.draft.progress_text or DEFAULT_PROGRESS_TEXT,
            max_length=4000,
            placeholder="Make any additional changes to the below text, as needed.",
        )
        self.add_item(self.progress_text)

    async def callback(self, interaction: nextcord.Interaction):
        self.view_ref.draft.progress_text = str(self.progress_text.value).strip() or DEFAULT_PROGRESS_TEXT
        await self.view_ref.refresh_editor(interaction)


class ThreadTopicsModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Thread Topics")
        self.view_ref = view
        self.thread_topics = nextcord.ui.TextInput(
            label="Thread Topics (one entry per line)",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            default_value=view.draft.thread_topics or None,
            max_length=4000,
            placeholder="Put each entry on a new line",
        )
        self.add_item(self.thread_topics)

    async def callback(self, interaction: nextcord.Interaction):
        self.view_ref.draft.thread_topics = str(self.thread_topics.value).strip() or "Placeholder"
        await self.view_ref.refresh_editor(interaction)


class CurrentProgressModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Current Progress")
        self.view_ref = view
        self.current_progress = nextcord.ui.TextInput(
            label="Current Progress",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.current_progress),
            max_length=10,
            placeholder="Warning: this is irreversible after submission",
        )
        self.add_item(self.current_progress)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            value = int(str(self.current_progress.value).strip())
            if value < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(embed=error_embed("Current Progress must be 0 or greater."), ephemeral=True)
            return
        self.view_ref.draft.current_progress = value
        await self.view_ref.refresh_editor(interaction)


class IconModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Thread Icon")
        self.view_ref = view
        self.icon_url = nextcord.ui.TextInput(
            label="Thread Icon URL",
            style=nextcord.TextInputStyle.short,
            required=False,
            default_value=view.draft.icon or DEFAULT_STORY_ARC_IMAGE_URL,
            max_length=1000,
            placeholder="Direct image URL for the thumbnail",
        )
        self.add_item(self.icon_url)

    async def callback(self, interaction: nextcord.Interaction):
        self.view_ref.draft.icon = str(self.icon_url.value).strip() or DEFAULT_STORY_ARC_IMAGE_URL
        await self.view_ref.refresh_editor(interaction)


class EmbedColorModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Embed Color")
        self.view_ref = view
        self.color_input = nextcord.ui.TextInput(
            label="Hex Color Code (default: #FF0000)",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=view.draft.embed_color or DEFAULT_EMBED_COLOR,
            placeholder="#FF0000",
            max_length=7,
        )
        self.add_item(self.color_input)

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.color_input.value).strip()
        if not VALID_HEX_RE.match(value):
            await interaction.response.send_message(
                embed=error_embed("Please enter a valid 6-digit hex code like `#FF0000`."),
                ephemeral=True,
            )
            return
        self.view_ref.draft.embed_color = value.upper()
        await self.view_ref.refresh_editor(interaction)


class MaxProgressModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Max Progress")
        self.view_ref = view
        self.max_progress = nextcord.ui.TextInput(
            label="Max Progress",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.max_progress),
            max_length=10,
        )
        self.add_item(self.max_progress)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            value = int(str(self.max_progress.value).strip())
            if value < 1:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(embed=error_embed("Max Progress must be 1 or greater."), ephemeral=True)
            return
        self.view_ref.draft.max_progress = value
        await self.view_ref.refresh_editor(interaction)


class GoalpostCountModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Goalpost Count")
        self.view_ref = view
        self.goalpost_count = nextcord.ui.TextInput(
            label="Goalpost Count (sets Max Goalpost)",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.max_goalpost),
            max_length=2,
            placeholder="This sets how many Goalpost fields will display",
        )
        self.add_item(self.goalpost_count)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            value = int(str(self.goalpost_count.value).strip())
            if value < 1 or value > MAX_GOALPOSTS:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed(f"Goalpost Count must be between 1 and {MAX_GOALPOSTS}."),
                ephemeral=True,
            )
            return
        self.view_ref.draft.max_goalpost = value
        self.view_ref.rebuild_buttons()
        await self.view_ref.refresh_editor(interaction)


class ProgressionModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Progression")
        self.view_ref = view
        self.current_progress = nextcord.ui.TextInput(
            label="Current Progress",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.current_progress),
            max_length=10,
            placeholder="Warning: this is irreversible after submission",
        )
        self.max_progress = nextcord.ui.TextInput(
            label="Max Progress",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.max_progress),
            max_length=10,
        )
        self.goalpost_count = nextcord.ui.TextInput(
            label="Goalpost Count (sets Max Goalpost)",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.max_goalpost),
            max_length=2,
            placeholder="This sets how many Goalpost fields will display",
        )
        self.mission_value = nextcord.ui.TextInput(
            label="Mission Value",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.mission_value),
            max_length=5,
            placeholder="Sets the base mission progress earned for completion",
        )
        self.thread_value = nextcord.ui.TextInput(
            label="Thread Value",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.thread_value),
            max_length=5,
            placeholder="Sets the base progress earned for completing a thread",
        )
        self.add_item(self.current_progress)
        self.add_item(self.max_progress)
        self.add_item(self.goalpost_count)
        self.add_item(self.mission_value)
        self.add_item(self.thread_value)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            current_progress = int(str(self.current_progress.value).strip())
            if current_progress < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Current Progress must be 0 or greater."),
                ephemeral=True,
            )
            return

        try:
            max_progress = int(str(self.max_progress.value).strip())
            if max_progress < 1:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Max Progress must be 1 or greater."),
                ephemeral=True,
            )
            return

        try:
            goalpost_count = int(str(self.goalpost_count.value).strip())
            if goalpost_count < 1 or goalpost_count > MAX_GOALPOSTS:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed(f"Goalpost Count must be between 1 and {MAX_GOALPOSTS}."),
                ephemeral=True,
            )
            return

        try:
            mission_value = int(str(self.mission_value.value).strip())
            if mission_value < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Mission Value must be 0 or greater."),
                ephemeral=True,
            )
            return

        try:
            thread_value = int(str(self.thread_value.value).strip())
            if thread_value < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Thread Value must be 0 or greater."),
                ephemeral=True,
            )
            return

        self.view_ref.draft.current_progress = current_progress
        self.view_ref.draft.max_progress = max_progress
        self.view_ref.draft.max_goalpost = goalpost_count
        self.view_ref.draft.mission_value = mission_value
        self.view_ref.draft.thread_value = thread_value
        self.view_ref.rebuild_buttons()

        await self.view_ref.refresh_editor(interaction)


class VoiceValueModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Voice Value")
        self.view_ref = view
        self.voice_value = nextcord.ui.TextInput(
            label="Voice Value",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(view.draft.voice_value),
            max_length=5,
            placeholder="Sets the base progress earned for a voice claim",
        )
        self.add_item(self.voice_value)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            value = int(str(self.voice_value.value).strip())
            if value < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Voice Value must be 0 or greater."),
                ephemeral=True,
            )
            return
        self.view_ref.draft.voice_value = value
        await self.view_ref.refresh_editor(interaction)


class GoalpostModal(nextcord.ui.Modal):
    def __init__(self, view, goalpost_number: int):
        super().__init__(f"Goalpost {goalpost_number}")
        self.view_ref = view
        self.goalpost_number = goalpost_number
        gp = view.draft.goalposts[goalpost_number]
        self.goalpost_name = nextcord.ui.TextInput(
            label="Name",
            style=nextcord.TextInputStyle.short,
            required=False,
            default_value=gp["name"] or None,
            max_length=100,
        )
        self.goalpost_description = nextcord.ui.TextInput(
            label="Description",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            default_value=gp["description"] or None,
            max_length=4000,
        )
        self.goalpost_progress = nextcord.ui.TextInput(
            label="Progress Requirement",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(gp["progress"]),
            max_length=10,
            placeholder="This Goalpost begins at this much Progress",
        )
        self.add_item(self.goalpost_name)
        self.add_item(self.goalpost_description)
        self.add_item(self.goalpost_progress)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            progress_req = int(str(self.goalpost_progress.value).strip())
            if progress_req < 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(embed=error_embed("Progress Requirement must be 0 or greater."), ephemeral=True)
            return
        gp = self.view_ref.draft.goalposts[self.goalpost_number]
        gp["name"] = str(self.goalpost_name.value).strip() or "Placeholder"
        gp["description"] = str(self.goalpost_description.value).strip() or "Placeholder"
        gp["progress"] = progress_req
        await self.view_ref.refresh_editor(interaction)


class EpilogueModal(nextcord.ui.Modal):
    def __init__(self, view):
        super().__init__("Arc Epilogue")
        self.view_ref = view
        self.ending_name = nextcord.ui.TextInput(
            label="Epilogue Name",
            style=nextcord.TextInputStyle.short,
            required=False,
            default_value=view.draft.ending_name or None,
            max_length=100,
        )
        self.ending_message = nextcord.ui.TextInput(
            label="Closing Summary",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            default_value=view.draft.ending_message or None,
            max_length=4000,
        )
        self.delete_existing = nextcord.ui.TextInput(
            label="Delete existing ending? yes / no",
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value="No",
            max_length=3,
        )
        self.add_item(self.ending_name)
        self.add_item(self.ending_message)
        self.add_item(self.delete_existing)

    async def callback(self, interaction: nextcord.Interaction):
        delete_value = str(self.delete_existing.value).strip().lower()
        if delete_value in {"yes", "y"}:
            self.view_ref.draft.ending_name = "Placeholder"
            self.view_ref.draft.ending_message = "Placeholder"
        else:
            self.view_ref.draft.ending_name = str(self.ending_name.value).strip() or "Placeholder"
            self.view_ref.draft.ending_message = str(self.ending_message.value).strip() or "Placeholder"
        await self.view_ref.save_and_refresh_public()
        await self.view_ref.refresh_editor(interaction)


class StoryArcEditorView(nextcord.ui.View):
    def __init__(self, bot, author_id: int, draft: StoryArcDraft, mode: str, row_index: Optional[int] = None):
        super().__init__(timeout=900)
        self.bot = bot
        self.author_id = author_id
        self.draft = draft
        self.mode = mode
        self.row_index = row_index
        self.message = None
        self.rebuild_buttons()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the original user can use these buttons.", ephemeral=True)
            return False
        return True

    def rebuild_buttons(self):
        self.clear_items()
        self.add_item(NameButton())
        self.add_item(ArcDescriptionButton())
        self.add_item(ProgressTextButton())
        self.add_item(ThreadTopicsButton())
        self.add_item(IconButton())
        self.add_item(EmbedColorButton())
        self.add_item(AlertUsersButton())

        self.add_item(ProgressionButton())
        self.add_item(VoiceValueButton())

        for i in range(1, self.draft.max_goalpost + 1):
            self.add_item(GoalpostButton(i))
        self.add_item(EpilogueButton())

        if self.mode == "update":
            if self.draft.arc_status == "INACTIVE":
                self.add_item(StartArcButton())
            if self.draft.arc_status == "ACTIVE":
                self.add_item(EndArcButton())
            if self.draft.arc_status == "COMPLETE":
                self.add_item(RestartArcButton())
        self.add_item(SubmitArcButton())
        self.add_item(CancelArcButton())

    async def refresh_editor(self, interaction: nextcord.Interaction):
        self.rebuild_buttons()
        await interaction.response.edit_message(embed=build_story_arc_embed(self.draft), view=self)

    async def save(self):
        ensure_story_arc_headers()
        previous_draft = None
        if self.mode == "update" and self.row_index is not None:
            previous_draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(self.row_index))

        self.draft.normalize()
        if not self.draft.creator_id:
            self.draft.creator_id = str(self.author_id)
        existing = find_arc_row_by_name(self.draft.name)
        if self.mode == "create":
            if existing:
                raise ValueError(f'A story arc named "{self.draft.name}" already exists.')

            self.row_index = save_story_arc_record(row_values_to_map(self.draft.to_row()))
            if self.row_index is None:
                raise ValueError("Failed to create the local story arc record.")

            if not self.draft.dev_thread_id or str(self.draft.dev_thread_id).strip().lower() == "placeholder":
                forum = await self.bot.fetch_channel(DEV_FORUM_CHANNEL_ID)
                thread_obj, message_id = await create_story_arc_thread(forum, self.draft, public=False)
                self.draft.dev_thread_id = str(thread_obj.id)
                self.draft.dev_thread_message_id = message_id

            save_story_arc_record(row_values_to_map(self.draft.to_row()), row_id=self.row_index)


        else:
            if self.row_index is None:
                raise ValueError("No local row is attached to this editor.")
            save_story_arc_record(row_values_to_map(self.draft.to_row()), row_id=self.row_index)

        cog = self.bot.get_cog("StoryArcCog")
        if cog and hasattr(cog, "invalidate_arc_choice_cache"):
            cog.invalidate_arc_choice_cache()
        await refresh_dev_thread_post(self.bot, self.draft)
        dev_thread = await resolve_story_arc_thread_channel(self.bot, self.draft.dev_thread_id)
        if dev_thread is not None:
            await ping_story_arc_alert_users(dev_thread, self.draft.alert_user_ids)
        await refresh_public_thread_post(self.bot, self.draft)

        if previous_draft is not None and self.draft.arc_status == "ACTIVE":
            reached_goalposts = get_reached_goalpost_numbers(
                previous_draft.current_goalpost,
                self.draft.current_goalpost,
                self.draft.max_goalpost,
            )
            for goalpost_number in reached_goalposts:
                queued = await queue_goalpost_reached_alert(self.bot, self.draft, goalpost_number)
                if queued and self.row_index is not None:
                    save_story_arc_record(row_values_to_map(self.draft.to_row()), row_id=self.row_index)
                    break

    async def save_and_refresh_public(self):
        if self.mode != "update" or self.row_index is None:
            return
        await self.save()


class NameButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Name", style=nextcord.ButtonStyle.primary, row=0)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(NameModal(self.view))


class ArcDescriptionButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Arc Description", style=nextcord.ButtonStyle.primary, row=0)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(ArcDescriptionModal(self.view))


class ProgressTextButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Progress Text", style=nextcord.ButtonStyle.primary, row=0)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(ProgressTextModal(self.view))


class ThreadTopicsButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Thread Topics", style=nextcord.ButtonStyle.primary, row=0)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(ThreadTopicsModal(self.view))


class IconButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Icon", style=nextcord.ButtonStyle.primary, row=0)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(IconModal(self.view))


class AlertUsersButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Add Users", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        view: StoryArcEditorView = self.view
        picker = StoryArcAlertUsersView(view, interaction.guild)
        await interaction.response.send_message(embed=picker.build_embed(), view=picker, ephemeral=True)


class EmbedColorButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Embed Color", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(EmbedColorModal(self.view))


class CurrentProgressButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Current Progress", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(CurrentProgressModal(self.view))


class MaxProgressButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Max Progress", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(MaxProgressModal(self.view))


class GoalpostCountButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Goalpost Count", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(GoalpostCountModal(self.view))


class ProgressionButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Progression", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(ProgressionModal(self.view))


class VoiceValueButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Voice Value", style=nextcord.ButtonStyle.primary, row=1)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(VoiceValueModal(self.view))


class GoalpostButton(nextcord.ui.Button):
    def __init__(self, number: int):
        row = 2 if number <= 4 else 3
        super().__init__(label=f"Goalpost {number}", style=nextcord.ButtonStyle.secondary, row=row)
        self.number = number

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(GoalpostModal(self.view, self.number))


class EpilogueButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Epilogue", style=nextcord.ButtonStyle.secondary, row=3)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(EpilogueModal(self.view))


class StoryArcAlertUserSelect(nextcord.ui.UserSelect):
    def __init__(self, parent_view: "StoryArcAlertUsersView"):
        self.parent_view = parent_view
        super().__init__(placeholder="Add users to alert", min_values=1, max_values=25)

    async def callback(self, interaction: nextcord.Interaction):
        selected = set(self.parent_view.selected_ids)
        for user in self.values:
            selected.add(int(user.id))
        self.parent_view.selected_ids = list(selected)
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class StoryArcAlertUserRemoveSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "StoryArcAlertUsersView"):
        self.parent_view = parent_view
        guild = parent_view.guild
        options = []
        for user_id in parent_view.selected_ids[:25]:
            member = guild.get_member(int(user_id)) if guild is not None else None
            label = member.display_name if member is not None else str(user_id)
            options.append(nextcord.SelectOption(label=label[:100], value=str(user_id)))
        super().__init__(
            placeholder="Remove selected users",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No removable users", value="__none__")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no users to remove.", ephemeral=True)
            return
        user_id = int(value)
        self.parent_view.selected_ids = [item for item in self.parent_view.selected_ids if item != user_id]
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class StoryArcAlertUsersConfirmButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: StoryArcAlertUsersView = self.view
        view.parent_view.draft.alert_user_ids = list(dict.fromkeys(view.selected_ids))
        view.parent_view.rebuild_buttons()
        if view.parent_view.message is not None:
            await view.parent_view.message.edit(embed=build_story_arc_embed(view.parent_view.draft), view=view.parent_view)
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Goalpost alert users updated.", color=nextcord.Color.green()),
            view=None,
        )


class StoryArcAlertUsersCancelButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Abort", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="User alert selection canceled.", color=nextcord.Color.red()),
            view=None,
        )


class StoryArcAlertUsersView(nextcord.ui.View):
    def __init__(self, parent_view: "StoryArcEditorView", guild: Optional[nextcord.Guild]):
        super().__init__(timeout=300)
        self.parent_view = parent_view
        self.guild = guild
        self.selected_ids = list(dict.fromkeys(parent_view.draft.alert_user_ids))
        self.rebuild_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.parent_view.author_id:
            await interaction.response.send_message("Only the original user can use these buttons.", ephemeral=True)
            return False
        return True

    def build_embed(self) -> nextcord.Embed:
        mentions = [f"• {mention}" for mention in build_user_mentions(self.guild, self.selected_ids)]
        return nextcord.Embed(
            title="Goalpost Alert Users",
            description=(
                "Choose which users should be alerted when goalposts are reached.\n\n"
                "**Selected Users**\n"
                + ("\n".join(mentions) if mentions else "—")
            ),
            color=parse_hex_color(self.parent_view.draft.embed_color),
        )

    def rebuild_components(self):
        self.clear_items()
        self.add_item(StoryArcAlertUserSelect(self))
        self.add_item(StoryArcAlertUserRemoveSelect(self))
        self.add_item(StoryArcAlertUsersConfirmButton())
        self.add_item(StoryArcAlertUsersCancelButton())


class SubmitArcButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=nextcord.ButtonStyle.success, row=4)

    async def callback(self, interaction: nextcord.Interaction):
        view: StoryArcEditorView = self.view
        await interaction.response.defer()
        try:
            await view.save()
        except Exception as e:
            await interaction.edit_original_message(
                embed=error_embed(f"Failed to save story arc: `{e}`"),
                view=None,
            )
            return
        embed = nextcord.Embed(
            description=f"Story arc `{view.draft.name}` saved successfully.",
            color=nextcord.Color.green(),
        )
        await interaction.edit_original_message(embed=embed, view=None)


class CancelArcButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger, row=4)

    async def callback(self, interaction: nextcord.Interaction):
        view: StoryArcEditorView = self.view
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Story arc editor closed.", color=nextcord.Color.red()),
            view=None,
        )


class ConfirmStartArcView(nextcord.ui.View):
    def __init__(self, parent: StoryArcEditorView):
        super().__init__(timeout=300)
        self.parent_view = parent

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return interaction.user.id == self.parent_view.author_id

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success)
    async def confirm(self, button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        draft = self.parent_view.draft
        try:
            forum = await self.parent_view.bot.fetch_channel(FORUM_CHANNEL_ID)
            tag = nextcord.Object(id=ACTIVE_TAG_ID)
            thread_obj, message_id = await create_story_arc_thread(
                forum,
                draft,
                public=True,
                applied_tags=[tag],
            )
            await ping_active_agents_role(thread_obj)
            draft.thread_id = str(thread_obj.id)
            draft.thread_message_id = message_id
            draft.arc_status = "ACTIVE"
            await self.parent_view.save_and_refresh_public()
            await post_arc_started_alert(self.parent_view.bot, draft)
        except Exception as e:
            await interaction.followup.edit_message(interaction.message.id, embed=error_embed(f"Failed to start arc: `{e}`"), view=None)
            return
        embed = nextcord.Embed(
            description=f"Arc created successfully.\n\nThread: <#{draft.thread_id}>",
            color=nextcord.Color.green(),
        )
        await interaction.followup.edit_message(interaction.message.id, embed=embed, view=None)

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Arc start canceled.", color=nextcord.Color.red()),
            view=None,
        )


class StartArcButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Start Arc", style=nextcord.ButtonStyle.secondary, row=4)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description=(
                    "Are you sure? Setting this arc to ACTIVE will create a new forum entry in "
                    "the story arc forum channel using the current embed preview."
                ),
                color=nextcord.Color.yellow(),
            ),
            view=ConfirmStartArcView(self.view),
        )


class ConfirmEndArcView(nextcord.ui.View):
    def __init__(self, parent: StoryArcEditorView):
        super().__init__(timeout=300)
        self.parent_view = parent

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return interaction.user.id == self.parent_view.author_id

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success)
    async def confirm(self, button, interaction: nextcord.Interaction):
        await interaction.response.send_modal(EndArcModal(self.parent_view))

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Arc ending canceled.", color=nextcord.Color.red()),
            view=None,
        )


class EndArcModal(nextcord.ui.Modal):
    def __init__(self, parent: StoryArcEditorView):
        super().__init__("End Arc")
        self.parent_view = parent
        self.epilogue_name = nextcord.ui.TextInput(
            label="Epilogue Ending",
            style=nextcord.TextInputStyle.short,
            required=True,
            max_length=100,
        )
        self.closing_summary = nextcord.ui.TextInput(
            label="Closing Summary",
            style=nextcord.TextInputStyle.paragraph,
            required=True,
            max_length=4000,
        )
        self.add_item(self.epilogue_name)
        self.add_item(self.closing_summary)

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.parent_view.draft
        draft.ending_name = str(self.epilogue_name.value).strip() or "Placeholder"
        draft.ending_message = str(self.closing_summary.value).strip() or "Placeholder"
        draft.arc_status = "COMPLETE"
        await self.parent_view.save_and_refresh_public()
        await post_arc_completed_alert(self.parent_view.bot, draft)
        try:
            if draft.thread_id:
                channel = await self.parent_view.bot.fetch_channel(int(draft.thread_id))
                await channel.edit(applied_tags=[nextcord.Object(id=COMPLETE_TAG_ID)])
        except Exception:
            pass
        await interaction.response.edit_message(
            embed=nextcord.Embed(description=f"Arc ended successfully.\n\nThread: <#{draft.thread_id}>" if draft.thread_id else "Arc ended successfully.", color=nextcord.Color.green()),
            view=None,
        )


class EndArcButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="End Arc", style=nextcord.ButtonStyle.secondary, row=4)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description="This will mark the ARC as complete. Are you sure you want to proceed?",
                color=nextcord.Color.yellow(),
            ),
            view=ConfirmEndArcView(self.view),
        )


class RestartArcButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Restart Arc", style=nextcord.ButtonStyle.secondary, row=4)

    async def callback(self, interaction: nextcord.Interaction):
        view: StoryArcEditorView = self.view
        view.draft.arc_status = "ACTIVE"
        await view.save_and_refresh_public()
        view.rebuild_buttons()
        await interaction.response.edit_message(embed=build_story_arc_embed(view.draft), view=view)


class ArcListSelect(nextcord.ui.StringSelect):
    def __init__(self, bot, author_id: int, rows: List[Tuple[str, str, int]]):
        options = [
            nextcord.SelectOption(label=name[:100], value=name, description=f"{status} arc")
            for name, status, _ in rows[:25]
        ]
        super().__init__(placeholder="Open an arc", min_values=1, max_values=1, options=options)
        self.bot = bot
        self.author_id = author_id

    async def callback(self, interaction: nextcord.Interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the original user can use this menu.", ephemeral=True)
            return
        row_index = find_arc_row_by_name(self.values[0])
        if not row_index:
            await interaction.response.send_message(embed=error_embed("That arc could not be found."), ephemeral=True)
            return
        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        embed = build_story_arc_embed(draft)
        await interaction.response.edit_message(embed=embed, view=None)


class ArcListView(nextcord.ui.View):
    def __init__(self, bot, author_id: int, rows: List[Tuple[str, str, int]]):
        super().__init__(timeout=300)
        if rows:
            self.add_item(ArcListSelect(bot, author_id, rows))



class ConfirmDeleteArcView(nextcord.ui.View):
    def __init__(self, bot, author_id: int, arc_name: str, row_index: int):
        super().__init__(timeout=300)
        self.bot = bot
        self.author_id = author_id
        self.arc_name = arc_name
        self.row_index = row_index

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the original user can use these buttons.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.danger)
    async def confirm_delete(self, _button, interaction: nextcord.Interaction):
        deleted = delete_arc_row(self.row_index)
        if not deleted:
            await interaction.response.edit_message(
                embed=error_embed("That story arc could not be deleted."),
                view=None,
            )
            return

        cog = self.bot.get_cog("StoryArcCog")
        if cog and hasattr(cog, "invalidate_arc_choice_cache"):
            cog.invalidate_arc_choice_cache()

        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description=f"Story arc `{self.arc_name}` deleted successfully.",
                color=nextcord.Color.green(),
            ),
            view=None,
        )

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.secondary)
    async def cancel_delete(self, _button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description="Story arc deletion canceled.",
                color=nextcord.Color.red(),
            ),
            view=None,
        )


class StoryArcCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._arc_choice_cache = []
        self._arc_choice_cache_expires = 0.0
        self._registered_pending_goalpost_views = False

    async def cog_load(self):
        if not self._registered_pending_goalpost_views:
            self.register_pending_goalpost_views()
            self._registered_pending_goalpost_views = True

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._registered_pending_goalpost_views:
            self.register_pending_goalpost_views()
            self._registered_pending_goalpost_views = True

    def register_pending_goalpost_views(self):
        ensure_story_arc_headers()
        for row_map in list_story_arc_records():
            dev_thread_id = str(row_map.get("Dev Thread ID", "")).strip()
            pending_goalpost = as_int(row_map.get("Pending Goalpost Announcement", 0), 0)
            pending_message_id = as_int(row_map.get("Pending Goalpost Alert Message ID", 0), 0)
            if not dev_thread_id or not pending_goalpost or not pending_message_id:
                continue
            self.bot.add_view(
                GoalpostAnnouncementConfirmView(self.bot, dev_thread_id, pending_goalpost),
                message_id=pending_message_id,
            )

    def get_cached_arc_choices(self) -> List[Tuple[str, str, int]]:
        now = time.time()
        if now < self._arc_choice_cache_expires and self._arc_choice_cache:
            return self._arc_choice_cache
        rows = sort_arc_choices(get_all_arc_choices())
        self._arc_choice_cache = rows
        self._arc_choice_cache_expires = now + 45
        return rows

    def invalidate_arc_choice_cache(self):
        self._arc_choice_cache = []
        self._arc_choice_cache_expires = 0.0

    async def refresh_arc_by_name(self, arc_name: str):
        row_index = find_arc_row_by_name(arc_name)
        if not row_index:
            return False
        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        await refresh_dev_thread_post(self.bot, draft)
        await refresh_public_thread_post(self.bot, draft)
        return True

    async def add_thread_progress(self, arc_name: str, amount: Optional[int] = None, source_name: str = "", source_url: str = "", participants_text: str = "", title: str = "THREAD CLAIM"):
        ensure_story_arc_headers()
        row_index = find_arc_row_by_name(arc_name)
        if not row_index:
            return False
        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        if draft.pending_goalpost_announcement:
            return False
        previous_goalpost = draft.current_goalpost
        progress_amount = max(0, int(draft.thread_value if amount is None else amount))
        if progress_amount <= 0:
            return False
        draft.current_progress = min(draft.max_progress, draft.current_progress + progress_amount)
        draft.normalize()
        reached_goalposts = []
        if draft.arc_status == "ACTIVE":
            reached_goalposts = []
        if draft.arc_status == "ACTIVE":
            reached_goalposts = get_reached_goalpost_numbers(previous_goalpost, draft.current_goalpost, draft.max_goalpost)
        save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
        await refresh_dev_thread_post(self.bot, draft)
        await refresh_public_thread_post(self.bot, draft)
        for goalpost_number in reached_goalposts:
            queued = await queue_goalpost_reached_alert(self.bot, draft, goalpost_number)
            if queued:
                save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
                break
        await post_dev_progress_update(self.bot, draft, progress_amount, source_name or draft.name, source_url, title=title, participants_text=participants_text)
        self.invalidate_arc_choice_cache()
        return True

    async def add_voice_progress(self, arc_name: str, amount: Optional[int] = None, source_name: str = "", source_url: str = "", participants_text: str = ""):
        ensure_story_arc_headers()
        row_index = find_arc_row_by_name(arc_name)
        if not row_index:
            return False
        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        if draft.pending_goalpost_announcement:
            return False
        previous_goalpost = draft.current_goalpost
        progress_amount = max(0, int(draft.voice_value if amount is None else amount))
        if progress_amount <= 0:
            return False
        draft.current_progress = min(draft.max_progress, draft.current_progress + progress_amount)
        draft.normalize()
        reached_goalposts = []
        if draft.arc_status == "ACTIVE":
            reached_goalposts = get_reached_goalpost_numbers(previous_goalpost, draft.current_goalpost, draft.max_goalpost)
        save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
        await refresh_dev_thread_post(self.bot, draft)
        await refresh_public_thread_post(self.bot, draft)
        for goalpost_number in reached_goalposts:
            queued = await queue_goalpost_reached_alert(self.bot, draft, goalpost_number)
            if queued:
                save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
                break
        await post_dev_progress_update(self.bot, draft, progress_amount, source_name or draft.name, source_url, title="VOICE CLAIM", participants_text=participants_text)
        self.invalidate_arc_choice_cache()
        return True

    async def add_mission_progress(self, arc_name: str, amount: Optional[int] = None, source_name: str = "", source_url: str = "", participants_text: str = ""):
        ensure_story_arc_headers()
        row_index = find_arc_row_by_name(arc_name)
        if not row_index:
            return False
        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))
        if draft.pending_goalpost_announcement:
            return False
        previous_goalpost = draft.current_goalpost
        progress_amount = max(0, int(draft.mission_value if amount is None else amount))
        if progress_amount <= 0:
            return False
        draft.current_progress = min(draft.max_progress, draft.current_progress + progress_amount)
        draft.normalize()
        reached_goalposts = get_reached_goalpost_numbers(previous_goalpost, draft.current_goalpost, draft.max_goalpost)
        save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
        await refresh_dev_thread_post(self.bot, draft)
        await refresh_public_thread_post(self.bot, draft)
        for goalpost_number in reached_goalposts:
            queued = await queue_goalpost_reached_alert(self.bot, draft, goalpost_number)
            if queued:
                save_story_arc_record(row_values_to_map(draft.to_row()), row_id=row_index)
                break
        await post_dev_progress_update(self.bot, draft, progress_amount, source_name or draft.name, source_url, title="MISSION REPORT", participants_text=participants_text)
        self.invalidate_arc_choice_cache()
        return True

    async def story_arc_name_autocomplete(self, interaction: nextcord.Interaction, name_input: str):
        action = getattr(getattr(interaction, "namespace", None), "action", None)
        if action in {"create", "list"}:
            return []
        choices = self.get_cached_arc_choices()
        needle = (name_input or "").strip().lower()
        if not needle:
            return [f"{name} [{status}]" for name, status, _ in choices[:25]]
        results = []
        for name, status, _ in choices:
            display = f"{name} [{status}]"
            if needle in display.lower() or needle in name.lower():
                results.append(display)
            if len(results) >= 25:
                break
        return results

    @nextcord.slash_command(name="story-arc", description="Create, update, view, list, or delete story arcs.")
    async def story_arc(
        self,
        interaction: nextcord.Interaction,
        action: str = SlashOption(
            name="action",
            description="What would you like to do?",
            required=True,
            choices={
                "Create a new arc": "create",
                "Update an existing arc": "update",
                "View an existing arc": "view",
                "List all arcs": "list",
                "Delete a story arc": "delete",
            },
        ),
        name: Optional[str] = SlashOption(
            name="name",
            description="Story arc name",
            required=True,
            autocomplete=True,
        ),
    ):
        if not isinstance(interaction.user, nextcord.Member) or not is_director(interaction.user):
            await interaction.response.send_message(embed=error_embed("You do not have permission to use this command."), ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        ensure_story_arc_headers()

        if action == "list":
            rows = sort_arc_choices(get_all_arc_choices())
            if not rows:
                await interaction.followup.send(embed=error_embed("No story arcs were found."), ephemeral=True)
                return
            bullet_lines = []
            for arc_name, status, _ in rows:
                bullet_lines.append(f"• {arc_name} [{status}]")
            embed = nextcord.Embed(
                title="Story Arcs",
                description="\n".join(bullet_lines),
                color=nextcord.Color.dark_grey(),
            )
            await interaction.followup.send(embed=embed, view=ArcListView(self.bot, interaction.user.id, rows), ephemeral=True)
            return

        normalized_name = normalize_arc_name(name or "")
        if not normalized_name:
            await interaction.followup.send(embed=error_embed("Please provide a story arc name."), ephemeral=True)
            return

        if action == "create":
            if find_arc_row_by_name(normalized_name):
                await interaction.followup.send(
                    embed=error_embed(f'A story arc named "{normalized_name}" already exists.'),
                    ephemeral=True,
                )
                return
            draft = StoryArcDraft(name=normalized_name)
            draft.creator_id = str(interaction.user.id)
            draft.current_progress = 0
            view = StoryArcEditorView(self.bot, interaction.user.id, draft, mode="create")
            view.message = await interaction.followup.send(embed=build_story_arc_embed(draft), view=view, ephemeral=True, wait=True)
            return

        row_index = find_arc_row_by_name(normalized_name)
        if not row_index:
            await interaction.followup.send(embed=error_embed("That story arc could not be found."), ephemeral=True)
            return

        if action == "delete":
            embed = nextcord.Embed(
                title="Delete story arc?",
                description=(
                    f"This will permanently delete `{normalized_name}` from the Story Arcs sheet.\n\n"
                    "This action cannot be undone."
                ),
                color=nextcord.Color.red(),
            )
            await interaction.followup.send(
                embed=embed,
                view=ConfirmDeleteArcView(self.bot, interaction.user.id, normalized_name, row_index),
                ephemeral=True,
            )
            return

        draft = StoryArcDraft.from_sheet_row(get_arc_row_dict(row_index))

        if action == "view":
            await interaction.followup.send(embed=build_story_arc_embed(draft), ephemeral=True)
            return

        if action == "update":
            view = StoryArcEditorView(self.bot, interaction.user.id, draft, mode="update", row_index=row_index)
            view.message = await interaction.followup.send(embed=build_story_arc_embed(draft), view=view, ephemeral=True, wait=True)
            return

    @story_arc.on_autocomplete("name")
    async def story_arc_name_autocomplete_handler(self, interaction: nextcord.Interaction, name: str):
        return await self.story_arc_name_autocomplete(interaction, name)


def setup(bot):
    bot.add_cog(StoryArcCog(bot))
