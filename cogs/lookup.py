from typing import Iterable, Optional

import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands

from reference_storage import (
    bootstrap_reference_data,
    create_action_reference,
    create_boon,
    create_status_effect,
    create_technique,
    delete_action_reference,
    delete_boon,
    delete_status_effect,
    delete_technique,
    delete_lookup_view,
    get_action_reference,
    get_boon,
    get_status_effect,
    get_technique,
    list_action_references,
    list_boons,
    list_lookup_views,
    list_status_effects,
    list_techniques,
    update_action_reference,
    update_boon,
    update_status_effect,
    update_technique,
    upsert_lookup_view,
)


DIRECTOR_ROLE_ID = 1488146586755272738
TYPE_TECHNIQUES = "Techniques"
TYPE_BOONS = "Boons"
TYPE_STATUS_EFFECTS = "Status Effects"
TYPE_BASIC_ACTIONS = "Basic Actions"
TYPE_ACTIONS_LABEL = "Actions"
TYPE_BOND_ACTIONS = "Bond Actions"
TYPE_CHOICES = [TYPE_TECHNIQUES, TYPE_BOONS, TYPE_STATUS_EFFECTS, TYPE_ACTIONS_LABEL, TYPE_BOND_ACTIONS]
MOD_ACTION_EDIT = "EDIT"
MOD_ACTION_CREATE = "CREATE"
MOD_ACTION_DELETE = "DELETE"
VIEW_MODE_RESULT = "result"
VIEW_MODE_EDITOR = "editor"
EMBED_COLOR = 0xFF0000


def _normalize(value: str) -> str:
    return str(value or "").strip()


def _normalized_key(value: str) -> str:
    return " ".join(_normalize(value).casefold().split())


def _get_selected_option(interaction: Interaction, option_name: str) -> str:
    namespace_value = ""
    if hasattr(interaction, "namespace"):
        namespace_value = _normalize(getattr(interaction.namespace, option_name, ""))
        if namespace_value:
            return namespace_value

    data = getattr(interaction, "data", None) or {}
    for option in data.get("options", []) or []:
        if str(option.get("name", "")) == option_name:
            return _normalize(option.get("value", ""))
    return ""


def _strip_markdown_bold(value: str) -> str:
    return _normalize(value).strip("*").strip()


def _quote_lines(value: str) -> str:
    text = str(value or "")
    lines = text.splitlines() or [_normalize(text)]
    quoted_lines = []
    for line in lines:
        if line.strip():
            quoted_lines.append(f"> {line}")
        else:
            quoted_lines.append(">")
    return "\n".join(quoted_lines).strip() or ">"


def _match_names(values: Iterable[str], current: str) -> list[str]:
    needle = _normalize(current).lower()
    matches = []
    for value in values:
        candidate = _normalize(value)
        if not candidate:
            continue
        if needle and needle not in candidate.lower():
            continue
        matches.append(candidate)
    matches.sort(key=str.lower)
    return matches[:25]


def _resolve_type(value: str) -> str:
    normalized = _normalize(value).lower()
    if normalized == TYPE_BOONS.lower():
        return TYPE_BOONS
    if normalized == TYPE_STATUS_EFFECTS.lower():
        return TYPE_STATUS_EFFECTS
    if normalized in {TYPE_BASIC_ACTIONS.lower(), TYPE_ACTIONS_LABEL.lower()}:
        return TYPE_BASIC_ACTIONS
    if normalized == TYPE_BOND_ACTIONS.lower():
        return TYPE_BOND_ACTIONS
    return TYPE_TECHNIQUES


def _is_director(member: nextcord.abc.User | nextcord.Member) -> bool:
    roles = getattr(member, "roles", None) or []
    return any(getattr(role, "id", 0) == DIRECTOR_ROLE_ID for role in roles)


def _is_director_interaction(interaction: Interaction) -> bool:
    if _is_director(interaction.user):
        return True
    guild = getattr(interaction, "guild", None)
    if guild is None:
        return False
    member = guild.get_member(interaction.user.id)
    return _is_director(member) if member is not None else False


def _title_case_effect_category(value: str) -> str:
    cleaned = _normalize(value)
    return cleaned.title() if cleaned else "Unknown"


class TechniqueMetaModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", view: "LookupEditorView", data: dict):
        super().__init__("Edit Technique Metadata")
        self.cog = cog
        self.view_ref = view
        self.data = dict(data)
        self.technique_name = nextcord.ui.TextInput(
            label="Technique Name",
            default_value=_normalize(data.get("name", "")),
            max_length=100,
        )
        self.archetype = nextcord.ui.TextInput(
            label="Archetype",
            default_value=_normalize(data.get("archetype", "")),
            max_length=100,
        )
        self.keywords = nextcord.ui.TextInput(
            label="Keywords",
            default_value=_normalize(data.get("keywords", "")),
            required=False,
            max_length=300,
        )
        self.clock_seg = nextcord.ui.TextInput(
            label="Clock Seg",
            default_value=_normalize(data.get("clock_seg", "")),
            required=False,
            max_length=100,
        )
        self.add_item(self.technique_name)
        self.add_item(self.archetype)
        self.add_item(self.keywords)
        self.add_item(self.clock_seg)

    async def callback(self, interaction: nextcord.Interaction):
        self.data["name"] = _normalize(self.technique_name.value)
        self.data["archetype"] = _normalize(self.archetype.value)
        self.data["keywords"] = _normalize(self.keywords.value)
        self.data["clock_seg"] = _normalize(self.clock_seg.value)
        await interaction.response.edit_message(
            embed=self.cog.build_editor_embed(self.view_ref.entry_type, self.data),
            view=self.view_ref,
        )


class TechniqueLevelModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", view: "LookupEditorView", level_number: int, data: dict):
        super().__init__(f"Edit Technique Level {level_number}")
        self.cog = cog
        self.view_ref = view
        self.level_number = level_number
        self.data = dict(data)
        name_key = f"level_{level_number}_name"
        desc_key = f"level_{level_number}_description"
        self.level_name = nextcord.ui.TextInput(
            label=f"Level {level_number} Name",
            default_value=_normalize(data.get(name_key, "")),
            max_length=120,
        )
        self.level_description = nextcord.ui.TextInput(
            label=f"Level {level_number} Description",
            default_value=_normalize(data.get(desc_key, "")),
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.level_name)
        self.add_item(self.level_description)

    async def callback(self, interaction: nextcord.Interaction):
        self.data[f"level_{self.level_number}_name"] = _normalize(self.level_name.value)
        self.data[f"level_{self.level_number}_description"] = _normalize(self.level_description.value)
        await interaction.response.edit_message(
            embed=self.cog.build_editor_embed(self.view_ref.entry_type, self.data),
            view=self.view_ref,
        )


class BoonEditModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", view: "LookupEditorView", data: dict):
        super().__init__("Edit Boon")
        self.cog = cog
        self.view_ref = view
        self.data = dict(data)
        self.outlook = nextcord.ui.TextInput(
            label="Outlook",
            default_value=_normalize(data.get("outlook", "")),
            max_length=100,
        )
        self.boon = nextcord.ui.TextInput(
            label="Boon Name",
            default_value=_normalize(data.get("boon", "")),
            max_length=150,
        )
        self.description = nextcord.ui.TextInput(
            label="Description",
            default_value=_normalize(data.get("description", "")),
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.outlook)
        self.add_item(self.boon)
        self.add_item(self.description)

    async def callback(self, interaction: nextcord.Interaction):
        self.data["outlook"] = _normalize(self.outlook.value)
        self.data["boon"] = _normalize(self.boon.value)
        self.data["description"] = _normalize(self.description.value)
        await interaction.response.edit_message(
            embed=self.cog.build_editor_embed(self.view_ref.entry_type, self.data),
            view=self.view_ref,
        )


class StatusEffectEditModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", view: "LookupEditorView", data: dict):
        super().__init__("Edit Status Effect")
        self.cog = cog
        self.view_ref = view
        self.data = dict(data)
        self.effect_name = nextcord.ui.TextInput(
            label="Status Effect Name",
            default_value=_normalize(data.get("name", "")),
            max_length=100,
        )
        self.category = nextcord.ui.TextInput(
            label="Category",
            default_value=_normalize(data.get("category", "")),
            max_length=100,
        )
        self.rule_text = nextcord.ui.TextInput(
            label="Rules Text",
            default_value=_normalize(data.get("rule_text", "")),
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.removal_text = nextcord.ui.TextInput(
            label="Duration / Removal",
            default_value=_normalize(data.get("removal_text", "")),
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.effect_name)
        self.add_item(self.category)
        self.add_item(self.rule_text)
        self.add_item(self.removal_text)

    async def callback(self, interaction: nextcord.Interaction):
        self.data["name"] = _normalize(self.effect_name.value)
        self.data["category"] = _normalize(self.category.value)
        self.data["rule_text"] = _normalize(self.rule_text.value)
        self.data["removal_text"] = _normalize(self.removal_text.value)
        await interaction.response.edit_message(
            embed=self.cog.build_editor_embed(self.view_ref.entry_type, self.data),
            view=self.view_ref,
        )


class ActionReferenceEditModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", view: "LookupEditorView", data: dict):
        super().__init__("Edit Action Reference")
        self.cog = cog
        self.view_ref = view
        self.data = dict(data)
        self.action_name = nextcord.ui.TextInput(
            label="Action Name",
            default_value=_normalize(data.get("name", "")),
            max_length=100,
        )
        self.category = nextcord.ui.TextInput(
            label="Category",
            default_value=_normalize(data.get("category", "")),
            max_length=100,
        )
        self.cost = nextcord.ui.TextInput(
            label="Cost",
            default_value=_normalize(data.get("cost", "")),
            required=False,
            max_length=200,
        )
        self.description = nextcord.ui.TextInput(
            label="Description",
            default_value=_normalize(data.get("description", "")),
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.details = nextcord.ui.TextInput(
            label="Details",
            default_value=_normalize(data.get("details", "")),
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            max_length=4000,
        )
        self.add_item(self.action_name)
        self.add_item(self.category)
        self.add_item(self.cost)
        self.add_item(self.description)
        self.add_item(self.details)

    async def callback(self, interaction: nextcord.Interaction):
        self.data["name"] = _normalize(self.action_name.value)
        self.data["category"] = _normalize(self.category.value)
        self.data["cost"] = _normalize(self.cost.value)
        self.data["description"] = _normalize(self.description.value)
        self.data["details"] = _normalize(self.details.value)
        await interaction.response.edit_message(
            embed=self.cog.build_editor_embed(self.view_ref.entry_type, self.data),
            view=self.view_ref,
        )


class AddTechniqueModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog"):
        super().__init__("Add Technique")
        self.cog = cog
        self.technique_name = nextcord.ui.TextInput(label="Technique Name", max_length=100)
        self.archetype = nextcord.ui.TextInput(label="Archetype", max_length=100)
        self.keywords = nextcord.ui.TextInput(label="Keywords", required=False, max_length=300)
        self.clock_seg = nextcord.ui.TextInput(label="Clock Seg", required=False, max_length=100)
        self.add_item(self.technique_name)
        self.add_item(self.archetype)
        self.add_item(self.keywords)
        self.add_item(self.clock_seg)

    async def callback(self, interaction: nextcord.Interaction):
        payload = {
            "name": _normalize(self.technique_name.value),
            "archetype": _normalize(self.archetype.value),
            "keywords": _normalize(self.keywords.value),
            "clock_seg": _normalize(self.clock_seg.value),
            "level_1_name": "",
            "level_1_description": "",
            "level_2_name": "",
            "level_2_description": "",
            "level_3_name": "",
            "level_3_description": "",
        }
        if not payload["name"]:
            await interaction.response.send_message("Technique name is required.", ephemeral=True)
            return
        if not create_technique(payload):
            await interaction.response.send_message("A technique with that name already exists.", ephemeral=True)
            return
        await self.cog.send_result_message(interaction, interaction.user.id, TYPE_TECHNIQUES, payload, payload["name"])


class AddBoonModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog"):
        super().__init__("Add Boon")
        self.cog = cog
        self.outlook = nextcord.ui.TextInput(label="Outlook", max_length=100)
        self.boon = nextcord.ui.TextInput(label="Boon Name", max_length=150)
        self.description = nextcord.ui.TextInput(
            label="Description",
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.outlook)
        self.add_item(self.boon)
        self.add_item(self.description)

    async def callback(self, interaction: nextcord.Interaction):
        payload = {
            "outlook": _normalize(self.outlook.value),
            "boon": _normalize(self.boon.value),
            "description": _normalize(self.description.value),
        }
        if not payload["outlook"] or not payload["boon"]:
            await interaction.response.send_message("Outlook and boon name are required.", ephemeral=True)
            return
        if not create_boon(payload):
            await interaction.response.send_message("That boon already exists for this outlook.", ephemeral=True)
            return
        await self.cog.send_result_message(
            interaction,
            interaction.user.id,
            TYPE_BOONS,
            payload,
            payload["outlook"],
            payload["boon"],
        )


class AddStatusEffectModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog"):
        super().__init__("Add Status Effect")
        self.cog = cog
        self.effect_name = nextcord.ui.TextInput(label="Status Effect Name", max_length=100)
        self.category = nextcord.ui.TextInput(label="Category", max_length=100)
        self.rule_text = nextcord.ui.TextInput(
            label="Rules Text",
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.removal_text = nextcord.ui.TextInput(
            label="Duration / Removal",
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.add_item(self.effect_name)
        self.add_item(self.category)
        self.add_item(self.rule_text)
        self.add_item(self.removal_text)

    async def callback(self, interaction: nextcord.Interaction):
        payload = {
            "name": _normalize(self.effect_name.value),
            "category": _normalize(self.category.value),
            "rule_text": _normalize(self.rule_text.value),
            "removal_text": _normalize(self.removal_text.value),
        }
        if not payload["name"]:
            await interaction.response.send_message("Status effect name is required.", ephemeral=True)
            return
        if not create_status_effect(payload):
            await interaction.response.send_message("A status effect with that name already exists.", ephemeral=True)
            return
        await self.cog.send_result_message(interaction, interaction.user.id, TYPE_STATUS_EFFECTS, payload, payload["name"])


class AddActionReferenceModal(nextcord.ui.Modal):
    def __init__(self, cog: "LookupReferenceCog", action_group: str):
        super().__init__(f"Create {action_group[:-1] if action_group.endswith('s') else action_group}")
        self.cog = cog
        self.action_group = action_group
        self.action_name = nextcord.ui.TextInput(label="Action Name", max_length=100)
        self.category = nextcord.ui.TextInput(label="Category", max_length=100)
        self.cost = nextcord.ui.TextInput(label="Cost", required=False, max_length=200)
        self.description = nextcord.ui.TextInput(
            label="Description",
            style=nextcord.TextInputStyle.paragraph,
            max_length=4000,
        )
        self.details = nextcord.ui.TextInput(
            label="Details",
            style=nextcord.TextInputStyle.paragraph,
            required=False,
            max_length=4000,
        )
        self.add_item(self.action_name)
        self.add_item(self.category)
        self.add_item(self.cost)
        self.add_item(self.description)
        self.add_item(self.details)

    async def callback(self, interaction: nextcord.Interaction):
        payload = {
            "action_group": self.action_group,
            "name": _normalize(self.action_name.value),
            "category": _normalize(self.category.value),
            "cost": _normalize(self.cost.value),
            "description": _normalize(self.description.value),
            "details": _normalize(self.details.value),
        }
        if not payload["name"]:
            await interaction.response.send_message("Action name is required.", ephemeral=True)
            return
        if not create_action_reference(payload):
            await interaction.response.send_message("An action with that name already exists in this group.", ephemeral=True)
            return
        await self.cog.send_result_message(interaction, interaction.user.id, self.action_group, payload, payload["name"])


class LookupResultView(nextcord.ui.View):
    def __init__(
        self,
        cog: "LookupReferenceCog",
        message_id: int,
        owner_id: int,
    ):
        super().__init__(timeout=None)
        self.cog = cog
        self.message_id = int(message_id)
        self.owner_id = int(owner_id)
        self.add_item(
            LookupResultCloseButton()
        )

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id == self.owner_id or _is_director_interaction(interaction):
            return True
        await interaction.response.send_message("Only the requester or a Director can close this lookup.", ephemeral=True)
        return False

    async def on_timeout(self):
        return

class LookupEditorView(nextcord.ui.View):
    def __init__(
        self,
        cog: "LookupReferenceCog",
        message_id: int,
        owner_id: int,
        entry_type: str,
        primary_key: str,
        secondary_key: str = "",
    ):
        super().__init__(timeout=None)
        self.cog = cog
        self.message_id = int(message_id)
        self.owner_id = int(owner_id)
        self.entry_type = _resolve_type(entry_type)
        self.primary_key = _normalize(primary_key)
        self.secondary_key = _normalize(secondary_key)

        if self.entry_type == TYPE_BOONS:
            self.add_item(LookupEditorActionButton("Edit Boon", nextcord.ButtonStyle.primary, "lookup:editor:edit_boon"))
        elif self.entry_type in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            self.add_item(LookupEditorActionButton("Edit Action", nextcord.ButtonStyle.primary, "lookup:editor:edit_action"))
        elif self.entry_type == TYPE_STATUS_EFFECTS:
            self.add_item(LookupEditorActionButton("Edit Status", nextcord.ButtonStyle.primary, "lookup:editor:edit_status"))
        elif self.entry_type == TYPE_TECHNIQUES:
            self.add_item(LookupEditorActionButton("Edit Meta", nextcord.ButtonStyle.primary, "lookup:editor:edit_meta"))
            self.add_item(LookupEditorActionButton("Edit L1", nextcord.ButtonStyle.secondary, "lookup:editor:edit_l1"))
            self.add_item(LookupEditorActionButton("Edit L2", nextcord.ButtonStyle.secondary, "lookup:editor:edit_l2"))
            self.add_item(LookupEditorActionButton("Edit L3", nextcord.ButtonStyle.secondary, "lookup:editor:edit_l3"))

        self.add_item(LookupEditorActionButton("Confirm", nextcord.ButtonStyle.success, "lookup:editor:confirm"))
        self.add_item(LookupEditorActionButton("Cancel", nextcord.ButtonStyle.danger, "lookup:editor:cancel"))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not _is_director_interaction(interaction):
            await interaction.response.send_message("Only Directors can use the edit controls.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        return


class LookupResultCloseButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Close Embed", style=nextcord.ButtonStyle.danger, custom_id="lookup:result:close")

    async def callback(self, interaction: nextcord.Interaction):
        view: LookupResultView = self.view
        if interaction.user.id != view.owner_id and not _is_director_interaction(interaction):
            await interaction.response.send_message("Only the requester or a Director can close this lookup.", ephemeral=True)
            return
        delete_lookup_view(view.message_id)
        try:
            await interaction.response.defer()
        except Exception:
            pass
        await interaction.message.delete()


class LookupEditorActionButton(nextcord.ui.Button):
    def __init__(self, label: str, style: nextcord.ButtonStyle, custom_id: str):
        super().__init__(label=label, style=style, custom_id=custom_id)

    async def callback(self, interaction: nextcord.Interaction):
        view: LookupEditorView = self.view
        await view.cog.handle_editor_action(interaction, view, self.custom_id)


class LookupDeleteConfirmView(nextcord.ui.View):
    def __init__(self, cog: "LookupReferenceCog", owner_id: int, entry_type: str, primary_key: str, secondary_key: str = ""):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = int(owner_id)
        self.entry_type = _resolve_type(entry_type)
        self.primary_key = _normalize(primary_key)
        self.secondary_key = _normalize(secondary_key)

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not _is_director_interaction(interaction):
            await interaction.response.send_message("Only Directors can use lookup mod actions.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Confirm", style=nextcord.ButtonStyle.success)
    async def confirm(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        deleted = self.cog.delete_lookup_entry(self.entry_type, self.primary_key, self.secondary_key)
        if not deleted:
            await interaction.response.edit_message(
                embed=nextcord.Embed(
                    title="Lookup Delete Failed",
                    description="I couldn't delete that lookup entry.",
                    color=EMBED_COLOR,
                ),
                view=None,
            )
            return
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                title="Lookup Entry Deleted",
                description="The selected lookup entry has been removed from the local archive.",
                color=EMBED_COLOR,
            ),
            view=None,
        )

    @nextcord.ui.button(label="Cancel", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.edit_message(
            embed=nextcord.Embed(
                title="Lookup Delete Canceled",
                description="No changes were made.",
                color=EMBED_COLOR,
            ),
            view=None,
        )


class LookupReferenceCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._registered_lookup_views = False

    async def cog_load(self):
        bootstrap_reference_data()
        if not self._registered_lookup_views:
            await self._register_lookup_views()
            self._registered_lookup_views = True

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._registered_lookup_views:
            await self._register_lookup_views()
            self._registered_lookup_views = True

    async def _register_lookup_views(self):
        for record in list_lookup_views():
            message_id = int(record.get("message_id", 0) or 0)
            owner_id = int(record.get("owner_id", 0) or 0)
            entry_type = _resolve_type(str(record.get("entry_type", "")))
            view_mode = _normalize(record.get("view_mode", ""))
            primary_key = str(record.get("primary_key", "") or "")
            secondary_key = str(record.get("secondary_key", "") or "")
            if not message_id:
                continue
            if view_mode == VIEW_MODE_EDITOR:
                self.bot.add_view(
                    LookupEditorView(self, message_id, owner_id, entry_type, primary_key, secondary_key),
                    message_id=message_id,
                )
            else:
                self.bot.add_view(
                    LookupResultView(self, message_id, owner_id),
                    message_id=message_id,
                )

    def _type_names(self) -> list[str]:
        return TYPE_CHOICES

    def _reference_names_for_type(self, entry_type: str) -> list[str]:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            return [str(entry["boon"]) for entry in list_boons()]
        if resolved == TYPE_STATUS_EFFECTS:
            return [str(entry["name"]) for entry in list_status_effects()]
        if resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            return [str(entry["name"]) for entry in list_action_references(resolved)]
        return [str(entry["name"]) for entry in list_techniques()]

    def _find_boon_by_name(self, boon_name: str) -> Optional[dict]:
        entry_name = _normalized_key(boon_name)
        return next(
            (entry for entry in list_boons() if _normalized_key(str(entry.get("boon", ""))) == entry_name),
            None,
        )

    def _find_technique_by_name(self, technique_name: str) -> Optional[dict]:
        entry_name = _normalized_key(technique_name)
        exact = next(
            (entry for entry in list_techniques() if _normalized_key(str(entry.get("name", ""))) == entry_name),
            None,
        )
        if exact is not None:
            return get_technique(str(exact.get("name", ""))) or exact
        partial = next(
            (entry for entry in list_techniques() if entry_name and entry_name in _normalized_key(str(entry.get("name", "")))),
            None,
        )
        if partial is not None:
            return get_technique(str(partial.get("name", ""))) or partial
        return None

    def _find_status_effect_by_name(self, effect_name: str) -> Optional[dict]:
        entry_name = _normalized_key(effect_name)
        exact = next(
            (entry for entry in list_status_effects() if _normalized_key(str(entry.get("name", ""))) == entry_name),
            None,
        )
        if exact is not None:
            return get_status_effect(str(exact.get("name", ""))) or exact
        partial = next(
            (entry for entry in list_status_effects() if entry_name and entry_name in _normalized_key(str(entry.get("name", "")))),
            None,
        )
        if partial is not None:
            return get_status_effect(str(partial.get("name", ""))) or partial
        return None

    def _find_action_reference_by_name(self, action_group: str, action_name: str) -> Optional[dict]:
        entry_name = _normalized_key(action_name)
        exact = next(
            (entry for entry in list_action_references(action_group) if _normalized_key(str(entry.get("name", ""))) == entry_name),
            None,
        )
        if exact is not None:
            return get_action_reference(action_group, str(exact.get("name", ""))) or exact
        partial = next(
            (entry for entry in list_action_references(action_group) if entry_name and entry_name in _normalized_key(str(entry.get("name", "")))),
            None,
        )
        if partial is not None:
            return get_action_reference(action_group, str(partial.get("name", ""))) or partial
        return None

    def get_result_payload(self, entry_type: str, name: str) -> Optional[dict]:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            boon_entry = self._find_boon_by_name(name)
            if boon_entry is None:
                return None
            return get_boon(str(boon_entry["outlook"]), str(boon_entry["boon"])) or boon_entry
        if resolved == TYPE_STATUS_EFFECTS:
            return self._find_status_effect_by_name(name)
        if resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            return self._find_action_reference_by_name(resolved, name)
        return self._find_technique_by_name(name)

    def delete_lookup_entry(self, entry_type: str, primary_key: str, secondary_key: str = "") -> bool:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            return delete_boon(primary_key, secondary_key)
        if resolved == TYPE_STATUS_EFFECTS:
            return delete_status_effect(primary_key)
        if resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            return delete_action_reference(resolved, primary_key)
        return delete_technique(primary_key)

    def get_payload_by_keys(self, entry_type: str, primary_key: str, secondary_key: str = "") -> Optional[dict]:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            return get_boon(primary_key, secondary_key)
        if resolved == TYPE_STATUS_EFFECTS:
            return get_status_effect(primary_key)
        if resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            return get_action_reference(resolved, primary_key)
        return get_technique(primary_key)

    def _lookup_title_prefix(self, entry_type: str) -> str:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_TECHNIQUES:
            return "TECHNIQUE"
        if resolved == TYPE_BOONS:
            return "BOON"
        if resolved == TYPE_STATUS_EFFECTS:
            return "STATUS EFFECT"
        if resolved == TYPE_BOND_ACTIONS:
            return "BOND ACTION"
        return "ACTION"

    def _compact_lookup_embed(self, title: str, meta_lines: list[str], body_parts: list[str]) -> nextcord.Embed:
        description_parts: list[str] = []
        if meta_lines:
            description_parts.append("\n".join(meta_lines))
        visible_body = [part for part in body_parts if _normalize(part)]
        if visible_body:
            if description_parts:
                description_parts.append("")
            description_parts.append("\n\n".join(visible_body))
        return nextcord.Embed(
            title=title,
            description="\n".join(description_parts) if description_parts else "No description recorded.",
            color=EMBED_COLOR,
        )

    def build_technique_embed(self, technique: dict, technique_level: Optional[int] = None) -> nextcord.Embed:
        title = _normalize(technique.get("name", "")) or "Technique"
        archetype = _normalize(technique.get("archetype", "")) or "Unknown"
        keywords = _normalize(technique.get("keywords", "")) or "None listed"
        complexity_value = _normalize(technique.get("complexity", ""))
        complexity = int(complexity_value) if complexity_value.isdigit() else 0
        complexity_text = "✪" * complexity if complexity > 0 else "✪"
        alt_resource_flag = _normalize(technique.get("alt_resource", "")).casefold() in {"true", "yes", "1"}
        title_suffix = f", LEVEL {technique_level}" if technique_level in {1, 2, 3} else ""
        meta_lines = [
            f"> {archetype.upper()} Archetype / {complexity_text}",
            f"> **Keywords:** *{keywords}*",
        ]
        if alt_resource_flag:
            meta_lines.append("> **Alt Resource.** Can't take with other alt resources.")
        roman = {1: "I", 2: "II", 3: "III"}
        levels_to_show = [technique_level] if technique_level in {1, 2, 3} else [1, 2, 3]
        level_blocks: list[str] = []
        for level_number in levels_to_show:
            level_name = _normalize(technique.get(f"level_{level_number}_name", "")) or "Unnamed"
            level_description = _normalize(technique.get(f"level_{level_number}_description", "")) or "No description recorded."
            level_blocks.append(f"**Level {roman[level_number]} // {level_name}**\n{level_description}")
        return self._compact_lookup_embed(
            f"TECHNIQUE // {title}{title_suffix}",
            meta_lines,
            level_blocks,
        )

    def build_boon_embed(self, boon: dict) -> nextcord.Embed:
        boon_name = _normalize(boon.get("boon", "")) or "Boon"
        outlook = _normalize(boon.get("outlook", "")) or "Unknown Outlook"
        description = _normalize(boon.get("description", "")) or "No description recorded."
        return self._compact_lookup_embed(
            f"BOON // {boon_name}",
            [f"> *{outlook}*"],
            [description],
        )

    def build_status_effect_embed(self, effect: dict) -> nextcord.Embed:
        effect_name = _normalize(effect.get("name", "")) or "Status Effect"
        category = _title_case_effect_category(effect.get("category", "")) or "Other"
        rule_text = _normalize(effect.get("rule_text", "")) or "No rule text recorded."
        removal_text = _normalize(effect.get("removal_text", "")) or "No removal text recorded."
        return self._compact_lookup_embed(
            f"STATUS EFFECT // {effect_name}",
            [f"> **Category:** *{category}*"],
            [rule_text, f"**Duration / Removal**\n{removal_text}"],
        )

    def build_action_reference_embed(self, entry_type: str, action: dict) -> nextcord.Embed:
        action_name = _normalize(action.get("name", "")) or "Action"
        category = _normalize(action.get("category", "")) or "Action"
        cost = _normalize(action.get("cost", "")) or "No listed cost."
        description = _normalize(action.get("description", "")) or "No description recorded."
        details = _normalize(action.get("details", ""))
        resolved = _resolve_type(entry_type)
        meta_lines = [f"> {category}"] if resolved != TYPE_BOND_ACTIONS else []
        meta_lines.append(f"> {cost}")
        body_parts = [description]
        if details:
            body_parts.append(details)
        return self._compact_lookup_embed(
            f"{self._lookup_title_prefix(resolved)} // {action_name}",
            meta_lines,
            body_parts,
        )

    def build_result_embed(self, entry_type: str, payload: dict, technique_level: Optional[int] = None) -> nextcord.Embed:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            return self.build_boon_embed(payload)
        if resolved == TYPE_STATUS_EFFECTS:
            return self.build_status_effect_embed(payload)
        if resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            return self.build_action_reference_embed(resolved, payload)
        return self.build_technique_embed(payload, technique_level=technique_level)

    def build_editor_embed(self, entry_type: str, payload: dict) -> nextcord.Embed:
        resolved = _resolve_type(entry_type)
        if resolved == TYPE_BOONS:
            boon_name = _normalize(payload.get("boon", "")) or "Boon"
            outlook = _normalize(payload.get("outlook", "")) or "Unknown Outlook"
            description = _normalize(payload.get("description", "")) or "No description recorded."
            embed = nextcord.Embed(
                title="REFERENCE EDITOR // BOON",
                description=_quote_lines(f"**{boon_name}**"),
                color=EMBED_COLOR,
            )
            embed.add_field(name="Outlook", value=outlook, inline=False)
            embed.add_field(name="Description", value=description, inline=False)
        elif resolved == TYPE_STATUS_EFFECTS:
            effect_name = _normalize(payload.get("name", "")) or "Status Effect"
            category = _title_case_effect_category(payload.get("category", ""))
            rule_text = _normalize(payload.get("rule_text", "")) or "No rule text recorded."
            removal_text = _normalize(payload.get("removal_text", "")) or "No removal text recorded."
            embed = nextcord.Embed(
                title="REFERENCE EDITOR // STATUS EFFECT",
                description=_quote_lines(f"**{effect_name}**"),
                color=EMBED_COLOR,
            )
            embed.add_field(name="Category", value=category, inline=False)
            embed.add_field(name="Rules Text", value=rule_text, inline=False)
            embed.add_field(name="Duration / Removal", value=removal_text, inline=False)
        elif resolved in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            action_name = _normalize(payload.get("name", "")) or "Action"
            category = _normalize(payload.get("category", "")) or "Action"
            cost = _normalize(payload.get("cost", "")) or "No listed cost."
            description = _normalize(payload.get("description", "")) or "No description recorded."
            details = _normalize(payload.get("details", "")) or "No additional notes recorded."
            embed = nextcord.Embed(
                title="REFERENCE EDITOR // ACTION",
                description=_quote_lines(f"**{action_name}**"),
                color=EMBED_COLOR,
            )
            embed.add_field(name="Category", value=category, inline=True)
            embed.add_field(name="Cost", value=cost, inline=True)
            embed.add_field(name="Description", value=description, inline=False)
            embed.add_field(name="Details", value=details, inline=False)
        else:
            title = _normalize(payload.get("name", "")) or "Technique"
            archetype = _normalize(payload.get("archetype", "")) or "Unknown"
            keywords = _normalize(payload.get("keywords", "")) or "None listed"
            clock_seg = _normalize(payload.get("clock_seg", "")) or "None"
            embed = nextcord.Embed(
                title="REFERENCE EDITOR // TECHNIQUE",
                description=_quote_lines(f"**{title}**"),
                color=EMBED_COLOR,
            )
            embed.add_field(name="Archetype", value=archetype, inline=True)
            embed.add_field(name="Keywords", value=keywords, inline=True)
            embed.add_field(name="Clock Seg", value=clock_seg, inline=True)
            roman = {1: "I", 2: "II", 3: "III"}
            for level_number in [1, 2, 3]:
                embed.add_field(
                    name=f"Level {roman[level_number]} // {_normalize(payload.get(f'level_{level_number}_name', '')) or 'Unnamed'}",
                    value=_normalize(payload.get(f"level_{level_number}_description", "")) or "No description recorded.",
                    inline=False,
                )
        embed.set_footer(text="Directors only // Review changes, then confirm or cancel")
        return embed

    def parse_technique_from_embed(self, embed: nextcord.Embed, fallback: "LookupEditorView") -> dict:
        payload = self.get_payload_by_keys(TYPE_TECHNIQUES, fallback.primary_key) or {}
        payload.update(
            {
                "name": _strip_markdown_bold(embed.description or payload.get("name", "")),
                "archetype": "",
                "keywords": "",
                "clock_seg": "",
                "level_1_name": "",
                "level_1_description": "",
                "level_2_name": "",
                "level_2_description": "",
                "level_3_name": "",
                "level_3_description": "",
            }
        )
        for field in embed.fields:
            field_name = _normalize(field.name)
            field_value = _normalize(field.value)
            if field_name == "Archetype":
                payload["archetype"] = field_value
            elif field_name == "Keywords":
                payload["keywords"] = field_value
            elif field_name == "Clock Seg":
                payload["clock_seg"] = "" if field_value == "None" else field_value
            elif field_name.startswith("Level I //"):
                payload["level_1_name"] = field_name.split("//", 1)[1].strip()
                payload["level_1_description"] = field_value
            elif field_name.startswith("Level II //"):
                payload["level_2_name"] = field_name.split("//", 1)[1].strip()
                payload["level_2_description"] = field_value
            elif field_name.startswith("Level III //"):
                payload["level_3_name"] = field_name.split("//", 1)[1].strip()
                payload["level_3_description"] = field_value
        return payload

    def parse_boon_from_embed(self, embed: nextcord.Embed, fallback: "LookupEditorView") -> dict:
        payload = self.get_payload_by_keys(TYPE_BOONS, fallback.primary_key, fallback.secondary_key) or {}
        payload["boon"] = _strip_markdown_bold(embed.description or payload.get("boon", ""))
        payload.setdefault("outlook", "")
        payload.setdefault("description", "")
        for field in embed.fields:
            field_name = _normalize(field.name)
            field_value = _normalize(field.value)
            if field_name == "Outlook":
                payload["outlook"] = field_value
            elif field_name == "Description":
                payload["description"] = field_value
        return payload

    def parse_status_effect_from_embed(self, embed: nextcord.Embed, fallback: "LookupEditorView") -> dict:
        payload = self.get_payload_by_keys(TYPE_STATUS_EFFECTS, fallback.primary_key) or {}
        payload["name"] = _strip_markdown_bold(embed.description or payload.get("name", ""))
        payload.setdefault("category", "")
        payload.setdefault("rule_text", "")
        payload.setdefault("removal_text", "")
        for field in embed.fields:
            field_name = _normalize(field.name)
            field_value = _normalize(field.value)
            if field_name == "Category":
                payload["category"] = field_value
            elif field_name == "Rules Text":
                payload["rule_text"] = field_value
            elif field_name == "Duration / Removal":
                payload["removal_text"] = field_value
        return payload

    def parse_action_reference_from_embed(self, embed: nextcord.Embed, fallback: "LookupEditorView") -> dict:
        payload = self.get_payload_by_keys(fallback.entry_type, fallback.primary_key) or {}
        payload["action_group"] = fallback.entry_type
        payload["name"] = _strip_markdown_bold(embed.description or payload.get("name", ""))
        payload.setdefault("category", "")
        payload.setdefault("cost", "")
        payload.setdefault("description", "")
        payload.setdefault("details", "")
        for field in embed.fields:
            field_name = _normalize(field.name)
            field_value = _normalize(field.value)
            if field_name == "Category":
                payload["category"] = field_value
            elif field_name == "Cost":
                payload["cost"] = field_value
            elif field_name == "Description":
                payload["description"] = field_value
            elif field_name == "Details":
                payload["details"] = field_value
        return payload

    def get_editor_payload(self, view: "LookupEditorView", interaction: nextcord.Interaction) -> dict:
        embed = interaction.message.embeds[0] if interaction.message and interaction.message.embeds else None
        if view.entry_type == TYPE_BOONS:
            if embed is None:
                return self.get_payload_by_keys(TYPE_BOONS, view.primary_key, view.secondary_key) or {}
            return self.parse_boon_from_embed(embed, view)
        if view.entry_type == TYPE_STATUS_EFFECTS:
            if embed is None:
                return self.get_payload_by_keys(TYPE_STATUS_EFFECTS, view.primary_key) or {}
            return self.parse_status_effect_from_embed(embed, view)
        if view.entry_type in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            if embed is None:
                return self.get_payload_by_keys(view.entry_type, view.primary_key) or {}
            return self.parse_action_reference_from_embed(embed, view)
        if embed is None:
            return self.get_payload_by_keys(TYPE_TECHNIQUES, view.primary_key) or {}
        return self.parse_technique_from_embed(embed, view)

    async def send_result_message(
        self,
        interaction: Interaction,
        owner_id: int,
        entry_type: str,
        payload: dict,
        primary_key: str,
        secondary_key: str = "",
    ):
        await interaction.response.send_message(embed=self.build_result_embed(entry_type, payload))
        message = await interaction.original_message()
        view = LookupResultView(self, message.id, owner_id)
        await message.edit(view=view)
        upsert_lookup_view(
            message.id,
            message.channel.id,
            owner_id,
            entry_type,
            VIEW_MODE_RESULT,
            primary_key,
            secondary_key,
        )

    async def send_editor_message(
        self,
        interaction: Interaction,
        owner_id: int,
        entry_type: str,
        payload: dict,
        primary_key: str,
        secondary_key: str = "",
    ):
        await interaction.response.send_message(
            embed=self.build_editor_embed(entry_type, payload),
            view=LookupEditorView(self, 0, owner_id, entry_type, primary_key, secondary_key),
            ephemeral=True,
        )

    async def handle_editor_action(self, interaction: nextcord.Interaction, editor_view: LookupEditorView, custom_id: str):
        message = interaction.message
        if message is None:
            await interaction.response.send_message("This editor is no longer available.", ephemeral=True)
            return

        primary_key = editor_view.primary_key
        secondary_key = editor_view.secondary_key
        entry_type = editor_view.entry_type
        owner_id = editor_view.owner_id

        if custom_id == "lookup:editor:cancel":
            delete_lookup_view(message.id)
            try:
                await interaction.response.defer()
            except Exception:
                pass
            await message.delete()
            return

        if custom_id == "lookup:editor:confirm":
            if entry_type == TYPE_BOONS:
                payload = self.parse_boon_from_embed(message.embeds[0], editor_view)
                saved = update_boon(primary_key, secondary_key, payload)
                new_primary = str(payload.get("outlook", ""))
                new_secondary = str(payload.get("boon", ""))
            elif entry_type == TYPE_STATUS_EFFECTS:
                payload = self.parse_status_effect_from_embed(message.embeds[0], editor_view)
                saved = update_status_effect(primary_key, payload)
                new_primary = str(payload.get("name", ""))
                new_secondary = ""
            elif entry_type in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
                payload = self.parse_action_reference_from_embed(message.embeds[0], editor_view)
                saved = update_action_reference(entry_type, primary_key, payload)
                new_primary = str(payload.get("name", ""))
                new_secondary = ""
            else:
                payload = self.parse_technique_from_embed(message.embeds[0], editor_view)
                saved = update_technique(primary_key, payload)
                new_primary = str(payload.get("name", ""))
                new_secondary = ""

            if not saved:
                await interaction.response.send_message("I couldn't save those changes.", ephemeral=True)
                return

            result_view = LookupResultView(self, message.id, owner_id)
            result_embed = self.build_result_embed(entry_type, payload)
            result_embed.set_footer(text="CONTROL Reference Archive // Changes saved")
            upsert_lookup_view(
                message.id,
                message.channel.id,
                owner_id,
                entry_type,
                VIEW_MODE_RESULT,
                new_primary,
                new_secondary,
            )
            await interaction.response.edit_message(embed=result_embed, view=result_view)
            return

        current_payload = self.get_editor_payload(editor_view, interaction)
        if custom_id == "lookup:editor:edit_meta":
            await interaction.response.send_modal(TechniqueMetaModal(self, editor_view, current_payload))
            return
        if custom_id == "lookup:editor:edit_l1":
            await interaction.response.send_modal(TechniqueLevelModal(self, editor_view, 1, current_payload))
            return
        if custom_id == "lookup:editor:edit_l2":
            await interaction.response.send_modal(TechniqueLevelModal(self, editor_view, 2, current_payload))
            return
        if custom_id == "lookup:editor:edit_l3":
            await interaction.response.send_modal(TechniqueLevelModal(self, editor_view, 3, current_payload))
            return
        if custom_id == "lookup:editor:edit_boon":
            await interaction.response.send_modal(BoonEditModal(self, editor_view, current_payload))
            return
        if custom_id == "lookup:editor:edit_status":
            await interaction.response.send_modal(StatusEffectEditModal(self, editor_view, current_payload))
            return
        if custom_id == "lookup:editor:edit_action":
            await interaction.response.send_modal(ActionReferenceEditModal(self, editor_view, current_payload))
            return

    @nextcord.slash_command(
        name="lookup",
        description="Look up gameplay features in DAWN THE RPG.",
    )
    async def lookup(
        self,
        interaction: Interaction,
        type: str = SlashOption(
            name="type",
            description="Select whether to search Techniques, Boons, or Status Effects.",
            required=True,
            autocomplete=True,
        ),
        name: str = SlashOption(
            name="name",
            description="Select the specific reference entry to display.",
            required=True,
            autocomplete=True,
        ),
        technique_level: Optional[int] = SlashOption(
            name="technique-level",
            description="Limit output to the selected level.",
            required=False,
            choices={"1": 1, "2": 2, "3": 3},
        ),
        mod_action: Optional[str] = SlashOption(
            name="mod-action",
            description="Optional Director-only action. Supports EDIT, CREATE, and DELETE.",
            required=False,
            autocomplete=True,
        ),
    ):
        entry_type = _resolve_type(type)
        entry_name = _normalize(name)
        requested_action = _normalize(mod_action).upper()

        if requested_action in {MOD_ACTION_EDIT, MOD_ACTION_CREATE, MOD_ACTION_DELETE} and not _is_director_interaction(interaction):
            await interaction.response.send_message("Only Directors can use lookup mod actions.", ephemeral=True)
            return

        if requested_action == MOD_ACTION_CREATE:
            if entry_type == TYPE_BOONS:
                await interaction.response.send_modal(AddBoonModal(self))
            elif entry_type == TYPE_STATUS_EFFECTS:
                await interaction.response.send_modal(AddStatusEffectModal(self))
            elif entry_type in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
                await interaction.response.send_modal(AddActionReferenceModal(self, entry_type))
            else:
                await interaction.response.send_modal(AddTechniqueModal(self))
            return

        if not entry_name:
            await interaction.response.send_message("Please choose a lookup entry name.", ephemeral=True)
            return

        payload = self.get_result_payload(entry_type, entry_name)
        if payload is None:
            await interaction.response.send_message(
                f'No {entry_type[:-1].lower() if entry_type.endswith("s") else entry_type.lower()} named "{entry_name}" was found in the local archive.',
                ephemeral=True,
            )
            return

        selected_technique_level = technique_level if entry_type == TYPE_TECHNIQUES else None

        if entry_type == TYPE_BOONS:
            primary_key = str(payload.get("outlook", ""))
            secondary_key = str(payload.get("boon", ""))
        elif entry_type == TYPE_STATUS_EFFECTS:
            primary_key = str(payload.get("name", ""))
            secondary_key = ""
        elif entry_type in {TYPE_BASIC_ACTIONS, TYPE_BOND_ACTIONS}:
            primary_key = str(payload.get("name", ""))
            secondary_key = ""
        else:
            primary_key = str(payload.get("name", ""))
            secondary_key = ""

        if requested_action == MOD_ACTION_EDIT:
            await self.send_editor_message(interaction, interaction.user.id, entry_type, payload, primary_key, secondary_key)
            return

        if requested_action == MOD_ACTION_DELETE:
            embed = nextcord.Embed(
                title="Confirm Lookup Delete",
                description=f'Are you sure you want to delete `{entry_name}` from `{entry_type}`?',
                color=EMBED_COLOR,
            )
            await interaction.response.send_message(
                embed=embed,
                view=LookupDeleteConfirmView(self, interaction.user.id, entry_type, primary_key, secondary_key),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            embed=self.build_result_embed(entry_type, payload, technique_level=selected_technique_level)
        )
        message = await interaction.original_message()
        view = LookupResultView(self, message.id, interaction.user.id)
        await message.edit(view=view)
        upsert_lookup_view(
            message.id,
            message.channel.id,
            interaction.user.id,
            entry_type,
            VIEW_MODE_RESULT,
            primary_key,
            secondary_key,
        )

    @lookup.on_autocomplete("type")
    async def lookup_type_autocomplete(self, interaction: Interaction, current: str):
        await interaction.response.send_autocomplete(_match_names(self._type_names(), current))

    @lookup.on_autocomplete("name")
    async def lookup_name_autocomplete(self, interaction: Interaction, current: str):
        if _normalize(_get_selected_option(interaction, "mod-action")).upper() == MOD_ACTION_CREATE:
            await interaction.response.send_autocomplete([])
            return
        selected_type = _get_selected_option(interaction, "type")
        values = self._reference_names_for_type(selected_type)
        await interaction.response.send_autocomplete(_match_names(values, current))

    @lookup.on_autocomplete("mod_action")
    async def lookup_mod_action_autocomplete(self, interaction: Interaction, current: str):
        if not _is_director_interaction(interaction):
            await interaction.response.send_autocomplete([])
            return
        await interaction.response.send_autocomplete(_match_names([MOD_ACTION_EDIT, MOD_ACTION_CREATE, MOD_ACTION_DELETE], current))


def setup(bot: commands.Bot):
    bot.add_cog(LookupReferenceCog(bot))
