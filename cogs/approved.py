import os
import time
from urllib.parse import quote

import nextcord
from nextcord import Interaction
from nextcord.ext import commands

from branding import fbc_logo
from character_storage import get_character_record, upsert_character_record
from cogs.character import extract_character_thread_id

PENDING_ROLE_ID = 1488146586738360379
ACTIVE_AGENTS_ROLE_ID = 1488146586755272734
SUPERVISOR_ROLE_ID = 1488146586755272736
DIRECTOR_ROLE_ID = 1488146586755272738
HUMAN_RESOURCES_ROLE_ID = 1491102812501839944
CHARACTER_DATABASE_CHANNEL_ID = 1488146588458287221
APPLICATION_TICKET_QUEUE_CHANNEL_ID = 1488214779691536504
FBC_UPDATES_CHANNEL_ID = 1489420379431899306
APPLICATION_REVIEW_BASE_URL = (
    os.getenv("ALTIMIT_APPLICATION_REVIEW_BASE_URL", "").strip()
    or os.getenv("ALTIMIT_SITE_BASE_URL", "").strip()
    or "https://dawn.blurple-waffle.space"
).rstrip("/")
EMBED_COLOR = 0xFF0000
PROMPT_TIMEOUT_SECONDS = 300


def build_new_hire_orientation_embed(active_agents_role: nextcord.Role) -> nextcord.Embed:
    public_embed = nextcord.Embed(
        title="FBC // NEW HIRE ORIENTATION",
        description=(
            f"Congratulations on your acceptance to the FBC! You have been granted the {active_agents_role.mention} status. "
            f"Please resubmit your paperwork to <#{CHARACTER_DATABASE_CHANNEL_ID}> and register in our system using "
            "`/character - Create a New Character`. Additionally, create a profile in Tupperbot if you do not plan to use our "
            "`/post` command."
        ),
        color=EMBED_COLOR,
    )
    public_embed.set_thumbnail(url=fbc_logo)
    public_embed.set_footer(text="PROPERTY OF THE FEDERAL BUREAU OF CONTROL // UNAUTHORIZED DISTRIBUTION PROHIBITED")
    return public_embed


def build_new_hire_alert_embed(target_mention: str) -> nextcord.Embed:
    alert_embed = nextcord.Embed(
        title="FBC // NEW HIRE ALERT",
        description=(
            f"The **FEDERAL BUREAU OF CONTROL** is pleased to announce that {target_mention} has completed orientation. "
            "They are now qualified to undertake field work assignments, pending completion of mandatory startup paperwork."
        ),
        color=EMBED_COLOR,
    )
    alert_embed.set_thumbnail(url=fbc_logo)
    return alert_embed


async def send_new_hire_alert(guild: nextcord.Guild, target_mention: str) -> bool:
    if guild is None:
        return False
    updates_channel = guild.get_channel(FBC_UPDATES_CHANNEL_ID)
    if updates_channel is None:
        try:
            fetched = await guild.fetch_channel(FBC_UPDATES_CHANNEL_ID)
            updates_channel = fetched
        except Exception:
            updates_channel = None
    if updates_channel is None:
        return False
    try:
        await updates_channel.send(embed=build_new_hire_alert_embed(target_mention))
    except Exception:
        return False
    return True


def build_application_review_url(character_name: str) -> str:
    target = str(character_name or "").strip()
    if not target:
        return f"{APPLICATION_REVIEW_BASE_URL}/admin?section=review-applications"
    return (
        f"{APPLICATION_REVIEW_BASE_URL}/admin?section=review-applications"
        f"&application={quote(target)}"
    )


def build_application_review_embed(applicant_mention: str, character_name: str, review_url: str) -> nextcord.Embed:
    embed = nextcord.Embed(
        title="FBC // CHARACTER APPLICATION",
        description=(
            "A new personnel application has been filed with Bureau Records and routed for restricted review. "
            "Authorized staff may open the linked dossier to inspect the submitted file."
        ),
        color=EMBED_COLOR,
    )
    embed.add_field(name="Filed By", value=str(applicant_mention or "Unknown"), inline=False)
    embed.add_field(name="Proposed Agent", value=str(character_name or "Unknown"), inline=False)
    embed.add_field(name="Review Dossier", value=f"[OPEN APPLICATION REVIEW]({review_url})", inline=False)
    embed.set_thumbnail(url=fbc_logo)
    embed.set_footer(text="PROPERTY OF THE FEDERAL BUREAU OF CONTROL // REVIEW ACCESS RESTRICTED")
    return embed


class ApprovedCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.pending_prompts: dict[tuple[int, int], dict] = {}

    def can_use_command(self, member: nextcord.Member) -> bool:
        allowed_ids = {SUPERVISOR_ROLE_ID, DIRECTOR_ROLE_ID}
        return any(role.id in allowed_ids for role in member.roles)

    def can_use_application_command(self, member: nextcord.Member) -> bool:
        allowed_ids = {HUMAN_RESOURCES_ROLE_ID, DIRECTOR_ROLE_ID}
        return any(role.id in allowed_ids for role in member.roles)

    async def _resolve_member(self, guild: nextcord.Guild, user_id: int) -> nextcord.Member | None:
        member = guild.get_member(int(user_id or 0))
        if member is not None:
            return member
        try:
            return await guild.fetch_member(int(user_id or 0))
        except Exception:
            return None

    async def _resolve_channel(self, channel_id: int):
        channel = self.bot.get_channel(int(channel_id or 0))
        if channel is not None:
            return channel
        try:
            return await self.bot.fetch_channel(int(channel_id or 0))
        except Exception:
            return None

    async def _cleanup_prompt(self, state: dict):
        interaction: nextcord.Interaction | None = state.get("interaction")
        if interaction is None:
            return
        try:
            await interaction.delete_original_message()
            return
        except Exception:
            pass
        try:
            await interaction.edit_original_message(content="", embed=None, view=None)
        except Exception:
            pass

    async def _approve_member(
        self,
        actor: nextcord.Member,
        target: nextcord.Member,
        channel: nextcord.abc.Messageable,
        *,
        require_pending: bool = True,
    ) -> bool:
        pending_role = actor.guild.get_role(PENDING_ROLE_ID)
        active_agents_role = actor.guild.get_role(ACTIVE_AGENTS_ROLE_ID)
        if active_agents_role is None:
            await channel.send("The Active Agents role could not be found.", delete_after=5)
            return False

        if require_pending and pending_role is not None and pending_role not in target.roles:
            return False

        try:
            if pending_role is not None and pending_role in target.roles:
                await target.remove_roles(pending_role, reason=f"Approved by {actor}")
            if active_agents_role not in target.roles:
                await target.add_roles(active_agents_role, reason=f"Approved by {actor}")
        except nextcord.Forbidden:
            await channel.send("I do not have permission to update that user's roles.", delete_after=5)
            return False
        except Exception:
            await channel.send("Something went wrong while updating roles.", delete_after=5)
            return False

        await channel.send(embed=build_new_hire_orientation_embed(active_agents_role))
        await send_new_hire_alert(actor.guild, target.mention)
        return True

    async def _promote_character_application(self, record: dict) -> tuple[dict | None, str, str]:
        source_record = dict(record or {})
        if not source_record:
            return None, "", "That character application record could not be found."
        altimit_cog = self.bot.get_cog("AltimitSiteCog")
        next_record = dict(source_record)
        if altimit_cog is not None and hasattr(altimit_cog, "_apply_character_create_defaults"):
            try:
                next_record = altimit_cog._apply_character_create_defaults(next_record, set_last_mission=True)
            except Exception:
                next_record = dict(source_record)
        next_record["Approved"] = "1"
        next_record["Application State"] = "approved"
        if altimit_cog is not None and hasattr(altimit_cog, "_character_directory_entry_url"):
            try:
                next_record["Character Sheet"] = altimit_cog._character_directory_entry_url(next_record)
            except Exception:
                pass
        if altimit_cog is not None and hasattr(altimit_cog, "_load_character_application_data") and hasattr(altimit_cog, "_materialize_application_site_profile"):
            try:
                application_data = altimit_cog._load_character_application_data(str(next_record.get("Name", "") or "").strip())
            except Exception:
                application_data = {}
            build_data = application_data.get("build") if isinstance(application_data, dict) and isinstance(application_data.get("build"), dict) else {}
            narrative_data = application_data.get("narrative") if isinstance(application_data, dict) and isinstance(application_data.get("narrative"), dict) else {}
            if build_data:
                try:
                    _site_payload, missing_sections, profile_saved = altimit_cog._materialize_application_site_profile(
                        next_record,
                        build_data,
                        narrative_data,
                    )
                except Exception as exc:
                    return None, "", str(exc).strip() or "Unable to materialize the approved character dossier."
                if missing_sections:
                    return None, "", "Approved dossier is missing: " + ", ".join(missing_sections[:6])
                if not profile_saved:
                    return None, "", "Unable to synchronize the approved character dossier."
        thread_value = str(next_record.get("Character Thread", "") or "").strip()
        thread_error = ""
        if altimit_cog is not None and hasattr(altimit_cog, "_ensure_character_database_thread"):
            try:
                ensured_value, ensured_error = await altimit_cog._ensure_character_database_thread(next_record)
                thread_value = str(ensured_value or thread_value).strip()
                thread_error = str(ensured_error or "").strip()
            except Exception as exc:
                thread_error = str(exc).strip() or "Unable to create the character database thread."
        if thread_error:
            return None, thread_value, thread_error
        if thread_value:
            next_record["Character Thread"] = thread_value
        if not upsert_character_record(next_record):
            return None, thread_value, "Unable to move that character application into production."
        return next_record, thread_value, ""

    async def _notify_character_database_thread(
        self,
        *,
        guild: nextcord.Guild,
        thread_value: str,
        owner_mention: str,
        character_name: str,
        review_url: str = "",
    ) -> bool:
        thread_id = extract_character_thread_id(thread_value)
        if not thread_id:
            return False
        thread = await self._resolve_channel(thread_id)
        if thread is None or not callable(getattr(thread, "send", None)):
            return False
        target_name = str(character_name or "").strip() or "Unknown"
        target_review_url = str(review_url or "").strip() or build_application_review_url(target_name)
        del guild
        del owner_mention
        message_lines = [(
            f"-# **Production Update:** `{target_name}` has been approved and transferred into Bureau Records. "
            f"[OPEN APPLICATION REVIEW]({target_review_url})"
        )]
        try:
            await thread.send("\n".join(line for line in message_lines if str(line).strip()))
        except Exception:
            return False
        return True

    @nextcord.slash_command(name="apply-v2", description="Approve a submitted character application and move it into production.")
    async def apply_v2(self, interaction: Interaction, character_name: str):
        actor = interaction.user if isinstance(interaction.user, nextcord.Member) else None
        if actor is None or not self.can_use_application_command(actor):
            await interaction.response.send_message(
                "Only Human Resources and Directors can use this command.",
                ephemeral=True,
            )
            return
        target_name = str(character_name or "").strip()
        if not target_name:
            await interaction.response.send_message("Character name is required.", ephemeral=True)
            return
        record = get_character_record(target_name)
        if not record:
            await interaction.response.send_message("That character application could not be found.", ephemeral=True)
            return
        if str(record.get("Application State", "")).strip().casefold() == "approved" and str(record.get("Approved", "")).strip() == "1":
            await interaction.response.send_message("That character is already in production.", ephemeral=True)
            return
        owner_id_text = str(record.get("Owner", "") or "").strip()
        try:
            owner_id = int(owner_id_text)
        except Exception:
            owner_id = 0
        if not owner_id:
            await interaction.response.send_message("That character application does not have a valid owner ID.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("This command can only be used in the server.", ephemeral=True)
            return
        target_member = await self._resolve_member(guild, owner_id)
        if target_member is None:
            await interaction.response.send_message("I couldn't find the applicant in this server.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        if interaction.channel is None:
            await interaction.followup.send("I couldn't resolve the current channel for the approval embed.", ephemeral=True)
            return
        approved = await self._approve_member(actor, target_member, interaction.channel, require_pending=False)
        if not approved:
            await interaction.followup.send("I couldn't complete the role approval step.", ephemeral=True)
            return
        promoted_record, thread_value, promote_error = await self._promote_character_application(record)
        if promoted_record is None:
            await interaction.followup.send(promote_error or "I couldn't move that character application into production.", ephemeral=True)
            return
        image_sync_error = ""
        altimit_cog = self.bot.get_cog("AltimitSiteCog")
        if thread_value and altimit_cog is not None and hasattr(altimit_cog, "_sync_character_database_thread_image_post"):
            try:
                _, image_sync_error = await altimit_cog._sync_character_database_thread_image_post(
                    promoted_record,
                    send_owner_ping=True,
                )
            except Exception as exc:
                image_sync_error = str(exc).strip() or "The asset image post could not be synced."
        thread_notice_sent = False
        if thread_value:
            thread_notice_sent = await self._notify_character_database_thread(
                guild=guild,
                thread_value=thread_value,
                owner_mention=target_member.mention,
                character_name=str(promoted_record.get("Name", "")).strip() or target_name,
                review_url=build_application_review_url(str(promoted_record.get("Name", "")).strip() or target_name),
            )
        summary = "Application approved, roles updated, and character moved into production."
        if image_sync_error:
            summary += f" The asset thread image post could not be synced: {image_sync_error}"
        if thread_value and not thread_notice_sent:
            summary += " The character database thread was created, but I couldn't post the production update there."
        elif not thread_value:
            summary += " No character database thread link was available afterward."
        await interaction.followup.send(summary, ephemeral=True)

    @nextcord.slash_command(name="approved", description="Approve new members, mission, etc.")
    async def approved(self, interaction: Interaction):
        if not isinstance(interaction.user, nextcord.Member) or not self.can_use_command(interaction.user):
            await interaction.response.send_message(
                "Only Supervisors and Directors can use this command.",
                ephemeral=True,
            )
            return

        state = {
            "interaction": interaction,
            "created_at": time.time(),
            "guild_id": interaction.guild.id if interaction.guild else 0,
        }
        self.pending_prompts[(interaction.user.id, interaction.channel_id)] = state

        embed = nextcord.Embed(
            title="FBC // APPROVAL MATRIX",
            description="Submit a user mention in this channel now, for example `@username`, to complete this approval.",
            color=EMBED_COLOR,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot or not message.guild:
            return

        key = (message.author.id, message.channel.id)
        state = self.pending_prompts.get(key)
        if state is None:
            return

        if time.time() - float(state.get("created_at", 0)) > PROMPT_TIMEOUT_SECONDS:
            self.pending_prompts.pop(key, None)
            await self._cleanup_prompt(state)
            return

        if not message.mentions:
            return

        actor = message.author if isinstance(message.author, nextcord.Member) else None
        if actor is None or not self.can_use_command(actor):
            self.pending_prompts.pop(key, None)
            await self._cleanup_prompt(state)
            return

        target = message.mentions[0]
        if not isinstance(target, nextcord.Member):
            try:
                fetched = await message.guild.fetch_member(target.id)
                target = fetched
            except Exception:
                target = None
        if target is None:
            try:
                await message.delete()
            except Exception:
                pass
            interaction = state.get("interaction")
            if interaction is not None:
                try:
                    await interaction.edit_original_message(
                        embed=nextcord.Embed(
                            description="The user / thread provided does not match any approval criteria.",
                            color=EMBED_COLOR,
                        ),
                        view=None,
                    )
                except Exception:
                    pass
            return

        if any(role.id == ACTIVE_AGENTS_ROLE_ID for role in target.roles):
            self.pending_prompts.pop(key, None)
            try:
                await message.delete()
            except Exception:
                pass
            interaction = state.get("interaction")
            if interaction is not None:
                try:
                    await interaction.edit_original_message(
                        embed=nextcord.Embed(
                            description="The user / thread provided does not match any approval criteria.",
                            color=EMBED_COLOR,
                        ),
                        view=None,
                    )
                except Exception:
                    pass
            return

        self.pending_prompts.pop(key, None)
        try:
            await message.delete()
        except Exception:
            pass
        approved = await self._approve_member(actor, target, message.channel)
        if approved:
            await self._cleanup_prompt(state)
        else:
            interaction = state.get("interaction")
            if interaction is not None:
                try:
                    await interaction.edit_original_message(
                        embed=nextcord.Embed(
                            description="The user / thread provided does not match any approval criteria.",
                            color=EMBED_COLOR,
                        ),
                        view=None,
                    )
                except Exception:
                    pass


def setup(bot: commands.Bot):
    bot.add_cog(ApprovedCog(bot))
