import asyncio
import os
import re
from pathlib import Path
from typing import Optional

import aiohttp

os.environ["ALTIMIT_PREVIEW_OPEN"] = "0"
os.environ.setdefault("ALTIMIT_SITE_PORT", "8788")

from cogs.altimit_site import AltimitSiteCog, CHARACTER_DATABASE_FORUM_CHANNEL_ID
from cogs.approved import ApprovedCog
from discord_app_config import HOTLINE_APPLICATION_ID


def _load_bot_token() -> str:
    for key in ("BOT_TOKEN", "DISCORD_BOT_TOKEN", "CONTROL_BOT_TOKEN"):
        value = str(os.getenv(key, "") or "").strip()
        if value:
            return value
    control_bot_path = Path(__file__).with_name("control-bot.py")
    if control_bot_path.exists():
        text = control_bot_path.read_text(encoding="utf-8", errors="ignore")
        match = re.search(r'BOT_TOKEN\s*=\s*["\']([^"\']+)["\']', text)
        if match:
            return match.group(1).strip()
    return ""


class _RestRole:
    def __init__(self, guild: "_RestGuild", role_id: int, name: str = ""):
        self.guild = guild
        self.id = int(role_id or 0)
        self.name = str(name or "").strip()
        self.members: list["_RestMember"] = []
        self.mention = f"<@&{self.id}>" if self.id else ""


class _RestMember:
    def __init__(self, guild: "_RestGuild", payload: dict):
        self.guild = guild
        self._payload = dict(payload or {})
        self.roles: list[_RestRole] = []
        user_payload = dict(self._payload.get("user") or {})
        self.id = int(user_payload.get("id") or 0)
        self.name = str(user_payload.get("username", "") or "").strip()
        self.display_name = (
            str(self._payload.get("nick", "") or "").strip()
            or str(user_payload.get("global_name", "") or "").strip()
            or str(user_payload.get("username", "") or "").strip()
        )
        self.mention = f"<@{self.id}>" if self.id else ""

    def _apply_role_ids(self, role_ids: list[int]):
        normalized_ids = [int(role_id or 0) for role_id in role_ids if int(role_id or 0) > 0]
        for role in self.guild._role_cache.values():
            role.members = [member for member in list(role.members or []) if int(getattr(member, "id", 0) or 0) != self.id]
        next_roles: list[_RestRole] = []
        for role_id in normalized_ids:
            role = self.guild._role_cache.get(role_id)
            if role is None:
                role = _RestRole(self.guild, role_id)
                self.guild._role_cache[role_id] = role
            next_roles.append(role)
            if all(int(getattr(member, "id", 0) or 0) != self.id for member in list(role.members or [])):
                role.members.append(self)
        self.roles = next_roles
        self._payload["roles"] = [str(role_id) for role_id in normalized_ids]

    async def add_roles(self, *roles: _RestRole, reason: Optional[str] = None):
        next_ids = {int(getattr(role, "id", 0) or 0) for role in list(self.roles or []) if int(getattr(role, "id", 0) or 0) > 0}
        next_ids.update(int(getattr(role, "id", 0) or 0) for role in list(roles or []) if int(getattr(role, "id", 0) or 0) > 0)
        payload = await self.guild._bot._discord_patch(
            f"/guilds/{self.guild.id}/members/{self.id}",
            {"roles": [str(role_id) for role_id in sorted(next_ids)]},
            headers={"X-Audit-Log-Reason": str(reason or "")} if str(reason or "").strip() else None,
        )
        if isinstance(payload, dict):
            member_payload = dict(payload)
            member_payload.setdefault("user", dict(self._payload.get("user") or {}))
            self._payload = member_payload
            refreshed_ids = []
            for raw_role_id in list(member_payload.get("roles") or []):
                try:
                    refreshed_ids.append(int(raw_role_id or 0))
                except Exception:
                    continue
            self._apply_role_ids(refreshed_ids)

    async def remove_roles(self, *roles: _RestRole, reason: Optional[str] = None):
        remove_ids = {int(getattr(role, "id", 0) or 0) for role in list(roles or []) if int(getattr(role, "id", 0) or 0) > 0}
        next_ids = [
            int(getattr(role, "id", 0) or 0)
            for role in list(self.roles or [])
            if int(getattr(role, "id", 0) or 0) > 0 and int(getattr(role, "id", 0) or 0) not in remove_ids
        ]
        payload = await self.guild._bot._discord_patch(
            f"/guilds/{self.guild.id}/members/{self.id}",
            {"roles": [str(role_id) for role_id in sorted(set(next_ids))]},
            headers={"X-Audit-Log-Reason": str(reason or "")} if str(reason or "").strip() else None,
        )
        if isinstance(payload, dict):
            member_payload = dict(payload)
            member_payload.setdefault("user", dict(self._payload.get("user") or {}))
            self._payload = member_payload
            refreshed_ids = []
            for raw_role_id in list(member_payload.get("roles") or []):
                try:
                    refreshed_ids.append(int(raw_role_id or 0))
                except Exception:
                    continue
            self._apply_role_ids(refreshed_ids)


class _RestMessage:
    def __init__(self, bot: "_PreviewBot", channel_id: int, payload: dict):
        self._bot = bot
        self.channel_id = int(channel_id or 0)
        self._payload = dict(payload or {})
        self.id = int(self._payload.get("id") or 0)

    async def delete(self):
        if self.channel_id <= 0 or self.id <= 0:
            return
        await self._bot._discord_delete(f"/channels/{self.channel_id}/messages/{self.id}")


class _RestForumTag:
    def __init__(self, payload: dict):
        self._payload = dict(payload or {})
        self.id = int(self._payload.get("id") or 0)
        self.name = str(self._payload.get("name", "") or "").strip()
        self.moderated = bool(self._payload.get("moderated", False))


class _RestGuild:
    def __init__(self, bot: "_PreviewBot", guild_id: int):
        self._bot = bot
        self.id = int(guild_id or 0)
        self._member_cache: dict[int, _RestMember] = {}
        self._role_cache: dict[int, _RestRole] = {}

    def prime_roles(self, payloads: list[dict]):
        self._role_cache = {}
        for payload in list(payloads or []):
            role_id = int((payload or {}).get("id") or 0)
            if role_id <= 0:
                continue
            self._role_cache[role_id] = _RestRole(self, role_id, str((payload or {}).get("name", "") or "").strip())

    def prime_members(self, payloads: list[dict]):
        self._member_cache = {}
        for payload in list(payloads or []):
            member = _RestMember(self, payload)
            if member.id > 0:
                self._member_cache[member.id] = member
        for role in self._role_cache.values():
            role.members = []
        for member in self._member_cache.values():
            member.roles = []
            for raw_role_id in list(member._payload.get("roles") or []):
                try:
                    role_id = int(raw_role_id or 0)
                except Exception:
                    role_id = 0
                if role_id <= 0:
                    continue
                role = self._role_cache.get(role_id)
                if role is None:
                    role = _RestRole(self, role_id)
                    self._role_cache[role_id] = role
                member.roles.append(role)
                role.members.append(member)

    def get_member(self, user_id: int):
        return self._member_cache.get(int(user_id or 0))

    async def fetch_member(self, user_id: int):
        cached = self.get_member(user_id)
        if cached is not None:
            return cached
        payload = await self._bot._discord_get(f"/guilds/{self.id}/members/{int(user_id)}")
        if not isinstance(payload, dict):
            return None
        member = _RestMember(self, payload)
        if member.id > 0:
            self._member_cache[member.id] = member
        return member

    def get_role(self, role_id: int):
        return self._role_cache.get(int(role_id or 0))

    def get_channel(self, channel_id: int):
        return self._bot.get_channel(channel_id)

    def get_thread(self, channel_id: int):
        channel = self._bot.get_channel(channel_id)
        return channel if isinstance(channel, _RestThread) else None

    async def fetch_channel(self, channel_id: int):
        return await self._bot.fetch_channel(channel_id)


class _RestChannel:
    def __init__(self, bot: "_PreviewBot", guild: _RestGuild, payload: dict):
        self._bot = bot
        self.guild = guild
        self._payload = dict(payload or {})
        self.id = int(self._payload.get("id") or 0)
        self.name = str(self._payload.get("name", "") or "").strip()
        self.type = int(self._payload.get("type") or 0)

    async def create_thread(self, *, name: str, type, invitable: bool = False, auto_archive_duration: int = 1440):
        type_value = int(getattr(type, "value", type) or 0)
        payload = await self._bot._discord_post(
            f"/channels/{self.id}/threads",
            {
                "name": name,
                "type": type_value,
                "invitable": bool(invitable),
                "auto_archive_duration": int(auto_archive_duration or 1440),
            },
        )
        if not isinstance(payload, dict):
            raise RuntimeError("Discord did not return a thread payload.")
        return self._bot._wrap_channel_payload(payload)

    async def send(self, content: str = "", *, embed=None, delete_after=None):
        payload: dict[str, object] = {}
        if str(content or "").strip():
            payload["content"] = str(content)
        if embed is not None:
            if hasattr(embed, "to_dict"):
                payload["embeds"] = [embed.to_dict()]
            elif isinstance(embed, dict):
                payload["embeds"] = [dict(embed)]
        response = await self._bot._discord_post(f"/channels/{self.id}/messages", payload)
        if isinstance(response, dict) and int(response.get("id") or 0) > 0:
            return _RestMessage(self._bot, self.id, response)
        return None


class _RestForumChannel(_RestChannel):
    def __init__(self, bot: "_PreviewBot", guild: _RestGuild, payload: dict):
        super().__init__(bot, guild, payload)
        self.available_tags = [
            _RestForumTag(tag_payload)
            for tag_payload in list(self._payload.get("available_tags") or [])
            if isinstance(tag_payload, dict)
        ]

    async def create_thread(
        self,
        *,
        name: str,
        content: Optional[str] = None,
        applied_tags: Optional[list[_RestForumTag]] = None,
        auto_archive_duration: int = 1440,
        reason: Optional[str] = None,
        **_: object,
    ):
        payload: dict[str, object] = {
            "name": str(name or "").strip(),
            "auto_archive_duration": int(auto_archive_duration or 1440),
            "rate_limit_per_user": 0,
        }
        tag_ids = [
            str(int(getattr(tag, "id", 0) or 0))
            for tag in list(applied_tags or [])
            if int(getattr(tag, "id", 0) or 0) > 0
        ]
        if tag_ids:
            payload["applied_tags"] = tag_ids
        if content is not None and str(content).strip():
            payload["message"] = {"content": str(content)}
        headers = {"X-Audit-Log-Reason": str(reason or "")} if str(reason or "").strip() else None
        response = await self._bot._discord_post(
            f"/channels/{self.id}/threads",
            payload,
            headers=headers,
            params={"use_nested_fields": "true"},
        )
        if not isinstance(response, dict):
            raise RuntimeError("Discord did not return a thread payload.")
        return self._bot._wrap_channel_payload(response)


class _RestThread(_RestChannel):
    async def add_user(self, member: _RestMember):
        member_id = int(getattr(member, "id", 0) or 0)
        if member_id <= 0:
            return
        await self._bot._discord_put(f"/channels/{self.id}/thread-members/{member_id}")

class _PreviewBot:
    application_id = HOTLINE_APPLICATION_ID
    user = None
    _connection = None

    def __init__(self):
        self._token = _load_bot_token()
        self._session: Optional[aiohttp.ClientSession] = None
        self._guild_cache: dict[int, _RestGuild] = {}
        self._channel_cache: dict[int, _RestChannel] = {}
        self._cog_cache: dict[str, object] = {}
        self.guilds: list[_RestGuild] = []

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "Authorization": f"Bot {self._token}",
                    "User-Agent": "AltimitPreviewRoleProbe/1.0",
                }
            )
        return self._session

    async def _discord_get(self, path: str):
        if not self._token:
            return None
        session = await self._ensure_session()
        async with session.get(f"https://discord.com/api/v10{path}") as response:
            if response.status >= 400:
                return None
            try:
                return await response.json()
            except Exception:
                return None

    async def _discord_post(self, path: str, payload: dict, headers: Optional[dict] = None, params: Optional[dict] = None):
        if not self._token:
            return None
        session = await self._ensure_session()
        request_headers = dict(headers or {})
        async with session.post(
            f"https://discord.com/api/v10{path}",
            json=payload,
            headers=request_headers or None,
            params=dict(params or {}) or None,
        ) as response:
            body = await response.text()
            if response.status >= 400:
                raise RuntimeError(body or f"Discord POST failed with status {response.status}.")
            try:
                return await response.json()
            except Exception:
                return {}

    async def _discord_patch(self, path: str, payload: dict, headers: Optional[dict] = None):
        if not self._token:
            return None
        session = await self._ensure_session()
        request_headers = dict(headers or {})
        async with session.patch(
            f"https://discord.com/api/v10{path}",
            json=payload,
            headers=request_headers or None,
        ) as response:
            body = await response.text()
            if response.status >= 400:
                raise RuntimeError(body or f"Discord PATCH failed with status {response.status}.")
            try:
                return await response.json()
            except Exception:
                return {}

    async def _discord_delete(self, path: str):
        if not self._token:
            return None
        session = await self._ensure_session()
        async with session.delete(f"https://discord.com/api/v10{path}") as response:
            body = await response.text()
            if response.status >= 400:
                raise RuntimeError(body or f"Discord DELETE failed with status {response.status}.")
            if not body.strip():
                return {}
            try:
                return await response.json()
            except Exception:
                return {}

    async def _discord_put(self, path: str, payload: Optional[dict] = None):
        if not self._token:
            return None
        session = await self._ensure_session()
        async with session.put(f"https://discord.com/api/v10{path}", json=payload) as response:
            body = await response.text()
            if response.status >= 400:
                raise RuntimeError(body or f"Discord PUT failed with status {response.status}.")
            if not body.strip():
                return {}
            try:
                return await response.json()
            except Exception:
                return {}

    def _wrap_channel_payload(self, payload: dict):
        guild_id = int((payload or {}).get("guild_id") or 0)
        guild = self._guild_cache.get(guild_id)
        if guild is None and guild_id > 0:
            guild = _RestGuild(self, guild_id)
            self._guild_cache[guild_id] = guild
            if all(int(getattr(existing, "id", 0) or 0) != guild_id for existing in self.guilds):
                self.guilds.append(guild)
        channel_type = int((payload or {}).get("type") or 0)
        if channel_type == 15:
            wrapper_cls = _RestForumChannel
        elif channel_type in {11, 12}:
            wrapper_cls = _RestThread
        else:
            wrapper_cls = _RestChannel
        channel = wrapper_cls(self, guild, payload)
        if channel.id > 0:
            self._channel_cache[channel.id] = channel
        return channel

    async def prime(self):
        if not self._token:
            print("Altimit preview warning: no bot token was available, so live role resolution is disabled.")
            return
        payload = await self._discord_get(f"/channels/{CHARACTER_DATABASE_FORUM_CHANNEL_ID}")
        guild_id = int((payload or {}).get("guild_id") or 0)
        if not guild_id:
            print("Altimit preview warning: forum channel lookup did not return a guild id.")
            return
        guild = self._guild_cache.get(guild_id)
        if guild is None:
            guild = _RestGuild(self, guild_id)
            self._guild_cache[guild_id] = guild
        self.guilds = [guild]
        roles_payload = await self._discord_get(f"/guilds/{guild_id}/roles")
        if isinstance(roles_payload, list):
            guild.prime_roles([entry for entry in roles_payload if isinstance(entry, dict)])
        members_payload = await self._discord_get(f"/guilds/{guild_id}/members?limit=1000")
        if isinstance(members_payload, list):
            guild.prime_members([entry for entry in members_payload if isinstance(entry, dict)])
        if isinstance(payload, dict):
            self._wrap_channel_payload(payload)

    def get_guild(self, guild_id):
        return self._guild_cache.get(int(guild_id or 0))

    def get_channel(self, channel_id):
        return self._channel_cache.get(int(channel_id or 0))

    def register_cog(self, name: str, cog: object):
        target_name = str(name or "").strip()
        if target_name:
            self._cog_cache[target_name] = cog

    def get_cog(self, name: str):
        return self._cog_cache.get(str(name or "").strip())

    async def fetch_channel(self, channel_id):
        payload = await self._discord_get(f"/channels/{int(channel_id or 0)}")
        if not isinstance(payload, dict):
            return None
        return self._wrap_channel_payload(payload)

    async def close(self):
        if self._session is not None and not self._session.closed:
            await self._session.close()


async def _run() -> None:
    bot = _PreviewBot()
    try:
        await asyncio.wait_for(bot.prime(), timeout=5)
    except asyncio.TimeoutError:
        print("Altimit preview warning: Discord role probe timed out, continuing without live role resolution.")
    except Exception as exc:
        print(f"Altimit preview warning: Discord role probe failed: {exc}")
    approved_cog = ApprovedCog(bot)
    bot.register_cog("ApprovedCog", approved_cog)
    cog = AltimitSiteCog(bot)
    bot.register_cog("AltimitSiteCog", cog)
    await cog._start_site()
    print(f"Altimit preview running at {cog._base_domain() if hasattr(cog, '_base_domain') else 'configured base URL'} on port {os.environ.get('ALTIMIT_SITE_PORT', '8788')}")
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await cog._shutdown_site()
        await bot.close()


if __name__ == "__main__":
    asyncio.run(_run())
