
import re
from datetime import datetime
from typing import Optional

import nextcord
from nextcord.ext import commands
from character_storage import get_character_record, list_character_names_sorted, list_character_records, upsert_character_record
from story_arc_storage import get_story_arc_record_by_name, list_story_arc_records

SUPERVISOR_ROLE_ID = 1488146586755272736
CLAIM_THREAD_CHANNEL_ID = 1488146588458287225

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

THREAD_LINK_RE = re.compile(r"discord\.com/channels/(\d+)/(\d+)(?:/(\d+))?", re.IGNORECASE)
THREAD_MENTION_RE = re.compile(r"^<#(\d+)>$")
DIGITS_RE = re.compile(r"^(\d+)$")

GREEN_CHECK_ICON = "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3b/Eo_circle_green_checkmark.svg/960px-Eo_circle_green_checkmark.svg.png"
MISSION_REPORT_ICON = "https://cdn-icons-png.flaticon.com/512/1317/1317755.png"
EMBED_COLOR = 0xFF0000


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


def build_thread_url(guild_id: int, thread_id: int) -> str:
    return f"https://discord.com/channels/{guild_id}/{thread_id}"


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


def user_is_supervisor(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(role.id == SUPERVISOR_ROLE_ID for role in member.roles)


def update_character_record(row_number: int, row_values: list[str]):
    data = {
        "Owner": str(row_values[0] if len(row_values) > 0 else ""),
        "Name": str(row_values[1] if len(row_values) > 1 else ""),
        "Codename": str(row_values[2] if len(row_values) > 2 else ""),
        "Age": str(row_values[3] if len(row_values) > 3 else ""),
        "Tier": str(row_values[4] if len(row_values) > 4 else ""),
        "Classification": str(row_values[5] if len(row_values) > 5 else ""),
        "Status": str(row_values[6] if len(row_values) > 6 else ""),
        "Image": str(row_values[7] if len(row_values) > 7 else ""),
        "Mission Count": str(row_values[8] if len(row_values) > 8 else ""),
        "Last Mission": str(row_values[9] if len(row_values) > 9 else ""),
        "Group": str(row_values[10] if len(row_values) > 10 else ""),
        "Character Sheet": str(row_values[11] if len(row_values) > 11 else ""),
        "Character Thread": str(row_values[12] if len(row_values) > 12 else ""),
        "Embed Color": str(row_values[13] if len(row_values) > 13 else ""),
        "Influence": str(row_values[14] if len(row_values) > 14 else "1"),
    }
    upsert_character_record(data)


def get_character_row_by_name(name: str) -> tuple[Optional[int], Optional[dict]]:
    record = get_character_record_by_name(name)
    return (1 if record else None), record


class MissionNotesModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "ClaimMissionCog",
        thread: nextcord.Thread,
        selected_records: list[dict],
        story_arc_name: str,
        mission_success: bool,
        session_count: int,
    ):
        super().__init__("Mission Report Details")
        self.cog = cog
        self.claim_thread = thread
        self.selected_records = selected_records
        self.story_arc_name = story_arc_name
        self.mission_success = mission_success
        self.session_count = session_count
        self.notes = nextcord.ui.TextInput(
            label="Additional Rewards or Notes",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            max_length=1500,
            placeholder="Optional notes for the mission report.",
        )
        self.add_item(self.notes)

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=False)
        await self.cog.process_mission_claim(
            interaction=interaction,
            claim_thread=self.claim_thread,
            selected_records=self.selected_records,
            story_arc_name=self.story_arc_name,
            mission_success=self.mission_success,
            session_count=self.session_count,
            notes=str(self.notes.value or "").strip(),
        )


class ClaimMissionCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._claim_inflight: set[int] = set()

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if user_is_supervisor(interaction.user):
            return True

        if not interaction.response.is_done():
            await interaction.response.send_message("Only Supervisors can use this command.", ephemeral=True)
        else:
            await interaction.followup.send("Only Supervisors can use this command.", ephemeral=True)
        return False

    def calculate_progress_gain(self, base_value: int, mission_success: bool, session_count: int) -> int:
        gain = max(0, int(base_value))
        if mission_success:
            gain += 1
        gain += min(max(int(session_count), 0), 3)
        return min(gain, 5)

    async def update_story_arc_progress(
        self,
        guild: nextcord.Guild,
        story_arc_name: str,
        claim_thread: nextcord.Thread,
        progress_gain: int,
    ) -> bool:
        if not story_arc_name or progress_gain <= 0:
            return False

        story_arc_cog = self.bot.get_cog("StoryArcCog")
        if not story_arc_cog or not hasattr(story_arc_cog, "add_mission_progress"):
            raise RuntimeError("StoryArcCog.add_mission_progress is not available.")

        updated = await story_arc_cog.add_mission_progress(
            story_arc_name,
            amount=progress_gain,
            source_name=claim_thread.name,
            source_url=build_thread_url(guild.id, claim_thread.id),
        )
        if not updated:
            raise RuntimeError(f"Failed to update story arc progress for {story_arc_name}.")
        return True

    async def process_mission_claim(
        self,
        interaction: nextcord.Interaction,
        claim_thread: nextcord.Thread,
        selected_records: list[dict],
        story_arc_name: str,
        mission_success: bool,
        session_count: int,
        notes: str,
    ):
        guild = interaction.guild
        if guild is None:
            await interaction.followup.send("This command must be used in a server.", ephemeral=True)
            return
        try:
            summary_embed, _summary_message = await self.execute_mission_claim(
                guild=guild,
                claim_thread=claim_thread,
                selected_records=selected_records,
                story_arc_name=story_arc_name,
                mission_success=mission_success,
                session_count=session_count,
                notes=notes,
                summary_channel=interaction.channel,
            )
        except RuntimeError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        await interaction.followup.send(embed=summary_embed)

    def build_mission_summary_embed(
        self,
        *,
        guild: nextcord.Guild,
        claim_thread: nextcord.Thread,
        selected_records: list[dict],
        story_arc_name: str,
        mission_success: bool,
        notes: str,
    ) -> nextcord.Embed:
        thread_url = build_thread_url(guild.id, claim_thread.id)
        thread_name = claim_thread.name
        character_summary = build_linked_participants_text(guild.id, selected_records)
        outcome_text = "Completed Successfully" if mission_success else "Failed"
        summary_embed = nextcord.Embed(
            title="MISSION REPORT",
            description=(
                f"## [{thread_name}]({thread_url})\n\n"
                f"**MISSION LOGS:** [Here]({thread_url})\n"
                f"**PERSONNEL INVOLVED:** {character_summary or '**UNKNOWN**'}\n"
                f"**OUTCOME:** {outcome_text}"
            ),
            color=EMBED_COLOR,
        )
        summary_embed.set_thumbnail(url=GREEN_CHECK_ICON)
        if story_arc_name:
            summary_embed.add_field(name="ASSOCIATED PLOT FILE", value=story_arc_name, inline=False)
        if notes:
            summary_embed.add_field(name="FILE NOTES", value=notes, inline=False)
        summary_embed.set_footer(text="Mission record entered and personnel files updated.")
        return summary_embed

    async def execute_mission_claim(
        self,
        *,
        guild: nextcord.Guild,
        claim_thread: nextcord.Thread,
        selected_records: list[dict],
        story_arc_name: str,
        mission_success: bool,
        session_count: int,
        notes: str,
        summary_channel=None,
    ) -> tuple[nextcord.Embed, Optional[nextcord.Message]]:
        inflight_key = int(claim_thread.id)
        if inflight_key in self._claim_inflight:
            raise RuntimeError("A mission claim for this thread is already being processed.")
        self._claim_inflight.add(inflight_key)
        try:
            thread_url = build_thread_url(guild.id, claim_thread.id)
            thread_name = claim_thread.name
            participant_summary = build_linked_participants_text(guild.id, selected_records)
            outcome_text = "Completed Successfully" if mission_success else "Failed"

            progress_gain = 0
            if story_arc_name:
                record = get_story_arc_record_by_name(story_arc_name)
                if record and str(record.get("Arc Status", "")).strip().upper() == "ACTIVE":
                    base_mission_value = int(str(record.get("Mission Value", "1") or "1").strip() or 1)
                    progress_gain = self.calculate_progress_gain(base_mission_value, mission_success, session_count)

            for record in selected_records:
                character_thread_value = str(record.get("Character Thread", "")).strip()
                character_thread = await resolve_thread_channel(guild, character_thread_value)
                if not character_thread:
                    continue

                player_embed = nextcord.Embed(
                    title="MISSION REPORT",
                    description=f"## [{thread_name}]({thread_url})",
                    color=EMBED_COLOR,
                )
                player_embed.set_thumbnail(url=MISSION_REPORT_ICON)
                player_embed.add_field(
                    name="Outcome",
                    value=outcome_text,
                    inline=False,
                )
                player_embed.add_field(
                    name="Participants",
                    value=participant_summary or "**UNKNOWN**",
                    inline=False,
                )
                player_embed.set_footer(text="Filed to personnel record.")
                await character_thread.send(embed=player_embed)

            for record in selected_records:
                row_number, live_record = get_character_row_by_name(str(record.get("Name", "")).strip())
                if not row_number or not live_record:
                    continue

                mission_count = int(str(live_record.get("Mission Count", "0") or 0).strip() or 0) + 1
                last_mission = datetime.now().date().isoformat()

                row_values = [
                    str(live_record.get("Owner", "")),
                    str(live_record.get("Name", "")),
                    str(live_record.get("Codename", "")),
                    str(live_record.get("Age", "")),
                    str(live_record.get("Tier", "")),
                    str(live_record.get("Classification", "")),
                    str(live_record.get("Status", "")),
                    str(live_record.get("Image", "")),
                    str(mission_count),
                    str(last_mission),
                    str(live_record.get("Group", "")),
                    str(live_record.get("Character Sheet", "")),
                    str(live_record.get("Character Thread", "")),
                    str(live_record.get("Embed Color", "")),
                ]
                update_character_record(row_number, row_values)

            if story_arc_name and progress_gain > 0:
                await self.update_story_arc_progress(
                    guild=guild,
                    story_arc_name=story_arc_name,
                    claim_thread=claim_thread,
                    progress_gain=progress_gain,
                )

            summary_embed = self.build_mission_summary_embed(
                guild=guild,
                claim_thread=claim_thread,
                selected_records=selected_records,
                story_arc_name=story_arc_name,
                mission_success=mission_success,
                notes=notes,
            )
            summary_message = None
            if summary_channel is not None:
                summary_message = await summary_channel.send(embed=summary_embed)
            return summary_embed, summary_message
        finally:
            self._claim_inflight.discard(inflight_key)

    @nextcord.slash_command(name="claim-mission", description="File a mission report and update personnel records.")
    async def claim_mission(
        self,
        interaction: nextcord.Interaction,
        thread: str = nextcord.SlashOption(name="thread", description="Mission thread link, mention, or ID", required=True),
        characters: str = nextcord.SlashOption(
            name="characters",
            description="Lookup character or insert comma-separated list",
            required=True,
            autocomplete=True,
        ),
        story_arc: str = nextcord.SlashOption(
            name="story-arc",
            description="Choose an active story arc or N/A",
            required=True,
            autocomplete=True,
        ),
        mission_success: str = nextcord.SlashOption(
            name="mission-success",
            description="Did the mission complete successfully?",
            required=True,
            choices={"Yes": "yes", "No": "no"},
        ),
        session_count: Optional[int] = nextcord.SlashOption(
            name="session-count",
            description="How many sessions were run? Adds up to +3 progress.",
            required=False,
        ),
        character_1: Optional[str] = nextcord.SlashOption(name="character-1", description="Additional character", required=False, autocomplete=True),
        character_2: Optional[str] = nextcord.SlashOption(name="character-2", description="Additional character", required=False, autocomplete=True),
        character_3: Optional[str] = nextcord.SlashOption(name="character-3", description="Additional character", required=False, autocomplete=True),
        character_4: Optional[str] = nextcord.SlashOption(name="character-4", description="Additional character", required=False, autocomplete=True),
        character_5: Optional[str] = nextcord.SlashOption(name="character-5", description="Additional character", required=False, autocomplete=True),
    ):
        if interaction.channel_id != CLAIM_THREAD_CHANNEL_ID:
            await interaction.response.send_message(
                f"This command can only be used in <#{CLAIM_THREAD_CHANNEL_ID}>.",
                ephemeral=True,
            )
            return

        if not interaction.guild:
            await interaction.response.send_message("This command must be used in a server.", ephemeral=True)
            return

        claim_thread = await resolve_thread_channel(interaction.guild, thread)
        if not claim_thread:
            await interaction.response.send_message("Invalid mission thread link or ID.", ephemeral=True)
            return

        raw_names: list[str] = []
        if characters:
            raw_names.extend([part.strip() for part in str(characters).split(",") if part.strip()])
        for extra in [character_1, character_2, character_3, character_4, character_5]:
            cleaned = (extra or "").strip()
            if cleaned:
                raw_names.append(cleaned)

        selected_names: list[str] = []
        seen: set[str] = set()
        for value in raw_names:
            lowered = value.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            selected_names.append(value)

        if not selected_names:
            await interaction.response.send_message("You must choose at least one character.", ephemeral=True)
            return

        selected_records: list[dict] = []
        for name_value in selected_names:
            record = get_character_record_by_name(name_value)
            if not record:
                await interaction.response.send_message(f"Invalid character name: {name_value}", ephemeral=True)
                return
            selected_records.append(record)

        story_arc_value = (story_arc or "").strip()
        normalized_story_arc_value = normalize_story_arc_choice(story_arc_value)
        if not normalized_story_arc_value:
            valid_story_arc = ""
        else:
            record = get_story_arc_record_by_name(normalized_story_arc_value)
            if not record or str(record.get("Arc Status", "")).strip().upper() != "ACTIVE":
                await interaction.response.send_message("Please choose a valid active story arc or `N/A`.", ephemeral=True)
                return
            valid_story_arc = str(record.get("Name", "")).strip()

        mission_success_bool = str(mission_success or "").strip().lower() == "yes"
        safe_session_count = max(0, int(session_count or 0))

        await interaction.response.send_modal(
            MissionNotesModal(
                cog=self,
                thread=claim_thread,
                selected_records=selected_records,
                story_arc_name=valid_story_arc,
                mission_success=mission_success_bool,
                session_count=safe_session_count,
            )
        )

    @claim_mission.on_autocomplete("characters")
    @claim_mission.on_autocomplete("character_1")
    @claim_mission.on_autocomplete("character_2")
    @claim_mission.on_autocomplete("character_3")
    @claim_mission.on_autocomplete("character_4")
    @claim_mission.on_autocomplete("character_5")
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

    @claim_mission.on_autocomplete("story_arc")
    async def autocomplete_story_arc(self, interaction: nextcord.Interaction, current: str):
        try:
            arcs = get_claimable_story_arc_choices()
        except Exception:
            arcs = ["No Story Arc"]

        needle = (current or "").strip().lower()
        if needle:
            arcs = [arc for arc in arcs if needle in arc.lower()]
        await interaction.response.send_autocomplete(arcs[:25])


def setup(bot):
    bot.add_cog(ClaimMissionCog(bot))
