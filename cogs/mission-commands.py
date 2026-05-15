import logging
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from datetime import timezone, timedelta
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    import pytz
except Exception:
    pytz = None

import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands

from branding import fbc_logo
from character_storage import get_character_record, list_owned_characters
from story_arc_storage import list_story_arc_records
from utils.sheets import SUPPORTED_FILE_TYPES, convert_webp_to_png, upload_to_imgur
try:
    from .mission_review_storage import (
        clear_review_message,
        init_db as init_review_db,
        list_review_states,
        load_review_state,
        save_review_state,
    )
except ImportError:
    from cogs.mission_review_storage import (
        clear_review_message,
        init_db as init_review_db,
        list_review_states,
        load_review_state,
        save_review_state,
    )
try:
    from mission_submission_storage import (
        get_submission_by_board_thread,
        get_submission_by_staff_thread,
        init_db as init_submission_db,
        list_submissions,
        save_submission,
    )
except ImportError:
    from .mission_submission_storage import (
        get_submission_by_board_thread,
        get_submission_by_staff_thread,
        init_db as init_submission_db,
        list_submissions,
        save_submission,
    )


# Roles allowed to use commands in this cog at all
BASE_COMMAND_ROLE_IDS = {
    1488146586755272734,  # Active Agents
    1488146586755272736,  # Supervisors
    1488146586755272738,  # Directors
}

# Roles allowed to use /mission-review
MISSION_REVIEW_ROLE_IDS = {
    1488146586755272736,  # Supervisors
    1488146586755272738,  # Directors
}
SUPERVISOR_ROLE_ID = 1488146586755272736

CHARACTER_LIST_WORKSHEET_NAME = "Character List"
MISSION_BOARD_CHANNEL_ID = 1494740717078052904
MISSION_SUBMISSIONS_CHANNEL_ID = 1495436035981705426
CLAIMS_CHANNEL_ID = 1488146588458287225
APPLICATION_BUTTON_TIMEOUT = 60 * 60 * 24 * 7  # 1 week
EMBED_COLOR = 0xFF0000
MISSION_ROSTER_ICON_URL = fbc_logo
DIRECTOR_ROLE_ID = 1488146586755272738
ACTIVE_AGENTS_ROLE_ID = 1488146586755272734
MISSION_NOTIFY_VC_ROLE_ID = 1495468770045595899
MISSION_NOTIFY_PBP_ROLE_ID = 1495468805881729144
MISSION_TAG_OPEN_ID = 1495446516058423328
MISSION_TAG_CLOSED_ID = 1495446571255463976
MISSION_TAG_VC_ID = 1495444837690773524
MISSION_TAG_PBP_ID = 1495444868426764338
MISSION_TAG_WITHDRAWN_ID = 1495443717052698796
MISSION_SUBMISSION_ACTIVE_TAG_ID = 1495436267091919039
MISSION_SUBMISSION_SECONDARY_TAG_ID = 1495436326902956072
COMMON_TIMEZONE_CHOICES = [
    ("Eastern", "America/New_York"),
    ("Central", "America/Chicago"),
    ("Mountain", "America/Denver"),
    ("Pacific", "America/Los_Angeles"),
    ("UTC", "UTC"),
]


def _load_timezone(tz_name: str):
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if pytz is not None:
            try:
                return pytz.timezone(tz_name)
            except Exception:
                pass
    except Exception:
        pass
    fallback_offsets = {
        "America/New_York": timezone(timedelta(hours=-4)),
        "America/Chicago": timezone(timedelta(hours=-5)),
        "America/Denver": timezone(timedelta(hours=-6)),
        "America/Los_Angeles": timezone(timedelta(hours=-7)),
        "UTC": timezone.utc,
    }
    return fallback_offsets.get(tz_name, timezone(timedelta(hours=-4)))


DEFAULT_INPUT_TZ = _load_timezone("America/New_York")


def coerce_input_timezone(tz_name: str | None):
    return _load_timezone(str(tz_name or "").strip() or "America/New_York")


def attach_timezone(dt_value: datetime, tzinfo):
    if hasattr(tzinfo, "localize"):
        try:
            return tzinfo.localize(dt_value)
        except Exception:
            pass
    return dt_value.replace(tzinfo=tzinfo or DEFAULT_INPUT_TZ)


def get_timezone_label(tz_name: str | None) -> str:
    normalized = str(tz_name or "").strip()
    for label, value in COMMON_TIMEZONE_CHOICES:
        if value == normalized:
            return label
    return "Eastern"


def get_claimable_story_arc_choices() -> list[str]:
    active: list[str] = []
    for record in list_story_arc_records():
        name = str(record.get("Name", "")).strip()
        status = str(record.get("Arc Status", "")).strip().upper()
        if not name or status != "ACTIVE":
            continue
        active.append(name)
    active.sort(key=str.lower)
    return ["No Story Arc", *active]


MISSION_ACTION_CHOICES = [
    "Create a new mission",
    "Edit an existing mission",
    "Review Mission applicants",
    "Submit a Mission Claim",
]


def coerce_int(value, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return default


def normalize_multiline(text: str) -> str:
    return str(text or "").replace("\r\n", "\n").strip()


def normalize_singleline(text: str) -> str:
    return " ".join(str(text or "").replace("\r\n", "\n").split()).strip()


def format_blockquote(text: str) -> str:
    cleaned = normalize_multiline(text)
    if not cleaned:
        return "> —"
    return "\n".join(f"> {line}" if line else ">" for line in cleaned.splitlines())


def human_join(values: list[str]) -> str:
    cleaned = [str(value).strip() for value in values if str(value).strip()]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]
    if len(cleaned) == 2:
        return f"{cleaned[0]} and {cleaned[1]}"
    return f"{', '.join(cleaned[:-1])}, and {cleaned[-1]}"


def format_submission_status_label(open_to_all: bool) -> str:
    return "`OPEN APPLICATIONS`" if open_to_all else "`CLOSED APPLICATIONS`"


def resolve_notify_target(guild: Optional[nextcord.Guild], target_id: int):
    if guild is None:
        return None
    role = guild.get_role(int(target_id))
    if role is not None:
        return role
    member = guild.get_member(int(target_id))
    if member is not None:
        return member
    return None


def build_notify_mentions(guild: Optional[nextcord.Guild], target_ids: list[int]) -> list[str]:
    mentions: list[str] = []
    seen: set[int] = set()
    for target_id in target_ids:
        target_id = int(target_id)
        if target_id in seen:
            continue
        seen.add(target_id)
        target = resolve_notify_target(guild, target_id)
        if target is not None:
            mentions.append(target.mention)
    return mentions


def build_board_ping_mentions(guild: Optional[nextcord.Guild], owner_user_id: int, target_ids: list[int]) -> list[str]:
    mentions: list[str] = []
    seen: set[str] = set()

    owner_mention = f"<@{int(owner_user_id)}>" if int(owner_user_id or 0) else ""
    if owner_mention and owner_mention not in seen:
        seen.add(owner_mention)
        mentions.append(owner_mention)

    for mention in build_notify_mentions(guild, target_ids):
        if mention not in seen:
            seen.add(mention)
            mentions.append(mention)

    return mentions


def build_mission_title(mission_name: str, communication: list[str]) -> str:
    normalized = {str(value).upper().strip() for value in list(communication or []) if str(value).strip()}
    prefixes: list[str] = []
    if "PBP" in normalized:
        prefixes.append("[PLAY BY POST]")
    if "VC" in normalized:
        prefixes.append("[PLAY BY VOICE]")
    title = mission_name.upper()
    if not prefixes:
        return title
    return f"{' '.join(prefixes)} {title}".strip()


def build_communication_icon_suffix(communication: list[str]) -> str:
    icons = []
    normalized = {value.upper() for value in communication}
    if "VC" in normalized:
        icons.append("📣")
    if "PBP" in normalized:
        icons.append("📝")
    return f" {' '.join(icons)}" if icons else ""


def build_submission_embed(
    submission: dict,
    submitted_by_mention: str,
    *,
    include_staff_notes: bool,
    guild: Optional[nextcord.Guild] = None,
) -> nextcord.Embed:
    mission_name = str(submission.get("mission_name", "")).strip() or "Untitled Mission"
    communication = [str(item).upper() for item in submission.get("communication", [])]
    cc_mentions = build_notify_mentions(guild, submission.get("notify_role_ids", []) or [])
    icon_url = str(submission.get("embed_icon_url", "")).strip() or MISSION_ROSTER_ICON_URL
    banner_url = str(submission.get("embed_image_url", "")).strip()
    description = [
        f"## {build_mission_title(mission_name, communication)}",
        f"{format_submission_status_label(bool(submission.get('open_to_all', True)))}{build_communication_icon_suffix(communication)}",
        f"`REQUESTED PERSONNEL COUNT: {coerce_int(submission.get('applicant_count', 0), 0)}`",
        f"`CONTENT WARNING: {normalize_singleline(submission.get('content_warning', ''))}`" if normalize_singleline(submission.get("content_warning", "")) else "",
        "### REQUIREMENTS:",
        format_blockquote(str(submission.get("requirements_text", "")) or "None specified."),
        "### DESCRIPTION:",
        format_blockquote(str(submission.get("mission_description", ""))),
    ]
    embed = nextcord.Embed(
        title="FBC // REQUISITION FORM",
        description="\n".join(part for part in description if part),
        color=EMBED_COLOR,
    )
    embed.add_field(name="Application Deadline", value=str(submission.get("application_deadline", "—")) or "—", inline=True)
    embed.add_field(name="Mission Start", value=str(submission.get("mission_start", "—")) or "—", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=False)
    other_notes = normalize_multiline(str(submission.get("other_notes", "")))
    staff_notes = normalize_multiline(str(submission.get("staff_notes", "")))
    if other_notes:
        embed.add_field(name="OTHER NOTES", value=format_blockquote(other_notes), inline=False)
    if include_staff_notes and staff_notes:
        embed.add_field(name="STAFF NOTES", value=format_blockquote(staff_notes), inline=False)
    meta_lines = [
        "-# Federal Bureau of Control // Mission Intake & Authorization",
        f"-# Submitted by {submitted_by_mention}",
        f"-# CC: {' '.join(cc_mentions)}" if cc_mentions else "-# CC:",
        "-# Use `/apply` to sign up for this mission",
    ]
    embed.add_field(name="\u200b", value="\n".join(meta_lines), inline=False)
    embed.set_thumbnail(url=icon_url)
    if banner_url:
        embed.set_image(url=banner_url)
    return embed


def parse_role_mentions(raw_text: str) -> list[int]:
    ids = re.findall(r"<@&(\d+)>", str(raw_text or ""))
    seen: set[int] = set()
    ordered: list[int] = []
    for value in ids:
        role_id = int(value)
        if role_id in seen:
            continue
        seen.add(role_id)
        ordered.append(role_id)
    return ordered


def extract_registered_owner_id_from_embed(message: nextcord.Message) -> int:
    for embed in message.embeds:
        description = str(embed.description or "")
        match = re.search(r"\*\*REGISTERED TO:\*\*\s*<@(\d+)>", description)
        if match:
            return int(match.group(1))
    return 0


def can_withdraw_application(user: nextcord.abc.User | nextcord.Member, owner_id: int) -> bool:
    if int(getattr(user, "id", 0) or 0) == int(owner_id or 0):
        return True
    if not isinstance(user, nextcord.Member):
        return False
    return any(role.id in {DIRECTOR_ROLE_ID, SUPERVISOR_ROLE_ID} for role in user.roles)


def get_forum_tag(channel: nextcord.ForumChannel, tag_id: int) -> Optional[nextcord.ForumTag]:
    for tag in channel.available_tags:
        if int(tag.id) == int(tag_id):
            return tag
    return None


class WithdrawConfirmView(nextcord.ui.View):
    def __init__(self, owner_id: int, application_message: nextcord.Message):
        super().__init__(timeout=120)
        self.owner_id = owner_id
        self.application_message = application_message

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not can_withdraw_application(interaction.user, self.owner_id):
            await interaction.response.send_message(
                "Only the original user, a Supervisor, or a Director can withdraw this application.",
                ephemeral=True,
            )
            return False
        return True

    @nextcord.ui.button(label="Confirm Withdraw", style=nextcord.ButtonStyle.danger)
    async def confirm_withdraw(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        try:
            await self.application_message.delete()
        except Exception:
            pass

        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description="Mission application withdrawn.",
                color=EMBED_COLOR,
            ),
            view=None,
        )

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.secondary)
    async def cancel_withdraw(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                description="Withdrawal canceled. The mission application remains active.",
                color=EMBED_COLOR,
            ),
            view=None,
        )


class WithdrawApplicationButton(nextcord.ui.Button):
    def __init__(self, owner_id: int):
        super().__init__(
            label="Withdraw Application",
            style=nextcord.ButtonStyle.danger,
            custom_id=f"mission_apply:withdraw:{owner_id}",
        )
        self.owner_id = owner_id

    async def callback(self, interaction: nextcord.Interaction):
        owner_id = self.owner_id or extract_registered_owner_id_from_embed(interaction.message)
        if not can_withdraw_application(interaction.user, owner_id):
            await interaction.response.send_message(
                "Only the original user, a Supervisor, or a Director can withdraw this application.",
                ephemeral=True,
            )
            return

        confirm_embed = nextcord.Embed(
            title="Withdraw Application?",
            description="Are you sure you want to withdraw this application from the mission?",
            color=EMBED_COLOR,
        )

        await interaction.response.send_message(
            embed=confirm_embed,
            view=WithdrawConfirmView(owner_id, interaction.message),
            ephemeral=True,
        )


class MissionApplicationCharacterView(nextcord.ui.View):
    def __init__(self, char_data: dict, guild_id: int, owner_id: int):
        super().__init__(timeout=None)
        self.owner_id = owner_id
        self.message: Optional[nextcord.Message] = None

        character_thread_url = self.build_character_thread_url(guild_id, str(char_data.get("Character Thread", "")).strip())
        if character_thread_url:
            self.add_item(
                nextcord.ui.Button(
                    label="Asset Database",
                    url=character_thread_url,
                    style=nextcord.ButtonStyle.link,
                )
            )

        character_sheet_url = str(char_data.get("Character Sheet", "")).strip()
        if character_sheet_url:
            self.add_item(
                nextcord.ui.Button(
                    label="Character Sheet",
                    url=character_sheet_url,
                    style=nextcord.ButtonStyle.link,
                )
            )

        self.add_item(WithdrawApplicationButton(owner_id))

    def build_character_thread_url(self, guild_id: int, thread_value: str) -> Optional[str]:
        thread_value = thread_value.strip()
        if not thread_value:
            return None

        mention_match = re.match(r"^<#(\d+)>$", thread_value)
        if mention_match:
            return f"https://discord.com/channels/{guild_id}/{mention_match.group(1)}"

        digits_match = re.match(r"^(\d+)$", thread_value)
        if digits_match:
            return f"https://discord.com/channels/{guild_id}/{digits_match.group(1)}"

        link_match = re.match(r"^https://discord\.com/channels/\d+/(\d+)$", thread_value)
        if link_match:
            return f"https://discord.com/channels/{guild_id}/{link_match.group(1)}"

        return thread_value if thread_value.startswith("http") else None


class MissionApplicationWithdrawOnlyView(nextcord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=None)
        self.owner_id = owner_id
        self.add_item(WithdrawApplicationButton(owner_id))


class AcceptApplicantSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionReviewView"):
        self.parent_view = parent_view
        options = parent_view.build_add_options()
        super().__init__(
            custom_id=f"missionreview:add:{parent_view.target_thread.id}",
            placeholder="Add applicant to accepted list",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No applicants available", value="__none__", description="Nothing to add right now")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no applicants to add on this page.", ephemeral=True)
            return
        if value not in self.parent_view.accepted_applicants:
            self.parent_view.accepted_applicants.append(value)
        self.parent_view.rebuild_components()
        self.parent_view.persist_state()
        await interaction.response.edit_message(
            embed=self.parent_view.build_current_embed(),
            view=self.parent_view,
        )


class RemoveApplicantSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionReviewView"):
        self.parent_view = parent_view
        options = parent_view.build_remove_options()
        super().__init__(
            custom_id=f"missionreview:remove:{parent_view.target_thread.id}",
            placeholder="Remove applicant from accepted list",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No accepted applicants", value="__none__", description="Nothing to remove right now")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no accepted applicants to remove.", ephemeral=True)
            return
        self.parent_view.accepted_applicants = [
            applicant for applicant in self.parent_view.accepted_applicants
            if applicant != value
        ]
        self.parent_view.rebuild_components()
        self.parent_view.persist_state()
        await interaction.response.edit_message(
            embed=self.parent_view.build_current_embed(),
            view=self.parent_view,
        )


class RefreshApplicantsButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Refresh", style=nextcord.ButtonStyle.secondary, custom_id="missionreview:refresh")

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionReviewView" = self.view
        await interaction.response.defer()
        new_entries = await view.cog.scan_mission_applications(view.target_thread)
        existing_names = {entry["name"] for entry in new_entries}
        view.applicant_entries = new_entries
        view.accepted_applicants = [
            name for name in view.accepted_applicants
            if name in existing_names
        ]
        if view.current_page >= view.total_pages:
            view.current_page = max(0, view.total_pages - 1)
        view.rebuild_components()
        view.persist_state()
        await interaction.edit_original_message(
            embed=view.build_current_embed(),
            view=view,
        )


def format_discord_timestamp_input(date_value: str, time_value: str, tzinfo=None) -> Optional[str]:
    date_text = str(date_value or "").strip()
    time_text = str(time_value or "").strip()
    if not date_text or not time_text:
        return None

    normalized_time_candidates: list[str] = []
    compact_time = re.sub(r"\s+", "", time_text).upper()
    spaced_time = re.sub(r"\s+", " ", time_text).strip().upper()

    normalized_time_candidates.append(time_text)
    if spaced_time not in normalized_time_candidates:
        normalized_time_candidates.append(spaced_time)

    am_pm_match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([AP]M)", spaced_time)
    if am_pm_match:
        hour = am_pm_match.group(1)
        minute = am_pm_match.group(2) or "00"
        meridiem = am_pm_match.group(3)
        candidate = f"{int(hour)}:{minute} {meridiem}"
        if candidate not in normalized_time_candidates:
            normalized_time_candidates.append(candidate)

    datetime_formats = (
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%d %I %p",
    )
    parsed = None
    for candidate in normalized_time_candidates:
        for fmt in datetime_formats:
            try:
                parsed = datetime.strptime(f"{date_text} {candidate}", fmt)
                break
            except ValueError:
                continue
        if parsed is not None:
            break
    if parsed is None:
        return None
    localized = attach_timezone(parsed, tzinfo or DEFAULT_INPUT_TZ)
    unix_ts = int(localized.timestamp())
    return f"<t:{unix_ts}:F> (<t:{unix_ts}:R>)"


def format_discord_timestamp_input_combined(raw_value: str, tzinfo=None) -> Optional[str]:
    value = str(raw_value or "").strip()
    if not value:
        return None
    match = re.match(r"^(\d{4}-\d{2}-\d{2})\s+(.+)$", value)
    if not match:
        return None
    return format_discord_timestamp_input(match.group(1), match.group(2), tzinfo)


def format_default_datetime_text(dt_value: datetime) -> str:
    hour = dt_value.hour % 12 or 12
    minute = dt_value.minute
    meridiem = "AM" if dt_value.hour < 12 else "PM"
    if minute == 0:
        time_text = f"{hour}{meridiem}"
    else:
        time_text = f"{hour}:{minute:02d}{meridiem}"
    return f"{dt_value.strftime('%Y-%m-%d')} {time_text}"


def display_timestamp_for_form(value: str, tzinfo=None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = re.match(r"^<t:(\d+):F>", raw)
    if not match:
        return raw
    try:
        dt_value = datetime.fromtimestamp(int(match.group(1)), tz=tzinfo or DEFAULT_INPUT_TZ)
    except Exception:
        return raw
    return format_default_datetime_text(dt_value)


class AcceptApplicationsModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "MissionReviewView"):
        super().__init__("Accept Applications")
        self.parent_view = parent_view
        default_timestamp_text = parent_view.get_default_report_time_text()
        date_default = ""
        time_default = ""
        match = re.match(r"^(\d{4}-\d{2}-\d{2})\s+(.+)$", default_timestamp_text)
        if match:
            date_default = match.group(1)
            time_default = match.group(2)
        else:
            default_now = datetime.now(DEFAULT_INPUT_TZ)
            date_default = default_now.strftime("%Y-%m-%d")
            default_hour = default_now.hour % 12 or 12
            default_minute = f"{default_now.minute:02d}"
            default_meridiem = "AM" if default_now.hour < 12 else "PM"
            time_default = f"{default_hour}:{default_minute} {default_meridiem}"
        self.date_input = nextcord.ui.TextInput(
            label="Final Mission Date",
            placeholder="Date for the public acceptance post (YYYY-MM-DD)",
            default_value=date_default,
            max_length=40,
        )
        self.time_input = nextcord.ui.TextInput(
            label="Final Mission Time",
            placeholder="Time for the public acceptance post (8PM, 8 PM, 7:30PM, or 20:00)",
            default_value=time_default,
            max_length=60,
        )
        self.add_item(self.date_input)
        self.add_item(self.time_input)

    async def callback(self, interaction: nextcord.Interaction):
        formatted_timestamp = format_discord_timestamp_input(self.date_input.value, self.time_input.value)
        if not formatted_timestamp:
            await interaction.response.send_message(
                "Please enter the final mission date and time for the public acceptance post. Example: `2026-04-19` and `8PM`, `8 PM`, `7:30PM`, `7:30 PM`, or `20:00`.",
                ephemeral=True,
            )
            return
        self.parent_view.pending_report_time = formatted_timestamp
        self.parent_view.persist_state()
        await self.parent_view.send_acceptance_announcement(interaction)


class AcceptApplicationsConfirmView(nextcord.ui.View):
    def __init__(self, parent_view: "MissionReviewView"):
        super().__init__(timeout=300)
        self.parent_view = parent_view

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return await self.parent_view.interaction_check(interaction)

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success)
    async def confirm(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.parent_view.send_acceptance_announcement(interaction)

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class AcceptApplicationsButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Accept Applications", style=nextcord.ButtonStyle.success, custom_id="missionreview:accept")

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionReviewView" = self.view
        if not view.accepted_applicants:
            await interaction.response.send_message(
                "Add at least one applicant to the accepted list first.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(AcceptApplicationsModal(view))


class ClaimMissionOutcomeSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "ClaimMissionSetupView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(label="Success", value="yes", default=parent_view.mission_success == "yes"),
            nextcord.SelectOption(label="Failure", value="no", default=parent_view.mission_success == "no"),
        ]
        super().__init__(
            placeholder="Select mission outcome",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.mission_success = self.values[0]
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class ClaimMissionStoryArcSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "ClaimMissionSetupView"):
        self.parent_view = parent_view
        options = []
        for arc_name in get_claimable_story_arc_choices()[:25]:
            options.append(
                nextcord.SelectOption(
                    label=arc_name[:100],
                    value=arc_name,
                    default=arc_name == parent_view.story_arc_name,
                )
            )
        super().__init__(
            placeholder="Select story arc",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.story_arc_name = self.values[0]
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class ClaimMissionGenerateButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Generate Claim", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "ClaimMissionSetupView" = self.view
        if view.claim_in_progress:
            await interaction.response.send_message("A mission claim for this thread is already being processed.", ephemeral=True)
            return
        claim_cog = interaction.client.get_cog("ClaimMissionCog")
        if claim_cog is None or not hasattr(claim_cog, "execute_mission_claim"):
            await interaction.response.send_message(
                "The claim mission system is not available right now.",
                ephemeral=True,
            )
            return
        if interaction.guild is None:
            await interaction.response.send_message("This command must be used in a server.", ephemeral=True)
            return
        claim_channel = interaction.guild.get_channel(CLAIMS_CHANNEL_ID)
        if claim_channel is None:
            try:
                claim_channel = await interaction.guild.fetch_channel(CLAIMS_CHANNEL_ID)
            except Exception:
                claim_channel = None
        if claim_channel is None:
            await interaction.response.send_message("The claims channel could not be found.", ephemeral=True)
            return

        selected_records: list[dict] = []
        for name in view.parent_view.accepted_applicants:
            record = get_character_record(name)
            if record:
                selected_records.append(record)
        if not selected_records:
            await interaction.response.send_message("No valid accepted characters could be resolved.", ephemeral=True)
            return

        view.claim_in_progress = True
        view.refresh_components()
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.edit_original_message(embed=view.build_embed(), view=view)
        except Exception:
            pass
        try:
            _summary_embed, summary_message = await claim_cog.execute_mission_claim(
                guild=interaction.guild,
                claim_thread=view.parent_view.target_thread,
                selected_records=selected_records,
                story_arc_name="" if view.story_arc_name == "No Story Arc" else view.story_arc_name,
                mission_success=view.mission_success == "yes",
                session_count=0,
                notes=view.notes.strip(),
                summary_channel=claim_channel,
            )
        except RuntimeError as exc:
            failure_embed = nextcord.Embed(description=str(exc), color=EMBED_COLOR)
            await interaction.edit_original_message(embed=failure_embed, view=None)
            return
        success_embed = nextcord.Embed(
            description=(
                f"[Claim successful]({summary_message.jump_url})"
                if summary_message is not None
                else "Claim successful."
            ),
            color=EMBED_COLOR,
        )
        await interaction.edit_original_message(embed=success_embed, view=None)


class ClaimMissionCloseButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Close", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        aborted_embed = nextcord.Embed(
            description="Claim aborted.",
            color=EMBED_COLOR,
        )
        await interaction.response.edit_message(embed=aborted_embed, view=None)


class ClaimMissionNotesModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "ClaimMissionSetupView"):
        super().__init__("Other Rewards / Notes")
        self.parent_view = parent_view
        self.notes = nextcord.ui.TextInput(
            label="Other Rewards / Notes",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            default_value=parent_view.notes or None,
            max_length=1500,
            placeholder="Optional claim notes, rewards, or filing details.",
        )
        self.add_item(self.notes)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.notes = str(self.notes.value or "").strip()
        await interaction.response.edit_message(
            embed=self.parent_view.build_embed(),
            view=self.parent_view,
        )


class ClaimMissionNotesButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Other Rewards / Notes", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "ClaimMissionSetupView" = self.view
        await interaction.response.send_modal(ClaimMissionNotesModal(view))


class ClaimMissionSetupView(nextcord.ui.View):
    def __init__(self, parent_view: "MissionReviewView"):
        super().__init__(timeout=300)
        self.parent_view = parent_view
        self.mission_success = "yes"
        self.story_arc_name = "No Story Arc"
        self.notes = ""
        self.claim_in_progress = False
        self.refresh_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return await self.parent_view.interaction_check(interaction)

    def refresh_components(self):
        self.clear_items()
        self.add_item(ClaimMissionOutcomeSelect(self))
        self.add_item(ClaimMissionStoryArcSelect(self))
        self.add_item(ClaimMissionNotesButton())
        generate_button = ClaimMissionGenerateButton()
        if self.claim_in_progress:
            generate_button.disabled = True
            generate_button.label = "Generating..."
        self.add_item(generate_button)
        self.add_item(ClaimMissionCloseButton())

    def build_claim_command(self) -> str:
        characters = ", ".join(self.parent_view.accepted_applicants)
        story_arc_value = self.story_arc_name
        return (
            f"/claim-mission "
            f"thread:<#{self.parent_view.target_thread.id}> "
            f"characters:{characters} "
            f"story-arc:{story_arc_value} "
            f"mission-success:{self.mission_success}"
        )

    def build_embed(self, *, include_command: bool = False) -> nextcord.Embed:
        outcome_text = "Success" if self.mission_success == "yes" else "Failure"
        accepted_lines = [f"• {name}" for name in self.parent_view.accepted_applicants] or ["—"]
        description = (
            f"**Mission Outcome:** {outcome_text}\n"
            f"**Story Arc:** {self.story_arc_name}\n\n"
            f"**Accepted Participants**\n" + "\n".join(accepted_lines)
        )
        if self.notes:
            description += f"\n\n**Other Rewards / Notes**\n> " + "\n> ".join(self.notes.splitlines())
        if include_command:
            description += f"\n\n**Claim Command**\n```text\n{self.build_claim_command()}\n```"
        embed = nextcord.Embed(
            title="Claim Mission",
            description=description,
            color=EMBED_COLOR,
        )
        return embed


class ClaimMissionButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Claim Mission", style=nextcord.ButtonStyle.primary, custom_id="missionreview:claimmission")

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionReviewView" = self.view
        if not view.accepted_applicants:
            await interaction.response.send_message(
                "Add at least one applicant to the accepted list first.",
                ephemeral=True,
            )
            return
        claim_view = ClaimMissionSetupView(view)
        await interaction.response.send_message(
            embed=claim_view.build_embed(),
            view=claim_view,
            ephemeral=True,
        )


class MissionReviewView(nextcord.ui.View):
    PAGE_SIZE = 10

    def __init__(
        self,
        cog: "MissionApplications",
        applicant_entries: list[dict],
        target_thread: nextcord.Thread,
        *,
        accepted_applicants: Optional[list[str]] = None,
        current_page: int = 0,
        pending_report_time: str = "",
    ):
        super().__init__(timeout=None)
        self.cog = cog
        self.applicant_entries = applicant_entries
        self.target_thread = target_thread
        self.message: Optional[nextcord.Message] = None
        valid_names = {entry["name"] for entry in applicant_entries}
        self.accepted_applicants: list[str] = [
            name for name in (accepted_applicants or [])
            if name in valid_names
        ]
        self.current_page = max(0, min(current_page, self.total_pages - 1))
        self.pending_report_time: str = pending_report_time or ""
        self.rebuild_components()

    def get_default_report_time_text(self) -> str:
        submission = get_submission_by_board_thread(self.target_thread.id)
        input_tz = coerce_input_timezone(str(submission.get("input_timezone", "America/New_York")) if submission else "America/New_York")
        if self.pending_report_time:
            return display_timestamp_for_form(self.pending_report_time, input_tz) or self.pending_report_time
        mission_start = str(submission.get("mission_start", "")).strip() if submission else ""
        if mission_start:
            return display_timestamp_for_form(mission_start, input_tz) or mission_start
        return format_default_datetime_text(datetime.now(input_tz))

    def persist_state(self):
        save_review_state(
            self.target_thread.id,
            review_message_id=self.message.id if self.message else None,
            accepted_applicants=self.accepted_applicants,
            current_page=self.current_page,
            pending_report_time=self.pending_report_time,
        )

    async def deactivate_message(self):
        if self.message is None:
            return
        try:
            embed = self.build_current_embed()
            footer_text = embed.footer.text or ""
            archive_text = "Review controls archived. Run /mission action:`Review Mission applicants` again to reopen them."
            embed.set_footer(
                text=f"{footer_text} // {archive_text}" if footer_text else archive_text
            )
            await self.message.edit(embed=embed, view=None)
        except Exception:
            pass

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not isinstance(interaction.user, nextcord.Member) or not self.cog.has_mission_review_access(interaction.user):
            await interaction.response.send_message(
                "Only Supervisors and Directors can use these review controls.",
                ephemeral=True,
            )
            return False
        return True

    @property
    def total_pages(self) -> int:
        return max(1, (len(self.applicant_entries) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)

    def get_page_slice(self) -> list[dict]:
        start = self.current_page * self.PAGE_SIZE
        end = start + self.PAGE_SIZE
        return self.applicant_entries[start:end]

    def build_add_options(self) -> list[nextcord.SelectOption]:
        page_entries = self.get_page_slice()
        options = []
        for entry in page_entries:
            name = entry["name"]
            if name in self.accepted_applicants:
                continue
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    description=f"{entry['mission_count']} missions // Last: {entry['last_mission']}"[:100],
                )
            )
        return options[:25]

    def build_remove_options(self) -> list[nextcord.SelectOption]:
        options = []
        accepted_set = set(self.accepted_applicants)
        for entry in self.applicant_entries:
            name = entry["name"]
            if name not in accepted_set:
                continue
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    description=f"{entry['mission_count']} missions // Last: {entry['last_mission']}"[:100],
                )
            )
        return options[:25]

    def build_current_embed(self) -> nextcord.Embed:
        page_entries = self.get_page_slice()
        page_lines = [entry["display"] for entry in page_entries]
        if not page_lines:
            page_lines = ["No mission applications found on this page."]

        accepted_lines = [f"• {name}" for name in self.accepted_applicants] if self.accepted_applicants else ["—"]

        embed = nextcord.Embed(
            title="Mission Applicants",
            description=(
                "\n".join(page_lines)
                + "\n\n**Accepted Applicants**\n"
                + "\n".join(accepted_lines)
            ),
            color=EMBED_COLOR,
        )
        embed.set_footer(text=f"Page {self.current_page + 1} of {self.total_pages}")
        return embed

    def rebuild_components(self):
        self.clear_items()
        self.add_item(AcceptApplicantSelect(self))
        self.add_item(RemoveApplicantSelect(self))
        self.add_item(self.PreviousButton(disabled=self.current_page <= 0))
        self.add_item(self.NextButton(disabled=self.current_page >= self.total_pages - 1))
        self.add_item(AcceptApplicationsButton())
        self.add_item(ClaimMissionButton())
        self.add_item(RefreshApplicantsButton())
        self.add_item(self.CloseButton())

    async def send_acceptance_announcement(self, interaction: nextcord.Interaction):
        accepted_set = {name.lower() for name in self.accepted_applicants}
        mentions: list[str] = []
        deployed_lines: list[str] = []
        for entry in self.applicant_entries:
            if entry["name"].lower() not in accepted_set:
                continue
            owner_id = str(entry.get("owner_id", "")).strip()
            mention = f"<@{owner_id}>" if owner_id.isdigit() else "Unknown"
            if owner_id.isdigit():
                mentions.append(mention)
            character_name = str(entry.get("name", "")).strip() or "Unknown Character"
            character_thread_url = str(entry.get("character_thread_url", "")).strip()
            if character_thread_url:
                deployed_lines.append(f"* {mention} ([{character_name}]({character_thread_url}))")
            else:
                deployed_lines.append(f"* {mention} ({character_name})")

        seen = set()
        deduped_mentions = []
        for mention in mentions:
            if mention in seen:
                continue
            seen.add(mention)
            deduped_mentions.append(mention)

        report_time = self.pending_report_time or "the assigned time"
        embed = nextcord.Embed(
            title="MISSION ROSTER VERIFIED",
            description=(
                "By order of the Federal Bureau of Control, mission roster verification is complete.\n\n"
                "Accepted assets have been cleared for deployment. Report to the assigned location at "
                f"{report_time}.\n\n"
                "**AGENTS DEPLOYED**\n"
                + ("\n".join(deployed_lines) if deployed_lines else "—")
            ),
            color=EMBED_COLOR,
        )
        embed.set_thumbnail(url=MISSION_ROSTER_ICON_URL)
        embed.set_footer(text="Federal Bureau of Control // Mission Review & Deployment")
        content = " ".join(deduped_mentions) if deduped_mentions else None
        await interaction.response.defer(ephemeral=True)
        await self.target_thread.send(content=content, embed=embed)
        self.persist_state()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass

    class PreviousButton(nextcord.ui.Button):
        def __init__(self, *, disabled: bool = False):
            super().__init__(label="Previous", style=nextcord.ButtonStyle.primary, disabled=disabled, custom_id="missionreview:previous")

        async def callback(self, interaction: nextcord.Interaction):
            view: "MissionReviewView" = self.view
            if view.current_page > 0:
                view.current_page -= 1
            view.rebuild_components()
            view.persist_state()
            await interaction.response.edit_message(
                embed=view.build_current_embed(),
                view=view,
            )

    class NextButton(nextcord.ui.Button):
        def __init__(self, *, disabled: bool = False):
            super().__init__(label="Next", style=nextcord.ButtonStyle.primary, disabled=disabled, custom_id="missionreview:next")

        async def callback(self, interaction: nextcord.Interaction):
            view: "MissionReviewView" = self.view
            if view.current_page < view.total_pages - 1:
                view.current_page += 1
            view.rebuild_components()
            view.persist_state()
            await interaction.response.edit_message(
                embed=view.build_current_embed(),
                view=view,
            )

    class CloseButton(nextcord.ui.Button):
        def __init__(self):
            super().__init__(label="Close", style=nextcord.ButtonStyle.danger, custom_id="missionreview:close")

        async def callback(self, interaction: nextcord.Interaction):
            view: "MissionReviewView" = self.view
            clear_review_message(view.target_thread.id)
            await interaction.message.delete()
            self.view.stop()


@dataclass
class MissionSubmissionDraft:
    owner_user_id: int
    mission_name: str = ""
    mission_description: str = ""
    requirements_text: str = ""
    application_deadline: str = ""
    mission_start: str = ""
    input_timezone: str = "America/New_York"
    application_deadline_input: str = ""
    mission_start_input: str = ""
    applicant_count: int = 0
    content_warning: str = ""
    communication: list[str] = field(default_factory=list)
    open_to_all: bool = True
    other_notes: str = ""
    staff_notes: str = ""
    staff_thread_id: int = 0
    staff_message_id: int = 0
    board_thread_id: int = 0
    board_message_id: int = 0
    embed_icon_url: str = ""
    embed_image_url: str = ""
    notify_role_ids: list[int] = field(default_factory=list)
    approval_requested: bool = False
    status: str = "DRAFT"


class MissionCoreModal(nextcord.ui.Modal):
    def __init__(self, cog: "MissionApplications", user_id: int, draft: Optional[MissionSubmissionDraft] = None):
        super().__init__("Mission Submission")
        self.cog = cog
        self.user_id = user_id
        existing = draft or MissionSubmissionDraft(owner_user_id=user_id)
        input_tz = coerce_input_timezone(existing.input_timezone)
        now = datetime.now(input_tz)
        default_dt = format_default_datetime_text(now)
        self.existing = existing
        self.mission_name = nextcord.ui.TextInput(label="Mission Name", required=True, default_value=existing.mission_name or None, max_length=120)
        self.mission_description = nextcord.ui.TextInput(label="Mission Description", style=nextcord.TextInputStyle.paragraph, required=False, default_value=existing.mission_description or None, max_length=1500)
        self.requirements = nextcord.ui.TextInput(label="Requirements", style=nextcord.TextInputStyle.paragraph, required=False, placeholder="If applicable", default_value=existing.requirements_text or None, max_length=1000)
        self.application_deadline = nextcord.ui.TextInput(
            label=f"Application Deadline ({get_timezone_label(existing.input_timezone)})",
            required=False,
            placeholder="Displayed to players. Format: YYYY-MM-DD 8PM / 8:30PM / 20:00",
            default_value=existing.application_deadline_input or display_timestamp_for_form(existing.application_deadline, input_tz) or default_dt,
            max_length=70,
        )
        self.mission_start = nextcord.ui.TextInput(
            label=f"Mission Start ({get_timezone_label(existing.input_timezone)})",
            required=False,
            placeholder="Displayed to players. Format: YYYY-MM-DD 8PM / 8:30PM / 20:00",
            default_value=existing.mission_start_input or display_timestamp_for_form(existing.mission_start, input_tz) or default_dt,
            max_length=70,
        )
        for item in (self.mission_name, self.mission_description, self.requirements, self.application_deadline, self.mission_start):
            self.add_item(item)

    async def callback(self, interaction: nextcord.Interaction):
        input_tz = coerce_input_timezone(self.existing.input_timezone)
        application_deadline_input = str(self.application_deadline.value).strip()
        mission_start_input = str(self.mission_start.value).strip()
        deadline = format_discord_timestamp_input_combined(application_deadline_input, input_tz) if application_deadline_input else ""
        mission_start = format_discord_timestamp_input_combined(mission_start_input, input_tz) if mission_start_input else ""
        if str(self.application_deadline.value).strip() and not deadline:
            await interaction.response.send_message(f"Please use `YYYY-MM-DD 8PM`, `YYYY-MM-DD 8 PM`, `YYYY-MM-DD 8:30PM`, or `YYYY-MM-DD 20:00` for Application Deadline ({get_timezone_label(self.existing.input_timezone)}).", ephemeral=True)
            return
        if str(self.mission_start.value).strip() and not mission_start:
            await interaction.response.send_message(f"Please use `YYYY-MM-DD 8PM`, `YYYY-MM-DD 8 PM`, `YYYY-MM-DD 8:30PM`, or `YYYY-MM-DD 20:00` for Mission Start ({get_timezone_label(self.existing.input_timezone)}).", ephemeral=True)
            return
        draft = MissionSubmissionDraft(
            owner_user_id=self.user_id,
            mission_name=str(self.mission_name.value).strip(),
            mission_description=normalize_multiline(self.mission_description.value),
            requirements_text=normalize_multiline(self.requirements.value),
            application_deadline=deadline,
            mission_start=mission_start,
            input_timezone=self.existing.input_timezone or "America/New_York",
            application_deadline_input=application_deadline_input,
            mission_start_input=mission_start_input,
            applicant_count=self.existing.applicant_count,
            content_warning=self.existing.content_warning,
            communication=list(self.existing.communication),
            open_to_all=self.existing.open_to_all,
            other_notes=self.existing.other_notes,
            staff_notes=self.existing.staff_notes,
            staff_thread_id=self.existing.staff_thread_id,
            staff_message_id=self.existing.staff_message_id,
            board_thread_id=self.existing.board_thread_id,
            board_message_id=self.existing.board_message_id,
            embed_icon_url=self.existing.embed_icon_url,
            embed_image_url=self.existing.embed_image_url,
            notify_role_ids=list(self.existing.notify_role_ids or []),
            approval_requested=self.existing.approval_requested,
            status=self.existing.status,
        )
        view = MissionSubmissionFinalizeView(self.cog, draft, interaction.user.id)
        await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)
        try:
            view.message = await interaction.original_message()
        except Exception:
            view.message = None


class MissionCommunicationSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(label="Play-By-Post [PBP]", value="PBP", default="PBP" in parent_view.draft.communication),
            nextcord.SelectOption(label="Voice Chat [VC]", value="VC", default="VC" in parent_view.draft.communication),
        ]
        super().__init__(placeholder="Communication", min_values=1, max_values=2, options=options)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.communication = list(self.values)
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionOpenSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(label="Open to all applicants", value="open", default=parent_view.draft.open_to_all),
            nextcord.SelectOption(label="Closed applications", value="closed", default=not parent_view.draft.open_to_all),
        ]
        super().__init__(placeholder="Is this mission open to all applicants?", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.open_to_all = self.values[0] == "open"
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionTimezoneSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(
                label=label,
                value=value,
                default=value == parent_view.draft.input_timezone,
            )
            for label, value in COMMON_TIMEZONE_CHOICES
        ]
        super().__init__(placeholder="Mission time zone", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.input_timezone = self.values[0]
        self.parent_view.reparse_time_fields()
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionFinalizeSubmitButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit Mission", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await view.submit(interaction)


class MissionFinalizeAbortButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Abort", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(embed=nextcord.Embed(description="Mission submission aborted.", color=EMBED_COLOR), view=None)


class MissionApplicantCountModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        super().__init__("Applicant Count")
        self.parent_view = parent_view
        self.applicant_count = nextcord.ui.TextInput(
            label="Applicant Count",
            required=False,
            default_value=str(parent_view.draft.applicant_count or 0),
            max_length=4,
        )
        self.add_item(self.applicant_count)

    async def callback(self, interaction: nextcord.Interaction):
        count_raw = str(self.applicant_count.value or "").strip() or "0"
        if not count_raw.isdigit():
            await interaction.response.send_message("Applicant Count must be a whole number.", ephemeral=True)
            return
        self.parent_view.draft.applicant_count = int(count_raw)
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionOtherNotesModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        super().__init__("OTHER NOTES")
        self.parent_view = parent_view
        self.other_notes = nextcord.ui.TextInput(
            label="OTHER NOTES",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            placeholder="Add additional player-visible details here",
            default_value=parent_view.draft.other_notes or None,
            max_length=1500,
        )
        self.add_item(self.other_notes)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.other_notes = normalize_multiline(self.other_notes.value)
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionContentWarningModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        super().__init__("CONTENT WARNING")
        self.parent_view = parent_view
        self.content_warning = nextcord.ui.TextInput(
            label="CONTENT WARNING",
            style=nextcord.TextInputStyle.short,
            required=False,
            placeholder="Optional player-facing content warning",
            default_value=parent_view.draft.content_warning or None,
            max_length=200,
        )
        self.add_item(self.content_warning)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.content_warning = normalize_singleline(self.content_warning.value)
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionStaffNotesModal(nextcord.ui.Modal):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView"):
        super().__init__("STAFF NOTES")
        self.parent_view = parent_view
        self.staff_notes = nextcord.ui.TextInput(
            label="STAFF NOTES",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            placeholder="Add additional notes here (not player visible)",
            default_value=parent_view.draft.staff_notes or None,
            max_length=1500,
        )
        self.add_item(self.staff_notes)

    async def callback(self, interaction: nextcord.Interaction):
        self.parent_view.draft.staff_notes = normalize_multiline(self.staff_notes.value)
        self.parent_view.refresh_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionApplicantCountButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Applicant Count", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await interaction.response.send_modal(MissionApplicantCountModal(view))


class MissionOtherNotesButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Other Notes", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await interaction.response.send_modal(MissionOtherNotesModal(view))


class MissionContentWarningButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Content Warning", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await interaction.response.send_modal(MissionContentWarningModal(view))


class MissionStaffNotesButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Staff Notes", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await interaction.response.send_modal(MissionStaffNotesModal(view))


class MissionImageChoiceView(nextcord.ui.View):
    def __init__(self, parent_view: "MissionSubmissionFinalizeView", image_url: str):
        super().__init__(timeout=300)
        self.parent_view = parent_view
        self.image_url = image_url

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return await self.parent_view.interaction_check(interaction)

    @nextcord.ui.button(label="Embed Icon", style=nextcord.ButtonStyle.primary)
    async def set_icon(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.parent_view.draft.embed_icon_url = self.image_url
        await self.parent_view.refresh_preview_message()
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Mission embed icon updated.", color=EMBED_COLOR),
            view=None,
        )

    @nextcord.ui.button(label="Image Banner", style=nextcord.ButtonStyle.primary)
    async def set_banner(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.parent_view.draft.embed_image_url = self.image_url
        await self.parent_view.refresh_preview_message()
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Mission embed banner updated.", color=EMBED_COLOR),
            view=None,
        )

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(description="Mission image update canceled.", color=EMBED_COLOR),
            view=None,
        )


class MissionImagesButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Images", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionSubmissionFinalizeView" = self.view
        await view.wait_for_image_input(interaction)


class MissionSubmissionFinalizeView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", draft: MissionSubmissionDraft, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.draft = draft
        self.owner_id = owner_id
        self.message: Optional[nextcord.Message] = None
        self.refresh_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id and not self.cog.user_is_director(interaction.user):
            await interaction.response.send_message("Only the original user or a Director can use this mission form.", ephemeral=True)
            return False
        return True

    def refresh_components(self):
        self.clear_items()
        self.add_item(MissionTimezoneSelect(self))
        self.add_item(MissionCommunicationSelect(self))
        self.add_item(MissionOpenSelect(self))
        self.add_item(MissionApplicantCountButton())
        self.add_item(MissionContentWarningButton())
        self.add_item(MissionOtherNotesButton())
        self.add_item(MissionStaffNotesButton())
        self.add_item(MissionImagesButton())
        self.add_item(MissionFinalizeSubmitButton())
        self.add_item(MissionFinalizeAbortButton())

    def build_embed(self) -> nextcord.Embed:
        communication = human_join([value for value in self.draft.communication]) or "None selected"
        status_line = "Open to all applicants" if self.draft.open_to_all else "Closed applications"
        description_lines = [
            "Choose from the options below. All options can be updated later on before requesting approval.",
            "",
            f"**Time Zone:** {get_timezone_label(self.draft.input_timezone)}",
            f"**Communication:** {communication}",
            f"**Availability:** {status_line}",
            f"**Applicant Count:** {self.draft.applicant_count}",
        ]
        if self.draft.content_warning:
            description_lines.append(f"`CONTENT WARNING: {self.draft.content_warning}`")
        embed = nextcord.Embed(
            title="GFB REQUISITION REQUEST",
            description="\n".join(description_lines),
            color=EMBED_COLOR,
        )
        embed.set_thumbnail(url=self.draft.embed_icon_url or MISSION_ROSTER_ICON_URL)
        if self.draft.embed_image_url:
            embed.set_image(url=self.draft.embed_image_url)
        if self.draft.other_notes:
            embed.add_field(name="OTHER NOTES", value=format_blockquote(self.draft.other_notes), inline=False)
        if self.draft.staff_notes:
            embed.add_field(name="STAFF NOTES", value=format_blockquote(self.draft.staff_notes), inline=False)
        return embed

    def reparse_time_fields(self):
        input_tz = coerce_input_timezone(self.draft.input_timezone)
        deadline_input = str(self.draft.application_deadline_input or "").strip()
        mission_start_input = str(self.draft.mission_start_input or "").strip()
        self.draft.application_deadline = format_discord_timestamp_input_combined(deadline_input, input_tz) if deadline_input else ""
        self.draft.mission_start = format_discord_timestamp_input_combined(mission_start_input, input_tz) if mission_start_input else ""

    async def refresh_preview_message(self):
        if self.message is None:
            return
        try:
            await self.message.edit(embed=self.build_embed(), view=self)
        except Exception:
            pass

    async def wait_for_image_input(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(
            "Upload one image or post an image URL (ending in `.png`, `.jpeg`, etc) in this channel within 5 minutes. Send `clear images` to remove all custom images.",
            ephemeral=True,
        )

        def check(message: nextcord.Message):
            content = (message.content or "").strip()
            has_direct_image_url = bool(
                re.search(r"https?://\S+\.(?:png|jpe?g|gif|webp)(?:\?\S*)?$", content, re.IGNORECASE)
            )
            return (
                message.author.id == self.owner_id
                and interaction.channel is not None
                and message.channel.id == interaction.channel.id
                and (len(message.attachments) > 0 or has_direct_image_url or content.lower() == "clear images")
            )

        try:
            message = await self.cog.bot.wait_for("message", timeout=300, check=check)
        except Exception:
            await interaction.followup.send(
                embed=nextcord.Embed(
                    title="Image input timed out",
                    description="No image or image URL was received in time.",
                    color=EMBED_COLOR,
                ),
                ephemeral=True,
            )
            return

        image_url = ""
        try:
            if (message.content or "").strip().lower() == "clear images":
                self.draft.embed_icon_url = ""
                self.draft.embed_image_url = ""
                try:
                    await message.delete()
                except Exception:
                    pass
                await self.refresh_preview_message()
                await interaction.followup.send(
                    embed=nextcord.Embed(
                        description="Custom mission images cleared. The embed icon has been reset to the default and the banner image removed.",
                        color=EMBED_COLOR,
                    ),
                    ephemeral=True,
                )
                return

            if len(message.attachments) > 1:
                await interaction.followup.send("Only one image can be used at a time.", ephemeral=True)
                return

            if message.attachments:
                attachment = message.attachments[0]
                if attachment.content_type not in SUPPORTED_FILE_TYPES:
                    await interaction.followup.send("Unsupported file type.", ephemeral=True)
                    return
                image_path = os.path.join(tempfile.gettempdir(), f"mission_{attachment.filename}")
                saved_path = image_path
                await attachment.save(image_path)
                try:
                    if attachment.content_type == "image/webp":
                        saved_path = convert_webp_to_png(saved_path)
                    uploaded_url = upload_to_imgur(saved_path)
                    if not uploaded_url:
                        await interaction.followup.send("Failed to upload the image.", ephemeral=True)
                        return
                    image_url = uploaded_url
                finally:
                    for path in {saved_path, image_path}:
                        try:
                            if path and os.path.exists(path):
                                os.remove(path)
                        except Exception:
                            pass
            else:
                url_match = re.search(
                    r"https?://\S+\.(?:png|jpe?g|gif|webp)(?:\?\S*)?$",
                    (message.content or "").strip(),
                    re.IGNORECASE,
                )
                if not url_match:
                    await interaction.followup.send("That message did not contain a valid direct image URL.", ephemeral=True)
                    return
                image_url = url_match.group(0)

            try:
                await message.delete()
            except Exception:
                pass

            await interaction.followup.send(
                embed=nextcord.Embed(
                    description="Use this image as the mission embed icon or the banner image?",
                    color=EMBED_COLOR,
                ),
                view=MissionImageChoiceView(self, image_url),
                ephemeral=True,
            )
        finally:
            pass

    async def submit(self, interaction: nextcord.Interaction):
        if not self.draft.communication:
            await interaction.response.send_message(
                "Select at least one Communication option before submitting this mission.",
                ephemeral=True,
            )
            return
        if coerce_int(self.draft.applicant_count, 0) <= 0:
            await interaction.response.send_message(
                "Set `Applicant Count` to at least 1 before submitting this mission.",
                ephemeral=True,
            )
            return
        thread, message = await self.cog.create_or_update_submission(interaction, self.draft)
        if thread is None or message is None:
            return
        self.draft.staff_thread_id = thread.id
        self.draft.staff_message_id = message.id
        refreshed = get_submission_by_staff_thread(thread.id)
        if refreshed and interaction.guild is not None:
            await self.cog.refresh_submission_message(interaction.guild, refreshed)
        await interaction.response.edit_message(
            embed=nextcord.Embed(description=f"Mission submission filed in {thread.mention}.", color=EMBED_COLOR),
            view=None,
        )


class NotifyRoleSelect(nextcord.ui.RoleSelect):
    def __init__(self, parent_view: "MissionNotifyRolesView"):
        self.parent_view = parent_view
        super().__init__(placeholder="Add roles to notify", min_values=0, max_values=8)

    async def callback(self, interaction: nextcord.Interaction):
        selected = set(self.parent_view.selected_ids)
        for item in self.values:
            selected.add(item.id)
        self.parent_view.selected_ids = list(selected)
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(interaction.guild), view=self.parent_view)


class NotifyActiveAgentUserSelect(nextcord.ui.UserSelect):
    def __init__(self, parent_view: "MissionNotifyRolesView"):
        self.parent_view = parent_view
        super().__init__(
            placeholder="Add Active Agents users to notify",
            min_values=1,
            max_values=25,
        )

    async def callback(self, interaction: nextcord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("This selector must be used in a server.", ephemeral=True)
            return
        active_agents_role = interaction.guild.get_role(ACTIVE_AGENTS_ROLE_ID)
        active_agent_ids = {member.id for member in active_agents_role.members} if active_agents_role else set()
        invalid = [member.mention for member in self.values if member.id not in active_agent_ids]
        if invalid:
            await interaction.response.send_message(
                f"Only Active Agents can be added here. Invalid selections: {', '.join(invalid)}",
                ephemeral=True,
            )
            return
        selected = set(self.parent_view.selected_ids)
        for value in self.values:
            selected.add(int(value.id))
        self.parent_view.selected_ids = list(selected)
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(interaction.guild), view=self.parent_view)


class NotifyTargetRemoveSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionNotifyRolesView"):
        self.parent_view = parent_view
        options = []
        guild = parent_view.guild
        for target_id in parent_view.selected_ids[:25]:
            mentionable = parent_view.resolve_mentionable(guild, target_id)
            if mentionable is None:
                continue
            label = getattr(mentionable, "name", str(target_id))
            prefix = "Role" if isinstance(mentionable, nextcord.Role) else "User"
            options.append(nextcord.SelectOption(label=f"{prefix}: {label}"[:100], value=str(target_id)))
        super().__init__(
            placeholder="Remove selected roles or users",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No removable entries", value="__none__")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        value = self.values[0]
        if value == "__none__":
            await interaction.response.send_message("There are no entries to remove.", ephemeral=True)
            return
        target_id = int(value)
        self.parent_view.selected_ids = [item for item in self.parent_view.selected_ids if item != target_id]
        self.parent_view.rebuild_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(interaction.guild), view=self.parent_view)


class MissionNotifyRolesView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", submission: dict, owner_id: int, guild: nextcord.Guild):
        super().__init__(timeout=300)
        self.cog = cog
        self.submission = submission
        self.owner_id = owner_id
        self.guild = guild
        initial_ids = list(dict.fromkeys(submission.get("notify_role_ids", []) or []))
        if initial_ids == [ACTIVE_AGENTS_ROLE_ID]:
            initial_ids = []
        if not initial_ids:
            communication = {str(item).upper() for item in submission.get("communication", [])}
            if "VC" in communication:
                initial_ids.append(MISSION_NOTIFY_VC_ROLE_ID)
            if "PBP" in communication:
                initial_ids.append(MISSION_NOTIFY_PBP_ROLE_ID)
        self.selected_ids = initial_ids
        self.rebuild_components()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id and not self.cog.user_is_director(interaction.user):
            await interaction.response.send_message("Only the original user or a Director can use this mission form.", ephemeral=True)
            return False
        return True

    def build_embed(self, guild: Optional[nextcord.Guild]) -> nextcord.Embed:
        guild = guild or self.guild
        mentions = [f"• {mention}" for mention in build_notify_mentions(guild, self.selected_ids)]
        embed = nextcord.Embed(
            title="Mission Board Notifications",
            description=(
                "Select any roles or users you want notified when this mission is posted to the Mission Board.\n\n"
                "**Selected Notifications**\n"
                + ("\n".join(mentions) if mentions else "—")
            ),
            color=EMBED_COLOR,
        )
        return embed

    def resolve_mentionable(self, guild: Optional[nextcord.Guild], target_id: int):
        return resolve_notify_target(guild or self.guild, target_id)

    def rebuild_components(self):
        self.clear_items()
        self.add_item(NotifyRoleSelect(self))
        self.add_item(NotifyActiveAgentUserSelect(self))
        self.add_item(NotifyTargetRemoveSelect(self))
        self.add_item(MissionNotifyConfirmButton())
        self.add_item(MissionNotifyCancelButton())


class MissionNotifyConfirmButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Confirm", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: MissionNotifyRolesView = self.view
        await view.cog.post_submission_to_board(interaction, view.submission, view.selected_ids)


class MissionNotifyCancelButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.edit_message(embed=nextcord.Embed(description="Mission board posting canceled.", color=EMBED_COLOR), view=None)


class WithdrawSubmissionConfirmView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", submission: dict, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.submission = submission
        self.owner_id = owner_id

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id and not self.cog.user_is_director(interaction.user):
            await interaction.response.send_message("Only the original user or a Director can use this mission form.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Confirm Withdrawal", style=nextcord.ButtonStyle.danger)
    async def confirm(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.cog.withdraw_submission(interaction, self.submission)

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.secondary)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(embed=nextcord.Embed(description="Mission withdrawal canceled.", color=EMBED_COLOR), view=None)


class MissionSubmissionControlView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", staff_thread_id: int):
        super().__init__(timeout=None)
        self.cog = cog
        self.staff_thread_id = staff_thread_id
        controls = {item.custom_id: item for item in list(self.children) if getattr(item, "custom_id", None)}
        request_button = controls.get("missionsubmission:request")
        edit_button = controls.get("missionsubmission:edit")
        withdraw_button = controls.get("missionsubmission:withdraw")
        if request_button is not None:
            request_button.style = nextcord.ButtonStyle.success
        if edit_button is not None:
            edit_button.style = nextcord.ButtonStyle.primary
        self.clear_items()
        if edit_button is not None:
            self.add_item(edit_button)
        if request_button is not None:
            self.add_item(request_button)
        submission = self._load_submission()
        if submission and submission.get("status") == "WITHDRAWN":
            if request_button is not None:
                request_button.label = "Reopen Application"
            withdraw_button = None
        elif submission and submission.get("approval_requested"):
            if request_button is not None:
                request_button.label = "Post to Mission Board"
        if withdraw_button is not None:
            self.add_item(withdraw_button)

    def _load_submission(self, interaction: Optional[nextcord.Interaction] = None) -> Optional[dict]:
        submission = get_submission_by_staff_thread(self.staff_thread_id) if self.staff_thread_id else None
        if submission is not None:
            return submission
        if interaction is not None and isinstance(interaction.channel, nextcord.Thread):
            return get_submission_by_staff_thread(interaction.channel.id)
        return None

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        submission = self._load_submission(interaction)
        if submission is None:
            await interaction.response.send_message("This mission submission no longer exists.", ephemeral=True)
            return False
        if interaction.user.id != int(submission.get("owner_user_id", 0)) and not self.cog.user_is_director(interaction.user):
            await interaction.response.send_message("Only the original user or a Director can use these controls.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Request Approval", style=nextcord.ButtonStyle.success, custom_id="missionsubmission:request")
    async def request_or_post(self, button: nextcord.ui.Button, interaction: nextcord.Interaction):
        submission = self._load_submission(interaction)
        if submission is None:
            await interaction.response.send_message("This mission submission no longer exists.", ephemeral=True)
            return
        if submission.get("status") == "WITHDRAWN":
            await self.cog.reopen_submission(interaction, submission)
            return
        if not submission.get("approval_requested"):
            await self.cog.request_submission_approval(interaction, submission)
            button.label = "Post to Mission Board"
            return
        await self.cog.open_notify_roles_prompt(interaction, submission)

    @nextcord.ui.button(label="Edit Mission Details", style=nextcord.ButtonStyle.primary, custom_id="missionsubmission:edit")
    async def edit_contents(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        submission = self._load_submission(interaction)
        if submission is None:
            await interaction.response.send_message("This mission submission no longer exists.", ephemeral=True)
            return
        draft = self.cog.draft_from_submission(submission)
        await interaction.response.send_modal(MissionCoreModal(self.cog, interaction.user.id, draft))

    @nextcord.ui.button(label="Withdraw Submission", style=nextcord.ButtonStyle.danger, custom_id="missionsubmission:withdraw")
    async def withdraw(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        submission = self._load_submission(interaction)
        if submission is None:
            await interaction.response.send_message("This mission submission no longer exists.", ephemeral=True)
            return
        embed = nextcord.Embed(description="Are you sure you want to withdraw this submission?", color=EMBED_COLOR)
        await interaction.response.send_message(embed=embed, view=WithdrawSubmissionConfirmView(self.cog, submission, interaction.user.id), ephemeral=True)


class MissionBoardControlView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", board_thread_id: int):
        super().__init__(timeout=None)
        self.cog = cog
        self.board_thread_id = board_thread_id

    def _load_submission(self, interaction: Optional[nextcord.Interaction] = None) -> Optional[dict]:
        submission = get_submission_by_board_thread(self.board_thread_id) if self.board_thread_id else None
        if submission is not None:
            return submission
        if interaction is not None and isinstance(interaction.channel, nextcord.Thread):
            return get_submission_by_board_thread(interaction.channel.id)
        return None

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        return True

    @nextcord.ui.button(label="Submit Application", style=nextcord.ButtonStyle.success, custom_id="missionboard:apply")
    async def submit_application(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("This command must be used in a server.", ephemeral=True)
            return
        view = MissionBoardApplyView(self.cog, interaction.user.id, interaction.guild.id)
        await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)

    @nextcord.ui.button(label="Edit Mission Details", style=nextcord.ButtonStyle.primary, custom_id="missionboard:edit")
    async def edit_contents(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        submission = self._load_submission(interaction)
        if submission is None:
            await interaction.response.send_message("This mission submission no longer exists.", ephemeral=True)
            return
        if interaction.user.id != int(submission.get("owner_user_id", 0)) and not self.cog.user_is_director(interaction.user):
            await interaction.response.send_message("Only the original user or a Director can use this control.", ephemeral=True)
            return
        draft = self.cog.draft_from_submission(submission)
        await interaction.response.send_modal(MissionCoreModal(self.cog, interaction.user.id, draft))


class MissionBoardApplyCharacterSelect(nextcord.ui.StringSelect):
    def __init__(self, parent_view: "MissionBoardApplyView"):
        self.parent_view = parent_view
        options = [
            nextcord.SelectOption(label=str(record.get("Name", "")).strip()[:100], value=str(record.get("Name", "")).strip())
            for record in parent_view.characters[:25]
            if str(record.get("Name", "")).strip()
        ]
        super().__init__(
            placeholder="Choose a character to apply with",
            min_values=1,
            max_values=1,
            options=options or [nextcord.SelectOption(label="No characters available", value="__none__")],
            disabled=not options,
        )

    async def callback(self, interaction: nextcord.Interaction):
        if self.values[0] == "__none__":
            await interaction.response.send_message("You do not have any characters available to apply with.", ephemeral=True)
            return
        self.parent_view.selected_name = self.values[0]
        self.parent_view.submit_button.disabled = False
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class MissionBoardApplySubmitButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "MissionBoardApplyView" = self.view
        if not view.selected_name:
            await interaction.response.send_message("Select a character first.", ephemeral=True)
            return
        char_data = view.get_selected_character()
        if not char_data:
            await interaction.response.send_message("That character could not be found.", ephemeral=True)
            return
        await view.cog.handle_application_submission_response(
            interaction,
            char_data,
            close_original_message=True,
        )


class MissionBoardApplyCancelButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class MissionBoardApplyView(nextcord.ui.View):
    def __init__(self, cog: "MissionApplications", owner_id: int, guild_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = owner_id
        self.guild_id = guild_id
        self.selected_name: str = ""
        self.characters = self.cog.get_owned_character_records(str(owner_id))
        self.select = MissionBoardApplyCharacterSelect(self)
        self.submit_button = MissionBoardApplySubmitButton()
        self.cancel_button = MissionBoardApplyCancelButton()
        self.add_item(self.select)
        self.add_item(self.submit_button)
        self.add_item(self.cancel_button)
        self.submit_button.disabled = True

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This application form is not for you.", ephemeral=True)
            return False
        return True

    def get_selected_character(self) -> Optional[dict]:
        target = self.selected_name.strip().lower()
        for record in self.characters:
            if str(record.get("Name", "")).strip().lower() == target:
                return dict(record)
        return None

    def build_embed(self) -> nextcord.Embed:
        selected = self.get_selected_character()
        if selected:
            embed = self.cog.build_application_embed(selected)
            embed.title = "MISSION APPLICATION // PREVIEW"
            embed.set_footer(text="FBC Records & Review // Confirm submission or cancel")
            return embed
        embed = nextcord.Embed(
            title="MISSION APPLICATION // INTAKE",
            description=(
                "Select one of your registered assets below to preview and submit a mission application."
            ),
            color=EMBED_COLOR,
        )
        embed.set_thumbnail(url=fbc_logo)
        embed.set_footer(text="FBC Records & Review // Mission Application Intake")
        return embed

class MissionApplications(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_review_db()
        init_submission_db()
        self._registered_review_views = False
        self._registered_submission_views = False
        self._registered_application_views = False
        self._application_submit_inflight: set[tuple[int, str]] = set()

    async def cog_load(self):
        if not self._registered_review_views:
            await self._register_review_views()
            self._registered_review_views = True
        if not self._registered_submission_views:
            await self._register_submission_views()
            self._registered_submission_views = True
        if not self._registered_application_views:
            await self._register_application_views()
            self._registered_application_views = True

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._registered_review_views:
            await self._register_review_views()
            self._registered_review_views = True
        if not self._registered_submission_views:
            await self._register_submission_views()
            self._registered_submission_views = True
        if not self._registered_application_views:
            await self._register_application_views()
            self._registered_application_views = True

    async def _register_review_views(self):
        for state in list_review_states():
            thread_id = int(state.get("thread_id", 0) or 0)
            message_id = int(state.get("review_message_id", 0) or 0)
            if not thread_id or not message_id:
                continue
            thread = self.bot.get_channel(thread_id)
            if thread is None:
                try:
                    thread = await self.bot.fetch_channel(thread_id)
                except Exception:
                    continue
            if not isinstance(thread, nextcord.Thread):
                continue
            try:
                applicant_entries = await self.scan_mission_applications(thread)
            except Exception:
                continue
            if not applicant_entries:
                continue
            view = MissionReviewView(
                self,
                applicant_entries,
                thread,
                accepted_applicants=state.get("accepted_applicants"),
                current_page=state.get("current_page", 0),
                pending_report_time=state.get("pending_report_time", ""),
            )
            self.bot.add_view(view, message_id=message_id)

    async def _register_submission_views(self):
        for submission in list_submissions():
            staff_thread_id = int(submission.get("staff_thread_id", 0) or 0)
            if not staff_thread_id:
                continue
            staff_message_id = int(submission.get("staff_message_id", 0) or 0)
            if not staff_message_id:
                thread = self.bot.get_channel(staff_thread_id)
                if thread is None:
                    try:
                        thread = await self.bot.fetch_channel(staff_thread_id)
                    except Exception:
                        thread = None
                if isinstance(thread, nextcord.Thread):
                    starter_message = await self.get_thread_starter_message(thread)
                    if starter_message is not None:
                        staff_message_id = starter_message.id
                        self.persist_submission_dict(submission, staff_message_id=staff_message_id)
            if not staff_message_id:
                continue
            self.bot.add_view(MissionSubmissionControlView(self, staff_thread_id), message_id=staff_message_id)
            board_thread_id = int(submission.get("board_thread_id", 0) or 0)
            board_message_id = int(submission.get("board_message_id", 0) or 0)
            if board_thread_id and board_message_id:
                self.bot.add_view(MissionBoardControlView(self, board_thread_id), message_id=board_message_id)

    async def _register_application_views(self):
        forum = self.bot.get_channel(MISSION_BOARD_CHANNEL_ID)
        if forum is None:
            try:
                forum = await self.bot.fetch_channel(MISSION_BOARD_CHANNEL_ID)
            except Exception:
                forum = None
        if not isinstance(forum, nextcord.ForumChannel):
            return

        threads: list[nextcord.Thread] = []
        seen_thread_ids: set[int] = set()
        for thread in list(getattr(forum, "threads", []) or []):
            if isinstance(thread, nextcord.Thread):
                thread_id = int(getattr(thread, "id", 0) or 0)
                if thread_id and thread_id not in seen_thread_ids:
                    seen_thread_ids.add(thread_id)
                    threads.append(thread)
        try:
            async for thread in forum.archived_threads(limit=200):
                if not isinstance(thread, nextcord.Thread):
                    continue
                thread_id = int(getattr(thread, "id", 0) or 0)
                if thread_id and thread_id not in seen_thread_ids:
                    seen_thread_ids.add(thread_id)
                    threads.append(thread)
        except Exception:
            pass

        for thread in threads:
            if not isinstance(thread, nextcord.Thread):
                continue
            try:
                async for message in thread.history(limit=None):
                    if not message.interaction or message.interaction.name not in {"mission-application", "apply"}:
                        continue
                    owner_id = extract_registered_owner_id_from_embed(message) or int(getattr(message.interaction.user, "id", 0) or 0)
                    if not owner_id:
                        continue
                    character_name = ""
                    for embed in message.embeds:
                        if not embed.description:
                            continue
                        character_name = self.extract_asset_name_from_embed(embed)
                        if character_name:
                            break
                    if character_name:
                        char_data = self.get_character_for_owner(str(owner_id), character_name) or get_character_record(character_name)
                        if char_data:
                            view = MissionApplicationCharacterView(char_data, thread.guild.id, owner_id)
                            view.message = message
                            try:
                                await message.edit(view=view)
                            except Exception:
                                pass
                            self.bot.add_view(view, message_id=message.id)
                            continue
                    view = MissionApplicationWithdrawOnlyView(owner_id)
                    try:
                        await message.edit(view=view)
                    except Exception:
                        pass
                    self.bot.add_view(view, message_id=message.id)
            except Exception:
                continue

    async def resolve_member(self, interaction: nextcord.Interaction) -> Optional[nextcord.Member]:
        if isinstance(interaction.user, nextcord.Member):
            return interaction.user
        guild = interaction.guild
        if guild is None:
            return None
        member = guild.get_member(interaction.user.id)
        if member is not None:
            return member
        try:
            return await guild.fetch_member(interaction.user.id)
        except Exception:
            return None

    def has_base_access(self, member: nextcord.Member) -> bool:
        return any(role.id in BASE_COMMAND_ROLE_IDS for role in member.roles)

    def is_mission_board_channel(self, interaction: nextcord.Interaction) -> bool:
        if isinstance(interaction.channel, nextcord.Thread):
            return interaction.channel.parent_id == MISSION_BOARD_CHANNEL_ID
        return bool(interaction.channel and interaction.channel.id == MISSION_BOARD_CHANNEL_ID)

    def has_mission_review_access(self, member: nextcord.Member) -> bool:
        return any(role.id in MISSION_REVIEW_ROLE_IDS for role in member.roles)

    def user_is_director(self, user: nextcord.abc.User | nextcord.Member) -> bool:
        return isinstance(user, nextcord.Member) and any(role.id == DIRECTOR_ROLE_ID for role in user.roles)

    async def send_ephemeral_notice(self, interaction: Interaction, message: str):
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    def persist_submission_dict(self, submission: dict, **overrides):
        payload = dict(submission)
        payload.update(overrides)
        save_submission(
            staff_thread_id=int(payload.get("staff_thread_id", 0)),
            owner_user_id=int(payload.get("owner_user_id", 0)),
            staff_message_id=int(payload.get("staff_message_id", 0)),
            board_thread_id=int(payload.get("board_thread_id", 0)),
            board_message_id=int(payload.get("board_message_id", 0)),
            mission_name=str(payload.get("mission_name", "")),
            mission_description=str(payload.get("mission_description", "")),
            requirements_text=str(payload.get("requirements_text", "")),
            application_deadline=str(payload.get("application_deadline", "")),
            mission_start=str(payload.get("mission_start", "")),
            input_timezone=str(payload.get("input_timezone", "America/New_York")),
            application_deadline_input=str(payload.get("application_deadline_input", "")),
            mission_start_input=str(payload.get("mission_start_input", "")),
            applicant_count=coerce_int(payload.get("applicant_count", 0), 0),
            content_warning=str(payload.get("content_warning", "")),
            communication=list(payload.get("communication", [])),
            open_to_all=bool(payload.get("open_to_all", True)),
            other_notes=str(payload.get("other_notes", "")),
            staff_notes=str(payload.get("staff_notes", "")),
            embed_icon_url=str(payload.get("embed_icon_url", "")),
            embed_image_url=str(payload.get("embed_image_url", "")),
            notify_role_ids=[int(role_id) for role_id in payload.get("notify_role_ids", []) or []],
            approval_requested=bool(payload.get("approval_requested", False)),
            status=str(payload.get("status", "DRAFT")),
        )

    async def get_thread_starter_message(self, thread: nextcord.Thread) -> Optional[nextcord.Message]:
        starter = getattr(thread, "message", None)
        if starter is not None:
            return starter
        try:
            async for message in thread.history(limit=1, oldest_first=True):
                return message
        except Exception:
            return None
        return None

    async def get_submission_staff_thread(self, guild: nextcord.Guild, submission: dict) -> Optional[nextcord.Thread]:
        thread_id = int(submission.get("staff_thread_id", 0) or 0)
        if not thread_id:
            return None
        thread = guild.get_thread(thread_id)
        if thread is None:
            try:
                fetched = await guild.fetch_channel(thread_id)
                thread = fetched if isinstance(fetched, nextcord.Thread) else None
            except Exception:
                thread = None
        return thread

    async def refresh_submission_message(self, guild: nextcord.Guild, submission: dict):
        thread = await self.get_submission_staff_thread(guild, submission)
        if thread is None:
            return
        message_id = int(submission.get("staff_message_id", 0) or 0)
        if not message_id:
            starter = await self.get_thread_starter_message(thread)
            if starter is None:
                return
            message_id = starter.id
            submission = dict(submission)
            submission["staff_message_id"] = message_id
            self.persist_submission_dict(submission)
        try:
            message = await thread.fetch_message(message_id)
        except Exception:
            return
        owner_id = int(submission.get("owner_user_id", 0) or 0)
        await message.edit(
            content=f"<@{owner_id}>" if owner_id else None,
            embed=build_submission_embed(submission, f"<@{owner_id}>" if owner_id else "Unknown", include_staff_notes=True, guild=guild),
            view=MissionSubmissionControlView(self, int(submission.get("staff_thread_id", 0))),
        )
        board_thread_id = int(submission.get("board_thread_id", 0) or 0)
        board_message_id = int(submission.get("board_message_id", 0) or 0)
        if board_thread_id:
            board_thread = guild.get_thread(board_thread_id)
            if board_thread is None:
                try:
                    fetched = await guild.fetch_channel(board_thread_id)
                    board_thread = fetched if isinstance(fetched, nextcord.Thread) else None
                except Exception:
                    board_thread = None
            if board_thread is not None:
                board_message = None
                try:
                    if board_message_id:
                        board_message = await board_thread.fetch_message(board_message_id)
                except Exception:
                    board_message = None
                if board_message is None:
                    try:
                        board_message = await self.get_thread_starter_message(board_thread)
                    except Exception:
                        board_message = None
                    if board_message is not None and int(submission.get("board_message_id", 0) or 0) != int(board_message.id):
                        submission = dict(submission)
                        submission["board_message_id"] = board_message.id
                        self.persist_submission_dict(submission)
                if board_message is not None:
                    try:
                        await board_message.edit(
                            embed=build_submission_embed(
                                submission,
                                f"<@{owner_id}>" if owner_id else "Unknown",
                                include_staff_notes=False,
                                guild=guild,
                            ),
                            view=MissionBoardControlView(self, board_thread_id),
                        )
                    except Exception:
                        pass

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        member = await self.resolve_member(interaction)
        if member is None or not self.has_base_access(member):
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
        return True

    def get_user_character_names(self, user_id: str, current: str = "") -> list[str]:
        names: list[str] = []
        current = (current or "").strip().lower()
        for record in list_owned_characters(user_id):
            character_name = str(record.get("Name", "")).strip()
            if not character_name:
                continue
            if current and current not in character_name.lower():
                continue
            names.append(character_name)

        seen = set()
        deduped = []
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            deduped.append(name)

        return deduped[:25]

    def get_character_for_owner(self, user_id: str, character_name: str) -> Optional[dict]:
        target_name = (character_name or "").strip().lower()
        for record in list_owned_characters(user_id):
            name = str(record.get("Name", "")).strip()
            if name.lower() == target_name:
                return record
        return None

    def parse_thread_id(self, thread_value: str) -> Optional[int]:
        if re.match(r"^<#\d+>$", thread_value):
            return int(thread_value[2:-1])

        if re.match(r"^\d+$", thread_value):
            return int(thread_value)

        match = re.match(r"^https://discord\.com/channels/\d+/(\d+)$", thread_value)
        if match:
            return int(match.group(1))

        return None

    def extract_asset_name_from_embed(self, embed: nextcord.Embed) -> str:
        description = embed.description or ""
        match = re.search(r"\*\*ASSET NAME:\*\*\s*(.+)", description)
        if match:
            return match.group(1).strip()
        return ""

    def is_mission_application_embed(self, embed: nextcord.Embed) -> bool:
        title = str(embed.title or "").strip().upper()
        description = str(embed.description or "")
        return (
            title == "MISSION APPLICATION // ASSET RECORD"
            and "**ASSET NAME:**" in description
            and "**REGISTERED TO:**" in description
        )

    def build_character_thread_url(self, guild_id: int, thread_value: str) -> Optional[str]:
        thread_value = str(thread_value or "").strip()
        if not thread_value:
            return None

        mention_match = re.match(r"^<#(\d+)>$", thread_value)
        if mention_match:
            return f"https://discord.com/channels/{guild_id}/{mention_match.group(1)}"

        digits_match = re.match(r"^(\d+)$", thread_value)
        if digits_match:
            return f"https://discord.com/channels/{guild_id}/{digits_match.group(1)}"

        link_match = re.match(r"^https://discord\.com/channels/\d+/(\d+)$", thread_value)
        if link_match:
            return f"https://discord.com/channels/{guild_id}/{link_match.group(1)}"

        return thread_value if thread_value.startswith("http") else None

    def draft_from_submission(self, submission: dict) -> MissionSubmissionDraft:
        return MissionSubmissionDraft(
            owner_user_id=int(submission.get("owner_user_id", 0) or 0),
            mission_name=str(submission.get("mission_name", "")),
            mission_description=str(submission.get("mission_description", "")),
            requirements_text=str(submission.get("requirements_text", "")),
            application_deadline=str(submission.get("application_deadline", "")),
            mission_start=str(submission.get("mission_start", "")),
            input_timezone=str(submission.get("input_timezone", "America/New_York") or "America/New_York"),
            application_deadline_input=str(submission.get("application_deadline_input", "")),
            mission_start_input=str(submission.get("mission_start_input", "")),
            applicant_count=coerce_int(submission.get("applicant_count", 0), 0),
            content_warning=str(submission.get("content_warning", "")),
            communication=list(submission.get("communication", []) or []),
            open_to_all=bool(submission.get("open_to_all", True)),
            other_notes=str(submission.get("other_notes", "")),
            staff_notes=str(submission.get("staff_notes", "")),
            embed_icon_url=str(submission.get("embed_icon_url", "")),
            embed_image_url=str(submission.get("embed_image_url", "")),
            staff_thread_id=int(submission.get("staff_thread_id", 0) or 0),
            staff_message_id=int(submission.get("staff_message_id", 0) or 0),
            board_thread_id=int(submission.get("board_thread_id", 0) or 0),
            board_message_id=int(submission.get("board_message_id", 0) or 0),
            notify_role_ids=[int(role_id) for role_id in submission.get("notify_role_ids", []) or []],
            approval_requested=bool(submission.get("approval_requested", False)),
            status=str(submission.get("status", "DRAFT")),
        )

    def resolve_submission_for_context(self, interaction: Interaction, raw_thread: str = "") -> Optional[dict]:
        if raw_thread:
            thread_id = self.parse_thread_id(raw_thread)
            if not thread_id:
                return None
            return get_submission_by_staff_thread(thread_id) or get_submission_by_board_thread(thread_id)
        if isinstance(interaction.channel, nextcord.Thread):
            return get_submission_by_staff_thread(interaction.channel.id) or get_submission_by_board_thread(interaction.channel.id)
        return None

    async def create_or_update_submission(self, interaction: Interaction, draft: MissionSubmissionDraft) -> tuple[Optional[nextcord.Thread], Optional[nextcord.Message]]:
        if interaction.guild is None:
            await self.send_ephemeral_notice(interaction, "This command must be used in a server.")
            return None, None
        forum = interaction.guild.get_channel(MISSION_SUBMISSIONS_CHANNEL_ID)
        if forum is None:
            try:
                forum = await interaction.guild.fetch_channel(MISSION_SUBMISSIONS_CHANNEL_ID)
            except Exception:
                forum = None
        if not isinstance(forum, nextcord.ForumChannel):
            await self.send_ephemeral_notice(interaction, "The mission submissions forum could not be found.")
            return None, None
        submission_active_tag = get_forum_tag(forum, MISSION_SUBMISSION_ACTIVE_TAG_ID)
        submission_secondary_tag = get_forum_tag(forum, MISSION_SUBMISSION_SECONDARY_TAG_ID)
        submission_tags = [tag for tag in (submission_active_tag, submission_secondary_tag) if tag is not None]
        prefixed_name = f"[MISSION] {draft.mission_name[:100]}".strip()

        submission_payload = {
            "mission_name": draft.mission_name,
            "mission_description": draft.mission_description,
            "requirements_text": draft.requirements_text,
            "application_deadline": draft.application_deadline,
            "mission_start": draft.mission_start,
            "applicant_count": draft.applicant_count,
            "content_warning": draft.content_warning,
            "communication": list(draft.communication),
            "open_to_all": bool(draft.open_to_all),
            "other_notes": draft.other_notes,
            "staff_notes": draft.staff_notes,
            "embed_icon_url": draft.embed_icon_url,
            "embed_image_url": draft.embed_image_url,
        }
        embed = build_submission_embed(submission_payload, interaction.user.mention, include_staff_notes=True, guild=interaction.guild)

        if draft.staff_thread_id:
            thread = interaction.guild.get_thread(draft.staff_thread_id)
            if thread is None:
                try:
                    fetched = await interaction.guild.fetch_channel(draft.staff_thread_id)
                    thread = fetched if isinstance(fetched, nextcord.Thread) else None
                except Exception:
                    thread = None
            if thread is None:
                await self.send_ephemeral_notice(interaction, "The existing mission submission thread could not be found.")
                return None, None
            message = None
            if draft.staff_message_id:
                try:
                    message = await thread.fetch_message(draft.staff_message_id)
                except Exception:
                    message = None
            if message is None:
                message = await thread.send(
                    content=interaction.user.mention,
                    embed=embed,
                    view=MissionSubmissionControlView(self, thread.id),
                )
                draft.staff_message_id = message.id
            else:
                await message.edit(
                    content=interaction.user.mention,
                    embed=embed,
                    view=MissionSubmissionControlView(self, thread.id),
                )
            try:
                await thread.edit(name=prefixed_name)
            except Exception:
                pass
            draft.staff_thread_id = thread.id
        else:
            thread = await forum.create_thread(
                name=prefixed_name,
                content=interaction.user.mention,
                embed=embed,
                view=MissionSubmissionControlView(self, 0),
                applied_tags=submission_tags or None,
            )
            message = await self.get_thread_starter_message(thread)
            draft.staff_thread_id = thread.id
            draft.staff_message_id = message.id if message else 0
            if message is not None:
                await message.edit(view=MissionSubmissionControlView(self, thread.id))

        self.persist_submission_dict(
            {
                "staff_thread_id": draft.staff_thread_id,
                "owner_user_id": draft.owner_user_id,
                "staff_message_id": draft.staff_message_id,
                "board_thread_id": draft.board_thread_id,
                "board_message_id": draft.board_message_id,
                "mission_name": draft.mission_name,
                "mission_description": draft.mission_description,
                "requirements_text": draft.requirements_text,
                "application_deadline": draft.application_deadline,
                "mission_start": draft.mission_start,
                "input_timezone": draft.input_timezone,
                "application_deadline_input": draft.application_deadline_input,
                "mission_start_input": draft.mission_start_input,
                "applicant_count": draft.applicant_count,
                "content_warning": draft.content_warning,
                "communication": list(draft.communication),
                "open_to_all": draft.open_to_all,
                "other_notes": draft.other_notes,
                "staff_notes": draft.staff_notes,
                "embed_icon_url": draft.embed_icon_url,
                "embed_image_url": draft.embed_image_url,
                "notify_role_ids": list(draft.notify_role_ids or []),
                "approval_requested": draft.approval_requested,
                "status": draft.status,
            }
        )
        if draft.staff_message_id:
            self.bot.add_view(MissionSubmissionControlView(self, draft.staff_thread_id), message_id=draft.staff_message_id)
        if message is None and draft.staff_message_id:
            try:
                message = await thread.fetch_message(draft.staff_message_id)
            except Exception:
                message = None
        return thread, message

    async def open_review_for_thread(self, interaction: Interaction, target_thread: nextcord.Thread):
        applicant_entries = await self.scan_mission_applications(target_thread)

        if not applicant_entries:
            await self.send_ephemeral_notice(interaction, "No mission applications found in this thread.")
            return

        saved_state = load_review_state(target_thread.id) or {}
        previous_message_id = saved_state.get("review_message_id")
        if previous_message_id:
            try:
                previous_message = await target_thread.fetch_message(previous_message_id)
                archived_embed = previous_message.embeds[0] if previous_message.embeds else None
                if archived_embed is None:
                    archived_embed = nextcord.Embed(
                        title="Mission Applicants",
                        color=EMBED_COLOR,
                    )
                footer_text = archived_embed.footer.text or ""
                archive_text = "Review controls archived. Run /mission action:`Review Mission applicants` again to reopen them."
                archived_embed.set_footer(
                    text=f"{footer_text} // {archive_text}" if footer_text else archive_text
                )
                await previous_message.edit(embed=archived_embed, view=None)
            except Exception:
                pass

        view = MissionReviewView(
            self,
            applicant_entries,
            target_thread,
            accepted_applicants=saved_state.get("accepted_applicants"),
            current_page=saved_state.get("current_page", 0),
            pending_report_time=saved_state.get("pending_report_time", ""),
        )
        await interaction.followup.send(
            embed=view.build_current_embed(),
            view=view,
            ephemeral=True,
        )
        view.message = None
        view.persist_state()

    async def request_submission_approval(self, interaction: Interaction, submission: dict):
        thread = interaction.channel if isinstance(interaction.channel, nextcord.Thread) else None
        if thread is None:
            await self.send_ephemeral_notice(interaction, "This action must be used inside the submission thread.")
            return
        director_role = interaction.guild.get_role(DIRECTOR_ROLE_ID) if interaction.guild else None
        mention = director_role.mention if director_role else "Directors"
        embed = nextcord.Embed(
            description=f"{interaction.user.mention} is requesting approval for this mission.",
            color=EMBED_COLOR,
        )
        await thread.send(content=mention, embed=embed)
        save_submission(
            staff_thread_id=int(submission.get("staff_thread_id", 0)),
            owner_user_id=int(submission.get("owner_user_id", 0)),
            staff_message_id=int(submission.get("staff_message_id", 0)),
            board_thread_id=int(submission.get("board_thread_id", 0)),
            board_message_id=int(submission.get("board_message_id", 0)),
            mission_name=str(submission.get("mission_name", "")),
            mission_description=str(submission.get("mission_description", "")),
            requirements_text=str(submission.get("requirements_text", "")),
            application_deadline=str(submission.get("application_deadline", "")),
            mission_start=str(submission.get("mission_start", "")),
            input_timezone=str(submission.get("input_timezone", "America/New_York")),
            application_deadline_input=str(submission.get("application_deadline_input", "")),
            mission_start_input=str(submission.get("mission_start_input", "")),
            applicant_count=coerce_int(submission.get("applicant_count", 0), 0),
            content_warning=str(submission.get("content_warning", "")),
            communication=list(submission.get("communication", [])),
            open_to_all=bool(submission.get("open_to_all", True)),
            other_notes=str(submission.get("other_notes", "")),
            staff_notes=str(submission.get("staff_notes", "")),
            embed_icon_url=str(submission.get("embed_icon_url", "")),
            embed_image_url=str(submission.get("embed_image_url", "")),
            notify_role_ids=[int(role_id) for role_id in submission.get("notify_role_ids", []) or []],
            approval_requested=True,
            status=str(submission.get("status", "DRAFT")),
        )
        refreshed = get_submission_by_staff_thread(int(submission.get("staff_thread_id", 0)))
        if refreshed:
            await self.refresh_submission_message(interaction.guild, refreshed)
        await self.send_ephemeral_notice(interaction, "Approval request sent.")

    async def open_notify_roles_prompt(self, interaction: Interaction, submission: dict):
        if interaction.guild is None:
            await self.send_ephemeral_notice(interaction, "This command must be used in a server.")
            return
        view = MissionNotifyRolesView(self, submission, interaction.user.id, interaction.guild)
        await interaction.response.send_message(embed=view.build_embed(interaction.guild), view=view, ephemeral=True)

    async def post_submission_to_board(self, interaction: Interaction, submission: dict, selected_role_ids: list[int]):
        if interaction.guild is None:
            await self.send_ephemeral_notice(interaction, "This command must be used in a server.")
            return
        board_forum = interaction.guild.get_channel(MISSION_BOARD_CHANNEL_ID)
        if board_forum is None:
            try:
                board_forum = await interaction.guild.fetch_channel(MISSION_BOARD_CHANNEL_ID)
            except Exception:
                board_forum = None
        if not isinstance(board_forum, nextcord.ForumChannel):
            await self.send_ephemeral_notice(interaction, "The mission board forum could not be found.")
            return
        payload = dict(submission)
        payload["notify_role_ids"] = list(selected_role_ids)
        tags: list[nextcord.ForumTag] = []
        open_tag = get_forum_tag(board_forum, MISSION_TAG_OPEN_ID if bool(submission.get("open_to_all", True)) else MISSION_TAG_CLOSED_ID)
        if open_tag:
            tags.append(open_tag)
        for tag_id, code in ((MISSION_TAG_VC_ID, "VC"), (MISSION_TAG_PBP_ID, "PBP")):
            if code in {str(item).upper() for item in submission.get("communication", [])}:
                tag = get_forum_tag(board_forum, tag_id)
                if tag:
                    tags.append(tag)
        owner_user_id = int(submission.get("owner_user_id", 0) or 0)
        ping_mentions = build_board_ping_mentions(interaction.guild, owner_user_id, selected_role_ids)
        ping_content = " ".join(ping_mentions) if ping_mentions else None
        ping_allowed_mentions = nextcord.AllowedMentions(users=True, roles=True, everyone=False)
        board_embed = build_submission_embed(
            payload,
            f"<@{owner_user_id}>",
            include_staff_notes=False,
            guild=interaction.guild,
        )
        if int(submission.get("board_thread_id", 0) or 0):
            board_thread = interaction.guild.get_thread(int(submission.get("board_thread_id", 0)))
            if board_thread is None:
                try:
                    fetched = await interaction.guild.fetch_channel(int(submission.get("board_thread_id", 0)))
                    board_thread = fetched if isinstance(fetched, nextcord.Thread) else None
                except Exception:
                    board_thread = None
            if board_thread is not None:
                message = None
                board_message_id = int(submission.get("board_message_id", 0) or 0)
                if board_message_id:
                    try:
                        message = await board_thread.fetch_message(board_message_id)
                    except Exception:
                        message = None
                if message is None:
                    message = await board_thread.send(
                        content=ping_content,
                        embed=board_embed,
                        view=MissionBoardControlView(self, board_thread.id),
                        allowed_mentions=ping_allowed_mentions,
                    )
                    board_message_id = message.id
                else:
                    await message.edit(
                        content=ping_content,
                        embed=board_embed,
                        view=MissionBoardControlView(self, board_thread.id),
                        allowed_mentions=ping_allowed_mentions,
                    )
                if ping_content:
                    await message.edit(
                        content=None,
                        embed=board_embed,
                        view=MissionBoardControlView(self, board_thread.id),
                        allowed_mentions=nextcord.AllowedMentions.none(),
                    )
                await board_thread.edit(name=str(submission.get("mission_name", ""))[:100], applied_tags=tags)
                board_thread_id = board_thread.id
            else:
                created = await board_forum.create_thread(
                    name=str(submission.get("mission_name", ""))[:100],
                    content=ping_content,
                    embed=board_embed,
                    view=MissionBoardControlView(self, 0),
                    applied_tags=tags,
                    allowed_mentions=ping_allowed_mentions,
                )
                board_thread = created
                message = await self.get_thread_starter_message(created)
                if message is not None and ping_content:
                    await message.edit(
                        content=None,
                        embed=board_embed,
                        view=MissionBoardControlView(self, created.id),
                        allowed_mentions=nextcord.AllowedMentions.none(),
                    )
                board_thread_id = created.id
                board_message_id = message.id if message else 0
                if message is not None:
                    await message.edit(view=MissionBoardControlView(self, created.id))
        else:
            created = await board_forum.create_thread(
                name=str(submission.get("mission_name", ""))[:100],
                content=ping_content,
                embed=board_embed,
                view=MissionBoardControlView(self, 0),
                applied_tags=tags,
                allowed_mentions=ping_allowed_mentions,
            )
            board_thread = created
            message = await self.get_thread_starter_message(created)
            if message is not None and ping_content:
                await message.edit(
                    content=None,
                    embed=board_embed,
                    view=MissionBoardControlView(self, created.id),
                    allowed_mentions=nextcord.AllowedMentions.none(),
                )
            board_thread_id = created.id
            board_message_id = message.id if message else 0
            if message is not None:
                await message.edit(view=MissionBoardControlView(self, created.id))
        save_submission(
            staff_thread_id=int(submission.get("staff_thread_id", 0)),
            owner_user_id=int(submission.get("owner_user_id", 0)),
            staff_message_id=int(submission.get("staff_message_id", 0)),
            board_thread_id=board_thread_id,
            board_message_id=board_message_id,
            mission_name=str(submission.get("mission_name", "")),
            mission_description=str(submission.get("mission_description", "")),
            requirements_text=str(submission.get("requirements_text", "")),
            application_deadline=str(submission.get("application_deadline", "")),
            mission_start=str(submission.get("mission_start", "")),
            input_timezone=str(submission.get("input_timezone", "America/New_York")),
            application_deadline_input=str(submission.get("application_deadline_input", "")),
            mission_start_input=str(submission.get("mission_start_input", "")),
            applicant_count=coerce_int(submission.get("applicant_count", 0), 0),
            content_warning=str(submission.get("content_warning", "")),
            communication=list(submission.get("communication", [])),
            open_to_all=bool(submission.get("open_to_all", True)),
            other_notes=str(submission.get("other_notes", "")),
            staff_notes=str(submission.get("staff_notes", "")),
            embed_icon_url=str(submission.get("embed_icon_url", "")),
            embed_image_url=str(submission.get("embed_image_url", "")),
            notify_role_ids=list(selected_role_ids),
            approval_requested=True,
            status="POSTED",
        )
        if board_message_id:
            self.bot.add_view(MissionBoardControlView(self, board_thread_id), message_id=board_message_id)
        await interaction.response.edit_message(
            embed=nextcord.Embed(description=f"Mission posted to [the Mission Board]({board_thread.jump_url}).", color=EMBED_COLOR),
            view=None,
        )

    async def withdraw_submission(self, interaction: Interaction, submission: dict):
        if interaction.guild is None:
            await self.send_ephemeral_notice(interaction, "This command must be used in a server.")
            return
        await interaction.response.defer()
        thread = await self.get_submission_staff_thread(interaction.guild, submission)
        try:
            if thread is not None:
                await thread.send(embed=nextcord.Embed(description="Mission submission withdrawn.", color=EMBED_COLOR))
                withdrawn_tag = get_forum_tag(thread.parent, MISSION_TAG_WITHDRAWN_ID) if isinstance(thread.parent, nextcord.ForumChannel) else None
                kwargs = {"archived": True, "locked": True}
                if withdrawn_tag:
                    kwargs["applied_tags"] = [withdrawn_tag]
                await thread.edit(**kwargs)
            self.persist_submission_dict(submission, status="WITHDRAWN", approval_requested=False)
            refreshed = get_submission_by_staff_thread(int(submission.get("staff_thread_id", 0)))
            if refreshed:
                await self.refresh_submission_message(interaction.guild, refreshed)
            try:
                await interaction.delete_original_message()
            except Exception:
                pass
        except Exception as exc:
            await interaction.edit_original_message(
                embed=nextcord.Embed(description=f"Failed to withdraw submission: {exc}", color=EMBED_COLOR),
                view=None,
            )

    async def reopen_submission(self, interaction: Interaction, submission: dict):
        if interaction.guild is None:
            await self.send_ephemeral_notice(interaction, "This command must be used in a server.")
            return
        await interaction.response.defer()
        thread = await self.get_submission_staff_thread(interaction.guild, submission)
        try:
            if thread is not None:
                kwargs = {"archived": False, "locked": False}
                if isinstance(thread.parent, nextcord.ForumChannel):
                    remaining_tags = [tag for tag in thread.applied_tags if int(tag.id) != MISSION_TAG_WITHDRAWN_ID]
                    active_tag = get_forum_tag(thread.parent, MISSION_SUBMISSION_ACTIVE_TAG_ID)
                    if active_tag is not None and not any(int(tag.id) == int(active_tag.id) for tag in remaining_tags):
                        remaining_tags.append(active_tag)
                    secondary_tag = get_forum_tag(thread.parent, MISSION_SUBMISSION_SECONDARY_TAG_ID)
                    if secondary_tag is not None and not any(int(tag.id) == int(secondary_tag.id) for tag in remaining_tags):
                        remaining_tags.append(secondary_tag)
                    kwargs["applied_tags"] = remaining_tags
                await thread.edit(**kwargs)
                await thread.send(embed=nextcord.Embed(description="Mission application reopened.", color=EMBED_COLOR))
            self.persist_submission_dict(submission, status="DRAFT", approval_requested=False)
            refreshed = get_submission_by_staff_thread(int(submission.get("staff_thread_id", 0)))
            if refreshed:
                await self.refresh_submission_message(interaction.guild, refreshed)
        except Exception as exc:
            try:
                await interaction.followup.send(f"Failed to reopen mission submission: {exc}", ephemeral=True)
            except Exception:
                pass

    def build_application_embed(self, char_data: dict) -> nextcord.Embed:
        name = str(char_data.get("Name", "")).strip() or "Unnamed"
        owner_id = str(char_data.get("Owner", "")).strip()
        tier = str(char_data.get("Tier", "")).strip() or "N/A"
        mission_count = str(char_data.get("Mission Count", "")).strip() or "0"
        last_mission = str(char_data.get("Last Mission", "")).strip() or "N/A"
        image_url = str(char_data.get("Image", "")).strip()

        owner_text = f"<@{owner_id}>" if owner_id.isdigit() else "Unknown"

        embed = nextcord.Embed(
            title="MISSION APPLICATION // ASSET RECORD",
            description=(
                f"**ASSET NAME:** {name}\n"
                f"**REGISTERED TO:** {owner_text}\n"
                f"**TIER CLASSIFICATION:** {tier}\n"
                f"**MISSIONS FILED:** {mission_count}\n"
                f"**LAST DEPLOYMENT:** {last_mission}"
            ),
            color=EMBED_COLOR,
        )

        if image_url:
            embed.set_thumbnail(url=image_url)

        embed.set_footer(text="FBC Records & Review // Mission Application Intake")
        return embed

    def get_owned_character_records(self, user_id: str) -> list[dict]:
        records = list_owned_characters(user_id)
        records.sort(key=lambda record: str(record.get("Name", "")).strip().lower())
        return records

    async def submit_application_for_character(self, interaction: Interaction, char_data: dict) -> tuple[bool, Optional[str]]:
        if not isinstance(interaction.channel, nextcord.Thread):
            return False, "This command can only be used in a mission thread."
        if interaction.guild is None:
            return False, "This command must be used in a server."

        target_name = str(char_data.get("Name", "")).strip().lower()
        inflight_key = (int(interaction.channel.id), target_name)
        if inflight_key in self._application_submit_inflight:
            return False, f"An application for **{char_data.get('Name', 'that character')}** is already being processed."

        self._application_submit_inflight.add(inflight_key)
        try:
            existing_applicants = await self.scan_mission_applications(interaction.channel)
            if any(str(entry.get("name", "")).strip().lower() == target_name for entry in existing_applicants):
                return False, f"**{char_data.get('Name', 'That character')}** has already been applied to this mission."

            embed = self.build_application_embed(char_data)
            view = MissionApplicationCharacterView(char_data, interaction.guild.id, interaction.user.id)
            message = await interaction.channel.send(embed=embed, view=view)
            view.message = message
            try:
                self.bot.add_view(view, message_id=message.id)
            except Exception:
                pass
            return True, None
        finally:
            self._application_submit_inflight.discard(inflight_key)

    async def handle_application_submission_response(
        self,
        interaction: Interaction,
        char_data: dict,
        *,
        close_original_message: bool = False,
    ) -> bool:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)

        success, error = await self.submit_application_for_character(interaction, char_data)
        if not success:
            await interaction.followup.send(
                error or "I couldn't submit that application.",
                ephemeral=True,
            )
            return False

        character_name = str(char_data.get("Name", "That character")).strip() or "That character"
        await interaction.followup.send(
            f"Submitted **{character_name}** to this mission.",
            ephemeral=True,
        )

        if close_original_message:
            try:
                await interaction.delete_original_message()
            except Exception:
                pass
        return True

    async def scan_mission_applications(self, target_thread: nextcord.Thread) -> list[dict]:
        applicant_entries = []

        async for message in target_thread.history(limit=None):
            for embed in message.embeds:
                if not self.is_mission_application_embed(embed):
                    continue

                character_name = self.extract_asset_name_from_embed(embed)
                if not character_name:
                    continue

                owner_id = extract_registered_owner_id_from_embed(message)
                if not owner_id and message.interaction is not None:
                    owner_id = int(getattr(message.interaction.user, "id", 0) or 0)
                user_id = str(owner_id) if owner_id else ""
                char_data = self.get_character_for_owner(user_id, character_name) or get_character_record(character_name) or {}

                mission_count = str(char_data.get("Mission Count", "0"))
                last_mission = str(char_data.get("Last Mission", "N/A"))
                character_sheet_url = str(char_data.get("Character Sheet", "")).strip()
                character_thread_url = self.build_character_thread_url(
                    target_thread.guild.id,
                    str(char_data.get("Character Thread", "")).strip(),
                )

                display_name = f"[{character_name}]({character_sheet_url})" if character_sheet_url else character_name

                applicant_entries.append({
                    "name": character_name,
                    "owner_id": user_id,
                    "mission_count": mission_count,
                    "last_mission": last_mission,
                    "character_sheet_url": character_sheet_url,
                    "character_thread_url": character_thread_url,
                    "display": f"• **{display_name}** ({mission_count}) - Last Mission: {last_mission}",
                })

        deduped: dict[str, dict] = {}
        for entry in applicant_entries:
            deduped[entry["name"].lower()] = entry

        sorted_entries = sorted(deduped.values(), key=lambda x: x["name"].lower())
        return sorted_entries

    @nextcord.slash_command(name="apply", description="Apply one of your characters to a mission.")
    async def apply(
        self,
        interaction: Interaction,
        character: str = SlashOption(
            name="character",
            description="Select one of your characters to apply",
            required=True,
            autocomplete=True,
        ),
    ):
        if not self.is_mission_board_channel(interaction):
            await interaction.response.send_message(
                "This command can only be used in the Mission Board forum.",
                ephemeral=True,
            )
            return

        user_id = str(interaction.user.id)
        char_data = self.get_character_for_owner(user_id, character)

        if not char_data:
            await interaction.response.send_message(
                f"Character **{character}** was not found in Character List.",
                ephemeral=True,
            )
            return

        await self.handle_application_submission_response(interaction, char_data)

    @apply.on_autocomplete("character")
    async def autocomplete_characters(self, interaction: Interaction, current: str):
        member = await self.resolve_member(interaction)
        if member is None or not self.has_base_access(member):
            await interaction.response.send_autocomplete([])
            return

        user_id = str(interaction.user.id)
        characters = self.get_user_character_names(user_id, current)

        logging.info("Characters found for %s: %s", user_id, characters)
        await interaction.response.send_autocomplete(characters)

    @nextcord.slash_command(
        name="mission",
        description="Manage mission submission, review, and claim workflows.",
    )
    async def mission(
        self,
        interaction: Interaction,
        action: str = SlashOption(
            name="action",
            description="Choose a mission workflow",
            required=True,
            autocomplete=True,
        ),
    ):
        selected_action = (action or "").strip()
        if selected_action == "Create a new mission":
            if not isinstance(interaction.user, nextcord.Member) or not self.has_mission_review_access(interaction.user):
                await interaction.response.send_message("Only Supervisors and Directors can create mission submissions.", ephemeral=True)
                return
            await interaction.response.send_modal(MissionCoreModal(self, interaction.user.id))
            return

        if selected_action == "Edit an existing mission":
            if not isinstance(interaction.user, nextcord.Member) or not self.has_mission_review_access(interaction.user):
                await interaction.response.send_message("Only Supervisors and Directors can edit mission submissions.", ephemeral=True)
                return
            submission = self.resolve_submission_for_context(interaction)
            if submission is None:
                await interaction.response.send_message("Run this inside the staff submission thread or board mission thread.", ephemeral=True)
                return
            if interaction.user.id != int(submission.get("owner_user_id", 0)) and not self.user_is_director(interaction.user):
                await interaction.response.send_message("Only the original user or a Director can edit this mission submission.", ephemeral=True)
                return
            await interaction.response.send_modal(MissionCoreModal(self, interaction.user.id, self.draft_from_submission(submission)))
            return

        if selected_action == "Submit a Mission Claim":
            if not isinstance(interaction.user, nextcord.Member) or not self.has_mission_review_access(interaction.user):
                await interaction.response.send_message("Only Supervisors and Directors can submit mission claims.", ephemeral=True)
                return
            # Falls through to the review UI and lets the Claim Mission button handle final filing.
            await interaction.response.defer(ephemeral=True)
        elif selected_action == "Review Mission applicants":
            await interaction.response.defer(ephemeral=True)
        else:
            await interaction.response.send_message("Choose a valid mission action.", ephemeral=True)
            return

        if not self.is_mission_board_channel(interaction):
            await interaction.followup.send(
                "This command can only be used in the Mission Board forum.",
                ephemeral=True,
            )
            return

        if not isinstance(interaction.user, nextcord.Member) or not self.has_mission_review_access(interaction.user):
            await interaction.followup.send(
                "You do not have permission to use this command.",
                ephemeral=True,
            )
            return

        if not isinstance(interaction.channel, nextcord.Thread):
            await interaction.followup.send(
                "This command can only be used in a mission thread.",
                ephemeral=True,
            )
            return
        target_thread = interaction.channel

        await self.open_review_for_thread(interaction, target_thread)

    @mission.on_autocomplete("action")
    async def autocomplete_mission_actions(self, interaction: Interaction, current: str):
        needle = (current or "").strip().lower()
        options = [choice for choice in MISSION_ACTION_CHOICES if not needle or needle in choice.lower()]
        await interaction.response.send_autocomplete(options[:25])


def setup(bot: commands.Bot):
    bot.add_cog(MissionApplications(bot))
