import asyncio
import re
import time
from typing import Optional

import nextcord
from nextcord.ext import commands

from branding import fbc_logo
from character_storage import (
    get_character_record as get_legacy_character_record,
    get_character_record_by_id as get_legacy_character_record_by_id,
)
from character_repository import (
    adjust_character_influence,
    get_character_core,
    get_character_core_by_legacy_id,
    list_character_cores,
    list_owned_character_cores,
    set_character_influence,
)


DIRECTOR_ROLE_ID = 1488146586755272738
SUPERVISOR_ROLE_ID = 1488146586755272736
INFLUENCE_ICON_URL = "https://i.imgur.com/wwOykDE.png"
EMBED_COLOR = 0x8B5CF6
GAIN_EMBED_COLOR = EMBED_COLOR
THREAD_LINK_RE = re.compile(r"discord\.com/channels/(\d+)/(\d+)(?:/(\d+))?", re.IGNORECASE)
THREAD_MENTION_RE = re.compile(r"^<#(\d+)>$")
DIGITS_RE = re.compile(r"^(\d+)$")
ROLE_MENTION_RE = re.compile(r"^<@&(\d+)>$")


def user_is_staff(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(
        role.id in {DIRECTOR_ROLE_ID, SUPERVISOR_ROLE_ID} for role in member.roles
    )


def user_is_director(member: nextcord.abc.User | nextcord.Member) -> bool:
    return isinstance(member, nextcord.Member) and any(
        role.id == DIRECTOR_ROLE_ID for role in member.roles
    )


async def resolve_interaction_member(
    interaction: nextcord.Interaction,
) -> nextcord.abc.User | nextcord.Member:
    if isinstance(interaction.user, nextcord.Member):
        return interaction.user
    guild = interaction.guild
    user_id = getattr(interaction.user, "id", None)
    if guild is None or user_id is None:
        return interaction.user
    try:
        member = guild.get_member(int(user_id))
        if member is not None:
            return member
        return await guild.fetch_member(int(user_id))
    except Exception:
        return interaction.user


def parse_character_names(raw_value: str) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for part in str(raw_value or "").split(","):
        cleaned = part.strip()
        key = cleaned.lower()
        if not cleaned or key in seen:
            continue
        seen.add(key)
        ordered.append(cleaned)
    return ordered


def parse_role_mention(raw_value: str) -> Optional[int]:
    value = str(raw_value or "").strip()
    match = ROLE_MENTION_RE.match(value)
    return int(match.group(1)) if match else None


def human_join_bold(names: list[str]) -> str:
    items = [f"**{name}**" for name in names if str(name).strip()]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def get_influence_value(record: dict) -> int:
    raw = str(record.get("Influence", "1") or "1").strip()
    try:
        return int(raw)
    except ValueError:
        return 1


def get_action_embed_color(action: str) -> int:
    return GAIN_EMBED_COLOR if str(action or "").strip().lower() == "give" else EMBED_COLOR


def _thread_link_from_legacy_record(record: dict | None) -> str:
    return str((record or {}).get("Character Thread", "") or "").strip()


def _core_to_influence_record(core: dict, *, thread_link: str = "") -> dict:
    return {
        "Name": str(core.get("name", "")).strip(),
        "Owner": str(core.get("owner_id", "")).strip(),
        "Influence": str(int(core.get("influence", 1) or 1)),
        "Character ID": str(core.get("legacy_character_id", "")).strip(),
        "Character Thread": str(thread_link or "").strip(),
    }


def _legacy_record_for_core(core: dict) -> dict | None:
    character_id = str(core.get("legacy_character_id", "")).strip()
    if character_id:
        record = get_legacy_character_record_by_id(character_id)
        if record:
            return record
    name = str(core.get("name", "")).strip()
    if name:
        return get_legacy_character_record(name)
    return None


def _adapt_core_for_influence(core: dict) -> dict:
    return _core_to_influence_record(core, thread_link=_thread_link_from_legacy_record(_legacy_record_for_core(core)))


def _list_influence_records() -> list[dict]:
    return [_adapt_core_for_influence(core) for core in list_character_cores()]


def _list_owned_influence_records(owner_id: int | str) -> list[dict]:
    return [_adapt_core_for_influence(core) for core in list_owned_character_cores(owner_id)]


def _get_influence_record(name_or_id: str) -> Optional[dict]:
    core = get_character_core(name_or_id)
    return _adapt_core_for_influence(core) if core else None


def _get_influence_record_by_id(character_id: str) -> Optional[dict]:
    core = get_character_core_by_legacy_id(character_id)
    return _adapt_core_for_influence(core) if core else None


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


def build_message_url(guild_id: int, channel_id: int, message_id: int) -> str:
    return f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"


def column_number_to_letter(index: int) -> str:
    result = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        result = chr(65 + remainder) + result
    return result


def selected_option_value(interaction: nextcord.Interaction, option_name: str) -> str:
    namespace_value = ""
    if hasattr(interaction, "namespace"):
        namespace_value = str(getattr(interaction.namespace, option_name, "") or "").strip()
        if namespace_value:
            return namespace_value

    data = getattr(interaction, "data", None) or {}
    for option in data.get("options", []) or []:
        if str(option.get("name", "")) == option_name:
            return str(option.get("value", "") or "").strip()
    return ""


def normalize_influence_action(raw_value: str) -> str:
    action = str(raw_value or "").strip().lower()
    if action.startswith("give"):
        return "give"
    if action.startswith("take"):
        return "take"
    if action.startswith("spend"):
        return "spend"
    if action.startswith("show"):
        return "show"
    if action.startswith("override"):
        return "override"
    return action


def sort_influence_records(records: list[dict], sort_mode: str) -> list[dict]:
    normalized = str(sort_mode or "alphabetical").strip().lower()
    if normalized == "high_to_low":
        return sorted(
            [dict(record) for record in records],
            key=lambda record: (-get_influence_value(record), str(record.get("Name", "")).strip().lower()),
        )
    if normalized == "low_to_high":
        return sorted(
            [dict(record) for record in records],
            key=lambda record: (get_influence_value(record), str(record.get("Name", "")).strip().lower()),
        )
    return sorted(
        [dict(record) for record in records],
        key=lambda record: str(record.get("Name", "")).strip().lower(),
    )


class InfluenceRosterView(nextcord.ui.View):
    PAGE_SIZE = 15

    def __init__(self, requester_id: int, records: list[dict]):
        super().__init__(timeout=300)
        self.requester_id = requester_id
        self.base_records = [dict(record) for record in records if str(record.get("Name", "")).strip()]
        self.sort_mode = "alphabetical"
        self.page_index = 0
        self.sync_buttons()

    def get_sorted_records(self) -> list[dict]:
        return sort_influence_records(self.base_records, self.sort_mode)

    def total_pages(self) -> int:
        total = len(self.base_records)
        return max(1, (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE)

    def page_records(self) -> list[dict]:
        records = self.get_sorted_records()
        start = self.page_index * self.PAGE_SIZE
        end = start + self.PAGE_SIZE
        return records[start:end]

    def build_embed(self) -> nextcord.Embed:
        sort_label = {
            "alphabetical": "Alphabetical",
            "high_to_low": "Influence: High to Low",
            "low_to_high": "Influence: Low to High",
        }.get(self.sort_mode, "Alphabetical")
        lines = [f"* **{record['Name']}**: `{get_influence_value(record)}`" for record in self.page_records()]
        embed = nextcord.Embed(
            title="INFLUENCE // ALL CHARACTERS",
            description="\n".join(lines) if lines else "No character records found.",
            color=EMBED_COLOR,
        )
        embed.description = (
            (embed.description or "")
            + f"\n\n*{sort_label} // Page {self.page_index + 1} of {self.total_pages()}*"
        )
        return embed

    def sync_buttons(self):
        total_pages = self.total_pages()
        self.previous_button.disabled = self.page_index <= 0
        self.next_button.disabled = self.page_index >= total_pages - 1
        self.alphabetical_button.disabled = self.sort_mode == "alphabetical"
        self.high_to_low_button.disabled = self.sort_mode == "high_to_low"
        self.low_to_high_button.disabled = self.sort_mode == "low_to_high"

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("This viewer is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.clear_items()

    @nextcord.ui.button(label="←", style=nextcord.ButtonStyle.secondary)
    async def previous_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.page_index = max(0, self.page_index - 1)
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @nextcord.ui.button(label="→", style=nextcord.ButtonStyle.secondary)
    async def next_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.page_index = min(self.total_pages() - 1, self.page_index + 1)
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @nextcord.ui.button(label="High → Low", style=nextcord.ButtonStyle.primary)
    async def high_to_low_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.sort_mode = "high_to_low"
        self.page_index = 0
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @nextcord.ui.button(label="Low → High", style=nextcord.ButtonStyle.primary)
    async def low_to_high_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.sort_mode = "low_to_high"
        self.page_index = 0
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @nextcord.ui.button(label="Alphabetical", style=nextcord.ButtonStyle.primary)
    async def alphabetical_button(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        self.sort_mode = "alphabetical"
        self.page_index = 0
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class InfluenceTargetSearchModal(nextcord.ui.Modal):
    def __init__(self, view: "InfluenceTargetPickerView"):
        super().__init__("Search Characters")
        self.target_view = view
        self.query = nextcord.ui.TextInput(
            label="Character Name",
            placeholder="Type part of a character name...",
            required=False,
            default_value=str(view.search_query or ""),
            max_length=100,
        )
        self.add_item(self.query)

    async def callback(self, interaction: nextcord.Interaction):
        query = str(self.query.value or "").strip()
        if not query:
            await interaction.response.send_message("Type part of a character name first.", ephemeral=True)
            return
        matched_record = self.target_view.find_search_match(query)
        if matched_record is None:
            await interaction.response.send_message("I couldn't find a character matching that search.", ephemeral=True)
            return
        matched_name = str(matched_record.get("Name", "")).strip()
        if not matched_name:
            await interaction.response.send_message("I couldn't resolve that character.", ephemeral=True)
            return
        self.target_view.promote_record(matched_name)
        self.target_view.selected_keys.add(matched_name.casefold())
        self.target_view.search_query = matched_name
        self.target_view.rebuild()
        await interaction.response.edit_message(embed=self.target_view.build_embed(), view=self.target_view)


class InfluenceTargetSelect(nextcord.ui.StringSelect):
    def __init__(self, view: "InfluenceTargetPickerView"):
        options = []
        for record in view.page_records():
            name = str(record.get("Name", "")).strip()
            options.append(
                nextcord.SelectOption(
                    label=name[:100],
                    value=name,
                    default=name.casefold() in view.selected_keys,
                )
            )
        if not options:
            options = [nextcord.SelectOption(label="No matching characters", value="__none__")]
        super().__init__(
            placeholder="Choose one or more characters...",
            min_values=0 if options and options[0].value != "__none__" else 1,
            max_values=max(1, min(len(options), 25)),
            options=options,
            row=0,
            disabled=bool(options and options[0].value == "__none__"),
        )
        self.target_view = view

    async def callback(self, interaction: nextcord.Interaction):
        page_names = {
            str(record.get("Name", "")).strip().casefold()
            for record in self.target_view.page_records()
            if str(record.get("Name", "")).strip()
        }
        self.target_view.selected_keys.difference_update(page_names)
        for value in self.values:
            cleaned = str(value or "").strip()
            if cleaned and cleaned != "__none__":
                self.target_view.selected_keys.add(cleaned.casefold())
        self.target_view.rebuild()
        await interaction.response.edit_message(embed=self.target_view.build_embed(), view=self.target_view)


class InfluenceTargetPageButton(nextcord.ui.Button):
    def __init__(self, view: "InfluenceTargetPickerView", direction: int):
        label = "←" if direction < 0 else "→"
        disabled = view.page_index <= 0 if direction < 0 else view.page_index >= view.total_pages() - 1
        super().__init__(label=label, style=nextcord.ButtonStyle.secondary, row=1, disabled=disabled)
        self.target_view = view
        self.direction = direction

    async def callback(self, interaction: nextcord.Interaction):
        if self.direction < 0:
            self.target_view.page_index = max(0, self.target_view.page_index - 1)
        else:
            self.target_view.page_index = min(self.target_view.total_pages() - 1, self.target_view.page_index + 1)
        self.target_view.rebuild()
        await interaction.response.edit_message(embed=self.target_view.build_embed(), view=self.target_view)


class InfluenceTargetSearchButton(nextcord.ui.Button):
    def __init__(self, view: "InfluenceTargetPickerView"):
        super().__init__(label="Search by Name", style=nextcord.ButtonStyle.secondary, row=1)
        self.target_view = view

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.send_modal(InfluenceTargetSearchModal(self.target_view))


class InfluenceTargetClearSearchButton(nextcord.ui.Button):
    def __init__(self, view: "InfluenceTargetPickerView"):
        super().__init__(
            label="Clear Search",
            style=nextcord.ButtonStyle.secondary,
            row=1,
            disabled=not bool(str(view.search_query or "").strip()) and not bool(view.promoted_keys),
        )
        self.target_view = view

    async def callback(self, interaction: nextcord.Interaction):
        self.target_view.search_query = ""
        self.target_view.promoted_keys = []
        self.target_view.page_index = 0
        self.target_view.rebuild()
        await interaction.response.edit_message(embed=self.target_view.build_embed(), view=self.target_view)


class InfluenceTargetContinueButton(nextcord.ui.Button):
    def __init__(self, view: "InfluenceTargetPickerView"):
        super().__init__(
            label="Continue",
            style=nextcord.ButtonStyle.success,
            row=2,
            disabled=not bool(view.selected_keys),
        )
        self.target_view = view

    async def callback(self, interaction: nextcord.Interaction):
        selected_records = self.target_view.selected_records()
        if not selected_records:
            await interaction.response.send_message("Choose at least one character first.", ephemeral=True)
            return
        amount = self.target_view.quantity
        if amount is None:
            amount = await self.target_view.cog.prompt_for_amount(
                interaction=interaction,
                action=self.target_view.action,
                restore_view=self.target_view,
            )
            if amount is None:
                return
            self.target_view.quantity = amount
        validation_error = self.target_view.cog.validate_amount_for_targets(self.target_view.action, selected_records, amount)
        if validation_error:
            if interaction.response.is_done():
                await interaction.edit_original_message(
                    embed=nextcord.Embed(description=validation_error, color=EMBED_COLOR),
                    view=self.target_view,
                )
            else:
                await interaction.response.edit_message(
                    embed=nextcord.Embed(description=validation_error, color=EMBED_COLOR),
                    view=self.target_view,
                )
            return
        confirm_view = InfluenceConfirmView(
            self.target_view.cog,
            self.target_view.requester_id,
            self.target_view.action,
            selected_records,
            amount,
        )
        if interaction.response.is_done():
            await interaction.edit_original_message(embed=confirm_view.build_embed(), view=confirm_view)
        else:
            await interaction.response.edit_message(embed=confirm_view.build_embed(), view=confirm_view)


class InfluenceTargetCancelButton(nextcord.ui.Button):
    def __init__(self, view: "InfluenceTargetPickerView"):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger, row=2)
        self.target_view = view

    async def callback(self, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class InfluenceTargetPickerView(nextcord.ui.View):
    PAGE_SIZE = 25

    def __init__(
        self,
        cog: "InfluenceCog",
        requester_id: int,
        action: str,
        records: list[dict],
        *,
        quantity: Optional[int] = None,
        initial_targets: Optional[list[dict]] = None,
    ):
        super().__init__(timeout=300)
        self.cog = cog
        self.requester_id = requester_id
        self.action = str(action or "").strip().lower()
        self.quantity = quantity
        self.all_records = sorted(
            [dict(record) for record in records if str(record.get("Name", "")).strip()],
            key=lambda record: str(record.get("Name", "")).strip().lower(),
        )
        self.promoted_keys: list[str] = []
        self.selected_keys: set[str] = {
            str(record.get("Name", "")).strip().casefold()
            for record in list(initial_targets or [])
            if str(record.get("Name", "")).strip()
        }
        self.search_query = ""
        self.page_index = 0
        self.rebuild()

    def ordered_records(self) -> list[dict]:
        promoted_lookup = {key: index for index, key in enumerate(self.promoted_keys)}
        promoted_records: list[dict] = []
        remaining_records: list[dict] = []
        for record in self.all_records:
            key = str(record.get("Name", "")).strip().casefold()
            if key in promoted_lookup:
                promoted_records.append(dict(record))
            else:
                remaining_records.append(dict(record))
        promoted_records.sort(key=lambda record: promoted_lookup.get(str(record.get("Name", "")).strip().casefold(), 0))
        return promoted_records + remaining_records

    def filtered_records(self) -> list[dict]:
        return self.ordered_records()

    def find_search_match(self, query: str) -> Optional[dict]:
        lowered_query = str(query or "").strip().lower()
        if not lowered_query:
            return None
        for record in self.all_records:
            if str(record.get("Name", "")).strip().lower() == lowered_query:
                return dict(record)
        for record in self.all_records:
            if lowered_query in str(record.get("Name", "")).strip().lower():
                return dict(record)
        return None

    def promote_record(self, name: str):
        key = str(name or "").strip().casefold()
        if not key:
            return
        self.promoted_keys = [existing for existing in self.promoted_keys if existing != key]
        self.promoted_keys.insert(0, key)
        ordered = self.ordered_records()
        for index, record in enumerate(ordered):
            if str(record.get("Name", "")).strip().casefold() == key:
                self.page_index = index // self.PAGE_SIZE
                return

    def total_pages(self) -> int:
        records = self.filtered_records()
        return max(1, (len(records) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)

    def page_records(self) -> list[dict]:
        records = self.filtered_records()
        start = self.page_index * self.PAGE_SIZE
        end = start + self.PAGE_SIZE
        return records[start:end]

    def selected_records(self) -> list[dict]:
        return [
            dict(record)
            for record in self.all_records
            if str(record.get("Name", "")).strip().casefold() in self.selected_keys
        ]

    def selected_summary(self) -> str:
        selected_names = [str(record.get("Name", "")).strip() for record in self.selected_records()]
        if not selected_names:
            return "None"
        preview = selected_names[:10]
        summary = ", ".join(preview)
        if len(selected_names) > len(preview):
            summary += f", +{len(selected_names) - len(preview)} more"
        return summary

    def build_embed(self) -> nextcord.Embed:
        action_label = {
            "give": "Give",
            "take": "Take",
            "override": "Override",
        }.get(self.action, self.action.title())
        amount_label = f"`{self.quantity}`" if self.quantity is not None else "`Prompt on continue`"
        filtered_count = len(self.filtered_records())
        lines = [
            f"**Action:** {action_label}",
            f"**Amount:** {amount_label}",
            f"**Selected:** `{len(self.selected_keys)}`",
            f"**Targets:** {self.selected_summary()}",
        ]
        if self.search_query:
            lines.append(f"**Added From Search:** `{self.search_query}`")
        lines.extend(
            [
                "",
                f"Showing `{filtered_count}` character(s) // Page `{self.page_index + 1}/{self.total_pages()}`",
                "*Choose one or more characters from the dropdown. Use Search or the arrows to move through the roster.*",
            ]
        )
        return nextcord.Embed(
            title=f"SELECT TARGETS // {action_label.upper()} INFLUENCE",
            description="\n".join(lines),
            color=get_action_embed_color(self.action),
        )

    def rebuild(self):
        self.page_index = max(0, min(self.page_index, self.total_pages() - 1))
        self.clear_items()
        self.add_item(InfluenceTargetSelect(self))
        self.add_item(InfluenceTargetPageButton(self, -1))
        self.add_item(InfluenceTargetPageButton(self, 1))
        self.add_item(InfluenceTargetSearchButton(self))
        self.add_item(InfluenceTargetClearSearchButton(self))
        self.add_item(InfluenceTargetContinueButton(self))
        self.add_item(InfluenceTargetCancelButton(self))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("This target picker is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.clear_items()


class InfluenceConfirmView(nextcord.ui.View):
    def __init__(
        self,
        cog: "InfluenceCog",
        requester_id: int,
        action: str,
        target_records: list[dict],
        amount: int,
    ):
        super().__init__(timeout=300)
        self.cog = cog
        self.requester_id = requester_id
        self.action = action
        self.target_records = [dict(record) for record in target_records]
        self.amount = amount

    def _delta_text(self) -> str:
        if self.action == "override":
            return f"set to {self.amount}"
        sign = "+" if self.action == "give" else "-"
        return f"{sign}{self.amount}"

    def build_embed(self) -> nextcord.Embed:
        if self.action == "override":
            title = "CONFIRM INFLUENCE OVERRIDE"
            verb_text = f"should have their Influence set to **{self.amount}**"
        else:
            if self.action == "take":
                title = "CONFIRM INFLUENCE REMOVAL"
                verb = "removed"
            else:
                title = "CONFIRM INFLUENCE GAIN" if self.action == "give" else "CONFIRM INFLUENCE SPEND"
                verb = "earned" if self.action == "give" else "spent"
            verb_text = f"should have {self.amount} Influence {verb}"
        bulk_all = len(self.target_records) > 10
        lines: list[str] = []
        if not bulk_all:
            for record in self.target_records:
                current = get_influence_value(record)
                if self.action == "give":
                    new_total = current + self.amount
                elif self.action in {"spend", "take"}:
                    new_total = current - self.amount
                else:
                    new_total = self.amount
                lines.append(
                    f"* **{record['Name']}**: `{current} -> {new_total} ({self._delta_text()})`"
                )
        embed = nextcord.Embed(
            title=title,
            description=(
                (
                    f"Confirm that **all registered characters** {verb_text}.\n\n"
                    f"**Affected Records:** `{len(self.target_records)}`"
                )
                if bulk_all else
                (
                    f"Confirm that {human_join_bold([record['Name'] for record in self.target_records])} "
                    f"{verb_text}.\n\n"
                    f"**Updated Totals**\n" + "\n".join(lines)
                )
            ),
            color=get_action_embed_color(self.action),
        )
        return embed

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.requester_id:
            await interaction.response.send_message("This confirmation is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.clear_items()

    @nextcord.ui.button(label="Change Amount", style=nextcord.ButtonStyle.secondary)
    async def change_amount(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        new_amount = await self.cog.prompt_for_amount(
            interaction=interaction,
            action=self.action,
            restore_view=self,
        )
        if new_amount is None:
            return
        error = self.cog.validate_amount_for_targets(self.action, self.target_records, new_amount)
        if error:
            await interaction.edit_original_message(
                embed=nextcord.Embed(description=error, color=EMBED_COLOR),
                view=self,
            )
            return
        self.amount = new_amount
        await interaction.edit_original_message(embed=self.build_embed(), view=self)

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success)
    async def confirm(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await self.cog.apply_influence_change(
                interaction=interaction,
                action=self.action,
                target_records=self.target_records,
                amount=self.amount,
            )
        except Exception as exc:
            try:
                await interaction.followup.send(
                    f"Influence update failed: {exc}",
                    ephemeral=True,
                )
            except Exception:
                pass
            return
        try:
            await interaction.delete_original_message()
        except Exception:
            pass

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class InfluenceCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._sheet_row_map_cache: dict[str, int] = {}
        self._sheet_row_map_cache_at: float = 0.0
        self._sheet_row_map_ttl: float = 30.0

    def build_amount_prompt_embed(self, action: str, *, invalid: bool = False) -> nextcord.Embed:
        prompt_text = {
            "give": "Specify the amount of Influence to give.",
            "take": "Specify the amount of Influence to take.",
            "spend": "Specify the amount of Influence to spend.",
            "override": "Specify the value to set Influence to.",
        }.get(action, "Specify an Influence quantity.")
        if invalid:
            prompt_text += "\n\n*Send a whole number in this channel.*"
        return nextcord.Embed(description=prompt_text, color=EMBED_COLOR)

    def parse_amount_input(self, action: str, raw_value: str) -> Optional[int]:
        text = str(raw_value or "").strip()
        if not re.fullmatch(r"-?\d+", text):
            return None
        value = int(text)
        if action in {"give", "spend", "take"} and value <= 0:
            return None
        if action == "override" and value < 0:
            return None
        return value

    def validate_amount_for_targets(self, action: str, targets: list[dict], quantity: int) -> Optional[str]:
        if action in {"give", "spend", "take"} and quantity <= 0:
            return f"Quantity must be greater than 0 for {action.upper()}."
        if action == "override" and quantity < 0:
            return "Override cannot set Influence below 0."
        if action in {"spend", "take"}:
            for record in targets:
                if get_influence_value(record) - quantity < 0:
                    if len(targets) == 1:
                        action_word = "spend" if action == "spend" else "lose"
                        return f"**{record['Name']}** does not have enough Influence to {action_word} {quantity}."
                    return "One or more selected characters do not have enough Influence for that change."
        return None

    async def prompt_for_amount(
        self,
        interaction: nextcord.Interaction,
        action: str,
        restore_view: Optional[nextcord.ui.View] = None,
    ) -> Optional[int]:
        prompt_embed = self.build_amount_prompt_embed(action)
        if interaction.response.is_done():
            await interaction.edit_original_message(embed=prompt_embed, view=None)
        else:
            await interaction.response.send_message(embed=prompt_embed, ephemeral=True)

        def check(message: nextcord.Message) -> bool:
            return (
                message.author.id == interaction.user.id
                and interaction.channel is not None
                and message.channel.id == interaction.channel.id
            )

        while True:
            try:
                typed_message = await self.bot.wait_for("message", timeout=300, check=check)
            except asyncio.TimeoutError:
                timeout_embed = nextcord.Embed(
                    description="No amount was received. Influence update canceled.",
                    color=EMBED_COLOR,
                )
                await interaction.edit_original_message(embed=timeout_embed, view=None)
                return None

            parsed_amount = self.parse_amount_input(action, typed_message.content)
            try:
                await typed_message.delete()
            except Exception:
                pass

            if parsed_amount is None:
                await interaction.edit_original_message(
                    embed=self.build_amount_prompt_embed(action, invalid=True),
                    view=None,
                )
                continue

            if restore_view is not None:
                await interaction.edit_original_message(embed=prompt_embed, view=restore_view)
            return parsed_amount

    def resolve_targets(
        self,
        action: str,
        actor: nextcord.Member,
        raw_names: str,
        guild: Optional[nextcord.Guild] = None,
    ) -> tuple[list[dict], str | None]:
        all_records = _list_influence_records()
        all_records.sort(key=lambda record: str(record.get("Name", "")).strip().lower())
        all_map = {
            str(record.get("Name", "")).strip().lower(): dict(record)
            for record in all_records
            if str(record.get("Name", "")).strip()
        }
        owned_records = _list_owned_influence_records(actor.id)
        owned_map = {
            str(record.get("Name", "")).strip().lower(): dict(record)
            for record in owned_records
            if str(record.get("Name", "")).strip()
        }

        parsed_names = parse_character_names(raw_names)
        if not parsed_names:
            return [], "Please provide at least one character name."

        if len(parsed_names) == 1:
            role_id = parse_role_mention(parsed_names[0])
            if role_id is not None:
                if action in {"spend", "take"}:
                    return [], "Spend only supports one character you own, not a role mention."
                if guild is None:
                    return [], "I couldn't resolve that role in this server."
                role = guild.get_role(role_id)
                if role is None:
                    return [], "I couldn't find that role."
                owner_ids = {str(member.id) for member in role.members}
                matched_records = [
                    dict(record)
                    for record in all_records
                    if str(record.get("Owner", "")).strip() in owner_ids
                ]
                if not matched_records:
                    return [], "No character records are owned by members with that role."
                return matched_records, None

        if len(parsed_names) == 1 and parsed_names[0].strip().lower() == "all":
            if not user_is_director(actor):
                return [], "Only Directors can target all characters at once."
            return [dict(record) for record in all_records], None

        if action == "spend" and len(parsed_names) != 1:
            return [], "Spend only supports one character at a time."

        resolved: list[dict] = []
        missing: list[str] = []
        source = all_map if action in {"give", "override", "take"} else owned_map
        for name in parsed_names:
            record = source.get(name.lower())
            if record is None:
                missing.append(name)
                continue
            resolved.append(record)

        if missing:
            if action == "spend":
                return [], "I couldn't find a character you own with that name."
            return [], f"I couldn't find these characters: {', '.join(missing)}."

        return resolved, None

    def build_target_picker_records(self, action: str, actor: nextcord.Member) -> list[dict]:
        if action in {"give", "take", "override"} and user_is_staff(actor):
            records = _list_influence_records()
        else:
            records = _list_owned_influence_records(actor.id)
        return sort_influence_records(records, "alphabetical")

    def build_public_embed(self, action: str, updated_records: list[dict], amount: int) -> nextcord.Embed:
        gained = action == "give"
        taken = action == "take"
        overridden = action == "override"
        title = "INFLUENCE OVERRIDDEN" if overridden else ("INFLUENCE GAINED" if gained else ("INFLUENCE TAKEN" if taken else "INFLUENCE SPENT"))
        bulk_all = len(updated_records) > 1 and all(
            str(record.get("Name", "")).strip() for record in updated_records
        )
        subject = human_join_bold([record["Name"] for record in updated_records])
        plural = len(updated_records) > 1
        verb = "earned" if gained else ("removed" if taken else "spent")
        delta_text = f"{'+' if gained else '-'}{amount}"
        if overridden and bulk_all and len(updated_records) > 10:
            lines = [
                f"**All registered characters** have had their Influence set to **{amount}**.",
            ]
        elif bulk_all and len(updated_records) > 10:
            lines = [
                f"**All registered characters** have {verb} **{amount}** Influence.",
                "",
                f"**Influence Change Applied:** `{delta_text}` to all character records.",
            ]
        elif overridden:
            lines = [
                f"{subject} {'have' if plural else 'has'} had {'their' if plural else 'their'} Influence set to **{amount}**.",
            ]
        else:
            lines = [
                f"{subject} {'have' if plural else 'has'} {verb} **{amount}** Influence.",
                "",
                "**New Influence Totals**",
            ]
            for record in updated_records:
                lines.append(f"* **{record['Name']}**: `{get_influence_value(record)}` ({delta_text})")

        embed = nextcord.Embed(title=title, description="\n".join(lines), color=get_action_embed_color(action))
        if str(INFLUENCE_ICON_URL).strip():
            embed.set_thumbnail(url=INFLUENCE_ICON_URL)
        return embed

    def build_thread_embed(
        self,
        action: str,
        record: dict,
        amount: int,
        source_label: str,
        source_url: str,
        actor_mention: str = "",
    ) -> nextcord.Embed:
        gained = action == "give"
        taken = action == "take"
        overridden = action == "override"
        title = "INFLUENCE OVERRIDDEN" if overridden else ("INFLUENCE GAINED" if gained else ("INFLUENCE TAKEN" if taken else "INFLUENCE SPENT"))
        verb = "earned" if gained else ("removed" if taken else "spent")
        delta_text = f"{'+' if gained else '-'}{amount}"
        if overridden:
            description = (
                f"**{record['Name']}** has had their Influence set to **{amount}** in "
                f"[{source_label}]({source_url})"
                + (f" by {actor_mention}" if actor_mention else "")
                + ".\n\n"
                f"**New Influence Total:** `{get_influence_value(record)}`"
            )
        else:
            description = (
                f"**{record['Name']}** has {verb} **{amount}** Influence in "
                f"[{source_label}]({source_url}).\n\n"
                f"**New Influence Total:** `{get_influence_value(record)}` ({delta_text})"
            )
        embed = nextcord.Embed(
            title=title,
            description=description,
            color=get_action_embed_color(action),
        )
        if str(INFLUENCE_ICON_URL).strip():
            embed.set_thumbnail(url=INFLUENCE_ICON_URL)
        return embed

    def build_show_single_embed(self, record: dict) -> nextcord.Embed:
        name = str(record.get("Name", "")).strip() or "Unknown Character"
        influence = get_influence_value(record)
        embed = nextcord.Embed(
            title=f"INFLUENCE // {name.upper()}",
            description=f"**Current Influence:** `{influence}`",
            color=EMBED_COLOR,
        )
        if str(INFLUENCE_ICON_URL).strip():
            embed.set_thumbnail(url=INFLUENCE_ICON_URL)
        return embed

    def build_sheet_row_map(self) -> dict[str, int]:
        now = time.time()
        if self._sheet_row_map_cache and now - self._sheet_row_map_cache_at < self._sheet_row_map_ttl:
            return dict(self._sheet_row_map_cache)
        records = _list_influence_records()
        row_map: dict[str, int] = {}
        for row_index, record in enumerate(records, start=2):
            row_name = str(record.get("Name", "")).strip().lower()
            if row_name:
                row_map[row_name] = row_index
        self._sheet_row_map_cache = dict(row_map)
        self._sheet_row_map_cache_at = now
        return row_map

    def update_influence_in_sheet(self, updates: list[tuple[str, int]]):
        del updates
        self._sheet_row_map_cache_at = 0.0

    async def resolve_character_thread(self, guild: nextcord.Guild, record: dict) -> Optional[nextcord.Thread]:
        thread_id = parse_thread_id(str(record.get("Character Thread", "")).strip())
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

    async def apply_influence_change(
        self,
        interaction: nextcord.Interaction,
        action: str,
        target_records: list[dict],
        amount: int,
    ):
        updated_records: list[dict] = []
        for original in target_records:
            live_record = dict(original)
            current = get_influence_value(live_record)
            if action == "give":
                new_total = current + amount
            elif action in {"spend", "take"}:
                new_total = current - amount
            else:
                new_total = amount
            character_id = str(live_record.get("Character ID", "")).strip()
            refreshed = None
            if action == "override" and character_id:
                refreshed = set_character_influence(character_id, new_total)
            elif character_id:
                refreshed = adjust_character_influence(character_id, new_total - current)
            live_record["Influence"] = str(new_total)
            updated_records.append(
                (_adapt_core_for_influence(refreshed) if refreshed else None)
                or (_get_influence_record_by_id(character_id) if character_id else None)
                or _get_influence_record(str(live_record.get("Name", "")).strip())
                or live_record
            )

        public_embed = self.build_public_embed(action, updated_records, amount)
        public_message = await interaction.channel.send(embed=public_embed)

        guild = interaction.guild
        source_label = getattr(interaction.channel, "name", "source thread") or "source thread"
        source_url = build_message_url(guild.id, interaction.channel.id, public_message.id)
        if guild is not None:
            thread_results = await asyncio.gather(
                *(self.resolve_character_thread(guild, record) for record in updated_records),
                return_exceptions=True,
            )
            send_tasks = []
            source_channel_id = int(getattr(interaction.channel, "id", 0) or 0)
            for record, thread_result in zip(updated_records, thread_results):
                if isinstance(thread_result, Exception) or thread_result is None:
                    continue
                if int(getattr(thread_result, "id", 0) or 0) == source_channel_id:
                    continue
                send_tasks.append(
                    thread_result.send(
                        embed=self.build_thread_embed(action, record, amount, source_label, source_url, interaction.user.mention)
                    )
                )
            if send_tasks:
                await asyncio.gather(*send_tasks, return_exceptions=True)

    async def cog_application_command_check(self, interaction: nextcord.Interaction):
        if isinstance(interaction.user, nextcord.Member):
            return True
        if not interaction.response.is_done():
            await interaction.response.send_message("This command can only be used in the server.", ephemeral=True)
        else:
            await interaction.followup.send("This command can only be used in the server.", ephemeral=True)
        return False

    @nextcord.slash_command(
        name="influence",
        description="Show, give, spend, take, or override character Influence.",
    )
    async def influence(
        self,
        interaction: nextcord.Interaction,
        action: str = nextcord.SlashOption(
            required=True,
            description="Show (all), Spend (all), Take (staff only), Give (staff only), or Override (Director only).",
            autocomplete=True,
        ),
        character: str = nextcord.SlashOption(
            required=False,
            description="Character name. Leave blank to browse/select targets when supported.",
            autocomplete=True,
        ),
        quantity: int = nextcord.SlashOption(
            required=False,
            description="Amount to give/spend/take, or the exact value to set for Override.",
            min_value=0,
        ),
    ):
        action = str(action or "").strip().lower()
        if action.startswith("give"):
            action = "give"
        elif action.startswith("take"):
            action = "take"
        elif action.startswith("spend"):
            action = "spend"
        elif action.startswith("show"):
            action = "show"
        elif action.startswith("override"):
            action = "override"
        raw_character = str(character or "").strip()
        if action not in {"give", "spend", "show", "override", "take"}:
            await interaction.response.send_message("Please choose GIVE, SPEND, SHOW, TAKE, or OVERRIDE.", ephemeral=True)
            return

        if action == "give" and not user_is_staff(interaction.user):
            await interaction.response.send_message(
                "Only Directors and Supervisors can give Influence.",
                ephemeral=True,
            )
            return
        if action == "take" and not user_is_staff(interaction.user):
            await interaction.response.send_message(
                "Only Directors and Supervisors can take Influence.",
                ephemeral=True,
            )
            return
        if action == "override" and not user_is_director(interaction.user):
            await interaction.response.send_message(
                "Only Directors can override Influence.",
                ephemeral=True,
            )
            return

        if action == "show":
            if not raw_character or raw_character.strip().lower() == "all characters":
                records = sort_influence_records(_list_influence_records(), "alphabetical")
                view = InfluenceRosterView(interaction.user.id, records)
                await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)
                return
            role_id = parse_role_mention(raw_character)
            if role_id is not None:
                role = interaction.guild.get_role(role_id) if interaction.guild else None
                if role is None:
                    await interaction.response.send_message("I couldn't find that role.", ephemeral=True)
                    return
                owner_ids = {str(member.id) for member in role.members}
                records = [
                    dict(record)
                    for record in _list_influence_records()
                    if str(record.get("Owner", "")).strip() in owner_ids
                ]
                if not records:
                    await interaction.response.send_message("No character records are owned by members with that role.", ephemeral=True)
                    return
                view = InfluenceRosterView(interaction.user.id, sort_influence_records(records, "alphabetical"))
                embed = view.build_embed()
                embed.title = f"INFLUENCE // {str(role.name).upper()}"
                await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            record = _get_influence_record(raw_character)
            if record is None:
                await interaction.response.send_message("I couldn't find a character with that name.", ephemeral=True)
                return
            await interaction.response.send_message(embed=self.build_show_single_embed(record), ephemeral=True)
            return

        if action in {"give", "take", "override"}:
            initial_targets: list[dict] = []
            if raw_character:
                initial_targets, error = self.resolve_targets(action, interaction.user, raw_character, interaction.guild)
                if error:
                    await interaction.response.send_message(error, ephemeral=True)
                    return
            picker_records = self.build_target_picker_records(action, interaction.user)
            if not picker_records:
                await interaction.response.send_message("No character records are available to target.", ephemeral=True)
                return
            picker_view = InfluenceTargetPickerView(
                self,
                interaction.user.id,
                action,
                picker_records,
                quantity=quantity,
                initial_targets=initial_targets,
            )
            await interaction.response.send_message(
                embed=picker_view.build_embed(),
                view=picker_view,
                ephemeral=True,
            )
            return

        if not raw_character:
            await interaction.response.send_message("Choose a character name for that action.", ephemeral=True)
            return

        targets, error = self.resolve_targets(action, interaction.user, raw_character, interaction.guild)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return

        if action in {"give", "spend", "take", "override"} and quantity is None:
            quantity = await self.prompt_for_amount(interaction=interaction, action=action)
            if quantity is None:
                return
        else:
            validation_error = self.validate_amount_for_targets(action, targets, quantity)
            if validation_error:
                await interaction.response.send_message(validation_error, ephemeral=True)
                return

        validation_error = self.validate_amount_for_targets(action, targets, quantity)
        if validation_error:
            if interaction.response.is_done():
                await interaction.edit_original_message(
                    embed=nextcord.Embed(description=validation_error, color=EMBED_COLOR),
                    view=None,
                )
            else:
                await interaction.response.send_message(validation_error, ephemeral=True)
            return

        view = InfluenceConfirmView(self, interaction.user.id, action, targets, quantity)
        if interaction.response.is_done():
            await interaction.edit_original_message(embed=view.build_embed(), view=view)
        else:
            await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)

    @influence.on_autocomplete("action")
    async def autocomplete_actions(self, interaction: nextcord.Interaction, current: str):
        acting_user = await resolve_interaction_member(interaction)
        current = str(current or "").strip().lower()
        options = ["show", "spend"]
        if user_is_staff(acting_user):
            options.extend(["give", "take"])
        if user_is_director(acting_user):
            options.append("override")
        labels = {
            "show": "show",
            "spend": "spend",
            "take": "take (staff only)",
            "give": "give (staff only)",
            "override": "override (Director only)",
        }
        matches = [labels[option] for option in options if not current or current in option.lower() or current in labels[option].lower()]
        return matches[:25]

    @influence.on_autocomplete("character")
    async def autocomplete_characters(self, interaction: nextcord.Interaction, current: str):
        action = normalize_influence_action(selected_option_value(interaction, "action"))
        current_text = str(current or "").strip()
        acting_user = await resolve_interaction_member(interaction)
        if action == "show":
            records = _list_influence_records()
            names = sorted(
                [str(record.get("Name", "")).strip() for record in records if str(record.get("Name", "")).strip()],
                key=str.lower,
            )
            suggestions = []
            if not current_text or "all characters".startswith(current_text.lower()):
                suggestions.append("All Characters")
            suggestions.extend([name for name in names if not current_text or current_text.lower() in name.lower()])
            deduped: list[str] = []
            seen: set[str] = set()
            for suggestion in suggestions:
                key = suggestion.lower()
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(suggestion)
            return deduped[:25]
        if action in {"give", "override", "take"}:
            if not user_is_staff(acting_user):
                return []
            if action == "override" and not user_is_director(acting_user):
                return []
            records = _list_influence_records()
            names = sorted(
                [str(record.get("Name", "")).strip() for record in records if str(record.get("Name", "")).strip()],
                key=str.lower,
            )
            suggestions: list[str] = []
            lowered_current = current_text.lower()
            if user_is_director(acting_user) and (not current_text or "all".startswith(lowered_current)):
                suggestions.append("ALL")
            for name in names:
                if current_text and lowered_current not in name.lower():
                    continue
                suggestions.append(name)
            deduped: list[str] = []
            seen: set[str] = set()
            for suggestion in suggestions:
                key = suggestion.casefold()
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(suggestion)
            return deduped[:25]

        if action == "spend" or not user_is_staff(acting_user):
            all_matches = []
            records = _list_owned_influence_records(acting_user.id)
            names = sorted(
                [str(record.get("Name", "")).strip() for record in records if str(record.get("Name", "")).strip()],
                key=str.lower,
            )
            matches = [name for name in names if not current_text or current_text.lower() in name.lower()]
            return (all_matches + matches)[:25]

        if user_is_staff(acting_user):
            records = _list_influence_records()
            names = sorted(
                [str(record.get("Name", "")).strip() for record in records if str(record.get("Name", "")).strip()],
                key=str.lower,
            )
            matches = [name for name in names if not current_text or current_text.lower() in name.lower()]
            return matches[:25]

        return []

def setup(bot: commands.Bot):
    bot.add_cog(InfluenceCog(bot))
