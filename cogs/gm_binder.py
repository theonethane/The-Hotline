import asyncio
import re
from typing import Optional

import aiohttp
import nextcord
from nextcord.ext import commands

from character_storage import get_character_record, list_character_records
from cogs.character import owner_mention
from gm_binder_storage import (
    ensure_entry,
    get_section,
    list_sections,
    remove_section,
    upsert_section,
)


DIRECTOR_ROLE_ID = 1488146586755272738
SUPERVISOR_ROLE_ID = 1488146586755272736
EMBED_COLOR = 0x5865F2
IS_COMPONENTS_V2 = 1 << 15
PAGE_SIZE = 10
DEFAULT_PLACEHOLDER_TEXT = "Placeholder text"
VALID_BINDER_CATEGORIES = ("character",)
USER_MENTION_RE = re.compile(r"^<@!?(\d+)>$")


def user_is_staff(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(
        role.id in {DIRECTOR_ROLE_ID, SUPERVISOR_ROLE_ID} for role in member.roles
    )


def normalize_subject_key(name: str) -> str:
    return str(name or "").strip().casefold()


def parse_user_mention(value: str) -> Optional[int]:
    text = str(value or "").strip()
    match = USER_MENTION_RE.fullmatch(text)
    if match:
        return int(match.group(1))
    if text.isdigit():
        return int(text)
    return None


def format_indented_block(content: str) -> str:
    text = str(content or "").strip() or DEFAULT_PLACEHOLDER_TEXT
    lines = text.splitlines() or [DEFAULT_PLACEHOLDER_TEXT]
    formatted: list[str] = []
    for line in lines:
        stripped = str(line or "").rstrip()
        formatted.append(f"> {stripped}" if stripped else ">")
    return "\n".join(formatted)


def build_interactive_button(label: str, custom_id: str, style: int, *, disabled: bool = False) -> dict:
    payload = {
        "type": 2,
        "style": style,
        "label": str(label or "")[:80] or "Button",
        "custom_id": custom_id,
    }
    if disabled:
        payload["disabled"] = True
    return payload


def build_link_button(label: str, url: str) -> dict:
    return {
        "type": 2,
        "style": 5,
        "label": str(label or "")[:80] or "Link",
        "url": str(url or "").strip(),
    }


def build_string_select(
    custom_id: str,
    placeholder: str,
    options: list[dict],
    *,
    min_values: int = 1,
    max_values: int = 1,
    disabled: bool = False,
) -> dict:
    payload = {
        "type": 3,
        "custom_id": custom_id,
        "placeholder": str(placeholder or "")[:150] or "Choose...",
        "min_values": min_values,
        "max_values": max_values,
        "options": options[:25],
    }
    if disabled:
        payload["disabled"] = True
    return payload


def build_text(content: str) -> dict:
    return {
        "type": 10,
        "content": str(content or "") or " ",
    }


def build_text_chunks(content: str, *, limit: int = 3900) -> list[dict]:
    text = str(content or "")
    if not text:
        return [build_text(" ")]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunk = remaining[:split_at].rstrip()
        if not chunk:
            chunk = remaining[:limit]
            split_at = limit
        chunks.append(chunk)
        remaining = remaining[split_at:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return [build_text(chunk) for chunk in chunks]


def build_separator() -> dict:
    return {
        "type": 14,
        "divider": True,
        "spacing": 1,
    }


def build_action_row(*components: dict) -> dict:
    return {
        "type": 1,
        "components": [component for component in components if component][:5],
    }


def build_container(*children: dict) -> list[dict]:
    return [
        {
            "type": 17,
            "accent_color": EMBED_COLOR,
            "components": [child for child in children if child],
        }
    ]


def build_containers_from_children(children: list[dict], *, max_children: int = 10) -> list[dict]:
    cleaned = [child for child in children if child]
    if not cleaned:
        return build_container(build_text(" "))
    containers: list[dict] = []
    for index in range(0, len(cleaned), max_children):
        containers.extend(build_container(*cleaned[index:index + max_children]))
    return containers


class BinderAddSectionModal(nextcord.ui.Modal):
    def __init__(self, cog: "GMBinder", state: dict):
        super().__init__(title="Add Character Section")
        self.cog = cog
        self.state = dict(state)
        self.section_name = nextcord.ui.TextInput(
            label="Section Name",
            placeholder="Example: Relationships",
            required=True,
            max_length=100,
        )
        self.section_content = nextcord.ui.TextInput(
            label="Section Content",
            placeholder="Placeholder text",
            required=True,
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.section_name)
        self.add_item(self.section_content)

    async def callback(self, interaction: nextcord.Interaction):
        await self.cog._submit_add_section_modal(
            interaction,
            self.state,
            str(self.section_name.value or "").strip(),
            str(self.section_content.value or "").strip(),
        )


class BinderEditSectionModal(nextcord.ui.Modal):
    def __init__(self, cog: "GMBinder", state: dict, section_name: str, current_content: str):
        super().__init__(title=f"Edit {section_name[:35] or 'Section'}")
        self.cog = cog
        self.state = dict(state)
        self.section_name = str(section_name or "").strip()
        self.section_content = nextcord.ui.TextInput(
            label="Section Content",
            required=True,
            style=nextcord.TextInputStyle.paragraph,
            default_value=str(current_content or DEFAULT_PLACEHOLDER_TEXT)[:4000],
            max_length=4000,
        )
        self.add_item(self.section_content)

    async def callback(self, interaction: nextcord.Interaction):
        await self.cog._submit_edit_section_modal(
            interaction,
            self.state,
            self.section_name,
            str(self.section_content.value or "").strip(),
        )


class BinderRemoveSectionModal(nextcord.ui.Modal):
    def __init__(self, cog: "GMBinder", state: dict, section_name: str):
        super().__init__(title=f"Remove {section_name[:35] or 'Section'}")
        self.cog = cog
        self.state = dict(state)
        self.section_name = str(section_name or "").strip()
        self.confirm_text = nextcord.ui.TextInput(
            label="Type REMOVE to confirm",
            placeholder="REMOVE",
            required=True,
            max_length=20,
        )
        self.add_item(self.confirm_text)

    async def callback(self, interaction: nextcord.Interaction):
        await self.cog._submit_remove_section_modal(
            interaction,
            self.state,
            self.section_name,
            str(self.confirm_text.value or "").strip(),
        )


class GMBinder(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._http_session: Optional[aiohttp.ClientSession] = None
        self._panel_state: dict[int, dict] = {}
        self._user_panel_state: dict[int, dict] = {}

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if not isinstance(interaction.user, nextcord.Member):
            await interaction.response.send_message("This command can only be used in the server.", ephemeral=True)
            return False
        if not user_is_staff(interaction.user):
            await interaction.response.send_message("Only Supervisors and Directors can use /gm-binder.", ephemeral=True)
            return False
        return True

    async def cog_unload(self):
        if self._http_session and not self._http_session.closed:
            await self._http_session.close()

    async def get_http_session(self) -> aiohttp.ClientSession:
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        return self._http_session

    async def send_components_v2_response(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
        ephemeral: bool = False,
    ):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {
            "type": 4,
            "data": {
                "flags": IS_COMPONENTS_V2 | (64 if ephemeral else 0),
                "components": components,
            },
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 response failed: {response.status} {body}")

    async def update_components_v2_message(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
    ):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {
            "type": 7,
            "data": {
                "flags": IS_COMPONENTS_V2,
                "components": components,
            },
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 update failed: {response.status} {body}")

    async def defer_component_interaction(self, interaction: nextcord.Interaction):
        url = f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback"
        payload = {"type": 6}
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Component defer failed: {response.status} {body}")

    async def patch_components_v2_message(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
    ):
        application_id = getattr(interaction, "application_id", None)
        if not application_id:
            raise RuntimeError("Interaction application id was not available for message patch.")
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction.token}/messages/@original"
        payload = {
            "flags": IS_COMPONENTS_V2,
            "components": components,
        }
        session = await self.get_http_session()
        async with session.patch(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Components v2 patch failed: {response.status} {body}")

    def _base_state(self, requester_id: int) -> dict:
        return {
            "requester_id": int(requester_id),
            "guild_id": 0,
            "screen": "home",
            "page": 0,
            "owner_filter_id": None,
            "character_name": "",
            "notes_mode": "",
        }

    def _owner_label(self, state: dict, owner_id: str) -> str:
        owner_text = str(owner_id or "").strip()
        if owner_text.isdigit():
            guild_id = int(state.get("guild_id", 0) or 0)
            guild = self.bot.get_guild(guild_id) if guild_id and hasattr(self.bot, "get_guild") else None
            if guild is not None:
                member = guild.get_member(int(owner_text))
                if member is not None:
                    return str(getattr(member, "display_name", None) or getattr(member, "name", None) or owner_text)
        return owner_text or "Unknown"

    def _owner_avatar_url(self, state: dict, owner_id: str) -> str:
        owner_text = str(owner_id or "").strip()
        if owner_text.isdigit():
            guild_id = int(state.get("guild_id", 0) or 0)
            guild = self.bot.get_guild(guild_id) if guild_id and hasattr(self.bot, "get_guild") else None
            if guild is not None:
                member = guild.get_member(int(owner_text))
                if member is not None:
                    avatar = getattr(member, "display_avatar", None)
                    url = str(getattr(avatar, "url", "") or "").strip()
                    if url:
                        return url
        return ""

    def _all_character_records(self, state: dict) -> list[dict]:
        records = list_character_records()
        owner_filter_id = state.get("owner_filter_id")
        filtered: list[dict] = []
        for record in records:
            name = str(record.get("Name", "")).strip()
            if not name:
                continue
            owner = str(record.get("Owner", "")).strip()
            if owner_filter_id and owner != str(owner_filter_id):
                continue
            filtered.append(record)
        filtered.sort(key=lambda record: str(record.get("Name", "")).strip().casefold())
        return filtered

    def _page_records(self, state: dict) -> list[dict]:
        records = self._all_character_records(state)
        total_pages = max(1, ((len(records) - 1) // PAGE_SIZE) + 1) if records else 1
        state["page"] = max(0, min(int(state.get("page", 0) or 0), total_pages - 1))
        start = int(state["page"]) * PAGE_SIZE
        return records[start:start + PAGE_SIZE]

    def _build_home_components(self) -> list[dict]:
        body = "\n".join(
            [
                "# GM Binder",
                "",
                "Choose a binder category to browse or manage.",
            ]
        )
        return build_container(
            *build_text_chunks(body),
            build_separator(),
            build_action_row(
                build_interactive_button("Characters", "gm_binder:home:characters", 1),
                build_interactive_button("NPCs", "gm_binder:home:npcs", 2),
                build_interactive_button("Setting", "gm_binder:home:setting", 2),
                build_interactive_button("Miscellaneous", "gm_binder:home:misc", 2),
            ),
            build_action_row(
                build_interactive_button("Close", "gm_binder:close", 4),
            ),
        )

    def _build_placeholder_components(self, label: str) -> list[dict]:
        body = "\n".join(
            [
                f"# GM Binder // {label}",
                "",
                "This binder category is stubbed in and ready for wiring later.",
            ]
        )
        return build_container(
            *build_text_chunks(body),
            build_separator(),
            build_action_row(
                build_interactive_button("Back", "gm_binder:placeholder:back", 2),
                build_interactive_button("Close", "gm_binder:close", 4),
            ),
        )

    def _build_character_list_components(self, state: dict) -> list[dict]:
        records = self._all_character_records(state)
        page_records = self._page_records(state)
        total_pages = max(1, ((len(records) - 1) // PAGE_SIZE) + 1) if records else 1

        filters: list[str] = []
        if state.get("owner_filter_id"):
            filters.append(f"Owner {owner_mention(state['owner_filter_id'])}")

        lines = [
            "# GM Binder // Characters",
            ("**Filters:** " + " | ".join(filters)) if filters else "",
        ]
        if not page_records:
            lines.append("*No characters matched this filter.*")
        else:
            for record in page_records:
                name = str(record.get("Name", "")).strip() or "Unnamed Character"
                owner_raw = str(record.get("Owner", "") or "").strip()
                owner_label = owner_mention(int(owner_raw)) if owner_raw.isdigit() else self._owner_label(state, owner_raw)
                character_sheet = str(record.get("Character Sheet", "") or "").strip()
                name_text = f"[{name}]({character_sheet})" if character_sheet else name
                lines.append(f"- {name_text} — {owner_label}")
        lines.append(f"*Page {int(state.get('page', 0)) + 1}/{total_pages} | {len(records)} total*")

        children: list[dict] = [
            *build_text_chunks("\n".join(line for line in lines if line is not None)),
        ]

        if page_records:
            children.append(
                build_action_row(
                    build_string_select(
                        "gm_binder:list:open_name",
                        "Open character notes...",
                        [
                            {
                                "label": (str(record.get("Name", "")).strip() or "Unnamed Character")[:100],
                                "value": str(record.get("Name", "")).strip() or "__none__",
                            }
                            for record in page_records
                            if str(record.get("Name", "")).strip()
                        ],
                    )
                )
            )

        children.extend(
            [
                build_separator(),
                build_action_row(
                    build_interactive_button("Back", "gm_binder:list:page:back", 2, disabled=int(state.get("page", 0) or 0) <= 0),
                    build_interactive_button(
                        "Forward",
                        "gm_binder:list:page:next",
                        2,
                        disabled=int(state.get("page", 0) or 0) >= (total_pages - 1),
                    ),
                    build_interactive_button("Search", "gm_binder:list:search", 1),
                    build_interactive_button("Close", "gm_binder:close", 4),
                ),
            ]
        )
        return build_container(*children)

    def _character_record_from_state(self, state: dict) -> Optional[dict]:
        name = str(state.get("character_name", "") or "").strip()
        if not name:
            return None
        return get_character_record(name)

    def _build_character_notes_components(self, state: dict) -> list[dict]:
        record = self._character_record_from_state(state)
        if record is None:
            return build_container(
                *build_text_chunks("# GM Binder // Character\n\nI couldn't find that character anymore."),
                build_separator(),
                build_action_row(
                    build_interactive_button("Go Back", "gm_binder:notes:back", 2),
                    build_interactive_button("Close", "gm_binder:close", 4),
                ),
            )

        name = str(record.get("Name", "")).strip() or "Unnamed Character"
        ensure_entry("character", name, name)
        sections = list_sections("character", name)
        image_url = str(record.get("Image", "")).strip()
        character_sheet = str(record.get("Character Sheet", "")).strip()
        character_thread = str(record.get("Character Thread", "")).strip()
        owner_raw = str(record.get("Owner", "") or "").strip()
        owner_mention_text = owner_mention(int(owner_raw)) if owner_raw.isdigit() else self._owner_label(state, owner_raw)

        body_lines = [f"# GM Binder // {name} Notes"]
        body_lines.extend(["", f"*Author: {owner_mention_text}*"])

        summary_section = next(
            (section for section in sections if str(section.get("name", "")).strip().casefold() == "summary"),
            None,
        )
        remaining_sections = [
            section
            for section in sections
            if str(section.get("name", "")).strip().casefold() != "summary"
        ]

        if summary_section is not None:
            summary_content = str(summary_section.get("content", "")).strip() or DEFAULT_PLACEHOLDER_TEXT
            body_lines.extend(["", "## SUMMARY", format_indented_block(summary_content)])
        else:
            body_lines.extend(["", "## SUMMARY", format_indented_block(DEFAULT_PLACEHOLDER_TEXT)])
        summary_block = "\n".join(body_lines)
        remaining_lines: list[str] = []
        for index, section in enumerate(remaining_sections):
            section_name = str(section.get("name", "")).strip() or "SECTION"
            content = str(section.get("content", "")).strip() or DEFAULT_PLACEHOLDER_TEXT
            if index > 0:
                remaining_lines.extend(["", "---", ""])
            remaining_lines.extend([f"## {section_name}", format_indented_block(content)])

        header_section = {
            "type": 9,
            "components": [build_text(summary_block)],
        }
        if image_url:
            header_section["accessory"] = {
                "type": 11,
                "media": {"url": image_url},
                "description": f"{name} portrait",
            }

        children: list[dict] = [header_section]
        if remaining_lines:
            children.append(build_separator())
            children.extend(build_text_chunks("\n".join(remaining_lines)))
        children.append(build_separator())
        note_mode = str(state.get("notes_mode", "") or "").strip().lower()
        manage_notes_component: dict
        if note_mode in {"edit", "remove"}:
            picker_options = []
            for section in sections:
                if note_mode == "remove" and bool(section.get("is_default")):
                    continue
                section_name = str(section.get("name", "")).strip()
                if not section_name:
                    continue
                picker_options.append(
                    {
                        "label": section_name[:100],
                        "description": "Default section" if bool(section.get("is_default")) else "Custom section",
                        "value": section_name,
                    }
                )
            picker_options.append(
                {
                    "label": "Cancel",
                    "description": "Return to note management options",
                    "value": "__cancel__",
                }
            )
            manage_notes_component = build_string_select(
                f"gm_binder:notes:{note_mode}:section",
                "Choose a section...",
                picker_options,
                disabled=len(picker_options) == 1 and picker_options[0]["value"] == "__cancel__",
            )
        else:
            manage_notes_component = build_string_select(
                "gm_binder:notes:manage",
                "Manage Character Notes...",
                [
                    {"label": "Add a section", "value": "add"},
                    {"label": "Edit a section", "value": "edit"},
                    {"label": "Remove a section", "value": "remove"},
                ],
            )

        children.extend(
            [
                build_action_row(
                    manage_notes_component,
                ),
                build_action_row(
                    *(
                        [build_link_button("Sheet", character_sheet)]
                        if character_sheet
                        else []
                    ),
                    *(
                        [build_link_button("Database Entry", character_thread)]
                        if character_thread
                        else []
                    ),
                    build_interactive_button("Go Back", "gm_binder:notes:back", 2),
                    build_interactive_button("Close", "gm_binder:close", 4),
                ),
            ]
        )
        return build_container(*children)

    def _render_components(self, state: dict) -> list[dict]:
        screen = str(state.get("screen", "") or "home")
        if screen == "home":
            return self._build_home_components()
        if screen == "list":
            return self._build_character_list_components(state)
        if screen == "notes":
            return self._build_character_notes_components(state)
        if screen == "placeholder":
            return self._build_placeholder_components(str(state.get("placeholder_label", "") or "Placeholder"))
        return self._build_home_components()

    def _store_state(self, message_id: int, state: dict):
        state_copy = dict(state)
        self._panel_state[int(message_id)] = state_copy
        requester_id = int(state_copy.get("requester_id", 0) or 0)
        if requester_id:
            self._user_panel_state[requester_id] = dict(state_copy)

    def _store_user_state(self, state: dict):
        requester_id = int(state.get("requester_id", 0) or 0)
        if requester_id:
            self._user_panel_state[requester_id] = dict(state)

    def _get_state(self, message: Optional[nextcord.Message], user_id: int) -> Optional[dict]:
        if message is not None:
            state = self._panel_state.get(int(message.id))
            if state:
                return dict(state)
        return dict(self._user_panel_state.get(int(user_id), {}) or {}) or None

    async def _ensure_staff_owner(self, interaction: nextcord.Interaction, state: dict) -> bool:
        if not isinstance(interaction.user, nextcord.Member):
            await interaction.response.send_message("This binder can only be used in the server.", ephemeral=True)
            return False
        if not user_is_staff(interaction.user):
            await interaction.response.send_message("Only Supervisors and Directors can use the GM Binder.", ephemeral=True)
            return False
        if int(interaction.user.id) != int(state.get("requester_id", 0) or 0):
            await interaction.response.send_message("This binder panel belongs to the user who opened it.", ephemeral=True)
            return False
        return True

    async def _prompt_for_message(
        self,
        interaction: nextcord.Interaction,
        *,
        prompt: str,
        timeout: float = 180.0,
    ) -> Optional[str]:
        prompt_message: Optional[nextcord.Message] = None
        if interaction.channel is not None:
            try:
                prompt_message = await interaction.channel.send(prompt)
            except Exception:
                prompt_message = None

        def check(message: nextcord.Message) -> bool:
            return (
                message.author.id == interaction.user.id
                and message.channel.id == interaction.channel_id
            )

        response_message: Optional[nextcord.Message] = None
        try:
            response_message = await self.bot.wait_for("message", timeout=timeout, check=check)
        except asyncio.TimeoutError:
            if prompt_message is not None:
                try:
                    await prompt_message.delete()
                except Exception:
                    pass
            await interaction.followup.send("Timed out waiting for a response.", ephemeral=True)
            return None
        finally:
            if prompt_message is not None:
                try:
                    await prompt_message.delete()
                except Exception:
                    pass
            if response_message is not None:
                try:
                    await response_message.delete()
                except Exception:
                    pass
        return str(response_message.content or "").strip() if response_message is not None else None

    async def _patch_state(self, interaction: nextcord.Interaction, state: dict):
        await self.patch_components_v2_message(interaction, components=self._render_components(state))
        self._store_user_state(state)
        message = getattr(interaction, "message", None)
        if message is not None:
            self._store_state(message.id, state)

    async def _refresh_state(self, interaction: nextcord.Interaction, state: dict):
        await self.update_components_v2_message(interaction, components=self._render_components(state))
        self._store_user_state(state)
        message = getattr(interaction, "message", None)
        if message is not None:
            self._store_state(message.id, state)

    async def _submit_add_section_modal(self, interaction: nextcord.Interaction, state: dict, section_name: str, content: str):
        record = self._character_record_from_state(state)
        if record is None:
            await interaction.response.send_message("I couldn't find that character anymore.", ephemeral=True)
            return
        cleaned_name = str(section_name or "").strip()
        if not cleaned_name:
            await interaction.response.send_message("Section name is required.", ephemeral=True)
            return
        upsert_section("character", str(record.get("Name", "")).strip(), cleaned_name, str(content or "").strip() or DEFAULT_PLACEHOLDER_TEXT)
        state["notes_mode"] = ""
        await self._refresh_state(interaction, state)

    async def _submit_edit_section_modal(self, interaction: nextcord.Interaction, state: dict, section_name: str, content: str):
        record = self._character_record_from_state(state)
        if record is None:
            await interaction.response.send_message("I couldn't find that character anymore.", ephemeral=True)
            return
        upsert_section(
            "character",
            str(record.get("Name", "")).strip(),
            str(section_name or "").strip(),
            str(content or "").strip() or DEFAULT_PLACEHOLDER_TEXT,
            original_name=str(section_name or "").strip(),
        )
        state["notes_mode"] = ""
        await self._refresh_state(interaction, state)

    async def _submit_remove_section_modal(self, interaction: nextcord.Interaction, state: dict, section_name: str, confirm_text: str):
        record = self._character_record_from_state(state)
        if record is None:
            await interaction.response.send_message("I couldn't find that character anymore.", ephemeral=True)
            return
        if str(confirm_text or "").strip().upper() != "REMOVE":
            await interaction.response.send_message("Type `REMOVE` to confirm deleting that section.", ephemeral=True)
            return
        removed = remove_section("character", str(record.get("Name", "")).strip(), str(section_name or "").strip())
        if not removed:
            await interaction.response.send_message("That section could not be removed.", ephemeral=True)
            return
        state["notes_mode"] = ""
        await self._refresh_state(interaction, state)
    async def _handle_search_prompt(self, interaction: nextcord.Interaction, state: dict):
        await self.defer_component_interaction(interaction)
        raw = await self._prompt_for_message(
            interaction,
            prompt="Send a user mention in this channel to show all characters owned by that user. Send `none` to clear the owner search.",
        )
        if raw is None:
            return
        if raw.casefold() in {"none", "clear", "reset"}:
            state["owner_filter_id"] = None
            state["page"] = 0
            await self._patch_state(interaction, state)
            return
        owner_id = parse_user_mention(raw)
        if owner_id is None:
            await interaction.followup.send("I need a real user mention like `@Username`.", ephemeral=True)
            return
        state["owner_filter_id"] = owner_id
        state["page"] = 0
        await self._patch_state(interaction, state)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: nextcord.Interaction):
        if interaction.type != nextcord.InteractionType.component:
            return
        data = getattr(interaction, "data", None) or {}
        custom_id = str(data.get("custom_id", "") or "")
        if not custom_id.startswith("gm_binder:"):
            return
        message = getattr(interaction, "message", None)
        if message is None:
            await interaction.response.send_message("I couldn't resolve that binder panel.", ephemeral=True)
            return
        state = self._get_state(message, interaction.user.id)
        if not state:
            await interaction.response.send_message("That binder panel is no longer active. Open /gm-binder again.", ephemeral=True)
            return
        if not await self._ensure_staff_owner(interaction, state):
            return

        if custom_id == "gm_binder:close":
            await self.update_components_v2_message(
                interaction,
                components=build_container(*build_text_chunks("# GM Binder\n\nClosed.")),
            )
            self._panel_state.pop(int(message.id), None)
            self._user_panel_state.pop(int(interaction.user.id), None)
            return

        if custom_id == "gm_binder:home:characters":
            state.update({"screen": "list", "page": 0})
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:home:npcs":
            state.update({"screen": "placeholder", "placeholder_label": "NPCs"})
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:home:setting":
            state.update({"screen": "placeholder", "placeholder_label": "Setting"})
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:home:misc":
            state.update({"screen": "placeholder", "placeholder_label": "Miscellaneous"})
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:placeholder:back":
            state.update({"screen": "home"})
            await self._refresh_state(interaction, state)
            return

        if custom_id == "gm_binder:list:page:back":
            state["page"] = max(0, int(state.get("page", 0) or 0) - 1)
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:list:page:next":
            records = self._all_character_records(state)
            max_page = max(0, ((len(records) - 1) // PAGE_SIZE)) if records else 0
            state["page"] = min(max_page, int(state.get("page", 0) or 0) + 1)
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:list:search":
            await self._handle_search_prompt(interaction, state)
            return
        if custom_id == "gm_binder:list:open_name":
            values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
            selected_name = values[0] if values else ""
            if not selected_name or selected_name == "__none__":
                await interaction.response.send_message("There is nothing to open on this page.", ephemeral=True)
                return
            record = get_character_record(selected_name)
            if record is None:
                await interaction.response.send_message("I couldn't find that character anymore.", ephemeral=True)
                return
            state.update({"screen": "notes", "character_name": selected_name, "notes_mode": ""})
            await self._refresh_state(interaction, state)
            return

        if custom_id == "gm_binder:notes:back":
            state.update({"screen": "list", "character_name": "", "notes_mode": ""})
            await self._refresh_state(interaction, state)
            return
        if custom_id == "gm_binder:notes:manage":
            values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
            choice = values[0] if values else ""
            if choice == "add":
                await interaction.response.send_modal(BinderAddSectionModal(self, state))
                return
            if choice in {"edit", "remove"}:
                state["notes_mode"] = choice
                await self._refresh_state(interaction, state)
                return
            await interaction.response.send_message("I couldn't understand that notes action.", ephemeral=True)
            return
        if custom_id == "gm_binder:notes:edit:section":
            values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
            section_name = values[0] if values else ""
            if section_name == "__cancel__":
                state["notes_mode"] = ""
                await self._refresh_state(interaction, state)
                return
            if not section_name or section_name == "__none__":
                await interaction.response.send_message("There are no sections available for that action.", ephemeral=True)
                return
            record = self._character_record_from_state(state)
            if record is None:
                await interaction.response.send_message("I couldn't find that character anymore.", ephemeral=True)
                return
            section = get_section("character", str(record.get("Name", "")).strip(), section_name)
            if section is None:
                await interaction.response.send_message("That section no longer exists.", ephemeral=True)
                return
            current_content = str(section.get("content", "")).strip() or DEFAULT_PLACEHOLDER_TEXT
            await interaction.response.send_modal(BinderEditSectionModal(self, state, section_name, current_content))
            return
        if custom_id == "gm_binder:notes:remove:section":
            values = [str(value).strip() for value in (data.get("values") or []) if str(value).strip()]
            section_name = values[0] if values else ""
            if section_name == "__cancel__":
                state["notes_mode"] = ""
                await self._refresh_state(interaction, state)
                return
            if not section_name or section_name == "__none__":
                await interaction.response.send_message("There are no sections available for that action.", ephemeral=True)
                return
            await interaction.response.send_modal(BinderRemoveSectionModal(self, state, section_name))
            return

    @nextcord.slash_command(name="gm-binder", description="Open the GM binder.")
    async def gm_binder(
        self,
        interaction: nextcord.Interaction,
        category: Optional[str] = nextcord.SlashOption(
            required=False,
            autocomplete=True,
            description="Open directly to a binder category.",
        ),
    ):
        state = self._base_state(interaction.user.id)
        state["guild_id"] = int(getattr(interaction, "guild_id", 0) or getattr(getattr(interaction, "guild", None), "id", 0) or 0)
        selected_category = str(category or "").strip().lower()
        if selected_category == "character":
            state.update({"screen": "list", "page": 0})
        self._store_user_state(state)
        await self.send_components_v2_response(
            interaction,
            components=self._render_components(state),
            ephemeral=True,
        )
        try:
            message = await interaction.original_message()
            self._store_state(message.id, state)
        except Exception:
            pass

    @gm_binder.on_autocomplete("category")
    async def gm_binder_category_autocomplete(self, interaction: nextcord.Interaction, current: str):
        text = str(current or "").strip().casefold()
        matches = [value for value in VALID_BINDER_CATEGORIES if not text or text in value.casefold()]
        await interaction.response.send_autocomplete(matches[:25])


def setup(bot):
    bot.add_cog(GMBinder(bot))
