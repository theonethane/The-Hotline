import asyncio
import json
import os
from typing import Optional

import aiohttp
import nextcord
from nextcord.ext import commands

EMBED_COLOR = 0xFF0000
IS_COMPONENTS_V2 = 1 << 15
DIRECTOR_ROLE_ID = 1488146586755272738
TITLE_ASSIGNMENT_CHANNEL_ID = 1488146588458287217
RULES_CONFIRMATION_CHANNEL_ID = 1488146588017889392
TITLE_ASSIGNMENT_ICON_URL = "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3b/Eo_circle_green_checkmark.svg/960px-Eo_circle_green_checkmark.svg.png"
RULES_CONFIRMATION_ROLE_ID = 1488146586738360379
CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "runtime",
    "reaction_role_panel.json",
)

PANEL_TITLE = "REACTION ROLES"
PANEL_DESCRIPTION = (
    "We all know how these work. Use the buttons below to select your pronouns and other "
    "gameplay-relevant roles for ease of reference. If there are any roles you think we could "
    "add here, be it for inclusivity or gameplay reasons, let staff know and we'll take a look."
)

DEFAULT_ROLE_BUTTONS = [
    {"role_id": 1488146586738360376, "label": "He/Him", "emoji": "\u2642\ufe0f", "style": "blurple", "order": 0},
    {"role_id": 1488146586738360375, "label": "She/Her", "emoji": "\u2640\ufe0f", "style": "blurple", "order": 1},
    {"role_id": 1488146586738360374, "label": "They/Them", "emoji": "\U0001F539", "style": "blurple", "order": 2},
    {"role_id": 1488146586738360373, "label": "Looking for Roleplay", "emoji": "\u270f\ufe0f", "style": "blurple", "order": 3},
    {"role_id": 1488146586738360372, "label": "Looking for Spars", "emoji": "\U0001F94A", "style": "blurple", "order": 4},
    {"role_id": 1495468770045595899, "label": "Play by Voice", "emoji": "\U0001F399\ufe0f", "style": "blurple", "order": 5},
    {"role_id": 1495468805881729144, "label": "Play by Post", "emoji": "\u2328\ufe0f", "style": "blurple", "order": 6},
]

BUTTON_STYLE_OPTIONS = [
    ("Blurple", "blurple", nextcord.ButtonStyle.primary),
    ("Gray", "gray", nextcord.ButtonStyle.secondary),
    ("Green", "green", nextcord.ButtonStyle.success),
    ("Red", "red", nextcord.ButtonStyle.danger),
]
BUTTON_STYLE_LABELS = {value: label for label, value, _style in BUTTON_STYLE_OPTIONS}
BUTTON_STYLE_VALUES = {value: int(style.value) for _label, value, style in BUTTON_STYLE_OPTIONS}

ACTION_OPTIONS = [
    ("Add a Role", "add_role", "Add a new reaction role button to the panel."),
    ("Manage a Role", "manage_role", "Edit an existing button's label, emoji, or color."),
    ("Remove a Role", "remove_role", "Delete a button from the panel."),
    ("Change Button Order", "reorder_roles", "Reorder buttons while keeping the five-per-row layout."),
    ("Change Embed Text", "edit_embed_text", "Edit the panel title and description."),
]


def build_text(content: str) -> dict:
    text = str(content or "")
    if not text:
        text = " "
    return {"type": 10, "content": text}


def build_interactive_button(label: str, custom_id: str, style: int, *, disabled: bool = False, emoji: str | None = None) -> dict:
    payload = {
        "type": 2,
        "style": style,
        "label": label[:80],
        "custom_id": custom_id,
    }
    if disabled:
        payload["disabled"] = True
    if emoji:
        payload["emoji"] = {"name": emoji}
    return payload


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
        "placeholder": placeholder[:150],
        "min_values": min_values,
        "max_values": max_values,
        "options": options[:25],
    }
    if disabled:
        payload["disabled"] = True
    return payload


def build_role_select(
    custom_id: str,
    placeholder: str,
    *,
    disabled: bool = False,
    selected_role_id: int | None = None,
) -> dict:
    payload = {
        "type": 6,
        "custom_id": custom_id,
        "placeholder": placeholder[:150],
        "min_values": 1,
        "max_values": 1,
    }
    if disabled:
        payload["disabled"] = True
    if selected_role_id:
        payload["default_values"] = [{"id": str(int(selected_role_id)), "type": "role"}]
    return payload


def build_separator() -> dict:
    return {"type": 14, "divider": True, "spacing": 1}


def _style_label(style_key: str) -> str:
    return BUTTON_STYLE_LABELS.get(str(style_key or "").strip().lower(), "Blurple")


def _style_value(style_key: str) -> int:
    return BUTTON_STYLE_VALUES.get(str(style_key or "").strip().lower(), int(nextcord.ButtonStyle.primary.value))


def _default_config() -> dict:
    return {
        "title": PANEL_TITLE,
        "description": PANEL_DESCRIPTION,
        "buttons": [dict(entry) for entry in DEFAULT_ROLE_BUTTONS],
        "panel_message_id": 0,
        "panel_channel_id": TITLE_ASSIGNMENT_CHANNEL_ID,
    }


def _normalize_button_entries(buttons: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    seen_role_ids: set[int] = set()
    pending = sorted(
        [dict(entry) for entry in list(buttons or [])],
        key=lambda entry: int(entry.get("order", 0) or 0),
    )
    for index, entry in enumerate(pending):
        try:
            role_id = int(entry.get("role_id", 0) or 0)
        except Exception:
            continue
        if role_id <= 0 or role_id in seen_role_ids:
            continue
        label = str(entry.get("label", "") or "").strip()
        emoji = str(entry.get("emoji", "") or "").strip()
        style_key = str(entry.get("style", "blurple") or "blurple").strip().lower()
        if not label or not emoji:
            continue
        if style_key not in BUTTON_STYLE_VALUES:
            style_key = "blurple"
        seen_role_ids.add(role_id)
        normalized.append(
            {
                "role_id": role_id,
                "label": label,
                "emoji": emoji,
                "style": style_key,
                "order": index,
            }
        )
    return normalized


def load_panel_config() -> dict:
    config = _default_config()
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if isinstance(raw, dict):
            config["title"] = str(raw.get("title", config["title"]) or config["title"]).strip() or config["title"]
            config["description"] = str(raw.get("description", config["description"]) or config["description"]).strip() or config["description"]
            config["buttons"] = _normalize_button_entries(raw.get("buttons") or config["buttons"])
            config["panel_message_id"] = int(raw.get("panel_message_id", 0) or 0)
            config["panel_channel_id"] = int(raw.get("panel_channel_id", TITLE_ASSIGNMENT_CHANNEL_ID) or TITLE_ASSIGNMENT_CHANNEL_ID)
    except Exception:
        config["buttons"] = _normalize_button_entries(config["buttons"])
    if not config["buttons"]:
        config["buttons"] = _normalize_button_entries(DEFAULT_ROLE_BUTTONS)
    return config


def save_panel_config(config: dict):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    payload = {
        "title": str(config.get("title", PANEL_TITLE) or PANEL_TITLE).strip() or PANEL_TITLE,
        "description": str(config.get("description", PANEL_DESCRIPTION) or PANEL_DESCRIPTION).strip() or PANEL_DESCRIPTION,
        "buttons": _normalize_button_entries(config.get("buttons") or []),
        "panel_message_id": int(config.get("panel_message_id", 0) or 0),
        "panel_channel_id": int(config.get("panel_channel_id", TITLE_ASSIGNMENT_CHANNEL_ID) or TITLE_ASSIGNMENT_CHANNEL_ID),
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


class RulesConfirmationButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Confirm",
            emoji="\u2705",
            style=nextcord.ButtonStyle.success,
            custom_id=f"rulesconfirmation:{RULES_CONFIRMATION_ROLE_ID}",
        )
        self.role_id = RULES_CONFIRMATION_ROLE_ID

    async def callback(self, interaction: nextcord.Interaction):
        member = interaction.user if isinstance(interaction.user, nextcord.Member) else None
        if member is None or interaction.guild is None:
            await interaction.response.send_message("This panel can only be used in a server.", ephemeral=True)
            return

        role = interaction.guild.get_role(self.role_id)
        if role is None:
            await interaction.response.send_message("That role could not be found.", ephemeral=True)
            return

        try:
            if role not in member.roles:
                await member.add_roles(role, reason="Rules confirmation self-assigned role")
            await interaction.response.send_message(f"Confirmed. You now have {role.mention}.", ephemeral=True)
        except nextcord.Forbidden:
            await interaction.response.send_message("I do not have permission to change that role.", ephemeral=True)
        except Exception:
            await interaction.response.send_message("Something went wrong while updating that role.", ephemeral=True)


class RulesConfirmationView(nextcord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(RulesConfirmationButton())


class ReactionRoleLauncherButton(nextcord.ui.Button):
    def __init__(self, owner_id: int):
        super().__init__(
            label="Open Reaction Role Manager",
            style=nextcord.ButtonStyle.success,
            custom_id=f"titleassignment:launcher:{owner_id}",
        )
        self.owner_id = int(owner_id)

    async def callback(self, interaction: nextcord.Interaction):
        view = self.view
        if not isinstance(view, ReactionRoleLauncherView):
            await interaction.response.send_message("This launcher is no longer active.", ephemeral=True)
            return
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This launcher is only for the person who opened it.", ephemeral=True)
            return
        await view.cog.open_manager_panel(interaction)
        if view.message:
            try:
                await view.message.delete()
            except Exception:
                pass
        self.disabled = True
        view.stop()


class ReactionRoleLauncherView(nextcord.ui.View):
    def __init__(self, cog: "TitleAssignmentCog", owner_id: int):
        super().__init__(timeout=45)
        self.cog = cog
        self.owner_id = int(owner_id)
        self.message: Optional[nextcord.Message] = None
        self.add_item(ReactionRoleLauncherButton(owner_id))

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.delete()
            except Exception:
                pass


class ReactionRoleButtonTextModal(nextcord.ui.Modal):
    def __init__(self, cog: "TitleAssignmentCog", panel_id: str, *, default_label: str = "", default_emoji: str = ""):
        super().__init__(title="Button Text")
        self.cog = cog
        self.panel_id = str(panel_id)
        self.label_input = nextcord.ui.TextInput(
            label="Button Label",
            default_value=str(default_label or "")[:80],
            placeholder="Enter the button label",
            required=True,
            max_length=80,
        )
        self.emoji_input = nextcord.ui.TextInput(
            label="Button Emoji",
            default_value=str(default_emoji or "")[:32],
            placeholder="Enter the button emoji",
            required=True,
            max_length=32,
        )
        self.add_item(self.label_input)
        self.add_item(self.emoji_input)

    async def callback(self, interaction: nextcord.Interaction):
        panel_state = self.cog.manager_states.get(self.panel_id)
        if not panel_state or interaction.user.id != int(panel_state.get("requester_id", 0) or 0):
            await interaction.response.send_message("This manager is no longer active.", ephemeral=True)
            return
        panel_state["button_label"] = str(self.label_input.value or "").strip()
        panel_state["button_emoji"] = str(self.emoji_input.value or "").strip()
        await interaction.response.defer(ephemeral=True)
        await self.cog.refresh_manager_panel(self.panel_id)


class ReactionRoleEmbedTextModal(nextcord.ui.Modal):
    def __init__(self, cog: "TitleAssignmentCog", panel_id: str, *, default_title: str = "", default_description: str = ""):
        super().__init__(title="Embed Text")
        self.cog = cog
        self.panel_id = str(panel_id)
        self.title_input = nextcord.ui.TextInput(
            label="Embed Title",
            default_value=str(default_title or "")[:256],
            placeholder="Enter the panel title",
            required=True,
            max_length=256,
        )
        self.description_input = nextcord.ui.TextInput(
            label="Embed Description",
            default_value=str(default_description or "")[:4000],
            placeholder="Enter the panel description",
            required=True,
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.title_input)
        self.add_item(self.description_input)

    async def callback(self, interaction: nextcord.Interaction):
        panel_state = self.cog.manager_states.get(self.panel_id)
        if not panel_state or interaction.user.id != int(panel_state.get("requester_id", 0) or 0):
            await interaction.response.send_message("This manager is no longer active.", ephemeral=True)
            return
        config = load_panel_config()
        config["title"] = str(self.title_input.value or "").strip() or PANEL_TITLE
        config["description"] = str(self.description_input.value or "").strip() or PANEL_DESCRIPTION
        save_panel_config(config)
        panel_state["selected_action"] = ""
        await interaction.response.defer(ephemeral=True)
        await self.cog.refresh_manager_panel(self.panel_id)


class TitleAssignmentCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._persistent_view_registered = False
        self._http_session: Optional[aiohttp.ClientSession] = None
        self.manager_states: dict[str, dict] = {}

    def can_post_panel(self, member: nextcord.Member) -> bool:
        return any(role.id == DIRECTOR_ROLE_ID for role in member.roles)

    async def cog_load(self):
        if not self._persistent_view_registered:
            self.bot.add_view(RulesConfirmationView())
            self._persistent_view_registered = True

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._persistent_view_registered:
            self.bot.add_view(RulesConfirmationView())
            self._persistent_view_registered = True

    def cog_unload(self):
        session = self._http_session
        self._http_session = None
        if session is not None and not session.closed:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(session.close())
            except RuntimeError:
                pass

    @staticmethod
    def _mark_interaction_responded(interaction: nextcord.Interaction):
        try:
            interaction.response._responded = True
        except Exception:
            pass

    async def get_http_session(self) -> aiohttp.ClientSession:
        session = self._http_session
        if session is None or session.closed:
            self._http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))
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
                raise RuntimeError(f"Reaction role response failed: {response.status} {body}")
        self._mark_interaction_responded(interaction)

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
                raise RuntimeError(f"Reaction role update failed: {response.status} {body}")
        self._mark_interaction_responded(interaction)

    async def edit_components_v2_original_response(
        self,
        *,
        application_id: int,
        interaction_token: str,
        components: list[dict],
        ephemeral: bool = False,
    ):
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction_token}/messages/@original"
        payload = {
            "flags": IS_COMPONENTS_V2 | (64 if ephemeral else 0),
            "components": components,
        }
        session = await self.get_http_session()
        async with session.patch(url, json=payload) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Reaction role original edit failed: {response.status} {body}")

    async def delete_components_v2_original_response(
        self,
        *,
        application_id: int,
        interaction_token: str,
    ):
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction_token}/messages/@original"
        session = await self.get_http_session()
        async with session.delete(url) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Reaction role original delete failed: {response.status} {body}")

    async def create_or_edit_channel_message(
        self,
        *,
        channel_id: int,
        message_id: int,
        components: list[dict],
    ) -> dict:
        token = getattr(getattr(self.bot, "http", None), "token", None)
        if not token:
            raise RuntimeError("Bot token was not available for reaction role message publish.")
        session = await self.get_http_session()
        headers = {
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
        }
        payload = {
            "flags": IS_COMPONENTS_V2,
            "content": "",
            "embeds": [],
            "attachments": [],
            "components": components,
        }
        if message_id:
            url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
            async with session.patch(url, json=payload, headers=headers) as response:
                body = await response.json(content_type=None)
                if response.status not in {200, 204}:
                    raise RuntimeError(f"Reaction role message edit failed: {response.status} {body}")
                return body if isinstance(body, dict) else {}
        url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
        async with session.post(url, json=payload, headers=headers) as response:
            body = await response.json(content_type=None)
            if response.status not in {200, 204}:
                raise RuntimeError(f"Reaction role message create failed: {response.status} {body}")
            return body if isinstance(body, dict) else {}

    def build_rules_embed(self) -> nextcord.Embed:
        embed = nextcord.Embed(
            title="RULES CONFIRMATION",
            description=(
                "By selecting the option below, I confirm that I've read the rules and am not a filthy robot. "
                "Also, I promise to be a cool person."
            ),
            color=EMBED_COLOR,
        )
        embed.set_thumbnail(url=TITLE_ASSIGNMENT_ICON_URL)
        embed.set_footer(text="Federal Bureau of Control // Intake & Conduct Confirmation")
        return embed

    async def get_target_channel(self, guild: nextcord.Guild | None, channel_id: int):
        if guild is None:
            return None
        target_channel = guild.get_channel(channel_id)
        if target_channel is None:
            try:
                target_channel = await guild.fetch_channel(channel_id)
            except Exception:
                target_channel = None
        return target_channel

    def _new_manager_id(self) -> str:
        return f"rrm_{nextcord.utils.utcnow().timestamp():.6f}_{id(self) % 1000}"

    def _button_summary_line(self, entry: dict, guild: nextcord.Guild | None = None, *, include_order: bool = True) -> str:
        role_id = int(entry.get("role_id", 0) or 0)
        role_name = f"<@&{role_id}>"
        if guild is not None:
            role = guild.get_role(role_id)
            if role is not None:
                role_name = role.name
        order_prefix = f"{int(entry.get('order', 0) or 0) + 1}. " if include_order else ""
        style_text = _style_label(str(entry.get("style", "blurple")))
        row_number = (int(entry.get("order", 0) or 0) // 5) + 1
        return (
            f"{order_prefix}`{str(entry.get('label', '')).strip()}` {str(entry.get('emoji', '')).strip()} "
            f"- {role_name} - {style_text} - Row {row_number}"
        )

    def build_live_panel_components(self, config: dict) -> list[dict]:
        buttons = _normalize_button_entries(config.get("buttons") or [])
        lines = [
            f"# {str(config.get('title', PANEL_TITLE) or PANEL_TITLE).strip()}",
            str(config.get("description", PANEL_DESCRIPTION) or PANEL_DESCRIPTION).strip(),
        ]
        children: list[dict] = [build_text("\n\n".join(lines))]
        if buttons:
            children.append(build_separator())
        for start in range(0, len(buttons), 5):
            row_entries = buttons[start : start + 5]
            children.append(
                {
                    "type": 1,
                    "components": [
                        build_interactive_button(
                            str(entry.get("label", "")).strip(),
                            f"titleassignment:toggle:{int(entry.get('role_id', 0) or 0)}",
                            _style_value(str(entry.get("style", "blurple"))),
                            emoji=str(entry.get("emoji", "")).strip() or None,
                        )
                        for entry in row_entries
                    ],
                }
            )
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def build_manager_components(self, panel_id: str, guild: nextcord.Guild | None) -> list[dict]:
        panel_state = self.manager_states.get(panel_id) or {}
        config = load_panel_config()
        buttons = _normalize_button_entries(config.get("buttons") or [])
        action_key = str(panel_state.get("selected_action", "") or "").strip()
        title = str(config.get("title", PANEL_TITLE) or PANEL_TITLE).strip()
        description = str(config.get("description", PANEL_DESCRIPTION) or PANEL_DESCRIPTION).strip()
        preview_lines = [
            "# REACTION ROLE MANAGER",
            "",
            "**Preview Message**",
            f"Title: `{title}`",
            f"Description: {description}",
            "",
            "**Configured Buttons**",
        ]
        if buttons:
            preview_lines.extend(self._button_summary_line(entry, guild) for entry in buttons)
        else:
            preview_lines.append("No reaction role buttons are configured yet.")
        preview_lines.extend(
            [
                "",
                "**Confirm Behavior**",
                "If no action is selected, `Confirm` publishes the current panel to the reaction-role channel.",
                "If an action is selected, `Confirm` opens that management flow.",
            ]
        )
        children: list[dict] = [
            build_text("\n".join(preview_lines)),
            build_separator(),
            {
                "type": 1,
                "components": [
                    build_string_select(
                        f"titleassignment:manage:action:{panel_id}",
                        "Manage Reaction Roles...",
                        [
                            {
                                "label": label,
                                "value": value,
                                "description": helper,
                                **({"default": True} if value == action_key else {}),
                            }
                            for label, value, helper in ACTION_OPTIONS
                        ],
                    )
                ],
            },
            {
                "type": 1,
                "components": [
                    build_interactive_button("Confirm", f"titleassignment:manage:confirm:{panel_id}", int(nextcord.ButtonStyle.success.value)),
                    build_interactive_button("Cancel", f"titleassignment:manage:cancel:{panel_id}", int(nextcord.ButtonStyle.danger.value)),
                ],
            },
        ]
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def build_role_editor_components(self, panel_id: str, guild: nextcord.Guild, *, mode: str) -> list[dict]:
        panel_state = self.manager_states.get(panel_id) or {}
        current_role_id = int(panel_state.get("selected_role_id", 0) or 0)
        current_style = str(panel_state.get("selected_style", "blurple") or "blurple").strip().lower()
        label_value = str(panel_state.get("button_label", "") or "").strip()
        emoji_value = str(panel_state.get("button_emoji", "") or "").strip()
        mode_title = "Add a Role" if mode == "add" else "Manage a Role"
        if mode == "manage" and current_role_id:
            for entry in load_panel_config().get("buttons", []):
                if int(entry.get("role_id", 0) or 0) == current_role_id:
                    label_value = label_value or str(entry.get("label", "")).strip()
                    emoji_value = emoji_value or str(entry.get("emoji", "")).strip()
                    current_style = current_style or str(entry.get("style", "blurple")).strip().lower()
                    break
        role_name = "Not selected"
        role = guild.get_role(current_role_id)
        if role is not None:
            role_name = role.name
        lines = [
            f"# {mode_title.upper()}",
            "",
            f"**Selected Role:** {role_name}",
            f"**Button Color:** {_style_label(current_style)}",
            f"**Button Label:** `{label_value or 'Not set'}`",
            f"**Button Emoji:** `{emoji_value or 'Not set'}`",
        ]
        if mode == "manage":
            lines.append("")
            lines.append("Pick an existing configured role, adjust the color, and use the form button to edit label or emoji.")
        else:
            lines.append("")
            lines.append("Choose a server role, pick a color, and use the form button to set the required button text.")
        config = load_panel_config()
        managed_role_options = [
            {
                "label": str(entry.get("label", "")).strip()[:100],
                "value": str(int(entry.get("role_id", 0) or 0)),
                "description": str(guild.get_role(int(entry.get("role_id", 0) or 0)).name if guild.get_role(int(entry.get("role_id", 0) or 0)) else entry.get("label", ""))[:100],
                **({"default": True} if int(entry.get("role_id", 0) or 0) == current_role_id else {}),
            }
            for entry in _normalize_button_entries(config.get("buttons") or [])
        ]
        role_picker = (
            build_string_select(
                f"titleassignment:manage:pick_existing:{panel_id}",
                "Select Configured Role...",
                managed_role_options,
                disabled=not managed_role_options,
            )
            if mode == "manage"
            else build_role_select(
                f"titleassignment:manage:role_select:{panel_id}",
                "Select a Role...",
                selected_role_id=current_role_id or None,
            )
        )
        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {"type": 1, "components": [role_picker]},
            {
                "type": 1,
                "components": [
                    build_string_select(
                        f"titleassignment:manage:style:{panel_id}",
                        "Select Button Color...",
                        [
                            {
                                "label": label,
                                "value": value,
                                "description": f"Use the {label.lower()} button style.",
                                **({"default": True} if value == current_style else {}),
                            }
                            for label, value, _style in BUTTON_STYLE_OPTIONS
                        ],
                    )
                ],
            },
            {
                "type": 1,
                "components": [
                    build_interactive_button("Set Button Text", f"titleassignment:manage:text_modal:{panel_id}", int(nextcord.ButtonStyle.primary.value)),
                    build_interactive_button(
                        "Submit",
                        f"titleassignment:manage:save_role:{panel_id}",
                        int(nextcord.ButtonStyle.success.value),
                        disabled=not (current_role_id and label_value and emoji_value),
                    ),
                    build_interactive_button("Cancel", f"titleassignment:manage:back:{panel_id}", int(nextcord.ButtonStyle.danger.value)),
                ],
            },
        ]
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def build_remove_role_components(self, panel_id: str, guild: nextcord.Guild) -> list[dict]:
        panel_state = self.manager_states.get(panel_id) or {}
        current_role_id = int(panel_state.get("selected_role_id", 0) or 0)
        config = load_panel_config()
        options = []
        for entry in _normalize_button_entries(config.get("buttons") or []):
            role_id = int(entry.get("role_id", 0) or 0)
            role = guild.get_role(role_id)
            options.append(
                {
                    "label": str(entry.get("label", "")).strip()[:100],
                    "value": str(role_id),
                    "description": str(role.name if role else role_id)[:100],
                    **({"default": True} if role_id == current_role_id else {}),
                }
            )
        selected_role_name = "Not selected"
        if current_role_id:
            role = guild.get_role(current_role_id)
            selected_role_name = role.name if role else str(current_role_id)
        lines = [
            "# REMOVE A ROLE",
            "",
            f"**Selected Button:** {selected_role_name}",
            "",
            "Choose the configured role button you want to delete from the panel.",
        ]
        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {"type": 1, "components": [build_string_select(f"titleassignment:manage:pick_existing:{panel_id}", "Select Configured Role...", options, disabled=not options)]},
            {
                "type": 1,
                "components": [
                    build_interactive_button("Remove", f"titleassignment:manage:remove_role:{panel_id}", int(nextcord.ButtonStyle.success.value), disabled=not bool(current_role_id)),
                    build_interactive_button("Cancel", f"titleassignment:manage:back:{panel_id}", int(nextcord.ButtonStyle.danger.value)),
                ],
            },
        ]
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def build_reorder_components(self, panel_id: str, guild: nextcord.Guild) -> list[dict]:
        panel_state = self.manager_states.get(panel_id) or {}
        current_role_id = int(panel_state.get("selected_role_id", 0) or 0)
        current_position = int(panel_state.get("selected_position", 0) or 0)
        config = load_panel_config()
        buttons = _normalize_button_entries(config.get("buttons") or [])
        role_options = []
        for entry in buttons:
            role_id = int(entry.get("role_id", 0) or 0)
            role = guild.get_role(role_id)
            role_options.append(
                {
                    "label": str(entry.get("label", "")).strip()[:100],
                    "value": str(role_id),
                    "description": str(role.name if role else role_id)[:100],
                    **({"default": True} if role_id == current_role_id else {}),
                }
            )
        position_options = [
            {
                "label": f"Position {index + 1}",
                "value": str(index),
                "description": f"Move the selected button to slot {index + 1}.",
                **({"default": True} if index == current_position else {}),
            }
            for index in range(len(buttons))
        ]
        selected_name = "Not selected"
        role = guild.get_role(current_role_id)
        if role is not None:
            selected_name = role.name
        lines = [
            "# CHANGE BUTTON ORDER",
            "",
            f"**Selected Button:** {selected_name}",
            f"**Target Position:** {current_position + 1 if buttons else 0}",
            "",
            "Buttons are laid out in order and automatically wrapped to five per row.",
        ]
        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {"type": 1, "components": [build_string_select(f"titleassignment:manage:pick_existing:{panel_id}", "Select Configured Role...", role_options, disabled=not role_options)]},
            {"type": 1, "components": [build_string_select(f"titleassignment:manage:position:{panel_id}", "Select Target Position...", position_options, disabled=not position_options)]},
            {
                "type": 1,
                "components": [
                    build_interactive_button("Save Order", f"titleassignment:manage:save_order:{panel_id}", int(nextcord.ButtonStyle.success.value), disabled=not bool(role_options)),
                    build_interactive_button("Cancel", f"titleassignment:manage:back:{panel_id}", int(nextcord.ButtonStyle.danger.value)),
                ],
            },
        ]
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def build_embed_text_components(self, panel_id: str) -> list[dict]:
        config = load_panel_config()
        lines = [
            "# CHANGE EMBED TEXT",
            "",
            f"**Title:** `{str(config.get('title', PANEL_TITLE)).strip()}`",
            f"**Description:** {str(config.get('description', PANEL_DESCRIPTION)).strip()}",
            "",
            "Open the form to update the panel title and description.",
        ]
        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {
                "type": 1,
                "components": [
                    build_interactive_button("Edit Embed Text", f"titleassignment:manage:embed_modal:{panel_id}", int(nextcord.ButtonStyle.primary.value)),
                    build_interactive_button("Back", f"titleassignment:manage:back:{panel_id}", int(nextcord.ButtonStyle.danger.value)),
                ],
            },
        ]
        return [{"type": 17, "accent_color": EMBED_COLOR, "components": children}]

    def components_for_panel(self, panel_id: str, guild: nextcord.Guild | None) -> list[dict]:
        panel_state = self.manager_states.get(panel_id) or {}
        mode = str(panel_state.get("mode", "main") or "main")
        if mode == "add" and guild is not None:
            return self.build_role_editor_components(panel_id, guild, mode="add")
        if mode == "manage" and guild is not None:
            return self.build_role_editor_components(panel_id, guild, mode="manage")
        if mode == "remove" and guild is not None:
            return self.build_remove_role_components(panel_id, guild)
        if mode == "reorder" and guild is not None:
            return self.build_reorder_components(panel_id, guild)
        if mode == "edit_embed":
            return self.build_embed_text_components(panel_id)
        return self.build_manager_components(panel_id, guild)

    async def refresh_manager_panel(self, panel_id: str):
        panel_state = self.manager_states.get(panel_id)
        if not panel_state:
            return
        guild = self.bot.get_guild(int(panel_state.get("guild_id", 0) or 0))
        components = self.components_for_panel(panel_id, guild)
        await self.edit_components_v2_original_response(
            application_id=int(panel_state.get("application_id", 0) or 0),
            interaction_token=str(panel_state.get("response_token", "") or "").strip(),
            components=components,
            ephemeral=True,
        )

    async def close_manager_panel(self, panel_id: str):
        panel_state = self.manager_states.pop(panel_id, None)
        if not panel_state:
            return
        await self.delete_components_v2_original_response(
            application_id=int(panel_state.get("application_id", 0) or 0),
            interaction_token=str(panel_state.get("response_token", "") or "").strip(),
        )

    async def publish_reaction_role_panel(self, guild: nextcord.Guild) -> dict:
        config = load_panel_config()
        target_channel = await self.get_target_channel(guild, int(config.get("panel_channel_id", TITLE_ASSIGNMENT_CHANNEL_ID) or TITLE_ASSIGNMENT_CHANNEL_ID))
        if target_channel is None:
            raise RuntimeError("The reaction-role channel could not be found.")
        result = await self.create_or_edit_channel_message(
            channel_id=target_channel.id,
            message_id=int(config.get("panel_message_id", 0) or 0),
            components=self.build_live_panel_components(config),
        )
        new_message_id = int(result.get("id", 0) or 0)
        if new_message_id:
            config["panel_message_id"] = new_message_id
            config["panel_channel_id"] = target_channel.id
            save_panel_config(config)
        return result

    async def open_manager_panel(self, interaction: nextcord.Interaction):
        member = interaction.user if isinstance(interaction.user, nextcord.Member) else None
        if member is None or interaction.guild is None or not self.can_post_panel(member):
            await interaction.response.send_message("Only Directors can manage this panel.", ephemeral=True)
            return
        panel_id = self._new_manager_id()
        self.manager_states[panel_id] = {
            "requester_id": interaction.user.id,
            "guild_id": interaction.guild.id,
            "mode": "main",
            "selected_action": "",
            "selected_role_id": 0,
            "selected_style": "blurple",
            "button_label": "",
            "button_emoji": "",
            "selected_position": 0,
            "application_id": int(getattr(interaction, "application_id", 0) or 0),
            "response_token": str(interaction.token or "").strip(),
        }
        if not interaction.response.is_done():
            await self.send_components_v2_response(
                interaction,
                components=self.build_manager_components(panel_id, interaction.guild),
                ephemeral=True,
            )

    def _apply_selected_action_mode(self, panel_state: dict):
        action_key = str(panel_state.get("selected_action", "") or "").strip()
        panel_state["selected_role_id"] = 0
        panel_state["selected_style"] = "blurple"
        panel_state["button_label"] = ""
        panel_state["button_emoji"] = ""
        panel_state["selected_position"] = 0
        if action_key == "add_role":
            panel_state["mode"] = "add"
        elif action_key == "manage_role":
            panel_state["mode"] = "manage"
        elif action_key == "remove_role":
            panel_state["mode"] = "remove"
        elif action_key == "reorder_roles":
            panel_state["mode"] = "reorder"
        elif action_key == "edit_embed_text":
            panel_state["mode"] = "edit_embed"
        else:
            panel_state["mode"] = "main"

    @nextcord.slash_command(name="reaction-roles", description="Manage the reaction role panel.")
    async def reaction_roles_command(self, interaction: nextcord.Interaction):
        await self.open_manager_panel(interaction)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: nextcord.Interaction):
        data = getattr(interaction, "data", None) or {}
        custom_id = str(data.get("custom_id", "") or "").strip()
        if custom_id.startswith("titleassignment:toggle:"):
            await self.handle_reaction_role_toggle(interaction, custom_id)
            return
        if custom_id.startswith("titleassignment:manage:"):
            await self.handle_manager_component(interaction, custom_id, data)

    async def handle_reaction_role_toggle(self, interaction: nextcord.Interaction, custom_id: str):
        member = interaction.user if isinstance(interaction.user, nextcord.Member) else None
        if member is None or interaction.guild is None:
            await interaction.response.send_message("This panel can only be used in a server.", ephemeral=True)
            return
        try:
            role_id = int(custom_id.rsplit(":", 1)[-1])
        except Exception:
            await interaction.response.send_message("That reaction role could not be resolved.", ephemeral=True)
            return
        role = interaction.guild.get_role(role_id)
        if role is None:
            await interaction.response.send_message("That role could not be found.", ephemeral=True)
            return
        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Self-assigned role toggle")
                await interaction.response.send_message(f"Removed {role.mention}.", ephemeral=True)
            else:
                await member.add_roles(role, reason="Self-assigned role toggle")
                await interaction.response.send_message(f"Added {role.mention}.", ephemeral=True)
        except nextcord.Forbidden:
            await interaction.response.send_message("I do not have permission to change that role.", ephemeral=True)
        except Exception:
            await interaction.response.send_message("Something went wrong while updating that role.", ephemeral=True)

    async def handle_manager_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        parts = custom_id.split(":")
        if len(parts) < 4:
            await interaction.response.send_message("This manager control is invalid.", ephemeral=True)
            return
        action = parts[2]
        panel_id = parts[3]
        panel_state = self.manager_states.get(panel_id)
        if not panel_state:
            await interaction.response.send_message("This reaction role manager is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0) or 0):
            await interaction.response.send_message("This reaction role manager belongs to someone else.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("This manager can only be used in a server.", ephemeral=True)
            return

        values = list(data.get("values") or [])

        if action == "action":
            panel_state["selected_action"] = str(values[0] if values else "").strip()
            await self.update_components_v2_message(
                interaction,
                components=self.build_manager_components(panel_id, guild),
            )
            return

        if action == "confirm":
            selected_action = str(panel_state.get("selected_action", "") or "").strip()
            if not selected_action:
                await interaction.response.defer(ephemeral=True)
                await self.publish_reaction_role_panel(guild)
                await self.close_manager_panel(panel_id)
                return
            self._apply_selected_action_mode(panel_state)
            await self.update_components_v2_message(
                interaction,
                components=self.components_for_panel(panel_id, guild),
            )
            return

        if action == "cancel":
            await interaction.response.defer(ephemeral=True)
            await self.close_manager_panel(panel_id)
            return

        if action == "back":
            panel_state["mode"] = "main"
            panel_state["selected_action"] = ""
            panel_state["selected_role_id"] = 0
            panel_state["selected_position"] = 0
            await self.update_components_v2_message(
                interaction,
                components=self.build_manager_components(panel_id, guild),
            )
            return

        if action == "role_select":
            panel_state["selected_role_id"] = int(values[0]) if values else 0
            await self.update_components_v2_message(
                interaction,
                components=self.components_for_panel(panel_id, guild),
            )
            return

        if action == "pick_existing":
            panel_state["selected_role_id"] = int(values[0]) if values else 0
            await self.update_components_v2_message(
                interaction,
                components=self.components_for_panel(panel_id, guild),
            )
            return

        if action == "style":
            panel_state["selected_style"] = str(values[0] if values else "blurple").strip().lower() or "blurple"
            await self.update_components_v2_message(
                interaction,
                components=self.components_for_panel(panel_id, guild),
            )
            return

        if action == "text_modal":
            default_label = str(panel_state.get("button_label", "") or "").strip()
            default_emoji = str(panel_state.get("button_emoji", "") or "").strip()
            if panel_state.get("mode") == "manage":
                for entry in load_panel_config().get("buttons", []):
                    if int(entry.get("role_id", 0) or 0) == int(panel_state.get("selected_role_id", 0) or 0):
                        default_label = default_label or str(entry.get("label", "")).strip()
                        default_emoji = default_emoji or str(entry.get("emoji", "")).strip()
                        break
            modal = ReactionRoleButtonTextModal(
                self,
                panel_id,
                default_label=default_label,
                default_emoji=default_emoji,
            )
            await interaction.response.send_modal(modal)
            return

        if action == "embed_modal":
            config = load_panel_config()
            modal = ReactionRoleEmbedTextModal(
                self,
                panel_id,
                default_title=str(config.get("title", PANEL_TITLE) or PANEL_TITLE),
                default_description=str(config.get("description", PANEL_DESCRIPTION) or PANEL_DESCRIPTION),
            )
            await interaction.response.send_modal(modal)
            return

        if action == "save_role":
            role_id = int(panel_state.get("selected_role_id", 0) or 0)
            label = str(panel_state.get("button_label", "") or "").strip()
            emoji = str(panel_state.get("button_emoji", "") or "").strip()
            style_key = str(panel_state.get("selected_style", "blurple") or "blurple").strip().lower()
            if not role_id or not label or not emoji:
                await interaction.response.send_message("Select a role and fill out both button text fields first.", ephemeral=True)
                return
            config = load_panel_config()
            buttons = _normalize_button_entries(config.get("buttons") or [])
            replaced = False
            for entry in buttons:
                if int(entry.get("role_id", 0) or 0) == role_id:
                    entry["label"] = label
                    entry["emoji"] = emoji
                    entry["style"] = style_key
                    replaced = True
                    break
            if not replaced:
                buttons.append(
                    {
                        "role_id": role_id,
                        "label": label,
                        "emoji": emoji,
                        "style": style_key,
                        "order": len(buttons),
                    }
                )
            config["buttons"] = _normalize_button_entries(buttons)
            save_panel_config(config)
            panel_state["mode"] = "main"
            panel_state["selected_action"] = ""
            panel_state["selected_role_id"] = 0
            panel_state["button_label"] = ""
            panel_state["button_emoji"] = ""
            panel_state["selected_style"] = "blurple"
            await self.update_components_v2_message(
                interaction,
                components=self.build_manager_components(panel_id, guild),
            )
            return

        if action == "remove_role":
            role_id = int(panel_state.get("selected_role_id", 0) or 0)
            config = load_panel_config()
            buttons = [
                entry
                for entry in _normalize_button_entries(config.get("buttons") or [])
                if int(entry.get("role_id", 0) or 0) != role_id
            ]
            config["buttons"] = _normalize_button_entries(buttons)
            save_panel_config(config)
            panel_state["mode"] = "main"
            panel_state["selected_action"] = ""
            panel_state["selected_role_id"] = 0
            await self.update_components_v2_message(
                interaction,
                components=self.build_manager_components(panel_id, guild),
            )
            return

        if action == "position":
            panel_state["selected_position"] = int(values[0]) if values else 0
            await self.update_components_v2_message(
                interaction,
                components=self.components_for_panel(panel_id, guild),
            )
            return

        if action == "save_order":
            role_id = int(panel_state.get("selected_role_id", 0) or 0)
            target_position = int(panel_state.get("selected_position", 0) or 0)
            config = load_panel_config()
            buttons = _normalize_button_entries(config.get("buttons") or [])
            moving_index = next((index for index, entry in enumerate(buttons) if int(entry.get("role_id", 0) or 0) == role_id), None)
            if moving_index is None:
                await interaction.response.send_message("Select a configured role first.", ephemeral=True)
                return
            entry = buttons.pop(int(moving_index))
            target_position = max(0, min(target_position, len(buttons)))
            buttons.insert(target_position, entry)
            config["buttons"] = _normalize_button_entries(buttons)
            save_panel_config(config)
            panel_state["mode"] = "main"
            panel_state["selected_action"] = ""
            panel_state["selected_role_id"] = 0
            panel_state["selected_position"] = 0
            await self.update_components_v2_message(
                interaction,
                components=self.build_manager_components(panel_id, guild),
            )
            return

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot or message.guild is None:
            return

        content = (message.content or "").strip().lower()
        if content not in {"?reaction-roles", "?rules-confirm"}:
            return

        member = message.author if isinstance(message.author, nextcord.Member) else None
        if member is None or not self.can_post_panel(member):
            try:
                warning = await message.channel.send("Only Directors can post this panel.")
                await warning.delete(delay=5)
            except Exception:
                pass
            return

        if content == "?reaction-roles":
            try:
                await message.delete()
            except Exception:
                pass
            launcher = ReactionRoleLauncherView(self, member.id)
            helper = await message.channel.send(
                f"{member.mention} open the reaction role manager below.",
                view=launcher,
            )
            launcher.message = helper
            return

        target_channel = await self.get_target_channel(message.guild, RULES_CONFIRMATION_CHANNEL_ID)
        if target_channel is None:
            try:
                warning = await message.channel.send("The rules confirmation channel could not be found.")
                await warning.delete(delay=5)
            except Exception:
                pass
            return

        try:
            await message.delete()
        except Exception:
            pass
        await target_channel.send(embed=self.build_rules_embed(), view=RulesConfirmationView())


def setup(bot: commands.Bot):
    bot.add_cog(TitleAssignmentCog(bot))
