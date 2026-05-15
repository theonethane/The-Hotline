import asyncio
import json
import os
from pathlib import Path

import nextcord
from nextcord.ext import commands

DIRECTOR_ROLE_ID = 1488146586755272738
RUNTIME_DIR = Path(r"C:\Control Bot\runtime")
RESTART_NOTICE_PATH = RUNTIME_DIR / "pending_restart_notice.json"


class RestartControl(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._restart_in_progress = False
        self._site_restart_in_progress = False
        self._startup_notice_sent = False

    @staticmethod
    def is_director(member: nextcord.Member) -> bool:
        return any(role.id == DIRECTOR_ROLE_ID for role in member.roles)

    async def restart_process(self):
        await asyncio.sleep(1.5)
        os._exit(1)

    async def restart_site(self) -> tuple[bool, str]:
        site_cog = self.bot.get_cog("AltimitSiteCog")
        if site_cog is None:
            return False, "Altimit site cog is not loaded."
        shutdown = getattr(site_cog, "_shutdown_site", None)
        startup = getattr(site_cog, "_start_site", None)
        if not callable(shutdown) or not callable(startup):
            return False, "Altimit site restart hooks are unavailable."
        try:
            await shutdown()
            await startup()
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        return True, "Altimit site restarted successfully."

    def write_pending_restart_notice(self, message: nextcord.Message):
        try:
            RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
            payload = {
                "channel_id": int(message.channel.id),
                "requester_id": int(message.author.id),
            }
            RESTART_NOTICE_PATH.write_text(json.dumps(payload), encoding="utf-8")
        except Exception:
            pass

    async def maybe_send_startup_notice(self):
        if self._startup_notice_sent or not RESTART_NOTICE_PATH.exists():
            return
        self._startup_notice_sent = True
        try:
            payload = json.loads(RESTART_NOTICE_PATH.read_text(encoding="utf-8"))
        except Exception:
            try:
                RESTART_NOTICE_PATH.unlink(missing_ok=True)
            except Exception:
                pass
            return

        channel_id = int(payload.get("channel_id", 0) or 0)
        requester_id = int(payload.get("requester_id", 0) or 0)
        if not channel_id:
            try:
                RESTART_NOTICE_PATH.unlink(missing_ok=True)
            except Exception:
                pass
            return

        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except Exception:
                channel = None

        try:
            if channel is not None:
                content = f"<@{requester_id}>" if requester_id else None
                await channel.send(
                    content=content,
                    embed=nextcord.Embed(
                        description="Bot restarted successfully and is back online.",
                        color=nextcord.Color.green(),
                    ),
                    allowed_mentions=nextcord.AllowedMentions(users=True, roles=False, everyone=False),
                )
        finally:
            try:
                RESTART_NOTICE_PATH.unlink(missing_ok=True)
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_ready(self):
        await self.maybe_send_startup_notice()

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot or message.guild is None:
            return

        command_text = (message.content or "").strip().lower()
        if command_text not in {"?restar", "?restart", "?restart-site"}:
            return

        member = message.author if isinstance(message.author, nextcord.Member) else None
        if member is None or not self.is_director(member):
            return

        if command_text == "?restart-site":
            if self._site_restart_in_progress:
                try:
                    await message.delete()
                except Exception:
                    pass
                return

            self._site_restart_in_progress = True
            try:
                await message.delete()
            except Exception:
                pass

            notice = None
            try:
                notice = await message.channel.send("Restarting site...")
                success, detail = await self.restart_site()
                await notice.edit(
                    content=None,
                    embed=nextcord.Embed(
                        description=detail,
                        color=nextcord.Color.green() if success else nextcord.Color.red(),
                    ),
                )
                await notice.delete(delay=8)
            except Exception:
                pass
            finally:
                self._site_restart_in_progress = False
            return

        if self._restart_in_progress:
            try:
                await message.delete()
            except Exception:
                pass
            return

        self._restart_in_progress = True
        self.write_pending_restart_notice(message)

        try:
            await message.delete()
        except Exception:
            pass

        notice = None
        try:
            notice = await message.channel.send("Restarting bot...")
            await notice.delete(delay=5)
        except Exception:
            notice = None

        asyncio.create_task(self.restart_process())


def setup(bot: commands.Bot):
    bot.add_cog(RestartControl(bot))
