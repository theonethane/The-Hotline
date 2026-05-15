from __future__ import annotations

import re
from typing import Optional

import nextcord
from nextcord.ext import commands

from bond_storage import delete_bond_record, get_bond_record, list_bonds, set_bond_tags, set_bond_value, upsert_bond_record
from character_storage import get_character_record, list_character_records, list_owned_characters


EMBED_COLOR = 0xB57EDC
BASIC_BOND_TAGS = ["Partner", "Rival", "Student", "Teacher", "Enemy"]
COMMON_BOND_TAGS = [
    "Friend",
    "Family",
    "Guardian",
    "Protector",
    "Trust",
    "Admiration",
    "Respect",
    "Love",
    "Crush",
    "Fear",
    "Jealousy",
    "Debt",
    "Mentor",
    "Ally",
]
THREAD_LINK_RE = re.compile(r"discord\.com/channels/(\d+)/(\d+)(?:/(\d+))?", re.IGNORECASE)
THREAD_MENTION_RE = re.compile(r"^<#(\d+)>$")
DIGITS_RE = re.compile(r"^(\d+)$")
TAG_EMOJI_MAP = {
    "partner": "🤝",
    "rival": "⚔️",
    "student": "📘",
    "teacher": "🎓",
    "enemy": "💢",
    "friend": "💛",
    "family": "🏠",
    "guardian": "🛡️",
    "protector": "🛡️",
    "trust": "🔒",
    "trusted": "🔒",
    "admiration": "⭐",
    "admire": "⭐",
    "respect": "🎖️",
    "love": "💕",
    "crush": "💘",
    "fear": "😨",
    "jealous": "🟢",
    "jealousy": "🟢",
    "debt": "🪙",
    "mentor": "🧭",
    "ally": "🫶",
}


def parse_thread_id(raw_value: str) -> Optional[int]:
    value = str(raw_value or "").strip()
    if not value:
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


def character_link(record: dict) -> str:
    name = str(record.get("Name", "")).strip() or "Unknown"
    thread_id = parse_thread_id(record.get("Character Thread", ""))
    if thread_id:
        return f"[**{name}**](https://discord.com/channels/1488146586713325689/{thread_id})"
    return f"**{name}**"


def clean_tag_value(raw_value: str) -> str:
    value = str(raw_value or "").strip()
    value = re.sub(r"\s+", "", value)
    return value


def tag_emoji(tag: str) -> str:
    value = str(tag or "").strip().lower()
    if not value:
        return "🏷️"
    if value in TAG_EMOJI_MAP:
        return TAG_EMOJI_MAP[value]
    if "friend" in value:
        return "💛"
    if "rival" in value:
        return "⚔️"
    if "teach" in value:
        return "🎓"
    if "mentor" in value:
        return TAG_EMOJI_MAP.get("mentor", "🧭")
    if "student" in value or "learn" in value:
        return "📘"
    if "enemy" in value or "hate" in value:
        return "💢"
    if "love" in value or "care" in value:
        return "💕"
    if "trust" in value:
        return "🔒"
    if "protect" in value or "guard" in value:
        return "🛡️"
    return "🏷️"


def format_tag_icons(tags: list[str]) -> str:
    icons = [tag_emoji(tag) for tag in tags if str(tag or "").strip()]
    return " ".join(icons)


def format_tag_list(tags: list[str]) -> str:
    formatted = []
    for tag in tags:
        value = str(tag or "").strip()
        if not value:
            continue
        formatted.append(f"{tag_emoji(value)} {value}")
    return ", ".join(formatted)


def format_bond_rank(value: int) -> str:
    rank = max(0, min(3, int(value or 0)))
    if rank <= 0:
        return "0/3"
    return "✪" * rank


class CharacterSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "BondManagerView", names: list[str], placeholder: str):
        options = [nextcord.SelectOption(label=name, value=name) for name in names[:25]]
        if not options:
            options = [nextcord.SelectOption(label="No valid characters", value="__none__")]
        super().__init__(
            placeholder=placeholder,
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )
        self.manager_view = view
        if view.selected_target_name:
            for option in self.options:
                option.default = option.value == view.selected_target_name

    async def callback(self, interaction: nextcord.Interaction):
        value = str(self.values[0])
        self.manager_view.selected_target_name = None if value == "__none__" else value
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class BasicTagSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "BondManagerView"):
        options = [nextcord.SelectOption(label=tag, value=tag) for tag in BASIC_BOND_TAGS]
        super().__init__(
            placeholder="Choose the bond's basic tag...",
            min_values=1,
            max_values=1,
            options=options,
            row=1,
        )
        self.manager_view = view
        if view.selected_basic_tag:
            for option in self.options:
                option.default = option.value == view.selected_basic_tag

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.selected_basic_tag = str(self.values[0] or "").strip() or None
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class TagRemoveSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "BondManagerView", tags: list[str]):
        options = [nextcord.SelectOption(label=tag, value=tag) for tag in tags[:25]]
        super().__init__(
            placeholder="Select a tag to remove...",
            min_values=1,
            max_values=1,
            options=options,
            row=2,
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        target_name = self.manager_view.selected_target_name
        bond = self.manager_view.get_selected_bond()
        if not target_name or bond is None:
            await interaction.response.send_message("Select a bond first.", ephemeral=True)
            return

        selected_tag = str(self.values[0] or "").strip()
        tags = [tag for tag in bond.get("tags", []) if tag.lower() != selected_tag.lower()]
        set_bond_tags(self.manager_view.source_name, target_name, tags)
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class TagAddSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "BondManagerView", available_tags: list[str]):
        options = [
            nextcord.SelectOption(label=f"{tag_emoji(tag)} {tag}", value=tag)
            for tag in available_tags[:25]
        ]
        if not options:
            options = [nextcord.SelectOption(label="No tags available", value="__none__")]
        super().__init__(
            placeholder="Add a bond tag...",
            min_values=1,
            max_values=1,
            options=options,
            row=2,
            disabled=not available_tags,
        )
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        target_name = self.manager_view.selected_target_name
        bond = self.manager_view.get_selected_bond()
        if not target_name or bond is None:
            await interaction.response.send_message("Select an existing bond first.", ephemeral=True)
            return

        selected_tag = str(self.values[0] or "").strip()
        if selected_tag == "__none__":
            await interaction.response.send_message("No tags are available to add.", ephemeral=True)
            return

        tags = list(bond.get("tags", []))
        if any(existing.lower() == selected_tag.lower() for existing in tags):
            await interaction.response.send_message("That bond already has this tag.", ephemeral=True)
            return

        max_tags = max(0, int(bond.get("bond_value", 0)))
        if len(tags) >= max_tags:
            await interaction.response.send_message(
                f"This bond can only have `{max_tags}` tag(s) at its current rank.",
                ephemeral=True,
            )
            return

        tags.append(selected_tag)
        set_bond_tags(self.manager_view.source_name, target_name, tags)
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class BondManagerView(nextcord.ui.View):
    def __init__(self, cog: "BondCog", requester_id: int, source_record: dict):
        super().__init__(timeout=900)
        self.cog = cog
        self.requester_id = requester_id
        self.source_record = dict(source_record)
        self.source_name = str(source_record.get("Name", "")).strip()
        self.mode = "home"
        self.selected_target_name: Optional[str] = None
        self.selected_basic_tag: Optional[str] = None
        self.remove_tag_mode = False
        self.message: Optional[nextcord.Message] = None
        self.refresh()

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("This bond manager is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.clear_items()
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass

    async def redraw(self, interaction: nextcord.Interaction, *, close: bool = False):
        try:
            if close:
                self.stop()
                self.clear_items()
                try:
                    if not interaction.response.is_done():
                        await interaction.response.defer()
                    await interaction.delete_original_message()
                except Exception:
                    if interaction.response.is_done():
                        await interaction.edit_original_message(content="\u200b", embed=None, view=None)
                    else:
                        await interaction.response.edit_message(content="\u200b", embed=None, view=None)
                return

            if interaction.response.is_done():
                await interaction.edit_original_message(embed=self.build_embed(), view=self)
            else:
                await interaction.response.edit_message(embed=self.build_embed(), view=self)
        except Exception as error:
            message = f"Bond UI error: {error}"
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)

    def all_record_map(self) -> dict[str, dict]:
        return {
            str(record.get("Name", "")).strip().lower(): dict(record)
            for record in list_character_records()
            if str(record.get("Name", "")).strip()
        }

    def all_other_character_names(self) -> list[str]:
        owner_id = str(self.source_record.get("Owner", "")).strip()
        names = [
            str(record.get("Name", "")).strip()
            for record in list_character_records()
            if str(record.get("Name", "")).strip()
            and str(record.get("Name", "")).strip().lower() != self.source_name.lower()
            and str(record.get("Owner", "")).strip() != owner_id
        ]
        return sorted(names, key=str.lower)

    def addable_character_names(self) -> list[str]:
        existing = {str(entry.get("target_name", "")).strip().lower() for entry in list_bonds(self.source_name, include_zero=True)}
        return [name for name in self.all_other_character_names() if name.lower() not in existing]

    def existing_bond_names(self) -> list[str]:
        return [
            str(entry.get("target_name", "")).strip()
            for entry in list_bonds(self.source_name, include_zero=True)
            if str(entry.get("target_name", "")).strip()
        ]

    def get_selected_bond(self) -> Optional[dict]:
        if not self.selected_target_name:
            return None
        return get_bond_record(self.source_name, self.selected_target_name)

    def available_add_tags(self) -> list[str]:
        bond = self.get_selected_bond()
        if bond is None:
            return []
        current_tags = {str(tag).strip().lower() for tag in bond.get("tags", [])}
        pool = BASIC_BOND_TAGS + [tag for tag in COMMON_BOND_TAGS if tag not in BASIC_BOND_TAGS]
        return [tag for tag in pool if tag.lower() not in current_tags]

    def bond_lines(self) -> list[str]:
        bonds = list_bonds(self.source_name, include_zero=True)
        if not bonds:
            return ["> - No bonds recorded."]

        record_map = self.all_record_map()
        lines: list[str] = []
        for bond in bonds:
            target_name = str(bond.get("target_name", "")).strip()
            target_record = record_map.get(target_name.lower()) or {"Name": target_name, "Owner": ""}
            tags = [str(tag).strip() for tag in bond.get("tags", []) if str(tag).strip()]
            icon_text = format_tag_icons(tags)
            icon_suffix = f" {icon_text}" if icon_text else ""
            lines.append(
                f"> - {character_link(target_record)}{icon_suffix} - `{format_bond_rank(int(bond.get('bond_value', 0)))}`"
            )
        return lines

    def build_embed(self) -> nextcord.Embed:
        title = "BOND // MANAGE"
        if self.mode == "add":
            title = "BOND // ADD"
        elif self.mode == "manage":
            title = "BOND // EDIT"
        elif self.mode == "delete":
            title = "BOND // DELETE"

        selected_line = ""
        bond = self.get_selected_bond()
        if self.selected_target_name:
            if self.mode == "manage":
                if bond is not None:
                    selected_line = f"**Current Bond:** `{format_bond_rank(int(bond.get('bond_value', 0)))}`"
            else:
                selected_line = f"**Selected Character:** {self.selected_target_name}"
                if bond is not None:
                    tags = format_tag_list(list(bond.get("tags", []))) or "No tags"
                    selected_line += f"\n**Current Bond:** `{format_bond_rank(int(bond.get('bond_value', 0)))}`\n**Tags:** {tags}"

        lines = []
        if self.mode == "add":
            lines.append("Select a new character and choose the bond's basic tag.")
            if self.selected_basic_tag:
                lines.append(f"**Basic Tag:** `{self.selected_basic_tag}`")
        elif self.mode == "manage":
            lines.append("Select an existing bond, then choose how to manage it.")
        elif self.mode == "delete":
            lines.append("Select an existing bond to delete permanently.")
        else:
            lines.append("Choose how you want to manage this character's bonds.")

        if selected_line:
            lines.append("")
            lines.append(selected_line)

        lines.append("")
        lines.append("**Bonds**")
        lines.extend(self.bond_lines())

        embed = nextcord.Embed(title=title, description="\n".join(lines), color=EMBED_COLOR)
        image_url = str(self.source_record.get("Image", "")).strip()
        if image_url:
            embed.set_author(name=self.source_name or "Unknown Character", icon_url=image_url)
        else:
            embed.set_author(name=self.source_name or "Unknown Character")
        return embed

    def refresh(self):
        valid_names = set()
        if self.mode == "add":
            valid_names = {name.lower() for name in self.addable_character_names()}
        elif self.mode in {"manage", "delete"}:
            valid_names = {name.lower() for name in self.existing_bond_names()}
        if self.selected_target_name and valid_names and self.selected_target_name.lower() not in valid_names:
            self.selected_target_name = None
        if self.mode != "add":
            self.selected_basic_tag = None
        self.clear_items()
        self.add_mode_specific_items()
        self.add_navigation_buttons()

    def add_mode_specific_items(self):
        if self.mode == "add":
            self.add_item(CharacterSelect(self, self.addable_character_names(), "Select a new bond character..."))
            self.add_item(BasicTagSelect(self))
        elif self.mode == "manage":
            self.add_item(CharacterSelect(self, self.existing_bond_names(), "Select an existing bond..."))
            bond = self.get_selected_bond()
            if bond is not None:
                self.add_item(TagAddSelect(self, self.available_add_tags()))
                if bond.get("tags"):
                    self.add_item(TagRemoveSelect(self, list(bond.get("tags", []))))
        elif self.mode == "delete":
            self.add_item(CharacterSelect(self, self.existing_bond_names(), "Select a bond to delete..."))

    def add_navigation_buttons(self):
        if self.mode == "home":
            self.add_item(AddBondButton(self))
            self.add_item(ManageBondButton(self))
            self.add_item(DeleteBondButton(self))
            self.add_item(CloseButton(self, row=1))
        elif self.mode == "add":
            self.add_item(ConfirmAddBondButton(self))
            self.add_item(BackButton(self))
            self.add_item(CloseButton(self, row=3))
        elif self.mode == "manage":
            self.add_item(IncreaseRankButton(self))
            self.add_item(DecreaseRankButton(self))
            self.add_item(BackButton(self))
            self.add_item(CloseButton(self, row=3))
        elif self.mode == "delete":
            self.add_item(ConfirmDeleteBondButton(self))
            self.add_item(BackButton(self))
            self.add_item(CloseButton(self, row=3))


class AddBondButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Add Bond", style=nextcord.ButtonStyle.success, row=1)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "add"
        self.manager_view.selected_target_name = None
        self.manager_view.selected_basic_tag = None
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class ManageBondButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Manage Bond", style=nextcord.ButtonStyle.primary, row=1)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "manage"
        self.manager_view.selected_target_name = None
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class DeleteBondButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Delete Bond", style=nextcord.ButtonStyle.danger, row=1)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "delete"
        self.manager_view.selected_target_name = None
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class ConfirmAddBondButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Establish Bond", style=nextcord.ButtonStyle.success, row=3)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        target_name = self.manager_view.selected_target_name
        basic_tag = self.manager_view.selected_basic_tag
        if not target_name or not basic_tag:
            await interaction.response.send_message("Select both a character and a basic bond tag first.", ephemeral=True)
            return

        upsert_bond_record(self.manager_view.source_name, target_name, 1, [basic_tag])
        self.manager_view.mode = "home"
        self.manager_view.selected_target_name = None
        self.manager_view.selected_basic_tag = None
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class BackButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Back", style=nextcord.ButtonStyle.secondary, row=3)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.manager_view.mode = "home"
        self.manager_view.selected_target_name = None
        self.manager_view.selected_basic_tag = None
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class IncreaseRankButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        bond = view.get_selected_bond()
        disabled = bond is None or int(bond.get("bond_value", 0)) >= 3
        super().__init__(label="Increase Rank", style=nextcord.ButtonStyle.success, row=1, disabled=disabled)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        bond = self.manager_view.get_selected_bond()
        if bond is None:
            await interaction.response.send_message("Select an existing bond first.", ephemeral=True)
            return
        current_value = int(bond.get("bond_value", 0))
        if current_value >= 3:
            await interaction.response.send_message("Bond rank cannot go above 3.", ephemeral=True)
            return
        set_bond_value(self.manager_view.source_name, self.manager_view.selected_target_name or "", current_value + 1)
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class DecreaseRankButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        bond = view.get_selected_bond()
        disabled = bond is None or int(bond.get("bond_value", 0)) <= 0
        super().__init__(label="Decrease Rank", style=nextcord.ButtonStyle.primary, row=1, disabled=disabled)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        bond = self.manager_view.get_selected_bond()
        if bond is None:
            await interaction.response.send_message("Select an existing bond first.", ephemeral=True)
            return
        current_value = int(bond.get("bond_value", 0))
        if current_value <= 0:
            await interaction.response.send_message("This bond is already at 0.", ephemeral=True)
            return
        set_bond_value(self.manager_view.source_name, self.manager_view.selected_target_name or "", current_value - 1)
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class ConfirmDeleteBondButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView):
        super().__init__(label="Delete Bond", style=nextcord.ButtonStyle.danger, row=3)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        target_name = self.manager_view.selected_target_name
        if not target_name:
            await interaction.response.send_message("Select an existing bond first.", ephemeral=True)
            return
        delete_bond_record(self.manager_view.source_name, target_name)
        self.manager_view.mode = "home"
        self.manager_view.selected_target_name = None
        self.manager_view.remove_tag_mode = False
        self.manager_view.refresh()
        await self.manager_view.redraw(interaction)


class CloseButton(nextcord.ui.Button):
    def __init__(self, view: BondManagerView, row: int):
        super().__init__(label="Close", style=nextcord.ButtonStyle.danger, row=row)
        self.manager_view = view

    async def callback(self, interaction: nextcord.Interaction):
        await self.manager_view.redraw(interaction, close=True)


class BondCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if isinstance(interaction.user, nextcord.Member):
            return True
        if not interaction.response.is_done():
            await interaction.response.send_message("This command can only be used in the server.", ephemeral=True)
        else:
            await interaction.followup.send("This command can only be used in the server.", ephemeral=True)
        return False

    @nextcord.slash_command(
        name="bond",
        description="Open the bond manager for one of your characters.",
    )
    async def bond(
        self,
        interaction: nextcord.Interaction,
        character: str = nextcord.SlashOption(
            required=True,
            description="One of your characters.",
            autocomplete=True,
        ),
    ):
        source_record = get_character_record(character)
        if source_record is None or str(source_record.get("Owner", "")).strip() != str(interaction.user.id):
            await interaction.response.send_message("I couldn't find one of your characters with that name.", ephemeral=True)
            return

        view = BondManagerView(self, interaction.user.id, source_record)
        await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)
        try:
            view.message = await interaction.original_message()
        except Exception:
            view.message = None

    @bond.on_autocomplete("character")
    async def autocomplete_characters(self, interaction: nextcord.Interaction, current: str):
        current_text = str(current or "").strip().lower()
        owned = list_owned_characters(interaction.user.id)
        names = sorted(
            [str(record.get("Name", "")).strip() for record in owned if str(record.get("Name", "")).strip()],
            key=str.lower,
        )
        matches = [name for name in names if not current_text or current_text in name.lower()]
        await interaction.response.send_autocomplete(matches[:25])


def setup(bot: commands.Bot):
    bot.add_cog(BondCog(bot))
