import asyncio
import json
import re
from typing import Optional
from difflib import SequenceMatcher

import nextcord
from nextcord.ext import commands
from branding import fbc_logo
from character_storage import get_character_record, list_character_names_sorted, list_character_records
from cogs.post_storage import list_all_profiles
from story_arc_storage import get_story_arc_record_by_name, list_story_arc_records
from workflow_storage import (
    get_pending_thread_claim,
    set_pending_thread_claim_status as set_pending_thread_claim_status_local,
    upsert_pending_thread_claim,
)

SUPERVISOR_ROLE_ID = 1488146586755272736
DIRECTOR_ROLE_ID = 1488146586755272738
BOTS_ROLE_ID = 1488146586755272737
ALLOWED_PARTICIPANT_BOT_IDS = {1441062925874761861, 431544605209788416}
CLAIM_THREAD_CHANNEL_ID = 1488146588458287225
CHARACTER_THREAD_PARENT_ID = 1488146588458287221

MIN_THREAD_WORD_COUNT = 2000
WORD_COUNT_TIER = 2000

APPROVED_ICON_URL = "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3b/Eo_circle_green_checkmark.svg/960px-Eo_circle_green_checkmark.svg.png"
DENIED_ICON_URL = "https://uxwing.com/wp-content/themes/uxwing/download/checkmark-cross/red-x-icon.png"
VOICE_CLAIM_ICON_URL = "https://cdn-icons-png.flaticon.com/512/3767/3767084.png"

CHARACTER_HEADERS = [
    "Owner",
    "Name",
    "Codename",
    "Age",
    "Tier",
    "Classification",
    "Status",
    "Image",
    "Mission Count",
    "Last Mission",
    "Group",
    "Character Sheet",
    "Character Thread",
    "Embed Color",
    "Influence",
]

PENDING_CLAIMS_HEADERS = [
    "Message ID",
    "Guild ID",
    "Requester ID",
    "Claim Thread ID",
    "Character Names JSON",
    "Story Arc",
    "Total Words",
    "Status",
    "Reviewer ID",
]

THREAD_LINK_RE = re.compile(r"discord\.com/channels/(\d+)/(\d+)(?:/(\d+))?", re.IGNORECASE)
THREAD_MENTION_RE = re.compile(r"^<#(\d+)>$")
DIGITS_RE = re.compile(r"^(\d+)$")
EMBED_COLOR = 0xFF0000
CLAIMS_LOG_STICKY_TITLE = "FBC // CLAIMS LOGS"


def get_thread_claim_threshold() -> int:
    return max(MIN_THREAD_WORD_COUNT, WORD_COUNT_TIER)


def similarity_ratio(left: str, right: str) -> int:
    return int(SequenceMatcher(None, (left or "").lower(), (right or "").lower()).ratio() * 100)


def find_closest_match(username: str, candidate_names: list[str], threshold: int = 80) -> Optional[str]:
    best_match = None
    highest_score = 0
    lowered_username = (username or "").strip().lower()
    for name in candidate_names:
        score = similarity_ratio(lowered_username, name)
        if score > highest_score and score >= threshold:
            highest_score = score
            best_match = name
        if " " in name:
            reversed_name = " ".join(name.split()[::-1])
            reversed_score = similarity_ratio(lowered_username, reversed_name)
            if reversed_score > highest_score and reversed_score >= threshold:
                highest_score = reversed_score
                best_match = name
    return best_match


def sort_characters_by_last_name(characters: list[str]) -> list[str]:
    def get_last_name(name: str) -> str:
        parts = name.split()
        if len(parts) >= 3:
            return parts[-1].lower()
        return (parts[1] if len(parts) > 1 else parts[0]).lower()

    characters_with_last_names = sorted([name for name in characters if len(name.split()) > 1], key=get_last_name)
    characters_without_last_names = sorted([name for name in characters if len(name.split()) == 1], key=str.lower)
    return characters_with_last_names + characters_without_last_names

def user_has_claim_access(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member)


def user_is_supervisor(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(role.id == SUPERVISOR_ROLE_ID for role in member.roles)


def user_is_director(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(role.id == DIRECTOR_ROLE_ID for role in member.roles)


def user_can_run_voice_claim(member: nextcord.abc.User | nextcord.Member) -> bool:
    return user_is_supervisor(member) or user_is_director(member)


def get_all_character_records() -> list[dict]:
    records = list_character_records()
    records.sort(key=lambda r: str(r.get("Name", "")).strip().lower())
    return records


def get_character_record_by_name(name: str) -> Optional[dict]:
    return get_character_record(name)


def get_all_character_names_sorted() -> list[str]:
    return list_character_names_sorted()


def normalize_story_arc_choice(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if cleaned.lower() == "no story arc":
        return ""
    return re.sub(r"\s*\[complete\]\s*$", "", cleaned, flags=re.IGNORECASE).strip()


def get_claimable_story_arc_choices() -> list[str]:
    active: list[str] = []
    complete: list[str] = []

    for record in list_story_arc_records():
        name = str(record.get("Name", "")).strip()
        status = str(record.get("Arc Status", "")).strip().upper()
        if not name:
            continue
        if status == "ACTIVE":
            active.append(name)
        elif status == "COMPLETE":
            complete.append(f"{name} [COMPLETE]")

    active.sort(key=str.lower)
    complete.sort(key=str.lower)
    return ["No Story Arc", *active, *complete]


def parse_thread_id(raw_value: str) -> Optional[int]:
    value = (raw_value or "").strip()
    if not value or value.lower() == "placeholder":
        return None

    mention_match = THREAD_MENTION_RE.match(value)
    if mention_match:
        return int(mention_match.group(1))

    digits_match = DIGITS_RE.match(value)
    if digits_match:
        return int(digits_match.group(1))

    link_match = THREAD_LINK_RE.search(value)
    if link_match:
        return int(link_match.group(2))

    return None

async def resolve_thread_channel(guild: nextcord.Guild, raw_value: str) -> Optional[nextcord.Thread]:
    thread_id = parse_thread_id(raw_value)
    if not thread_id:
        return None

    thread = guild.get_thread(thread_id)
    if thread is not None:
        return thread

    try:
        fetched = await guild.fetch_channel(thread_id)
    except Exception:
        return None

    return fetched if isinstance(fetched, nextcord.Thread) else None


def count_words(text: str) -> int:
    return len([word for word in (text or "").split() if word.strip()])


def count_message_words(message: nextcord.Message) -> int:
    total = count_words(message.content)
    for embed in message.embeds:
        total += count_words(embed.title or "")
        total += count_words(embed.description or "")
        if embed.author:
            total += count_words(embed.author.name or "")
        if embed.footer:
            total += count_words(embed.footer.text or "")
        for field in embed.fields:
            total += count_words(field.name or "")
            total += count_words(field.value or "")
    return total


async def get_thread_word_count(thread: nextcord.Thread) -> int:
    total_words = 0
    async for message in thread.history(limit=None):
        total_words += count_message_words(message)
    return total_words


async def get_thread_word_count_until(thread: nextcord.Thread, threshold: int) -> int:
    total_words = 0
    async for message in thread.history(limit=None):
        total_words += count_message_words(message)
        if total_words >= threshold:
            return total_words
    return total_words


def build_thread_url(guild_id: int, thread_id: int) -> str:
    return f"https://discord.com/channels/{guild_id}/{thread_id}"


def build_source_reference(name: str, url: str = "") -> str:
    display_name = (name or "Voice RP").strip() or "Voice RP"
    return f"[{display_name}]({url})" if (url or "").strip() else display_name


def build_voice_source_line(source_name: str, source_url: str = "", total_words: int = 0) -> str:
    line = f"**Voice RP:** {build_source_reference(source_name, source_url)}"
    if total_words > 0:
        line += f" (Word Count: {total_words})"
    return line


def build_thread_source_line(source_name: str, source_url: str = "", total_words: int = 0) -> str:
    line = f"**Thread:** {build_source_reference(source_name, source_url)}"
    if total_words > 0:
        line += f" (Word Count: {total_words})"
    return line


async def resolve_guild_text_channel(guild: nextcord.Guild, channel_id: int):
    if not channel_id:
        return None

    thread = guild.get_thread(channel_id)
    if thread is not None:
        return thread

    channel = guild.get_channel(channel_id)
    if channel is not None:
        return channel

    try:
        fetched = await guild.fetch_channel(channel_id)
    except Exception:
        return None

    return fetched


def is_claim_channel_context(channel) -> bool:
    if channel is None:
        return False
    channel_id = int(getattr(channel, "id", 0) or 0)
    parent_id = int(getattr(channel, "parent_id", 0) or 0)
    return channel_id == CLAIM_THREAD_CHANNEL_ID or parent_id == CLAIM_THREAD_CHANNEL_ID


def human_join_bolded(names: list[str]) -> str:
    bolded = [f"**{name}**" for name in names if name.strip()]
    if not bolded:
        return ""
    if len(bolded) == 1:
        return bolded[0]
    if len(bolded) == 2:
        return f"{bolded[0]} and {bolded[1]}"
    return f"{', '.join(bolded[:-1])}, and {bolded[-1]}"


def build_character_thread_link(guild_id: int, record: dict) -> str:
    name = str(record.get("Name", "")).strip()
    raw_thread = str(record.get("Character Thread", "")).strip()
    if not name:
        return ""
    thread_id = parse_thread_id(raw_thread)
    if thread_id:
        return f"[{name}]({build_thread_url(guild_id, thread_id)})"
    if raw_thread.startswith("http"):
        return f"[{name}]({raw_thread})"
    return name


def build_linked_participants_text(guild_id: int, selected_records: list[dict]) -> str:
    linked = [build_character_thread_link(guild_id, record) for record in selected_records if str(record.get("Name", "")).strip()]
    linked = [item for item in linked if item]
    if not linked:
        return ""
    if len(linked) == 1:
        return linked[0]
    if len(linked) == 2:
        return f"{linked[0]} and {linked[1]}"
    return f"{', '.join(linked[:-1])}, and {linked[-1]}"


def build_participation_description(primary_name: str, thread_name: str, other_names: list[str]) -> str:
    if other_names:
        return f"**{primary_name}** participated in **{thread_name}** with {human_join_bolded(other_names)}."
    return f"**{primary_name}** participated in **{thread_name}**."


def build_claim_character_lines(guild_id: int, selected_records: list[dict]) -> str:
    lines = []
    for record in selected_records:
        char_name = build_character_thread_link(guild_id, record)
        owner_id = str(record.get("Owner", "")).strip()
        owner_text = f" <@{owner_id}>" if owner_id.isdigit() else ""
        if char_name:
            lines.append(f"• {char_name}{owner_text}")
    return "\n".join(lines) if lines else "• No characters found"


def build_claims_log_sticky_embed(guild: Optional[nextcord.Guild]) -> nextcord.Embed:
    supervisor_role = guild.get_role(SUPERVISOR_ROLE_ID) if guild is not None else None
    director_role = guild.get_role(1488146586755272738) if guild is not None else None
    supervisor_text = supervisor_role.mention if supervisor_role is not None else "@Supervisors"
    director_text = director_role.mention if director_role is not None else "@Directors"
    embed = nextcord.Embed(
        title=CLAIMS_LOG_STICKY_TITLE,
        description=(
            "This channel is where you submit RP activity for review, allowing you to contribute **PROGRESS** towards an active Story Arc. "
            "The following commands are each usable here and *only* here:\n\n"
            "`/claim-mission`\n"
            "`/claim-thread`\n"
            "`/claim-voice`\n\n"
            "All claims are to be reviewed by staff before being accepted. Please note that Voice RPs are only valid if there are "
            f"{supervisor_text} or {director_text} present during that voice session."
        ),
        color=EMBED_COLOR,
    )
    embed.set_thumbnail(url=fbc_logo)
    return embed


async def send_claim_channel_request(
    channel,
    *,
    supervisor_mention: str,
    embed: nextcord.Embed,
    view=None,
) -> nextcord.Message:
    message = await channel.send(content=supervisor_mention, embed=embed, view=view)
    try:
        await message.edit(content=None)
    except Exception:
        pass
    return message


class ThreadReviewAddSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "ThreadReviewView"):
        self.parent_view = parent_view
        options = parent_view.build_add_options()
        super().__init__(
            placeholder="Add character to accepted list",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No characters available", value="__none__")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no characters to add.", ephemeral=True)
            return
        if value not in self.parent_view.accepted_names:
            self.parent_view.accepted_names.append(value)
        self.parent_view.accepted_names = sort_characters_by_last_name(self.parent_view.accepted_names)
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class ThreadReviewRemoveSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "ThreadReviewView"):
        self.parent_view = parent_view
        options = parent_view.build_remove_options()
        super().__init__(
            placeholder="Remove character from accepted list",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No accepted characters", value="__none__")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no accepted characters to remove.", ephemeral=True)
            return
        self.parent_view.accepted_names = [name for name in self.parent_view.accepted_names if name != value]
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class ThreadReviewStoryArcSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "ThreadReviewView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(
                label=arc[:100],
                value=arc,
                default=(arc == parent_view.story_arc_value),
            )
            for arc in get_claimable_story_arc_choices()[:25]
        ]
        super().__init__(
            placeholder="Select story arc",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.story_arc_value = self.values[0]
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class ThreadReviewSubmitButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit Thread Claim", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "ThreadReviewView" = self.view
        if not view.accepted_names:
            await interaction.response.send_message("Accept at least one character first.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("This command must be used in a server.", ephemeral=True)
            return
        claim_channel = guild.get_channel(CLAIM_THREAD_CHANNEL_ID)
        if claim_channel is None:
            try:
                claim_channel = await guild.fetch_channel(CLAIM_THREAD_CHANNEL_ID)
            except Exception:
                claim_channel = None
        if claim_channel is None:
            await interaction.response.send_message("The claims channel could not be found.", ephemeral=True)
            return

        selected_records: list[dict] = []
        for name in view.accepted_names:
            record = get_character_record_by_name(name)
            if record:
                selected_records.append(record)
        if not selected_records:
            await interaction.response.send_message("No valid character records were found for this claim.", ephemeral=True)
            return

        story_arc_name = ""
        normalized_story_arc_value = normalize_story_arc_choice(view.story_arc_value)
        if normalized_story_arc_value:
            record = get_story_arc_record_by_name(normalized_story_arc_value)
            if not record or str(record.get("Arc Status", "")).strip().upper() != "ACTIVE":
                await interaction.response.send_message("Please choose a valid active story arc or `No Story Arc`.", ephemeral=True)
                return
            story_arc_name = str(record.get("Name", "")).strip()

        if view.total_words < view.threshold:
            await interaction.response.send_message(
                f"This thread cannot be claimed yet. It must be at least **{view.threshold}** words.",
                ephemeral=True,
            )
            return

        supervisor_role = guild.get_role(SUPERVISOR_ROLE_ID)
        supervisor_mention = supervisor_role.mention if supervisor_role else "Supervisor"
        character_display = build_claim_character_lines(guild.id, selected_records)
        embed = nextcord.Embed(
            title=view.target_thread.name,
            description=(
                f"{build_thread_source_line(view.target_thread.name, build_thread_url(guild.id, view.target_thread.id), view.total_words)}\n\n"
                f"**Characters:**\n{character_display}"
            ),
            color=EMBED_COLOR,
        )
        if story_arc_name:
            embed.add_field(name="Story Arc", value=story_arc_name, inline=False)
        embed.set_footer(text="Thread claim pending Supervisor approval")

        await interaction.response.defer(ephemeral=True)
        message = await send_claim_channel_request(
            claim_channel,
            supervisor_mention=supervisor_mention,
            embed=embed,
            view=PersistentClaimThreadApprovalView(view.cog),
        )
        upsert_pending_claim(
            message_id=message.id,
            guild_id=guild.id,
            requester_id=interaction.user.id,
            claim_thread_id=view.target_thread.id,
            character_names=[str(record.get("Name", "")).strip() for record in selected_records],
            story_arc=story_arc_name,
            total_words=view.total_words,
            status="PENDING",
            reviewer_id="",
        )
        success_embed = nextcord.Embed(
            description=f"[Thread claim submitted]({message.jump_url})",
            color=EMBED_COLOR,
        )
        await interaction.edit_original_message(embed=success_embed, view=None)


class ThreadReviewCloseButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Close", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Thread claim review closed.", color=EMBED_COLOR),
            view=None,
        )


class ThreadReviewView(nextcord.ui.View):
    def __init__(
        self,
        cog: "ClaimThreadCog",
        requester_id: int,
        target_thread: nextcord.Thread,
        matched_names: list[str],
        unknown_names: list[str],
        total_words: int,
        threshold: int,
    ):
        super().__init__(timeout=900)
        self.cog = cog
        self.requester_id = requester_id
        self.target_thread = target_thread
        self.all_names = sort_characters_by_last_name(list(dict.fromkeys(matched_names)))
        self.accepted_names = list(self.all_names)
        self.unknown_names = sort_characters_by_last_name(list(dict.fromkeys(unknown_names)))
        self.total_words = total_words
        self.threshold = threshold
        self.story_arc_value = "No Story Arc"
        self.rebuild_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("Only the original user can use this review.", ephemeral=True)
            return False
        return True

    def build_add_options(self) -> list[nextcord.SelectOption]:
        accepted = {name.casefold() for name in self.accepted_names}
        return [
            nextcord.SelectOption(label=name[:100], value=name)
            for name in self.all_names
            if name.casefold() not in accepted
        ][:25]

    def build_remove_options(self) -> list[nextcord.SelectOption]:
        return [
            nextcord.SelectOption(label=name[:100], value=name)
            for name in self.accepted_names
        ][:25]

    def build_embed(self) -> nextcord.Embed:
        accepted_lines = [f"• {name}" for name in self.accepted_names] or ["—"]
        description = (
            f"{build_thread_source_line(self.target_thread.name, build_thread_url(self.target_thread.guild.id, self.target_thread.id), self.total_words)}\n"
            f"**Story Arc:** {self.story_arc_value}\n\n"
            f"**Accepted Participants**\n" + "\n".join(accepted_lines)
        )
        if self.total_words < self.threshold:
            description += f"\n\n**Warning:** This thread log is below the minimum recommended word count of **{self.threshold}**."
        if self.unknown_names:
            description += "\n\n**Unknown Participants**\n" + "\n".join(f"• {name}" for name in self.unknown_names)
        embed = nextcord.Embed(
            title="Thread Claim Review",
            description=description,
            color=EMBED_COLOR,
        )
        return embed

    def rebuild_components(self):
        self.clear_items()
        self.add_item(ThreadReviewAddSelect(self))
        self.add_item(ThreadReviewRemoveSelect(self))
        self.add_item(ThreadReviewStoryArcSelect(self))
        self.add_item(ThreadReviewSubmitButton())
        self.add_item(ThreadReviewCloseButton())


def build_dev_progress_embed(thread_name: str, thread_url: str, participants_text: str, progress_added: int) -> nextcord.Embed:
    embed = nextcord.Embed(
        title="THREAD CLAIM",
        description=(
            f"## {build_source_reference(thread_name, thread_url)}\n"
            f"Participants: {participants_text or '—'}\n"
            f"Progress: +{progress_added}"
        ),
        color=EMBED_COLOR,
    )
    embed.set_thumbnail(url=VOICE_CLAIM_ICON_URL)
    return embed


async def post_dev_progress_update(guild: nextcord.Guild, story_arc_name: str, thread_name: str, thread_url: str, participants_text: str, progress_added: int):
    record = get_story_arc_record_by_name(story_arc_name)
    if not record:
        return
    dev_thread_value = str(record.get("Dev Thread ID", "")).strip()
    if not dev_thread_value or dev_thread_value.lower() == "placeholder":
        return
    dev_thread = await resolve_thread_channel(guild, dev_thread_value)
    if not dev_thread:
        return
    await dev_thread.send(embed=build_dev_progress_embed(thread_name, thread_url, participants_text, progress_added))

def get_pending_claim_row_by_message_id(message_id: int) -> tuple[Optional[int], Optional[dict]]:
    record = get_pending_thread_claim(int(message_id or 0))
    return (2, record) if record else (None, None)


def infer_pending_claim_kind(record: Optional[dict], message: Optional[nextcord.Message] = None) -> str:
    claim_thread_id = int(str((record or {}).get("Claim Thread ID", "0")).strip() or 0)
    if claim_thread_id:
        return "thread"

    if message and message.embeds:
        embed = message.embeds[0]
        title = str(getattr(embed, "title", "") or "").strip().lower()
        description = str(getattr(embed, "description", "") or "").strip().lower()
        if title == "voice claim" or description.startswith("**voice rp:**"):
            return "voice"

    return "thread"


def upsert_pending_claim(
    message_id: int,
    guild_id: int,
    requester_id: int,
    claim_thread_id: int,
    character_names: list[str],
    story_arc: str,
    total_words: int,
    status: str = "PENDING",
    reviewer_id: str = "",
):
    upsert_pending_thread_claim(
        message_id=int(message_id or 0),
        guild_id=int(guild_id or 0),
        requester_id=int(requester_id or 0),
        claim_thread_id=int(claim_thread_id or 0),
        character_names=list(character_names or []),
        story_arc=str(story_arc or "").strip(),
        total_words=int(total_words or 0),
        status=str(status or "PENDING").strip() or "PENDING",
        reviewer_id=reviewer_id,
    )


def set_pending_claim_status(message_id: int, status: str, reviewer_id: int | str = ""):
    return set_pending_thread_claim_status_local(message_id, status, reviewer_id)


class PersistentClaimThreadApprovalView(nextcord.ui.View):
    def __init__(self, cog: "ClaimThreadCog"):
        super().__init__(timeout=None)
        self.cog = cog

    async def _guard_and_lock(self, interaction: nextcord.Interaction) -> tuple[bool, Optional[dict]]:
        member = interaction.user
        if not user_is_supervisor(member):
            await interaction.response.send_message("Only Supervisors can use these buttons.", ephemeral=True)
            return False, None

        message_id = interaction.message.id if interaction.message else None
        if not message_id:
            await interaction.response.send_message("Unable to identify this claim message.", ephemeral=True)
            return False, None

        lock = self.cog.get_message_lock(message_id)
        if lock.locked():
            await interaction.response.send_message(
                "This claim is already being processed by another Supervisor. Give it a moment and try again if needed.",
                ephemeral=True,
            )
            return False, None

        await lock.acquire()
        row_number = None
        try:
            row_number, record = get_pending_claim_row_by_message_id(message_id)
            if not row_number or not record:
                await interaction.response.send_message("This claim is no longer pending.", ephemeral=True)
                return False, None

            status = str(record.get("Status", "")).strip().upper() or "PENDING"
            if status == "PROCESSING":
                await interaction.response.send_message(
                    "This claim is already being processed by another Supervisor.",
                    ephemeral=True,
                )
                return False, None
            if status in {"APPROVED", "DENIED"}:
                await interaction.response.send_message("This claim has already been resolved.", ephemeral=True)
                return False, None

            set_pending_claim_status(message_id, "PROCESSING", member.id)
            await interaction.response.defer()
            return True, record
        except Exception:
            if interaction.response.is_done():
                pass
            else:
                try:
                    await interaction.response.send_message("Something went wrong while locking this claim.", ephemeral=True)
                except Exception:
                    pass
            return False, None
        finally:
            if row_number is None:
                lock.release()

    async def _finish_and_release(self, message_id: int):
        lock = self.cog.get_message_lock(message_id)
        if lock.locked():
            lock.release()

    @nextcord.ui.button(label="Approve", style=nextcord.ButtonStyle.success, custom_id="claimthread:approve")
    async def approve(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        message_id = interaction.message.id if interaction.message else 0
        ok, record = await self._guard_and_lock(interaction)
        if not ok or not record:
            return

        try:
            guild = interaction.guild
            if not guild:
                raise ValueError("This command must be used in a server.")

            claim_kind = infer_pending_claim_kind(record, interaction.message)
            claim_thread_id = int(str(record.get("Claim Thread ID", "0")).strip() or 0)
            claim_source = await resolve_guild_text_channel(guild, claim_thread_id) if claim_thread_id else None
            if claim_kind == "voice":
                source_name = "Voice RP"
                source_url = ""
            else:
                source_name = str(getattr(claim_source, "name", "") or "").strip() or "Thread"
                source_url = build_thread_url(guild.id, claim_thread_id) if claim_thread_id else ""

            character_names = json.loads(str(record.get("Character Names JSON", "[]") or "[]"))
            selected_records = []
            for name in character_names:
                found = get_character_record_by_name(name)
                if found:
                    selected_records.append(found)

            if not selected_records:
                raise ValueError("No valid character records were found for this claim.")

            story_arc_name = str(record.get("Story Arc", "")).strip()
            total_words = int(str(record.get("Total Words", "0")).strip() or 0)
            if claim_kind == "thread":
                threshold = get_thread_claim_threshold()
                if total_words < threshold:
                    raise ValueError(f"Thread claim is below the minimum required length of {threshold} words.")
            participants_text = build_linked_participants_text(guild.id, selected_records)

            await self.cog.process_approved_claim(
                guild=guild,
                selected_records=selected_records,
                story_arc_name=story_arc_name,
                total_words=total_words,
                source_name=source_name,
                source_url=source_url,
            )

            set_pending_claim_status(message_id, "APPROVED", interaction.user.id)

            arc_note = ""
            if story_arc_name:
                arc_note = f"\nStory Arc updated: **{story_arc_name}**"

            source_line = (
                build_voice_source_line(source_name, source_url, total_words)
                if claim_kind == "voice"
                else build_thread_source_line(source_name, source_url, total_words)
            )
            claim_label = "Voice claim" if claim_kind == "voice" else "Thread claim"

            approved_embed = nextcord.Embed(
                title="FBC RECORD // CLAIM DISPOSITION",
                description=(
                    f"{source_line}\n"
                    f"**PERSONNEL INVOLVED:** {participants_text}\n\n"
                    f"**SUPERVISOR DISPOSITION:** APPROVED\n"
                    f"{claim_label} authorized by Supervisor {interaction.user.mention}.{arc_note}"
                ),
                color=EMBED_COLOR,
            )
            approved_embed.set_thumbnail(url=APPROVED_ICON_URL)
            approved_embed.set_footer(text="Supervisor review complete. File authorized for processing.")
            await interaction.message.edit(embed=approved_embed, view=None)
        except Exception as exc:
            set_pending_claim_status(message_id, "PENDING", "")
            try:
                await interaction.followup.send(f"Failed to approve claim: {exc}", ephemeral=True)
            finally:
                await self._finish_and_release(message_id)
            return

        await self._finish_and_release(message_id)

    @nextcord.ui.button(label="Deny", style=nextcord.ButtonStyle.danger, custom_id="claimthread:deny")
    async def deny(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        message_id = interaction.message.id if interaction.message else 0
        ok, record = await self._guard_and_lock(interaction)
        if not ok or not record:
            return

        try:
            guild = interaction.guild
            if not guild:
                raise ValueError("This command must be used in a server.")

            claim_kind = infer_pending_claim_kind(record, interaction.message)
            claim_thread_id = int(str(record.get("Claim Thread ID", "0")).strip() or 0)
            claim_source = await resolve_guild_text_channel(guild, claim_thread_id) if claim_thread_id else None
            if claim_kind == "voice":
                source_name = "Voice RP"
                source_url = ""
            else:
                source_name = str(getattr(claim_source, "name", "") or "").strip() or "Thread"
                source_url = build_thread_url(guild.id, claim_thread_id) if claim_thread_id else ""
            character_names = json.loads(str(record.get("Character Names JSON", "[]") or "[]"))
            selected_records = []
            for name in character_names:
                found = get_character_record_by_name(name)
                if found:
                    selected_records.append(found)
            participants_text = build_linked_participants_text(guild.id, selected_records)
            source_line = (
                build_voice_source_line(source_name, source_url)
                if claim_kind == "voice"
                else build_thread_source_line(source_name, source_url)
            )
            claim_label = "Voice claim" if claim_kind == "voice" else "Thread claim"
            denied_embed = nextcord.Embed(
                title=f"{claim_label} Denied",
                description=(
                    f"{source_line}\n"
                    f"**Characters:** {participants_text}\n\n"
                    f"This {claim_label.lower()} was denied by {interaction.user.mention}."
                ),
                color=EMBED_COLOR,
            )
            denied_embed.set_thumbnail(url=DENIED_ICON_URL)
            denied_embed.set_footer(text=f"{claim_label} denied by Supervisor")
            set_pending_claim_status(message_id, "DENIED", interaction.user.id)
            await interaction.message.edit(embed=denied_embed, view=None)
        except Exception as exc:
            set_pending_claim_status(message_id, "PENDING", "")
            try:
                await interaction.followup.send(f"Failed to deny claim: {exc}", ephemeral=True)
            finally:
                await self._finish_and_release(message_id)
            return

        await self._finish_and_release(message_id)


class ClaimThreadCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._message_locks: dict[int, asyncio.Lock] = {}
        self._persistent_view_registered = False
        self._claims_log_sticky_lock = asyncio.Lock()

    async def cog_load(self):
        if not self._persistent_view_registered:
            self.bot.add_view(PersistentClaimThreadApprovalView(self))
            self._persistent_view_registered = True

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._persistent_view_registered:
            self.bot.add_view(PersistentClaimThreadApprovalView(self))
            self._persistent_view_registered = True
        await self.refresh_claims_log_sticky()

    async def refresh_claims_log_sticky(self):
        async with self._claims_log_sticky_lock:
            channel = self.bot.get_channel(CLAIM_THREAD_CHANNEL_ID)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(CLAIM_THREAD_CHANNEL_ID)
                except Exception:
                    return False
            embed = build_claims_log_sticky_embed(getattr(channel, "guild", None))
            existing_messages: list[nextcord.Message] = []
            try:
                async for message in channel.history(limit=50):
                    if not getattr(message.author, "bot", False):
                        continue
                    if not message.embeds:
                        continue
                    first_embed = message.embeds[0]
                    if str(getattr(first_embed, "title", "") or "").strip() == CLAIMS_LOG_STICKY_TITLE:
                        existing_messages.append(message)
            except Exception:
                existing_messages = []

            for message in existing_messages:
                try:
                    await message.delete()
                except Exception:
                    pass

            try:
                await channel.send(embed=embed)
            except Exception:
                return False
            return True

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.guild is None:
            return
        if int(getattr(message.channel, "id", 0) or 0) != CLAIM_THREAD_CHANNEL_ID:
            return
        if getattr(message.author, "bot", False) and message.embeds:
            first_embed = message.embeds[0]
            if str(getattr(first_embed, "title", "") or "").strip() == CLAIMS_LOG_STICKY_TITLE:
                return
        await asyncio.sleep(1)
        await self.refresh_claims_log_sticky()

    def get_message_lock(self, message_id: int) -> asyncio.Lock:
        lock = self._message_locks.get(message_id)
        if lock is None:
            lock = asyncio.Lock()
            self._message_locks[message_id] = lock
        return lock

    def build_profile_alias_map(self) -> dict[str, str]:
        alias_map: dict[str, str] = {}
        for profile in list_all_profiles():
            display_name = str(profile.character_name or "").strip()
            source_name = str(profile.source_character_name or "").strip()
            if not display_name or not source_name:
                continue
            alias_map.setdefault(display_name.lower(), source_name)
        for record in get_all_character_records():
            name = str(record.get("Name", "")).strip()
            if name:
                alias_map.setdefault(name.lower(), name)
        return alias_map

    async def scan_thread_participants(self, target_thread: nextcord.Thread) -> tuple[list[str], list[str]]:
        alias_map = self.build_profile_alias_map()
        all_character_names = sorted({value for value in alias_map.values()}, key=str.lower)
        observed_usernames: set[str] = set()

        async for message in target_thread.history(limit=None):
            author = message.author
            if not getattr(author, "bot", False):
                continue
            author_id = getattr(author, "id", 0)
            if author_id in ALLOWED_PARTICIPANT_BOT_IDS:
                pass
            else:
                roles = getattr(author, "roles", None) or []
                if any(getattr(role, "id", 0) == BOTS_ROLE_ID for role in roles):
                    continue
            display_name = str(getattr(author, "display_name", "") or getattr(author, "name", "") or "").strip()
            if display_name:
                observed_usernames.add(display_name)

        matched_names: list[str] = []
        unknown_names: list[str] = []
        seen_real_names: set[str] = set()
        filtered_usernames = list(observed_usernames)
        for username in filtered_usernames:
            mapped = alias_map.get(username.lower())
            if mapped:
                if mapped.lower() not in seen_real_names:
                    seen_real_names.add(mapped.lower())
                    matched_names.append(mapped)
                continue
            best_match = find_closest_match(username, all_character_names)
            if best_match:
                if best_match.lower() not in seen_real_names:
                    seen_real_names.add(best_match.lower())
                    matched_names.append(best_match)
            else:
                unknown_names.append(username)

        return sort_characters_by_last_name(matched_names), sort_characters_by_last_name(unknown_names)

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if user_has_claim_access(interaction.user):
            return True

        if not interaction.response.is_done():
            await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
        else:
            await interaction.followup.send("You do not have permission to use this command.", ephemeral=True)
        return False

    async def process_approved_claim(
        self,
        guild: nextcord.Guild,
        selected_records: list[dict],
        story_arc_name: str,
        total_words: int,
        source_name: str = "Voice RP",
        source_url: str = "",
    ):
        participants_text = build_linked_participants_text(guild.id, selected_records)

        for record in selected_records:
            character_thread_value = str(record.get("Character Thread", "")).strip()
            character_thread = await resolve_thread_channel(guild, character_thread_value)
            if not character_thread:
                continue

            embed = nextcord.Embed(
                title="VOICE CLAIM",
                description=f"## {build_source_reference(source_name, source_url)}",
                color=EMBED_COLOR,
            )
            embed.set_thumbnail(url=VOICE_CLAIM_ICON_URL)
            embed.add_field(
                name="Participants",
                value=participants_text or "—",
                inline=False,
            )
            if total_words > 0:
                embed.add_field(
                    name="Word Count",
                    value=str(total_words),
                    inline=False,
                )
            await character_thread.send(embed=embed)

        if story_arc_name:
            story_arc_cog = self.bot.get_cog("StoryArcCog")
            if not story_arc_cog or not hasattr(story_arc_cog, "add_voice_progress"):
                raise RuntimeError("StoryArcCog.add_voice_progress is not available.")
            updated = await story_arc_cog.add_voice_progress(
                story_arc_name,
                source_name=source_name,
                source_url=source_url,
                participants_text=participants_text,
            )
            if not updated:
                raise RuntimeError(f"Failed to update story arc progress for {story_arc_name}. StoryArcCog returned False.")

    @nextcord.slash_command(name="claim-voice", description="File a voice RP claim and update personnel records.")
    async def claim_voice(
        self,
        interaction: nextcord.Interaction,
        characters: str = nextcord.SlashOption(name="characters", description="Lookup character or insert comma-separated list", required=True, autocomplete=True),
        story_arc: str = nextcord.SlashOption(name="story-arc", description="Choose an active story arc or No Story Arc", required=True, autocomplete=True),
        character_1: Optional[str] = nextcord.SlashOption(name="character-1", description="Additional character", required=False, autocomplete=True),
        character_2: Optional[str] = nextcord.SlashOption(name="character-2", description="Additional character", required=False, autocomplete=True),
        character_3: Optional[str] = nextcord.SlashOption(name="character-3", description="Additional character", required=False, autocomplete=True),
        character_4: Optional[str] = nextcord.SlashOption(name="character-4", description="Additional character", required=False, autocomplete=True),
        character_5: Optional[str] = nextcord.SlashOption(name="character-5", description="Additional character", required=False, autocomplete=True),
    ):
        if not is_claim_channel_context(interaction.channel):
            await interaction.response.send_message(
                f"This command can only be used in <#{CLAIM_THREAD_CHANNEL_ID}> or its threads.",
                ephemeral=True,
            )
            return

        if not user_can_run_voice_claim(interaction.user):
            await interaction.response.send_message("Only Supervisors or Directors can use this command.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=False)

        if not interaction.guild:
            await interaction.followup.send("This command must be used in a server.", ephemeral=True)
            return

        raw_names = []
        raw_names.extend([part.strip() for part in (characters or "").split(",") if part.strip()])
        raw_names.extend([character_1, character_2, character_3, character_4, character_5])
        selected_names: list[str] = []
        seen: set[str] = set()
        for value in raw_names:
            cleaned = (value or "").strip()
            if not cleaned:
                continue
            lowered = cleaned.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            selected_names.append(cleaned)

        if not selected_names:
            await interaction.followup.send("You must choose at least one character.", ephemeral=True)
            return

        selected_records: list[dict] = []
        for name_value in selected_names:
            record = get_character_record_by_name(name_value)
            if not record:
                await interaction.followup.send(f"Invalid character name: {name_value}", ephemeral=True)
                return
            selected_records.append(record)

        story_arc_value = (story_arc or "").strip()
        normalized_story_arc_value = normalize_story_arc_choice(story_arc_value)
        if not normalized_story_arc_value:
            valid_story_arc = ""
        else:
            record = get_story_arc_record_by_name(normalized_story_arc_value)
            if not record or str(record.get("Arc Status", "")).strip().upper() != "ACTIVE":
                await interaction.followup.send(
                    "Please choose a valid active story arc or `No Story Arc`.",
                    ephemeral=True,
                )
                return
            valid_story_arc = str(record.get("Name", "")).strip()

        source_name = "Voice RP"
        source_url = ""
        total_words = 0

        try:
            await self.process_approved_claim(
                guild=interaction.guild,
                selected_records=selected_records,
                story_arc_name=valid_story_arc,
                total_words=total_words,
                source_name=source_name,
                source_url=source_url,
            )
        except Exception as exc:
            await interaction.followup.send(f"Failed to process voice claim: {exc}", ephemeral=True)
            return

        participants_text = build_linked_participants_text(interaction.guild.id, selected_records) or "—"
        embed = nextcord.Embed(
            title="VOICE CLAIM",
            description=(
                f"{build_voice_source_line(source_name, source_url, total_words)}\n"
                f"**PERSONNEL INVOLVED:** {participants_text}\n\n"
                f"**SUPERVISOR DISPOSITION:** AUTO-APPROVED"
            ),
            color=EMBED_COLOR,
        )
        if valid_story_arc:
            embed.add_field(name="Story Arc", value=valid_story_arc, inline=False)
        if user_is_director(interaction.user) and user_is_supervisor(interaction.user):
            embed.set_footer(text="Voice claim auto-approved by Director/Supervisor command access.")
        elif user_is_director(interaction.user):
            embed.set_footer(text="Voice claim auto-approved by Director command access.")
        else:
            embed.set_footer(text="Voice claim auto-approved by Supervisor command access.")
        embed.set_thumbnail(url=APPROVED_ICON_URL)
        await interaction.followup.send(embed=embed)

    @claim_voice.on_autocomplete("characters")
    @claim_voice.on_autocomplete("character_1")
    @claim_voice.on_autocomplete("character_2")
    @claim_voice.on_autocomplete("character_3")
    @claim_voice.on_autocomplete("character_4")
    @claim_voice.on_autocomplete("character_5")
    async def autocomplete_characters(self, interaction: nextcord.Interaction, current: str):
        try:
            names = get_all_character_names_sorted()
        except Exception:
            await interaction.response.send_autocomplete([])
            return

        needle = (current or "").strip().lower()
        if needle:
            names = [name for name in names if needle in name.lower()]
        await interaction.response.send_autocomplete(names[:25])

    @claim_voice.on_autocomplete("story_arc")
    async def autocomplete_story_arc(self, interaction: nextcord.Interaction, current: str):
        try:
            arcs = get_claimable_story_arc_choices()
        except Exception:
            arcs = ["No Story Arc"]

        needle = (current or "").strip().lower()
        if needle:
            arcs = [arc for arc in arcs if needle in arc.lower()]
        await interaction.response.send_autocomplete(arcs[:25])

    async def _run_thread_review(
        self,
        interaction: nextcord.Interaction,
        thread: Optional[str],
    ):
        if not interaction.guild:
            await interaction.response.send_message("This command must be used in a server.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        if thread:
            target_thread = await resolve_thread_channel(interaction.guild, thread)
        else:
            target_thread = interaction.channel if isinstance(interaction.channel, nextcord.Thread) else None
        if not isinstance(target_thread, nextcord.Thread):
            await interaction.followup.send("Please provide a valid thread or run this command inside a thread.", ephemeral=True)
            return

        matched_names, unknown_names = await self.scan_thread_participants(target_thread)
        total_words = await get_thread_word_count(target_thread)
        threshold = max(MIN_THREAD_WORD_COUNT, WORD_COUNT_TIER)
        view = ThreadReviewView(
            self,
            interaction.user.id,
            target_thread,
            matched_names,
            unknown_names,
            total_words,
            threshold,
        )
        await interaction.followup.send(embed=view.build_embed(), view=view, ephemeral=True)

    @nextcord.slash_command(name="thread-review", description="Scan a thread for participating characters and prepare a thread claim.")
    async def thread_review(
        self,
        interaction: nextcord.Interaction,
        thread: Optional[str] = nextcord.SlashOption(
            name="thread",
            description="Thread link, mention, or ID. Defaults to the current thread.",
            required=False,
        ),
    ):
        await self._run_thread_review(interaction, thread)

    @nextcord.slash_command(name="claim-thread", description="Submit a thread claim for Supervisor approval.")
    async def claim_thread(
        self,
        interaction: nextcord.Interaction,
        thread: str = nextcord.SlashOption(
            name="thread",
            description="Thread link, mention, or ID to claim.",
            required=True,
        ),
        characters: str = nextcord.SlashOption(name="characters", description="Lookup character or insert comma-separated list", required=True, autocomplete=True),
        story_arc: str = nextcord.SlashOption(name="story-arc", description="Choose an active story arc or No Story Arc", required=True, autocomplete=True),
        character_1: Optional[str] = nextcord.SlashOption(name="character-1", description="Additional character", required=False, autocomplete=True),
        character_2: Optional[str] = nextcord.SlashOption(name="character-2", description="Additional character", required=False, autocomplete=True),
        character_3: Optional[str] = nextcord.SlashOption(name="character-3", description="Additional character", required=False, autocomplete=True),
        character_4: Optional[str] = nextcord.SlashOption(name="character-4", description="Additional character", required=False, autocomplete=True),
        character_5: Optional[str] = nextcord.SlashOption(name="character-5", description="Additional character", required=False, autocomplete=True),
    ):
        if not is_claim_channel_context(interaction.channel):
            await interaction.response.send_message(
                f"This command can only be used in <#{CLAIM_THREAD_CHANNEL_ID}> or its threads.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=False)

        if not interaction.guild:
            await interaction.followup.send("This command must be used in a server.", ephemeral=True)
            return

        target_thread = await resolve_thread_channel(interaction.guild, thread)
        if not isinstance(target_thread, nextcord.Thread):
            await interaction.followup.send("Please provide a valid thread link, mention, or ID.", ephemeral=True)
            return

        raw_names = []
        raw_names.extend([part.strip() for part in (characters or "").split(",") if part.strip()])
        raw_names.extend([character_1, character_2, character_3, character_4, character_5])
        selected_names: list[str] = []
        seen: set[str] = set()
        for value in raw_names:
            cleaned = (value or "").strip()
            if not cleaned:
                continue
            lowered = cleaned.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            selected_names.append(cleaned)

        if not selected_names:
            await interaction.followup.send("You must choose at least one character.", ephemeral=True)
            return

        selected_records: list[dict] = []
        for name_value in selected_names:
            record = get_character_record_by_name(name_value)
            if not record:
                await interaction.followup.send(f"Invalid character name: {name_value}", ephemeral=True)
                return
            selected_records.append(record)

        story_arc_value = (story_arc or "").strip()
        normalized_story_arc_value = normalize_story_arc_choice(story_arc_value)
        if not normalized_story_arc_value:
            valid_story_arc = ""
        else:
            record = get_story_arc_record_by_name(normalized_story_arc_value)
            if not record or str(record.get("Arc Status", "")).strip().upper() != "ACTIVE":
                await interaction.followup.send(
                    "Please choose a valid active story arc or `No Story Arc`.",
                    ephemeral=True,
                )
                return
            valid_story_arc = str(record.get("Name", "")).strip()

        supervisor_role = interaction.guild.get_role(SUPERVISOR_ROLE_ID)
        supervisor_mention = supervisor_role.mention if supervisor_role else "Supervisor"
        character_display = build_claim_character_lines(interaction.guild.id, selected_records)
        source_channel_id = target_thread.id
        source_name = target_thread.name
        source_url = build_thread_url(interaction.guild.id, target_thread.id)
        total_words = await get_thread_word_count(target_thread)
        threshold = get_thread_claim_threshold()

        if total_words < threshold:
            await interaction.followup.send(
                f"This thread cannot be claimed yet. It must be at least **{threshold}** words.",
                ephemeral=True,
            )
            return

        embed = nextcord.Embed(
            title=target_thread.name,
            description=(
                f"{build_thread_source_line(source_name, source_url, total_words)}\n\n"
                f"**Characters:**\n{character_display}"
            ),
            color=EMBED_COLOR,
        )
        if valid_story_arc:
            embed.add_field(name="Story Arc", value=valid_story_arc, inline=False)
        embed.set_footer(text="Thread claim pending Supervisor approval")

        view = PersistentClaimThreadApprovalView(self)
        message = await interaction.followup.send(content=supervisor_mention, embed=embed, view=view, wait=True)
        try:
            await message.edit(content=None)
        except Exception:
            pass

        upsert_pending_claim(
            message_id=message.id,
            guild_id=interaction.guild.id,
            requester_id=interaction.user.id,
            claim_thread_id=source_channel_id,
            character_names=[str(record.get("Name", "")).strip() for record in selected_records],
            story_arc=valid_story_arc,
            total_words=total_words,
            status="PENDING",
            reviewer_id="",
        )

    @claim_thread.on_autocomplete("characters")
    @claim_thread.on_autocomplete("character_1")
    @claim_thread.on_autocomplete("character_2")
    @claim_thread.on_autocomplete("character_3")
    @claim_thread.on_autocomplete("character_4")
    @claim_thread.on_autocomplete("character_5")
    async def autocomplete_thread_claim_characters(self, interaction: nextcord.Interaction, current: str):
        try:
            names = get_all_character_names_sorted()
        except Exception:
            await interaction.response.send_autocomplete([])
            return

        needle = (current or "").strip().lower()
        if needle:
            names = [name for name in names if needle in name.lower()]
        await interaction.response.send_autocomplete(names[:25])

    @claim_thread.on_autocomplete("story_arc")
    async def autocomplete_thread_claim_story_arc(self, interaction: nextcord.Interaction, current: str):
        try:
            arcs = get_claimable_story_arc_choices()
        except Exception:
            arcs = ["No Story Arc"]

        needle = (current or "").strip().lower()
        if needle:
            arcs = [arc for arc in arcs if needle in arc.lower()]
        await interaction.response.send_autocomplete(arcs[:25])


def setup(bot):
    bot.add_cog(ClaimThreadCog(bot))
