import os
import re
import tempfile
import time
from dataclasses import dataclass
from typing import Optional

import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands

from branding import fbc_logo
from character_storage import get_character_record, list_character_records, list_owned_characters
from utils.sheets import SUPPORTED_FILE_TYPES, convert_webp_to_png, upload_to_imgur
try:
    from .post_storage import (
        CharacterPostRecord,
        DEFAULT_PROFILE_KEY,
        delete_post,
        delete_profile_case_variants,
        get_active_profile,
        get_last_character,
        get_post,
        get_post_by_message_id,
        get_profile,
        get_profile_by_tag,
        get_revert_text,
        get_thread_profile,
        init_db,
        list_profiles,
        delete_profile,
        save_post,
        save_profile,
        save_revert_text,
        set_active_profile,
        set_last_character,
        set_thread_profile,
    )
except ImportError:
    from cogs.post_storage import (
        CharacterPostRecord,
        DEFAULT_PROFILE_KEY,
        delete_post,
        delete_profile_case_variants,
        get_active_profile,
        get_last_character,
        get_post,
        get_post_by_message_id,
        get_profile,
        get_profile_by_tag,
        get_revert_text,
        get_thread_profile,
        init_db,
        list_profiles,
        delete_profile,
        save_post,
        save_profile,
        save_revert_text,
        set_active_profile,
        set_last_character,
        set_thread_profile,
    )


CHARACTER_LIST_WORKSHEET_NAME = "Character List"
DEFAULT_EMBED_COLOR = "#FF0000"
MAX_MODAL_BODY_LENGTH = 4000
SAFE_EMBED_CHUNK_LENGTH = 3900
CACHE_TTL_SECONDS = 30.0
ACTIVE_AGENTS_ROLE_ID = 1488146586755272734
SUPERVISOR_ROLE_ID = 1488146586755272736
DIRECTOR_ROLE_ID = 1488146586755272738
SHARED_POST_PROFILE_OWNER_KEY = "__staff__"
STAFF_PROFILES_SOURCE_NAME = "STAFF PROFILES"
STAFF_SHARED_PROFILE_NAME = "FEDERAL BUREAU OF CONTROL"
LEGACY_STAFF_PROFILES_SOURCE_NAME = "Staff Profiles"
LEGACY_STAFF_SHARED_PROFILE_NAME = "federal bureau of control"
STAFF_DEFAULT_POST_TAG = "FBC"
POST_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
RESERVED_QUICK_POST_COMMANDS = {"post", "edit", "revert", "manage", "cancel", "help", "post-staff"}

COLOR_OPTIONS = {
    "Red": "#FF0000",
    "Orange": "#FF7A00",
    "Yellow": "#FFD400",
    "Green": "#22C55E",
    "Teal": "#14B8A6",
    "Blue": "#3B82F6",
    "Indigo": "#6366F1",
    "Purple": "#8B5CF6",
    "Pink": "#EC4899",
    "Gray": "#6B7280",
}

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

HEX_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
IMAGE_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def normalize_hex_color(value: str) -> str:
    raw = (value or "").strip()
    if raw in COLOR_OPTIONS:
        return COLOR_OPTIONS[raw]
    if HEX_RE.match(raw):
        return "#" + raw.lstrip("#").upper()
    return DEFAULT_EMBED_COLOR


def ensure_character_headers(ws):
    row = ws.row_values(1)
    if row == CHARACTER_HEADERS:
        return
    end_col = chr(64 + len(CHARACTER_HEADERS))
    if len(CHARACTER_HEADERS) > 26:
        end_col = ""
        index = len(CHARACTER_HEADERS)
        while index > 0:
            index, remainder = divmod(index - 1, 26)
            end_col = chr(65 + remainder) + end_col
    ws.update(
        f"A1:{end_col}1",
        [CHARACTER_HEADERS],
        value_input_option="USER_ENTERED",
    )


def chunk_text(text: str, max_len: int = SAFE_EMBED_CHUNK_LENGTH) -> list[str]:
    text = (text or "").strip()
    if not text:
        return ["..."]
    chunks: list[str] = []

    def split_hard(s: str) -> list[str]:
        return [s[i:i + max_len] for i in range(0, len(s), max_len)]

    paragraphs = text.split("\n\n")
    current = ""

    for para in paragraphs:
        candidate = para.strip()
        if not candidate:
            candidate = "\u200b"

        if len(candidate) > max_len:
            lines = candidate.split("\n")
            buffer = current
            for line in lines:
                line = line.strip() or "\u200b"
                sep = "\n" if buffer else ""
                if len(buffer) + len(sep) + len(line) <= max_len:
                    buffer = f"{buffer}{sep}{line}" if buffer else line
                else:
                    if buffer:
                        chunks.append(buffer)
                    if len(line) <= max_len:
                        buffer = line
                    else:
                        sentences = re.split(r"(?<=[.!?])\s+", line)
                        sentence_buf = ""
                        for sentence in sentences:
                            sentence = sentence.strip()
                            if not sentence:
                                continue
                            sep2 = " " if sentence_buf else ""
                            if len(sentence_buf) + len(sep2) + len(sentence) <= max_len:
                                sentence_buf = f"{sentence_buf}{sep2}{sentence}" if sentence_buf else sentence
                            else:
                                if sentence_buf:
                                    chunks.append(sentence_buf)
                                if len(sentence) <= max_len:
                                    sentence_buf = sentence
                                else:
                                    chunks.extend(split_hard(sentence))
                                    sentence_buf = ""
                        buffer = sentence_buf
            current = buffer
            continue

        sep_para = "\n\n" if current else ""
        if len(current) + len(sep_para) + len(candidate) <= max_len:
            current = f"{current}{sep_para}{candidate}" if current else candidate
        else:
            if current:
                chunks.append(current)
            current = candidate

    if current:
        chunks.append(current)

    return chunks or ["..."]


def strip_final_notice(text: str) -> str:
    return str(text or "").strip()


def draft_has_meaningful_text(text: str) -> bool:
    cleaned = str(text or "").strip()
    return bool(cleaned and cleaned != "> ...")


def find_owned_character_name(owned: dict[str, dict], target_name: str) -> Optional[str]:
    target = (target_name or "").strip().lower()
    if not target:
        return None
    for name in owned.keys():
        if name.lower() == target:
            return name
    return None


def role_id_set(member: nextcord.abc.User | nextcord.Member) -> set[int]:
    roles = getattr(member, "roles", None) or []
    return {getattr(role, "id", 0) for role in roles}


def profile_display_name(source_character_name: str, profile_name: str) -> str:
    if not profile_name or profile_name == DEFAULT_PROFILE_KEY:
        return "Default Profile"
    return profile_name


def default_profile_key_for_source_name(source_character_name: str) -> str:
    if (source_character_name or "").strip().casefold() in {
        STAFF_PROFILES_SOURCE_NAME.casefold(),
        LEGACY_STAFF_PROFILES_SOURCE_NAME.casefold(),
    }:
        return STAFF_SHARED_PROFILE_NAME
    return DEFAULT_PROFILE_KEY


def normalize_post_tag(value: str) -> str:
    raw = str(value or "").strip()
    if raw.startswith("?"):
        raw = raw[1:]
    return raw.strip().upper()


def display_post_tag(value: str) -> str:
    tag = normalize_post_tag(value)
    return f"?{tag}" if tag else ""


@dataclass
class DraftState:
    user_id: int
    channel_id: int
    source_character_name: str
    default_character_name: str
    source_avatar_url: str
    default_avatar_url: str
    default_bottom_image_url: str
    default_embed_color: str
    default_header_title: str
    active_profile_name: str
    character_name: str
    avatar_url: str
    bottom_image_url: str
    embed_color: str
    header_title: str
    post_tag: str
    preview_text: str
    waiting_for_input: bool
    mode: str
    root_message_id: Optional[int]
    interaction: Optional[nextcord.Interaction]
    controller_message: Optional[nextcord.Message]
    view: "PostControllerView"


class PostSettingsModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "CharacterPostCog",
        draft_key: tuple[int, int],
        draft: DraftState,
        *,
        creating_new: bool = False,
        prepopulate: bool = True,
        picker_message: Optional[nextcord.Message] = None,
    ):
        super().__init__("Create Post Profile" if creating_new else "Profile Settings")
        self.cog = cog
        self.draft_key = draft_key
        self.creating_new = creating_new
        self.picker_message = picker_message
        self.default_profile_key = default_profile_key_for_source_name(draft.source_character_name)
        self.is_default_profile = (draft.active_profile_name == self.default_profile_key) and not creating_new
        self.original_profile_name = draft.active_profile_name or self.default_profile_key
        default_color = DEFAULT_EMBED_COLOR
        default_name = draft.default_character_name or "None"
        default_image = draft.source_avatar_url or "Default character image"
        name_placeholder = f"Default: {default_name}"
        image_placeholder = f"Default: {default_image}"
        if len(name_placeholder) > 100:
            name_placeholder = name_placeholder[:97] + "..."
        if len(image_placeholder) > 100:
            image_placeholder = image_placeholder[:97] + "..."
        self.tag_input = None
        if not self.is_default_profile:
            self.profile_name = nextcord.ui.TextInput(
                label="Profile Name",
                style=nextcord.TextInputStyle.short,
                required=creating_new,
                default_value=(self.original_profile_name if prepopulate and not creating_new else None),
                max_length=80,
                placeholder="Combat, Flashback, Alt Face, etc." if creating_new else "Leave blank to keep current profile name",
            )
            self.character_name = nextcord.ui.TextInput(
                label="Character Name",
                style=nextcord.TextInputStyle.short,
                required=False,
                default_value=(draft.default_character_name if creating_new else draft.character_name) if prepopulate else None,
                max_length=80,
                placeholder=name_placeholder,
            )
            self.add_item(self.profile_name)
            self.add_item(self.character_name)
        if not self.is_default_profile:
            self.image_url = nextcord.ui.TextInput(
                label="Character Image",
                style=nextcord.TextInputStyle.short,
                required=False,
                default_value=(draft.source_avatar_url if creating_new else draft.avatar_url) if prepopulate else None,
                max_length=300,
                placeholder=image_placeholder,
            )
            self.add_item(self.image_url)
        self.tag_input = nextcord.ui.TextInput(
            label="Posting Tag",
            style=nextcord.TextInputStyle.short,
            required=False,
            default_value=(draft.post_tag if prepopulate else None),
            max_length=32,
            placeholder="FBC" if self.cog.is_staff_profiles_source(draft.source_character_name) else "DAWN",
        )
        self.add_item(self.tag_input)
        self.embed_color = nextcord.ui.TextInput(
            label="Embed Color",
            style=nextcord.TextInputStyle.short,
            required=False,
            default_value=(draft.default_embed_color if creating_new else draft.embed_color) if prepopulate else None,
            max_length=7,
            placeholder=f"Default: {default_color}",
        )
        self.add_item(self.embed_color)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            draft = self.cog.drafts.get(self.draft_key)
            if not draft:
                await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
                return
            if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
                await interaction.response.send_message("Only Directors can create or edit shared Staff Profiles.", ephemeral=True)
                return
            color_value = str(self.embed_color.value or "").strip()
            name_value = ""
            image_value = ""
            profile_name_value = ""
            tag_value = normalize_post_tag(str(self.tag_input.value or "").strip()) if self.tag_input is not None else ""
            if not self.is_default_profile:
                profile_name_value = str(self.profile_name.value or "").strip()
                name_value = str(self.character_name.value or "").strip()
                image_value = str(self.image_url.value or "").strip()

                next_profile_name = profile_name_value or self.original_profile_name
                if self.creating_new and not next_profile_name:
                    await interaction.response.send_message("Profile name is required.", ephemeral=True)
                    return
                if next_profile_name.casefold() == DEFAULT_PROFILE_KEY.casefold():
                    await interaction.response.send_message("That profile name is reserved.", ephemeral=True)
                    return
                if self.creating_new or next_profile_name.casefold() != self.original_profile_name.casefold():
                    existing = self.cog.get_post_profile(
                        user_id=draft.user_id,
                        source_character_name=draft.source_character_name,
                        profile_name=next_profile_name,
                    )
                    if existing is not None:
                        await interaction.response.send_message("A profile with that name already exists.", ephemeral=True)
                        return
                    if not self.creating_new:
                        self.cog.delete_post_profile(
                            user_id=draft.user_id,
                            source_character_name=draft.source_character_name,
                            profile_name=self.original_profile_name,
                        )
                    draft.active_profile_name = next_profile_name
            if tag_value and not POST_TAG_RE.match(tag_value):
                await interaction.response.send_message(
                    "Posting tags must start with a letter or number and only use letters, numbers, `_`, or `-`.",
                    ephemeral=True,
                )
                return
            if tag_value and tag_value.casefold() in RESERVED_QUICK_POST_COMMANDS:
                await interaction.response.send_message("That posting tag is reserved.", ephemeral=True)
                return
            active_profile_name = draft.active_profile_name or self.default_profile_key
            current_profile_name_keys = {
                active_profile_name.casefold(),
                (self.original_profile_name or self.default_profile_key).casefold(),
            }
            if tag_value:
                if self.cog.is_staff_profiles_source(draft.source_character_name):
                    existing_by_tag = self.cog.get_post_profile_by_tag(
                        user_id=draft.user_id,
                        source_character_name=draft.source_character_name,
                        post_tag=tag_value,
                    )
                    if existing_by_tag is not None and existing_by_tag.profile_name.casefold() not in current_profile_name_keys:
                        await interaction.response.send_message("That posting tag is already in use by another Staff Profile.", ephemeral=True)
                        return
                    personal_conflict = self.cog.find_personal_post_profile_by_tag(
                        user_id=draft.user_id,
                        post_tag=tag_value,
                    )
                    if personal_conflict is not None:
                        await interaction.response.send_message("That posting tag is already in use by one of your personal Post profiles.", ephemeral=True)
                        return
                else:
                    personal_conflict = self.cog.find_personal_post_profile_by_tag(
                        user_id=draft.user_id,
                        post_tag=tag_value,
                    )
                    if personal_conflict is not None and (
                        personal_conflict.source_character_name.casefold() != draft.source_character_name.casefold()
                        or (personal_conflict.profile_name or DEFAULT_PROFILE_KEY).casefold() not in current_profile_name_keys
                    ):
                        await interaction.response.send_message("That posting tag is already in use by another one of your Post profiles.", ephemeral=True)
                        return
                    if self.cog.user_is_post_staff(interaction.user):
                        staff_conflict = self.cog.get_post_profile_by_tag(
                            user_id=draft.user_id,
                            source_character_name=STAFF_PROFILES_SOURCE_NAME,
                            post_tag=tag_value,
                        )
                        if staff_conflict is not None:
                            await interaction.response.send_message("That posting tag is already in use by a Staff Profile.", ephemeral=True)
                            return

            await interaction.response.defer()
            draft.header_title = ""
            draft.embed_color = draft.default_embed_color if not color_value else normalize_hex_color(color_value)
            draft.post_tag = tag_value
            if self.is_default_profile:
                draft.default_avatar_url = draft.source_avatar_url
                draft.avatar_url = draft.source_avatar_url
            else:
                if name_value:
                    draft.character_name = name_value
                elif not draft.character_name:
                    draft.character_name = self.original_profile_name if self.cog.is_staff_profiles_source(draft.source_character_name) else draft.default_character_name

                if image_value:
                    draft.avatar_url = image_value
                elif not draft.avatar_url:
                    draft.avatar_url = draft.default_avatar_url
            draft.bottom_image_url = ""
            self.cog.save_draft_profile_definition(draft)
            if self.picker_message is not None:
                try:
                    await self.picker_message.delete()
                except Exception:
                    try:
                        await self.picker_message.edit(content=None, embed=None, view=None)
                    except Exception:
                        pass
            await self.cog.refresh_draft_controller(
                draft,
                status="Profile created" if self.creating_new else "Profile settings updated",
            )
        except Exception as exc:
            try:
                if interaction.response.is_done():
                    await interaction.followup.send(f"Profile settings failed: {exc}", ephemeral=True)
                else:
                    await interaction.response.send_message(f"Profile settings failed: {exc}", ephemeral=True)
            except Exception:
                pass


class CreateProfileModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "CharacterPostCog",
        draft_key: tuple[int, int],
        draft: DraftState,
        picker_message: Optional[nextcord.Message] = None,
    ):
        super().__init__("Create Post Profile")
        self.cog = cog
        self.draft_key = draft_key
        self.picker_message = picker_message
        self.profile_name = nextcord.ui.TextInput(
            label="Profile Name",
            style=nextcord.TextInputStyle.short,
            required=True,
            max_length=80,
            placeholder="Combat, Flashback, Alt Face, etc.",
        )
        self.add_item(self.profile_name)

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
            await interaction.response.send_message("Only Directors can create shared Staff Profiles.", ephemeral=True)
            return
        profile_name = str(self.profile_name.value or "").strip()
        if not profile_name:
            await interaction.response.send_message("Profile name is required.", ephemeral=True)
            return
        if profile_name.casefold() == DEFAULT_PROFILE_KEY.casefold():
            await interaction.response.send_message("That profile name is reserved.", ephemeral=True)
            return
        existing = self.cog.get_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=profile_name,
        )
        if existing:
            await interaction.response.send_message("A profile with that name already exists.", ephemeral=True)
            return
        self.cog.ensure_default_profile(draft)
        await interaction.response.defer()
        draft.active_profile_name = profile_name
        if self.cog.is_staff_profiles_source(draft.source_character_name):
            draft.character_name = profile_name
            draft.post_tag = ""
        default_shared_avatar = draft.source_avatar_url or draft.default_avatar_url or fbc_logo
        try:
            self.cog.save_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=profile_name,
                character_name=draft.character_name or profile_name,
                avatar_url=default_shared_avatar if self.cog.is_staff_profiles_source(draft.source_character_name) else (draft.avatar_url or draft.default_avatar_url),
                bottom_image_url=draft.bottom_image_url,
                embed_color=draft.embed_color,
                header_title=draft.header_title,
                post_tag=draft.post_tag,
                is_active=True,
            )
            if self.picker_message is not None:
                try:
                    await self.picker_message.delete()
                except Exception:
                    try:
                        await self.picker_message.edit(content=None, embed=None, view=None)
                    except Exception:
                        pass
            self.cog.apply_profile_to_draft(draft, profile_name)
            await self.cog.refresh_draft_controller(
                draft,
                status="Profile created. Use Profile Settings to customize it.",
            )
        except Exception as exc:
            await interaction.followup.send(f"Profile creation failed: {exc}", ephemeral=True)


class ProfileSelect(nextcord.ui.StringSelect):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], draft: DraftState):
        self.cog = cog
        self.draft_key = draft_key
        self.cog.ensure_default_profile(draft)
        options = self.build_options(draft)
        super().__init__(
            placeholder="Select a profile",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    def build_options(self, draft: DraftState) -> list[nextcord.SelectOption]:
        profiles = self.cog.list_post_profiles(user_id=draft.user_id, source_character_name=draft.source_character_name)
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.cog.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        active_key = draft.active_profile_name or default_profile_name

        def display_label(profile_key: str) -> str:
            if profile_key == DEFAULT_PROFILE_KEY:
                return "Default Profile"
            return profile_key

        ordered: list[tuple[str, str]] = []
        ordered.append((active_key, display_label(active_key) + " [active]"))
        others = []
        seen = {active_key.casefold()}
        for profile in profiles:
            key = profile.profile_name or default_profile_name
            if key.casefold() in seen:
                continue
            others.append((key, display_label(key)))
        others.sort(key=lambda item: item[1].casefold())
        ordered.extend(others)
        if self.cog.can_manage_shared_profiles_for_draft(draft):
            ordered.append(("__create_new__", "Create New"))
            if any((profile.profile_name or default_profile_name) != default_profile_name for profile in profiles):
                ordered.append(("__delete_profile__", "Delete a Profile"))
        ordered.append(("__cancel__", "Cancel"))
        return [nextcord.SelectOption(label=label[:100], value=value) for value, label in ordered]

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        selected = self.values[0]
        if selected == "__cancel__":
            await interaction.response.defer()
            try:
                await interaction.delete_original_message()
            except Exception:
                pass
            return
        if selected == "__create_new__":
            if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
                await interaction.response.send_message("Only Directors can create shared Staff Profiles.", ephemeral=True)
                return
            await interaction.response.send_modal(
                CreateProfileModal(
                    self.cog,
                    self.draft_key,
                    draft,
                    picker_message=interaction.message,
                )
            )
            return
        if selected == "__delete_profile__":
            if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
                await interaction.response.send_message("Only Directors can delete shared Staff Profiles.", ephemeral=True)
                return
            await interaction.response.send_message(
                "Select which saved profile you want to delete.",
                ephemeral=True,
                view=DeleteProfilePickerView(self.cog, self.draft_key, draft.user_id, draft),
            )
            try:
                await interaction.delete_original_message()
            except Exception:
                pass
            return
        self.cog.apply_profile_to_draft(draft, selected)
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass
        await self.cog.refresh_draft_controller(draft, status="Profile preview updated")


class ProfilePickerView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], owner_id: int, draft: DraftState):
        super().__init__(timeout=300)
        self.cog = cog
        self.draft_key = draft_key
        self.owner_id = owner_id
        self.add_item(ProfileSelect(cog, draft_key, draft))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the original user can modify this draft.", ephemeral=True)
            return False
        return True


class DeleteProfileConfirmModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "CharacterPostCog",
        draft_key: tuple[int, int],
        profile_name: str,
        picker_message: Optional[nextcord.Message] = None,
    ):
        super().__init__("Delete Post Profile")
        self.cog = cog
        self.draft_key = draft_key
        self.profile_name = profile_name
        self.picker_message = picker_message
        self.confirm_text = nextcord.ui.TextInput(
            label="Type 'delete' to confirm",
            style=nextcord.TextInputStyle.short,
            required=True,
            max_length=20,
            placeholder=f"Delete {profile_name[:60]}",
        )
        self.add_item(self.confirm_text)

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
            await interaction.response.send_message("Only Directors can delete shared Staff Profiles.", ephemeral=True)
            return
        if str(self.confirm_text.value or "").strip().lower() != "delete":
            await interaction.response.send_message("Type `delete` exactly to confirm.", ephemeral=True)
            return
        default_profile_name = default_profile_key_for_source_name(draft.source_character_name)
        if self.profile_name == default_profile_name:
            await interaction.response.send_message("The default profile cannot be deleted.", ephemeral=True)
            return

        self.cog.delete_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=self.profile_name,
        )
        deleted_active = (draft.active_profile_name or default_profile_name).casefold() == self.profile_name.casefold()
        if deleted_active:
            self.cog.reset_draft_to_default_profile(
                draft,
                self.cog.get_post_profile(
                    user_id=draft.user_id,
                    source_character_name=draft.source_character_name,
                    profile_name=default_profile_name,
                ),
            )
            self.cog.set_active_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=default_profile_name,
            )
        elif self.cog.get_active_post_profile(user_id=draft.user_id, source_character_name=draft.source_character_name) is None:
            self.cog.set_active_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=default_profile_name,
            )

        await interaction.response.defer()
        if self.picker_message is not None:
            try:
                await self.picker_message.delete()
            except Exception:
                try:
                    await self.picker_message.edit(content=None, embed=None, view=None)
                except Exception:
                    pass
        await self.cog.refresh_draft_controller(
            draft,
            status="Profile deleted. Default Profile restored." if deleted_active else "Profile deleted",
        )


class DeleteProfileSelect(nextcord.ui.StringSelect):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], draft: DraftState):
        self.cog = cog
        self.draft_key = draft_key
        options = self.build_options(draft)
        super().__init__(
            placeholder="Choose a profile to delete",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    def build_options(self, draft: DraftState) -> list[nextcord.SelectOption]:
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.cog.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        profiles = self.cog.list_post_profiles(user_id=draft.user_id, source_character_name=draft.source_character_name)
        deleteable = [
            profile.profile_name
            for profile in profiles
            if profile.profile_name
            and (profile.profile_name or default_profile_name).casefold() != default_profile_name.casefold()
        ]
        deleteable.sort(key=str.casefold)
        deleteable.append("__cancel__")
        labels = []
        for key in deleteable:
            if key == "__cancel__":
                labels.append(nextcord.SelectOption(label="Cancel", value=key))
            else:
                labels.append(nextcord.SelectOption(label=key[:100], value=key))
        return labels

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        selected = self.values[0]
        if selected == "__cancel__":
            await interaction.response.defer()
            try:
                await interaction.delete_original_message()
            except Exception:
                pass
            return
        await interaction.response.send_modal(
            DeleteProfileConfirmModal(
                self.cog,
                self.draft_key,
                selected,
                picker_message=interaction.message,
            )
        )


class DeleteProfilePickerView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], owner_id: int, draft: DraftState):
        super().__init__(timeout=300)
        self.cog = cog
        self.draft_key = draft_key
        self.owner_id = owner_id
        self.add_item(DeleteProfileSelect(cog, draft_key, draft))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the original user can modify this draft.", ephemeral=True)
            return False
        return True


class StaffProfileDeleteButton(nextcord.ui.Button):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], draft: DraftState):
        super().__init__(label="Delete a Profile", style=nextcord.ButtonStyle.danger)
        self.cog = cog
        self.draft_key = draft_key
        self.draft_owner_id = draft.user_id

    async def callback(self, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
            await interaction.response.send_message("Only Directors can delete shared Staff Profiles.", ephemeral=True)
            return
        await interaction.response.send_message(
            "Select which saved profile you want to delete.",
            ephemeral=True,
            view=DeleteProfilePickerView(self.cog, self.draft_key, self.draft_owner_id, draft),
        )


class StaffProfileManageView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], owner_id: int, draft: DraftState):
        super().__init__(timeout=300)
        self.cog = cog
        self.draft_key = draft_key
        self.owner_id = owner_id
        self.add_item(DeleteProfileSelect(cog, draft_key, draft))

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the original user can modify this draft.", ephemeral=True)
            return False
        return True


class ProfileImageConfirmView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", draft_key: tuple[int, int], owner_id: int, image_url: str):
        super().__init__(timeout=60)
        self.cog = cog
        self.draft_key = draft_key
        self.owner_id = owner_id
        self.image_url = image_url
        self.prompt_message: Optional[nextcord.Message] = None

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the original user can update this draft.", ephemeral=True)
            return False
        return True

    async def _close_prompt(self):
        if self.prompt_message is None:
            return
        try:
            await self.prompt_message.delete()
        except Exception:
            pass

    @nextcord.ui.button(label="Yes", style=nextcord.ButtonStyle.success)
    async def confirm(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        draft = self.cog.drafts.get(self.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            await self._close_prompt()
            return
        if not self.cog.can_manage_shared_profiles(interaction.user, draft.source_character_name):
            await interaction.response.send_message("Only Directors can edit shared Staff Profiles.", ephemeral=True)
            await self._close_prompt()
            return
        self.cog.apply_profile_image_to_draft(draft, self.image_url)
        self.cog.save_draft_profile_definition(draft)
        await interaction.response.defer()
        await self._close_prompt()
        await self.cog.refresh_draft_controller(draft, status="Profile image updated")

    @nextcord.ui.button(label="No", style=nextcord.ButtonStyle.danger)
    async def cancel(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        await self._close_prompt()

    async def on_timeout(self):
        await self._close_prompt()


class SubmitPostButton(nextcord.ui.Button):
    def __init__(self, label: str):
        super().__init__(label=label, style=nextcord.ButtonStyle.success)

    async def callback(self, interaction: nextcord.Interaction):
        view: "PostControllerView" = self.view
        draft = view.cog.drafts.get(view.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        if not draft.preview_text.strip():
            await interaction.response.send_message("There is no draft text to post yet.", ephemeral=True)
            return
        if draft.mode == "edit" and draft.root_message_id is not None:
            await view.cog.edit_character_post(
                interaction=interaction,
                root_message_id=draft.root_message_id,
                source_character_name=draft.source_character_name,
                profile_name=draft.active_profile_name,
                character_name=draft.character_name,
                avatar_url=draft.avatar_url,
                bottom_image_url=draft.bottom_image_url,
                embed_color=draft.embed_color,
                header_title=draft.header_title,
                body=draft.preview_text,
            )
        else:
            await view.cog.create_character_post(
                interaction=interaction,
                source_character_name=draft.source_character_name,
                profile_name=draft.active_profile_name,
                character_name=draft.character_name,
                avatar_url=draft.avatar_url,
                bottom_image_url=draft.bottom_image_url,
                embed_color=draft.embed_color,
                header_title=draft.header_title,
                body=draft.preview_text,
            )
        view.cog.persist_draft_profile(draft)
        view.cog.drafts.pop(view.draft_key, None)


class ProfilesButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Switch Profile", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "PostControllerView" = self.view
        draft = view.cog.drafts.get(view.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        if view.shared_profile_controls_locked(draft):
            await interaction.response.send_message("Only Directors can manage shared Staff Profiles.", ephemeral=True)
            return
        view.cog.ensure_default_profile(draft)
        await interaction.response.send_message(
            "Select a saved profile or create a new one.",
            ephemeral=True,
            view=ProfilePickerView(view.cog, view.draft_key, view.owner_id, draft),
        )


class PostSettingsButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Profile Settings", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        try:
            view: "PostControllerView" = self.view
            draft = view.cog.drafts.get(view.draft_key)
            if not draft:
                await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
                return
            if view.shared_profile_controls_locked(draft):
                await interaction.response.send_message("Only Directors can edit shared Staff Profiles.", ephemeral=True)
                return
            await interaction.response.send_modal(PostSettingsModal(view.cog, view.draft_key, draft))
        except Exception as exc:
            try:
                if interaction.response.is_done():
                    await interaction.followup.send(f"Couldn't open Profile Settings: {exc}", ephemeral=True)
                else:
                    await interaction.response.send_message(f"Couldn't open Profile Settings: {exc}", ephemeral=True)
            except Exception:
                pass


class CurrentTextButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Copy Preview", style=nextcord.ButtonStyle.primary)

    async def callback(self, interaction: nextcord.Interaction):
        view: "PostControllerView" = self.view
        draft = view.cog.drafts.get(view.draft_key)
        if not draft:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        chunks = chunk_text(draft.preview_text, max_len=1800)
        first = True
        for chunk in chunks:
            message_text = f"```text\n{chunk}\n```"
            if first:
                await interaction.response.send_message(message_text, ephemeral=True)
                first = False
            else:
                await interaction.followup.send(message_text, ephemeral=True)


class CancelDraftButton(nextcord.ui.Button):
    def __init__(self):
        super().__init__(label="Cancel", style=nextcord.ButtonStyle.danger)

    async def callback(self, interaction: nextcord.Interaction):
        view: "PostControllerView" = self.view
        draft = view.cog.drafts.pop(view.draft_key, None)
        if draft is None:
            await interaction.response.send_message("This draft is no longer active.", ephemeral=True)
            return
        await view.cog.close_draft_controller(draft, interaction=interaction, message="Draft canceled.")


class DeleteConfirmView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", record: CharacterPostRecord, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.record = record
        self.owner_id = owner_id

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not self.cog.can_manage_post_record(interaction.user, self.record):
            await interaction.response.send_message("Only the original poster can delete this post.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Yes I'm sure", style=nextcord.ButtonStyle.success)
    async def confirm_delete(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        channel = self.cog.bot.get_channel(self.record.channel_id)
        if channel is None:
            channel = await self.cog.bot.fetch_channel(self.record.channel_id)
        await self.cog.delete_character_post_group(channel, self.record)
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except Exception:
            pass

    @nextcord.ui.button(label="No, nevermind", style=nextcord.ButtonStyle.danger)
    async def cancel_delete(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except Exception:
            pass


class EphemeralDeleteConfirmView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", record: CharacterPostRecord, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.record = record
        self.owner_id = owner_id

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not self.cog.can_manage_post_record(interaction.user, self.record):
            await interaction.response.send_message("Only the original poster can delete this post.", ephemeral=True)
            return False
        return True

    @nextcord.ui.button(label="Yes I'm sure", style=nextcord.ButtonStyle.success)
    async def confirm_delete(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        channel = interaction.channel or self.cog.bot.get_channel(self.record.channel_id)
        if channel is None:
            channel = await self.cog.bot.fetch_channel(self.record.channel_id)
        await self.cog.delete_character_post_group(channel, self.record)
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass

    @nextcord.ui.button(label="No, nevermind", style=nextcord.ButtonStyle.danger)
    async def cancel_delete(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.delete_original_message()
        except Exception:
            pass


class RevertConfirmView(nextcord.ui.View):
    def __init__(
        self,
        cog: "CharacterPostCog",
        record: CharacterPostRecord,
        owner_id: int,
        previous_text: str,
        *,
        ephemeral_message: bool,
    ):
        super().__init__(timeout=300)
        self.cog = cog
        self.record = record
        self.owner_id = owner_id
        self.previous_text = previous_text
        self.ephemeral_message = ephemeral_message

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not self.cog.can_manage_post_record(interaction.user, self.record):
            await interaction.response.send_message("Only the original poster can revert this post.", ephemeral=True)
            return False
        return True

    async def _close_prompt(self, interaction: nextcord.Interaction):
        try:
            if self.ephemeral_message:
                await interaction.delete_original_message()
            elif interaction.message is not None:
                await interaction.message.delete()
        except Exception:
            pass

    @nextcord.ui.button(label="Revert Text", style=nextcord.ButtonStyle.success)
    async def confirm_revert(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        current_record = get_post(self.record.root_message_id) or get_post_by_message_id(self.record.root_message_id) or self.record
        await self.cog.overwrite_post_record(current_record, self.previous_text)
        await self._close_prompt(interaction)

    @nextcord.ui.button(label="Abort", style=nextcord.ButtonStyle.danger)
    async def cancel_revert(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        await self._close_prompt(interaction)


class PostActionMenuView(nextcord.ui.View):
    def __init__(self, cog: "CharacterPostCog", record: CharacterPostRecord, owner_id: int, target_message_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.record = record
        self.owner_id = owner_id
        self.target_message_id = target_message_id
        self.menu_message: Optional[nextcord.Message] = None

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if not self.cog.can_manage_post_record(interaction.user, self.record):
            await interaction.response.send_message("Only the original poster can use this menu.", ephemeral=True)
            return False
        return True

    async def _close_menu(self, interaction: nextcord.Interaction):
        try:
            await interaction.message.delete()
        except Exception:
            pass

    @nextcord.ui.button(label="📝 Edit", style=nextcord.ButtonStyle.primary)
    async def edit_action(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        target_message = None
        if interaction.channel is not None:
            target_message = await interaction.channel.fetch_message(self.target_message_id)
        if target_message is None:
            await interaction.response.send_message("That post could not be found.", ephemeral=True)
            return
        await self.cog.open_edit_draft_ephemeral(target_message, self.record, interaction)
        await self._close_menu(interaction)

    @nextcord.ui.button(label="📋 Copy", style=nextcord.ButtonStyle.primary)
    async def copy_action(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.cog.send_copy_preview_ephemeral(interaction, self.record)
        await self._close_menu(interaction)

    @nextcord.ui.button(label="↩ Revert", style=nextcord.ButtonStyle.primary)
    async def revert_action(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await self.cog.send_revert_prompt_ephemeral(interaction, self.record)
        await self._close_menu(interaction)

    @nextcord.ui.button(label="❌ Delete", style=nextcord.ButtonStyle.primary)
    async def delete_action(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        embed = nextcord.Embed(
            title="POST DELETE // CONFIRMATION",
            description="Are you sure you want to delete this post? It cannot be recovered.",
            color=nextcord.Color.red(),
        )
        await interaction.response.send_message(
            embed=embed,
            view=EphemeralDeleteConfirmView(self.cog, self.record, self.owner_id),
            ephemeral=True,
        )
        await self._close_menu(interaction)

    @nextcord.ui.button(label="✖ Close", style=nextcord.ButtonStyle.primary)
    async def close_action(self, _button: nextcord.ui.Button, interaction: nextcord.Interaction):
        await interaction.response.defer()
        await self._close_menu(interaction)

    async def on_timeout(self):
        if self.menu_message is not None:
            try:
                await self.menu_message.delete()
            except Exception:
                pass


class PostControllerView(nextcord.ui.View):
    def __init__(
        self,
        cog: "CharacterPostCog",
        draft_key: tuple[int, int],
        owner_id: int,
        mode: str,
        *,
        can_manage_shared_profiles: bool = True,
    ):
        super().__init__(timeout=600)
        self.cog = cog
        self.draft_key = draft_key
        self.owner_id = owner_id
        self.can_manage_shared_profiles = can_manage_shared_profiles
        submit_label = "Edit Post" if mode == "edit" else "Submit Post"
        self.submit_button = SubmitPostButton(submit_label)
        self.profiles_button = ProfilesButton()
        self.settings_button = PostSettingsButton()
        self.copy_button = CurrentTextButton()
        self.cancel_button = CancelDraftButton()
        self.add_item(self.submit_button)
        self.add_item(self.profiles_button)
        self.add_item(self.settings_button)
        self.add_item(self.copy_button)
        self.add_item(self.cancel_button)

    def sync_state(self, draft: Optional[DraftState]):
        if draft is not None and self.shared_profile_controls_locked(draft):
            self.profiles_button.disabled = True
            self.settings_button.disabled = True
        else:
            self.profiles_button.disabled = False
            self.settings_button.disabled = False
        if self.settings_button not in self.children:
            self.add_item(self.settings_button)

    def shared_profile_controls_locked(self, draft: DraftState) -> bool:
        return self.cog.is_staff_profiles_source(draft.source_character_name) and not self.can_manage_shared_profiles

    async def interaction_check(self, interaction: nextcord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the original user can use this post controller.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        draft = self.cog.drafts.pop(self.draft_key, None)
        if draft:
            await self.cog.expire_draft_controller(draft)


class CharacterPostCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.drafts: dict[tuple[int, int], DraftState] = {}
        self.pending_dm_edits: dict[int, int] = {}
        self._character_cache: list[dict] = []
        self._character_cache_expires_at = 0.0
        init_db()
        self.ensure_staff_shared_profile_seed()

    def get_all_character_records(self, *, force_refresh: bool = False) -> list[dict]:
        now = time.monotonic()
        if not force_refresh and self._character_cache and now < self._character_cache_expires_at:
            return self._character_cache
        self._character_cache = list_character_records()
        self._character_cache_expires_at = now + CACHE_TTL_SECONDS
        return self._character_cache

    def has_post_access(self, member: nextcord.abc.User | nextcord.Member) -> bool:
        roles = getattr(member, "roles", None) or []
        return any(getattr(role, "id", 0) == ACTIVE_AGENTS_ROLE_ID for role in roles)

    def user_is_post_staff(self, member: nextcord.abc.User | nextcord.Member) -> bool:
        return bool(role_id_set(member) & {SUPERVISOR_ROLE_ID, DIRECTOR_ROLE_ID})

    def user_is_post_director(self, member: nextcord.abc.User | nextcord.Member) -> bool:
        return DIRECTOR_ROLE_ID in role_id_set(member)

    def is_staff_profiles_source(self, source_character_name: str) -> bool:
        normalized = (source_character_name or "").strip().casefold()
        return normalized in {
            STAFF_PROFILES_SOURCE_NAME.casefold(),
            LEGACY_STAFF_PROFILES_SOURCE_NAME.casefold(),
        }

    def is_staff_shared_post(self, record: CharacterPostRecord) -> bool:
        return self.is_staff_profiles_source(record.source_character_name or "")

    def can_manage_post_record(self, actor: nextcord.abc.User | nextcord.Member, record: CharacterPostRecord) -> bool:
        if actor.id == record.owner_user_id:
            return True
        return self.is_staff_shared_post(record) and self.user_is_post_staff(actor)

    def can_manage_shared_profiles(self, actor: nextcord.abc.User | nextcord.Member, source_character_name: str) -> bool:
        if not self.is_staff_profiles_source(source_character_name):
            return True
        return self.user_is_post_director(actor)

    def can_manage_shared_profiles_for_draft(self, draft: DraftState) -> bool:
        if not self.is_staff_profiles_source(draft.source_character_name):
            return True
        return bool(getattr(draft.view, "can_manage_shared_profiles", False))

    def _profile_owner_key_for_source(self, user_id: int | str, source_character_name: str) -> int | str:
        if self.is_staff_profiles_source(source_character_name):
            return SHARED_POST_PROFILE_OWNER_KEY
        return user_id

    def get_post_profile(self, *, user_id: int | str, source_character_name: str, profile_name: str):
        return get_profile(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
            profile_name,
        )

    def get_active_post_profile(self, *, user_id: int | str, source_character_name: str):
        return get_active_profile(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
        )

    def get_post_profile_by_tag(self, *, user_id: int | str, source_character_name: str, post_tag: str):
        return get_profile_by_tag(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
            normalize_post_tag(post_tag),
        )

    def list_personal_post_profiles(self, *, user_id: int | str):
        profiles = []
        for source_character_name in self.get_owned_characters(str(user_id)).keys():
            profiles.extend(self.list_post_profiles(user_id=user_id, source_character_name=source_character_name))
        return profiles

    def find_personal_post_profile_by_tag(self, *, user_id: int | str, post_tag: str):
        normalized_tag = normalize_post_tag(post_tag)
        if not normalized_tag:
            return None
        for profile in self.list_personal_post_profiles(user_id=user_id):
            if normalize_post_tag(profile.post_tag) == normalized_tag:
                return profile
        return None

    def list_post_profiles(self, *, user_id: int | str, source_character_name: str):
        return list_profiles(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
        )

    def save_post_profile(
        self,
        *,
        user_id: int | str,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        post_tag: str = "",
        is_active: bool = False,
    ):
        save_profile(
            owner_user_id=self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            post_tag=normalize_post_tag(post_tag),
            is_active=is_active,
        )

    def delete_post_profile(self, *, user_id: int | str, source_character_name: str, profile_name: str):
        delete_profile(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
            profile_name,
        )

    def set_active_post_profile(self, *, user_id: int | str, source_character_name: str, profile_name: str):
        set_active_profile(
            self._profile_owner_key_for_source(user_id, source_character_name),
            source_character_name,
            profile_name,
        )

    def get_staff_profiles_character_record(self) -> dict[str, str]:
        return {
            "Name": STAFF_PROFILES_SOURCE_NAME,
            "Image": fbc_logo,
            "Embed Color": DEFAULT_EMBED_COLOR,
        }

    def ensure_staff_shared_profile_seed(self):
        seeded = get_profile(SHARED_POST_PROFILE_OWNER_KEY, STAFF_PROFILES_SOURCE_NAME, STAFF_SHARED_PROFILE_NAME)
        legacy_seed = (
            get_profile(SHARED_POST_PROFILE_OWNER_KEY, LEGACY_STAFF_PROFILES_SOURCE_NAME, LEGACY_STAFF_SHARED_PROFILE_NAME)
            or get_profile(SHARED_POST_PROFILE_OWNER_KEY, STAFF_PROFILES_SOURCE_NAME, LEGACY_STAFF_SHARED_PROFILE_NAME)
            or get_profile(SHARED_POST_PROFILE_OWNER_KEY, LEGACY_STAFF_PROFILES_SOURCE_NAME, STAFF_SHARED_PROFILE_NAME)
        )
        preserved_avatar = ""
        preserved_bottom_image = ""
        preserved_embed_color = DEFAULT_EMBED_COLOR
        preserved_header = ""
        if seeded is not None:
            preserved_avatar = seeded.avatar_url or ""
            preserved_bottom_image = seeded.bottom_image_url or ""
            preserved_embed_color = normalize_hex_color(seeded.embed_color or DEFAULT_EMBED_COLOR)
            preserved_header = seeded.header_title or ""
        elif legacy_seed is not None:
            preserved_avatar = legacy_seed.avatar_url or ""
            preserved_bottom_image = legacy_seed.bottom_image_url or ""
            preserved_embed_color = normalize_hex_color(legacy_seed.embed_color or DEFAULT_EMBED_COLOR)
            preserved_header = legacy_seed.header_title or ""
        save_profile(
            owner_user_id=SHARED_POST_PROFILE_OWNER_KEY,
            source_character_name=STAFF_PROFILES_SOURCE_NAME,
            profile_name=STAFF_SHARED_PROFILE_NAME,
            character_name=STAFF_SHARED_PROFILE_NAME,
            avatar_url=preserved_avatar or fbc_logo,
            bottom_image_url=preserved_bottom_image,
            embed_color=preserved_embed_color or DEFAULT_EMBED_COLOR,
            header_title=preserved_header,
            post_tag=STAFF_DEFAULT_POST_TAG,
            is_active=True,
        )
        delete_profile_case_variants(
            SHARED_POST_PROFILE_OWNER_KEY,
            STAFF_PROFILES_SOURCE_NAME,
            STAFF_SHARED_PROFILE_NAME,
        )
        set_active_profile(SHARED_POST_PROFILE_OWNER_KEY, STAFF_PROFILES_SOURCE_NAME, STAFF_SHARED_PROFILE_NAME)
        for profile in list_profiles(SHARED_POST_PROFILE_OWNER_KEY, STAFF_PROFILES_SOURCE_NAME):
            avatar_url = (profile.avatar_url or "").strip()
            if avatar_url not in {"https://example.com/fbc.png", "http://example.com/fbc.png"}:
                continue
            save_profile(
                owner_user_id=SHARED_POST_PROFILE_OWNER_KEY,
                source_character_name=STAFF_PROFILES_SOURCE_NAME,
                profile_name=profile.profile_name,
                character_name=profile.character_name,
                avatar_url=fbc_logo,
                bottom_image_url=profile.bottom_image_url,
                embed_color=normalize_hex_color(profile.embed_color or DEFAULT_EMBED_COLOR),
                header_title=profile.header_title,
                post_tag=profile.post_tag,
                is_active=profile.is_active,
            )

    def get_personal_posting_sources_for_member(self, member: nextcord.abc.User | nextcord.Member) -> dict[str, dict]:
        return self.get_owned_characters(str(member.id))

    def get_posting_sources_for_member(self, member: nextcord.abc.User | nextcord.Member) -> dict[str, dict]:
        sources: dict[str, dict] = {}
        if self.user_is_post_staff(member):
            sources[STAFF_PROFILES_SOURCE_NAME] = self.get_staff_profiles_character_record()
        sources.update(self.get_personal_posting_sources_for_member(member))
        return sources

    def get_posting_source_for_member(
        self,
        member: nextcord.abc.User | nextcord.Member,
        source_character_name: str,
    ) -> Optional[dict]:
        available = self.get_posting_sources_for_member(member)
        target = (source_character_name or "").strip().lower()
        for name, record in available.items():
            if name.lower() == target:
                return record
        return None

    def get_personal_posting_source_for_member(
        self,
        member: nextcord.abc.User | nextcord.Member,
        source_character_name: str,
    ) -> Optional[dict]:
        available = self.get_personal_posting_sources_for_member(member)
        target = (source_character_name or "").strip().lower()
        for name, record in available.items():
            if name.lower() == target:
                return record
        return None

    def get_source_defaults(self, *, user_id: int, source_character_name: str) -> dict[str, str]:
        if self.is_staff_profiles_source(source_character_name):
            self.ensure_staff_shared_profile_seed()
            profile = self.get_post_profile(
                user_id=user_id,
                source_character_name=STAFF_PROFILES_SOURCE_NAME,
                profile_name=STAFF_SHARED_PROFILE_NAME,
            )
            return {
                "source_character_name": STAFF_PROFILES_SOURCE_NAME,
                "default_character_name": (profile.character_name if profile else STAFF_SHARED_PROFILE_NAME) or STAFF_SHARED_PROFILE_NAME,
                "source_avatar_url": (profile.avatar_url if profile else fbc_logo) or fbc_logo,
                "default_embed_color": normalize_hex_color((profile.embed_color if profile else DEFAULT_EMBED_COLOR) or DEFAULT_EMBED_COLOR),
                "default_bottom_image_url": "",
                "default_header_title": "",
            }
        char_data = self.get_character_for_owner(str(user_id), source_character_name)
        source_name = str(char_data.get("Name", "")).strip() if char_data else source_character_name
        source_avatar_url = ""
        if char_data:
            source_avatar_url = (
                str(char_data.get("Primary Portrait URL", "")).strip()
                or str(char_data.get("Image", "")).strip()
            )
        return {
            "source_character_name": source_name or source_character_name,
            "default_character_name": source_name or source_character_name,
            "source_avatar_url": source_avatar_url,
            "default_embed_color": normalize_hex_color(
                (str(char_data.get("Embed Color", "")).strip() if char_data else DEFAULT_EMBED_COLOR) or DEFAULT_EMBED_COLOR
            ),
            "default_bottom_image_url": "",
            "default_header_title": "",
        }

    def get_owned_characters(self, user_id: str) -> dict[str, dict]:
        owned: dict[str, dict] = {}
        for record in list_owned_characters(user_id):
            owner = str(record.get("Owner", "")).strip()
            name = str(record.get("Name", "")).strip()
            if owner == user_id and name:
                owned[name] = record
        return owned

    def get_character_for_owner(self, user_id: str, character_name: str) -> Optional[dict]:
        target = (character_name or "").strip().lower()
        for name, record in self.get_owned_characters(user_id).items():
            if name.lower() == target:
                return record
        alias_record = get_character_record(character_name)
        if alias_record and str(alias_record.get("Owner", "")).strip() == str(user_id).strip():
            return alias_record
        return None

    def resolve_active_personal_post_identity(
        self,
        *,
        member: nextcord.abc.User | nextcord.Member,
        channel_id: int,
    ) -> Optional[dict[str, str]]:
        available = self.get_personal_posting_sources_for_member(member)
        if not available:
            return None

        selected_name = find_owned_character_name(available, get_last_character(member.id) or "")
        if not selected_name:
            if len(available) == 1:
                selected_name = next(iter(available.keys()))
            else:
                return None

        defaults = self.get_source_defaults(user_id=member.id, source_character_name=selected_name)
        source_character_name = defaults["source_character_name"]
        default_character_name = defaults["default_character_name"]
        default_avatar_url = defaults["source_avatar_url"]
        default_embed_color = defaults["default_embed_color"]
        active_profile = self.get_active_post_profile(user_id=member.id, source_character_name=source_character_name)
        if self.is_staff_profiles_source(source_character_name):
            active_profile_name = (active_profile.profile_name if active_profile else STAFF_SHARED_PROFILE_NAME) or STAFF_SHARED_PROFILE_NAME
        else:
            active_profile_name = (active_profile.profile_name if active_profile else DEFAULT_PROFILE_KEY) or DEFAULT_PROFILE_KEY

        character_name = default_character_name
        avatar_url = default_avatar_url
        embed_color = default_embed_color
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(source_character_name) else DEFAULT_PROFILE_KEY
        default_profile = self.get_post_profile(
            user_id=member.id,
            source_character_name=source_character_name,
            profile_name=default_profile_name,
        )
        effective_default_avatar = default_avatar_url

        if active_profile_name == default_profile_name:
            if default_profile is not None:
                avatar_url = effective_default_avatar
                embed_color = normalize_hex_color(default_profile.embed_color or default_embed_color)
        else:
            profile = active_profile or self.get_post_profile(
                user_id=member.id,
                source_character_name=source_character_name,
                profile_name=active_profile_name,
            )
            if profile is not None:
                character_name = profile.character_name or default_character_name
                avatar_url = profile.avatar_url or effective_default_avatar
                embed_color = normalize_hex_color(profile.embed_color or default_embed_color)
            else:
                active_profile_name = default_profile_name

        return {
            "source_character_name": source_character_name,
            "profile_name": active_profile_name,
            "character_name": character_name,
            "avatar_url": avatar_url,
            "embed_color": embed_color,
        }

    def resolve_personal_post_identity_by_tag(
        self,
        *,
        member: nextcord.abc.User | nextcord.Member,
        post_tag: str,
    ) -> Optional[dict[str, str]]:
        if not self.has_post_access(member):
            return None
        profile = self.find_personal_post_profile_by_tag(user_id=member.id, post_tag=post_tag)
        if profile is None:
            return None

        defaults = self.get_source_defaults(user_id=member.id, source_character_name=profile.source_character_name)
        default_character_name = defaults["default_character_name"]
        default_avatar_url = defaults["source_avatar_url"]
        default_embed_color = defaults["default_embed_color"]
        profile_name = profile.profile_name or DEFAULT_PROFILE_KEY

        return {
            "source_character_name": defaults["source_character_name"],
            "profile_name": profile_name,
            "character_name": profile.character_name or default_character_name,
            "avatar_url": profile.avatar_url or default_avatar_url,
            "embed_color": normalize_hex_color(profile.embed_color or default_embed_color),
            "post_tag": normalize_post_tag(profile.post_tag),
        }

    def resolve_staff_post_identity(
        self,
        *,
        member: nextcord.abc.User | nextcord.Member,
        channel_id: int,
        profile_name: str = "",
        post_tag: str = "",
    ) -> Optional[dict[str, str]]:
        if not self.user_is_post_staff(member):
            return None
        defaults = self.get_source_defaults(user_id=member.id, source_character_name=STAFF_PROFILES_SOURCE_NAME)
        source_character_name = defaults["source_character_name"]
        default_character_name = defaults["default_character_name"]
        default_avatar_url = defaults["source_avatar_url"]
        default_embed_color = defaults["default_embed_color"]
        selected_profile = None
        if post_tag:
            selected_profile = self.get_post_profile_by_tag(
                user_id=member.id,
                source_character_name=source_character_name,
                post_tag=post_tag,
            )
        elif profile_name:
            selected_profile = self.get_post_profile(
                user_id=member.id,
                source_character_name=source_character_name,
                profile_name=profile_name,
            )
        else:
            remembered_profile = get_thread_profile(member.id, channel_id, source_character_name) if channel_id else ""
            selected_profile = (
                self.get_post_profile(
                    user_id=member.id,
                    source_character_name=source_character_name,
                    profile_name=remembered_profile,
                )
                if remembered_profile
                else None
            )
        default_profile = self.get_post_profile(
            user_id=member.id,
            source_character_name=source_character_name,
            profile_name=STAFF_SHARED_PROFILE_NAME,
        )
        if not post_tag and not profile_name:
            selected_profile = selected_profile or default_profile
        if selected_profile is None:
            return None
        return {
            "source_character_name": source_character_name,
            "profile_name": selected_profile.profile_name or STAFF_SHARED_PROFILE_NAME,
            "character_name": selected_profile.character_name or default_character_name,
            "avatar_url": selected_profile.avatar_url or default_avatar_url,
            "embed_color": normalize_hex_color(selected_profile.embed_color or default_embed_color),
            "post_tag": normalize_post_tag(selected_profile.post_tag),
        }

    def refresh_draft_source_defaults(self, draft: DraftState):
        defaults = self.get_source_defaults(user_id=draft.user_id, source_character_name=draft.source_character_name)
        draft.default_character_name = defaults["default_character_name"]
        draft.source_avatar_url = defaults["source_avatar_url"]
        draft.default_embed_color = defaults["default_embed_color"]
        draft.default_avatar_url = draft.source_avatar_url
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        if draft.active_profile_name == default_profile_name:
            draft.character_name = draft.default_character_name
            draft.avatar_url = draft.source_avatar_url

    def build_initial_draft(
        self,
        *,
        user_id: int,
        channel_id: int,
        source_character_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        mode: str,
        root_message_id: Optional[int],
        interaction: Optional[nextcord.Interaction],
        controller_message: Optional[nextcord.Message],
        preview_text: str,
    ) -> DraftState:
        return DraftState(
            user_id=user_id,
            channel_id=channel_id,
            source_character_name=source_character_name,
            default_character_name=character_name,
            source_avatar_url=avatar_url,
            default_avatar_url=avatar_url,
            default_bottom_image_url=bottom_image_url,
            default_embed_color=embed_color,
            default_header_title=header_title,
            active_profile_name=DEFAULT_PROFILE_KEY,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            post_tag="",
            preview_text=preview_text,
            waiting_for_input=True,
            mode=mode,
            root_message_id=root_message_id,
            interaction=interaction,
            controller_message=controller_message,
            view=None,  # type: ignore[assignment]
        )

    def set_active_thread_profile_for_draft(self, draft: DraftState):
        if draft.channel_id:
            set_thread_profile(
                draft.user_id,
                draft.channel_id,
                draft.source_character_name,
                draft.active_profile_name or DEFAULT_PROFILE_KEY,
            )

    def reset_draft_to_default_profile(self, draft: DraftState, profile=None):
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        draft.active_profile_name = default_profile_name
        draft.character_name = (profile.character_name if profile is not None else draft.default_character_name) or draft.default_character_name
        draft.default_avatar_url = draft.source_avatar_url
        draft.avatar_url = (profile.avatar_url if profile is not None else draft.source_avatar_url) or draft.source_avatar_url
        draft.bottom_image_url = ""
        draft.embed_color = normalize_hex_color(
            (profile.embed_color if profile is not None else draft.default_embed_color) or draft.default_embed_color
        )
        draft.header_title = ""
        draft.post_tag = normalize_post_tag((profile.post_tag if profile is not None else (STAFF_DEFAULT_POST_TAG if self.is_staff_profiles_source(draft.source_character_name) else "")) or "")

    def apply_saved_profile(self, *, user_id: int, channel_id: int, source_character_name: str, draft: DraftState):
        self.refresh_draft_source_defaults(draft)
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(source_character_name) else DEFAULT_PROFILE_KEY
        profile = self.get_active_post_profile(user_id=user_id, source_character_name=source_character_name) or self.get_post_profile(
            user_id=user_id,
            source_character_name=source_character_name,
            profile_name=default_profile_name,
        )
        if not profile:
            return
        if profile.profile_name == default_profile_name:
            self.reset_draft_to_default_profile(draft, profile)
            return
        draft.active_profile_name = profile.profile_name or DEFAULT_PROFILE_KEY
        draft.character_name = profile.character_name or draft.default_character_name
        draft.avatar_url = profile.avatar_url or draft.default_avatar_url or draft.source_avatar_url
        draft.bottom_image_url = profile.bottom_image_url
        draft.embed_color = normalize_hex_color(profile.embed_color or draft.default_embed_color)
        draft.header_title = profile.header_title
        draft.post_tag = normalize_post_tag(profile.post_tag)

    def apply_profile_to_draft(self, draft: DraftState, profile_name: str):
        self.refresh_draft_source_defaults(draft)
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        if profile_name == default_profile_name:
            self.reset_draft_to_default_profile(
                draft,
                self.get_post_profile(
                    user_id=draft.user_id,
                    source_character_name=draft.source_character_name,
                    profile_name=default_profile_name,
                ),
            )
            return
        else:
            profile = self.get_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=profile_name,
            )
            if profile is None:
                return
            draft.active_profile_name = profile.profile_name or default_profile_name
        draft.character_name = profile.character_name or draft.default_character_name
        draft.avatar_url = profile.avatar_url or draft.default_avatar_url or draft.source_avatar_url
        draft.bottom_image_url = profile.bottom_image_url
        draft.embed_color = normalize_hex_color(profile.embed_color or draft.default_embed_color)
        draft.header_title = profile.header_title
        draft.post_tag = normalize_post_tag(profile.post_tag)

    def ensure_default_profile(self, draft: DraftState):
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        if self.get_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=default_profile_name,
        ):
            return
        self.save_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=default_profile_name,
            character_name=draft.default_character_name,
            avatar_url=draft.source_avatar_url,
            bottom_image_url="",
            embed_color=draft.default_embed_color,
            header_title=draft.default_header_title,
            post_tag=STAFF_DEFAULT_POST_TAG if self.is_staff_profiles_source(draft.source_character_name) else "",
            is_active=draft.active_profile_name == default_profile_name,
        )

    def persist_draft_profile(self, draft: DraftState):
        self.ensure_default_profile(draft)
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        if draft.active_profile_name == default_profile_name:
            self.save_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=default_profile_name,
                character_name=draft.default_character_name if not self.is_staff_profiles_source(draft.source_character_name) else draft.character_name,
                avatar_url=draft.source_avatar_url if not self.is_staff_profiles_source(draft.source_character_name) else draft.avatar_url,
                bottom_image_url="",
                embed_color=draft.embed_color,
                header_title="",
                post_tag=draft.post_tag,
                is_active=True,
            )
            draft.default_avatar_url = draft.source_avatar_url
            draft.avatar_url = draft.source_avatar_url
            return
        self.save_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=draft.active_profile_name or default_profile_name,
            character_name=draft.character_name,
            avatar_url=draft.avatar_url or draft.default_avatar_url or draft.source_avatar_url,
            bottom_image_url=draft.bottom_image_url,
            embed_color=draft.embed_color,
            header_title=draft.header_title,
            post_tag=draft.post_tag,
            is_active=True,
        )

    def save_draft_profile_definition(self, draft: DraftState):
        self.ensure_default_profile(draft)
        default_profile_name = STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(draft.source_character_name) else DEFAULT_PROFILE_KEY
        if draft.active_profile_name == default_profile_name:
            existing_default = self.get_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=default_profile_name,
            )
            self.save_post_profile(
                user_id=draft.user_id,
                source_character_name=draft.source_character_name,
                profile_name=default_profile_name,
                character_name=draft.default_character_name if not self.is_staff_profiles_source(draft.source_character_name) else draft.character_name,
                avatar_url=draft.source_avatar_url if not self.is_staff_profiles_source(draft.source_character_name) else draft.avatar_url,
                bottom_image_url="",
                embed_color=draft.embed_color,
                header_title="",
                post_tag=draft.post_tag,
                is_active=bool(existing_default.is_active) if existing_default is not None else False,
            )
            draft.default_avatar_url = draft.source_avatar_url
            draft.avatar_url = draft.source_avatar_url
            return
        existing_profile = self.get_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=draft.active_profile_name or default_profile_name,
        )
        self.save_post_profile(
            user_id=draft.user_id,
            source_character_name=draft.source_character_name,
            profile_name=draft.active_profile_name or default_profile_name,
            character_name=draft.character_name,
            avatar_url=draft.avatar_url or draft.default_avatar_url or draft.source_avatar_url,
            bottom_image_url=draft.bottom_image_url,
            embed_color=draft.embed_color,
            header_title=draft.header_title,
            post_tag=draft.post_tag,
            is_active=bool(existing_profile.is_active) if existing_profile is not None else False,
        )

    def apply_profile_image_to_draft(self, draft: DraftState, image_url: str):
        cleaned = (image_url or "").strip()
        if not cleaned:
            return
        if draft.active_profile_name == DEFAULT_PROFILE_KEY:
            draft.default_avatar_url = draft.source_avatar_url
            draft.avatar_url = draft.source_avatar_url
        else:
            draft.avatar_url = cleaned

    def _attachment_is_supported_profile_image(self, attachment: nextcord.Attachment) -> bool:
        content_type = (attachment.content_type or "").lower()
        return content_type.startswith("image/") and content_type in SUPPORTED_FILE_TYPES

    def _extract_direct_image_url(self, content: str) -> str:
        cleaned = (content or "").strip()
        if not cleaned or not IMAGE_URL_RE.match(cleaned):
            return ""
        return cleaned

    async def upload_attachment_to_imgur(self, attachment: nextcord.Attachment) -> Optional[str]:
        image_path = os.path.join(tempfile.gettempdir(), f"post_profile_{int(time.time() * 1000)}_{attachment.filename}")
        saved_path = image_path
        await attachment.save(saved_path)
        try:
            if (attachment.content_type or "").lower() == "image/webp":
                saved_path = convert_webp_to_png(saved_path)
            return upload_to_imgur(saved_path)
        except Exception:
            return None
        finally:
            for path in {saved_path, image_path}:
                try:
                    if path and os.path.exists(path):
                        os.remove(path)
                except Exception:
                    pass

    async def prompt_profile_image_update(self, message: nextcord.Message, draft: DraftState, image_url: str):
        embed = nextcord.Embed(
            description="Do you want to apply this image as your new Profile Picture?",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        view = ProfileImageConfirmView(self, (draft.user_id, draft.channel_id), draft.user_id, image_url)
        prompt_message = await message.channel.send(content=message.author.mention, embed=embed, view=view)
        view.prompt_message = prompt_message

    def build_draft_embed(self, draft: DraftState, status: str = "Draft loaded") -> nextcord.Embed:
        preview = draft.preview_text or "> ..."
        post_name = draft.character_name or draft.default_character_name or draft.source_character_name
        command_name = "/post-staff" if self.is_staff_profiles_source(draft.source_character_name) else "/post"
        title = f"{'Editting' if draft.mode == 'edit' else 'Creating'} Post as {post_name}"
        embed = nextcord.Embed(
            title=title,
            description=f"**PREVIEW**\n{preview}",
            color=int(draft.embed_color.lstrip("#"), 16),
        )
        if draft.avatar_url:
            embed.set_thumbnail(url=draft.avatar_url)
        tag_text = display_post_tag(draft.post_tag)
        if tag_text:
            helper = f"Quick post with `{tag_text} your text here`."
            embed.description = f"{embed.description}\n\n{helper}"
        elif self.is_staff_profiles_source(draft.source_character_name):
            helper = "Set a posting tag in Profile Settings to enable `?TAG` quick posting."
            embed.description = f"{embed.description}\n\n{helper}"
        footer = f"Send text to update this {command_name} embed."
        if status and status != "Draft loaded":
            footer += f" {status}"
        embed.set_footer(text=footer)
        return embed

    def build_draft_timeout_embed(self) -> nextcord.Embed:
        return nextcord.Embed(
            description="Post draft timed out!",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )

    async def refresh_draft_controller(self, draft: DraftState, status: str = "Draft loaded"):
        draft.view.sync_state(draft)
        if draft.interaction is not None:
            try:
                await draft.interaction.edit_original_message(
                    embed=self.build_draft_embed(draft, status=status),
                    view=draft.view,
                )
                return
            except Exception:
                pass
        if draft.controller_message is not None:
            try:
                await draft.controller_message.edit(
                    content=f"{draft.user_id and f'<@{draft.user_id}>'}",
                    embed=self.build_draft_embed(draft, status=status),
                    view=draft.view,
                )
            except Exception:
                pass

    async def close_draft_controller(
        self,
        draft: DraftState,
        *,
        interaction: Optional[nextcord.Interaction] = None,
        message: str = "Draft closed.",
    ):
        if interaction is not None:
            try:
                if not interaction.response.is_done():
                    await interaction.response.defer()
            except Exception:
                pass
            try:
                await interaction.message.delete()
                return
            except Exception:
                pass
        if draft.interaction is not None:
            try:
                await draft.interaction.delete_original_message()
            except Exception:
                pass
        if draft.controller_message is not None:
            try:
                await draft.controller_message.delete()
            except Exception:
                pass

    async def expire_draft_controller(self, draft: DraftState):
        if draft_has_meaningful_text(draft.preview_text):
            try:
                user = self.bot.get_user(draft.user_id) or await self.bot.fetch_user(draft.user_id)
                backup_embed = nextcord.Embed(
                    title="POST DRAFT // BACKUP SAVED",
                    description=(
                        "Your `/post` draft timed out before it was submitted.\n\n"
                        "This is a backup copy of the last text that was saved in the draft."
                    ),
                    color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                )
                await user.send(embed=backup_embed)
                for chunk in chunk_text(draft.preview_text, max_len=1800):
                    await user.send(f"```text\n{chunk}\n```")
            except Exception:
                pass
        timeout_embed = self.build_draft_timeout_embed()
        if draft.interaction is not None:
            try:
                await draft.interaction.edit_original_message(embed=timeout_embed, view=None)
                return
            except Exception:
                pass
        if draft.controller_message is not None:
            try:
                await draft.controller_message.edit(content=None, embed=timeout_embed, view=None)
                return
            except Exception:
                pass

    async def get_or_create_webhook(self, channel):
        webhook_channel = channel.parent if isinstance(channel, nextcord.Thread) else channel
        webhooks = await webhook_channel.webhooks()
        for webhook in webhooks:
            if webhook.user and webhook.user.id == self.bot.user.id and webhook.name == "Character Post Proxy":
                return webhook
        return await webhook_channel.create_webhook(name="Character Post Proxy")

    async def send_post_group(
        self,
        *,
        channel,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        body: str,
    ):
        chunks = chunk_text(body)
        webhook = await self.get_or_create_webhook(channel)
        sent_messages = []
        thread = channel if isinstance(channel, nextcord.Thread) else None

        for idx, chunk in enumerate(chunks):
            embed = nextcord.Embed(
                description=chunk,
                color=int(embed_color.lstrip("#"), 16),
            )
            kwargs = {
                "username": character_name,
                "avatar_url": avatar_url or None,
                "embed": embed,
                "wait": True,
            }
            if thread is not None:
                kwargs["thread"] = thread
            msg = await webhook.send(**kwargs)
            sent_messages.append(msg)

        root_message = sent_messages[0]
        continuation_ids = [m.id for m in sent_messages[1:]]
        webhook_message_ids = [m.id for m in sent_messages]
        return root_message, continuation_ids, webhook_message_ids

    async def create_character_post(
        self,
        *,
        interaction: nextcord.Interaction,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        body: str,
    ):
        if not interaction.channel:
            await interaction.response.send_message("This command must be used in a channel.", ephemeral=True)
            return

        root_message, continuation_ids, webhook_message_ids = await self.send_post_group(
            channel=interaction.channel,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            body=body,
        )
        save_post(
            root_message_id=root_message.id,
            channel_id=interaction.channel.id,
            owner_user_id=interaction.user.id,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            continuation_message_ids=continuation_ids,
            webhook_message_ids=webhook_message_ids,
        )
        set_last_character(interaction.user.id, source_character_name)
        set_thread_profile(interaction.user.id, interaction.channel.id, source_character_name, profile_name)
        fallback_draft = self.build_initial_draft(
            user_id=interaction.user.id,
            channel_id=interaction.channel.id,
            source_character_name=source_character_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            mode="create",
            root_message_id=root_message.id,
            interaction=interaction,
            controller_message=None,
            preview_text=body,
        )
        fallback_draft.active_profile_name = profile_name or (
            STAFF_SHARED_PROFILE_NAME if self.is_staff_profiles_source(source_character_name) else DEFAULT_PROFILE_KEY
        )
        fallback_draft.view = PostControllerView(
            self,
            (interaction.user.id, interaction.channel.id),
            interaction.user.id,
            "create",
            can_manage_shared_profiles=self.user_is_post_director(interaction.user),
        )
        await self.close_draft_controller(
            self.drafts.get((interaction.user.id, interaction.channel.id)) or fallback_draft,
            message="Post created.",
        )

    async def create_character_post_from_message(
        self,
        *,
        message: nextcord.Message,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        embed_color: str,
        body: str,
    ):
        root_message, continuation_ids, webhook_message_ids = await self.send_post_group(
            channel=message.channel,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url="",
            embed_color=embed_color,
            header_title="",
            body=body,
        )
        save_post(
            root_message_id=root_message.id,
            channel_id=message.channel.id,
            owner_user_id=message.author.id,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url="",
            embed_color=embed_color,
            header_title="",
            continuation_message_ids=continuation_ids,
            webhook_message_ids=webhook_message_ids,
        )
        set_last_character(message.author.id, source_character_name)
        set_thread_profile(message.author.id, message.channel.id, source_character_name, profile_name)
        try:
            await message.delete()
        except Exception:
            pass

    async def reconstruct_post_text(self, record: CharacterPostRecord) -> str:
        channel = self.bot.get_channel(record.channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(record.channel_id)
        parts = []
        for msg_id in record.webhook_message_ids:
            try:
                msg = await channel.fetch_message(msg_id)
            except Exception:
                continue
            if msg.embeds and msg.embeds[0].description:
                parts.append(strip_final_notice(msg.embeds[0].description))
        return "\n\n".join(part for part in parts if part).strip()

    async def build_jump_url(self, record: CharacterPostRecord) -> str:
        channel = self.bot.get_channel(record.channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(record.channel_id)
        try:
            root_message = await channel.fetch_message(record.root_message_id)
            return root_message.jump_url
        except Exception:
            if getattr(channel, "guild", None) is not None:
                return f"https://discord.com/channels/{channel.guild.id}/{record.channel_id}/{record.root_message_id}"
            return str(record.root_message_id)

    async def send_copy_preview(self, requester: nextcord.Message, record: CharacterPostRecord):
        preview_text = await self.reconstruct_post_text(record)
        chunks = chunk_text(preview_text, max_len=1600)
        embeds: list[nextcord.Embed] = []
        for index, chunk in enumerate(chunks[:10], start=1):
            title = "Post Copy" if len(chunks) == 1 else f"Post Copy ({index}/{len(chunks[:10])})"
            embed = nextcord.Embed(
                title=title,
                description=f"```text\n{chunk}\n```",
                color=nextcord.Color(int(DEFAULT_EMBED_COLOR.lstrip("#"), 16)),
            )
            embeds.append(embed)
        await requester.channel.send(
            content=f"{requester.author.mention}",
            embeds=embeds,
            delete_after=120,
        )

    async def send_copy_preview_ephemeral(self, interaction: nextcord.Interaction, record: CharacterPostRecord):
        preview_text = await self.reconstruct_post_text(record)
        chunks = chunk_text(preview_text, max_len=1800)
        first = True
        for chunk in chunks[:10]:
            message_text = f"```text\n{chunk}\n```"
            if first:
                await interaction.response.send_message(message_text, ephemeral=True)
                first = False
            else:
                await interaction.followup.send(message_text, ephemeral=True)

    async def send_dm_edit_prompt(self, user: nextcord.abc.User, record: CharacterPostRecord):
        preview_text = await self.reconstruct_post_text(record)
        jump_url = await self.build_jump_url(record)
        chunks = chunk_text(preview_text, max_len=1600)
        dm = await user.create_dm()
        intro_embed = nextcord.Embed(
            title="Edit Post",
            description=(
                f"Editing message found [HERE]({jump_url}).\n\n"
                "Please send me the new content of the message here:\n\n"
                "Send `CANCEL` to abort this change."
            ),
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        await dm.send(embed=intro_embed)
        for chunk in chunks[:10]:
            await dm.send(f"```text\n{chunk}\n```")
        self.pending_dm_edits[user.id] = record.root_message_id

    async def remember_previous_version(self, record: CharacterPostRecord):
        previous_text = (await self.reconstruct_post_text(record)).strip()
        source_character_name = record.source_character_name or record.character_name
        if not previous_text or not source_character_name:
            return
        save_revert_text(
            record.owner_user_id,
            record.channel_id,
            source_character_name,
            previous_text,
        )

    def get_saved_revert_text(self, record: CharacterPostRecord) -> str:
        source_character_name = record.source_character_name or record.character_name
        if not source_character_name:
            return ""
        return get_revert_text(record.owner_user_id, record.channel_id, source_character_name).strip()

    async def send_dm_revert_prompt(self, user: nextcord.abc.User, record: CharacterPostRecord) -> bool:
        previous_text = self.get_saved_revert_text(record)
        if not previous_text:
            return False
        dm = await user.create_dm()
        embed = nextcord.Embed(
            title="Revert Post",
            description="This is the previous version of text for posts in this thread.",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        await dm.send(
            embed=embed,
            view=RevertConfirmView(self, record, user.id, previous_text, ephemeral_message=False),
        )
        for chunk in chunk_text(previous_text, max_len=1600)[:10]:
            await dm.send(f"```text\n{chunk}\n```")
        return True

    async def send_revert_prompt_ephemeral(self, interaction: nextcord.Interaction, record: CharacterPostRecord) -> bool:
        previous_text = self.get_saved_revert_text(record)
        if not previous_text:
            await interaction.response.send_message(
                "No previous version is stored for this character in this thread.",
                ephemeral=True,
            )
            return False
        embed = nextcord.Embed(
            title="Revert Post",
            description="This is the previous version of text for posts in this thread.",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        await interaction.response.send_message(
            embed=embed,
            view=RevertConfirmView(self, record, interaction.user.id, previous_text, ephemeral_message=True),
            ephemeral=True,
        )
        for chunk in chunk_text(previous_text, max_len=1800)[:10]:
            await interaction.followup.send(f"```text\n{chunk}\n```", ephemeral=True)
        return True

    def build_post_embed(self, *, body_chunk: str, embed_color: str) -> nextcord.Embed:
        return nextcord.Embed(
            description=body_chunk,
            color=int(embed_color.lstrip("#"), 16),
        )

    async def update_post_group_in_place(
        self,
        *,
        channel,
        record: CharacterPostRecord,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        body: str,
    ) -> CharacterPostRecord:
        chunks = chunk_text(body)
        webhook = await self.get_or_create_webhook(channel)
        thread = channel if isinstance(channel, nextcord.Thread) else None
        existing_ids = list(record.webhook_message_ids or [record.root_message_id, *record.continuation_message_ids])
        updated_ids: list[int] = []

        for idx, chunk in enumerate(chunks):
            embed = self.build_post_embed(body_chunk=chunk, embed_color=embed_color)
            if idx < len(existing_ids):
                edit_kwargs = {
                    "message_id": existing_ids[idx],
                    "embed": embed,
                }
                if thread is not None:
                    edit_kwargs["thread"] = thread
                await webhook.edit_message(**edit_kwargs)
                updated_ids.append(existing_ids[idx])
                continue

            send_kwargs = {
                "username": character_name,
                "avatar_url": avatar_url or None,
                "embed": embed,
                "wait": True,
            }
            if thread is not None:
                send_kwargs["thread"] = thread
            msg = await webhook.send(**send_kwargs)
            updated_ids.append(msg.id)

        for extra_id in existing_ids[len(chunks):]:
            try:
                msg = await channel.fetch_message(extra_id)
                await msg.delete()
            except Exception:
                continue

        root_message_id = updated_ids[0] if updated_ids else record.root_message_id
        continuation_ids = updated_ids[1:]
        save_post(
            root_message_id=root_message_id,
            channel_id=channel.id,
            owner_user_id=record.owner_user_id,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            continuation_message_ids=continuation_ids,
            webhook_message_ids=updated_ids,
        )
        return get_post(root_message_id) or get_post_by_message_id(root_message_id) or record

    async def overwrite_post_record(self, record: CharacterPostRecord, body: str):
        channel = self.bot.get_channel(record.channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(record.channel_id)
        await self.remember_previous_version(record)
        await self.update_post_group_in_place(
            channel=channel,
            record=record,
            source_character_name=record.source_character_name,
            profile_name=record.profile_name,
            character_name=record.character_name,
            avatar_url=record.avatar_url,
            bottom_image_url=record.bottom_image_url,
            embed_color=record.embed_color,
            header_title=record.header_title,
            body=body,
        )

    async def open_post_action_menu(
        self,
        *,
        requester: nextcord.abc.User,
        channel_message: nextcord.Message,
        record: CharacterPostRecord,
        trigger_message: Optional[nextcord.Message] = None,
    ):
        if trigger_message is not None:
            try:
                await trigger_message.delete()
            except Exception:
                pass
        embed = nextcord.Embed(
            title="Post Actions",
            description="Choose what you want to do with this post.",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        menu_view = PostActionMenuView(self, record, requester.id, channel_message.id)
        menu_message = await channel_message.channel.send(
            content=requester.mention,
            embed=embed,
            view=menu_view,
            delete_after=300,
        )
        menu_view.menu_message = menu_message

    async def prompt_delete_confirmation(self, user: nextcord.abc.User, record: CharacterPostRecord):
        jump_url = await self.build_jump_url(record)
        dm = await user.create_dm()
        embed = nextcord.Embed(
            title="POST DELETE // CONFIRMATION",
            description=(
                f"Are you sure you want to delete this post? It cannot be recovered.\n\n"
                f"Post: [HERE]({jump_url})"
            ),
            color=nextcord.Color.red(),
        )
        await dm.send(embed=embed, view=DeleteConfirmView(self, record, user.id))

    async def edit_character_post(
        self,
        *,
        interaction: nextcord.Interaction,
        root_message_id: int,
        source_character_name: str,
        profile_name: str,
        character_name: str,
        avatar_url: str,
        bottom_image_url: str,
        embed_color: str,
        header_title: str,
        body: str,
    ):
        await interaction.response.defer(ephemeral=True)
        record = get_post(root_message_id) or get_post_by_message_id(root_message_id)
        if not record:
            await interaction.followup.send("This post record was not found.", ephemeral=True)
            return
        if not self.can_manage_post_record(interaction.user, record):
            await interaction.followup.send("Only the original user can edit this post.", ephemeral=True)
            return
        channel = interaction.channel or self.bot.get_channel(record.channel_id) or await self.bot.fetch_channel(record.channel_id)
        await self.remember_previous_version(record)
        updated_record = await self.update_post_group_in_place(
            channel=channel,
            record=record,
            source_character_name=source_character_name,
            profile_name=profile_name,
            character_name=character_name,
            avatar_url=avatar_url,
            bottom_image_url=bottom_image_url,
            embed_color=embed_color,
            header_title=header_title,
            body=body,
        )
        set_last_character(interaction.user.id, source_character_name)
        set_thread_profile(interaction.user.id, channel.id, source_character_name, profile_name)
        draft = self.drafts.get((interaction.user.id, channel.id))
        if updated_record.root_message_id != record.root_message_id:
            delete_post(record.root_message_id)
        if draft:
            await self.close_draft_controller(draft, message="Post updated.")

    async def delete_character_post_group(self, channel, record: CharacterPostRecord, remove_db: bool = True):
        if channel is None:
            channel = self.bot.get_channel(record.channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(record.channel_id)
        for msg_id in record.webhook_message_ids:
            try:
                msg = await channel.fetch_message(msg_id)
                await msg.delete()
            except Exception:
                continue
        if remove_db:
            delete_post(record.root_message_id)

    def parse_color_choices(self, current: str, default_hex: str) -> list[str]:
        options = list(COLOR_OPTIONS.keys())
        results = []
        needle = (current or "").strip().lower()
        if not needle:
            results.extend(options)
            if default_hex not in results:
                results.append(default_hex)
            return results[:25]
        for name in options:
            if needle in name.lower():
                results.append(name)
        if HEX_RE.match(needle.replace("#", "")):
            results.append("#" + needle.lstrip("#").upper())
        if default_hex.lower().startswith(needle) and default_hex not in results:
            results.append(default_hex)
        deduped = []
        seen = set()
        for item in results:
            if item.lower() in seen:
                continue
            seen.add(item.lower())
            deduped.append(item)
        return deduped[:25]

    def build_post_help_embed(self) -> nextcord.Embed:
        embed = nextcord.Embed(
            title="Post Help",
            description="Create personal posts with `/post`, shared staff posts with `/post-staff`, and manage existing posts from the action menu.",
            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
        )
        embed.add_field(
            name="/post",
            value="Choose one of your owned characters once and the bot remembers that character for future `/post` and `?post` use until you switch.",
            inline=False,
        )
        embed.add_field(
            name="/post-staff",
            value="Open the shared staff posting flow. Shared Staff Profiles live here, not inside `/post`.",
            inline=False,
        )
        embed.add_field(
            name="Profiles",
            value="The last profile you switch to stays active for that character everywhere until you change it again.",
            inline=False,
        )
        embed.add_field(
            name="?post",
            value="Send `?post your text here` to post immediately with your current character and active profile.",
            inline=False,
        )
        embed.add_field(
            name="?TAG",
            value="Use `?TAG your text here` to quick-post with either one of your personal Post profiles or, for staff, a shared Staff Profile tag.",
            inline=False,
        )
        embed.add_field(
            name="?edit",
            value="Reply with `?edit` to have the edit prompt for that post sent to your DMs.",
            inline=False,
        )
        embed.add_field(
            name="?revert",
            value="Reply with `?revert` to get the last saved version of that character's post text in this thread sent to your DMs.",
            inline=False,
        )
        embed.add_field(
            name="?manage / 📝",
            value="Reply with `?manage` or react with `📝` to open the in-thread action menu for Edit, Copy, Revert, Delete, or Close.",
            inline=False,
        )
        return embed

    async def open_edit_draft_from_record(
        self,
        channel_message: nextcord.Message,
        record: CharacterPostRecord,
        requester: nextcord.abc.User,
    ):
        preview_text = await self.reconstruct_post_text(record)
        key = (requester.id, channel_message.channel.id)
        view = PostControllerView(
            self,
            key,
            requester.id,
            "edit",
            can_manage_shared_profiles=self.user_is_post_director(requester),
        )
        draft = self.build_initial_draft(
            user_id=requester.id,
            channel_id=channel_message.channel.id,
            source_character_name=record.source_character_name or record.character_name,
            character_name=record.character_name,
            avatar_url=record.avatar_url,
            bottom_image_url=record.bottom_image_url,
            embed_color=normalize_hex_color(record.embed_color),
            header_title=record.header_title,
            mode="edit",
            root_message_id=record.root_message_id,
            interaction=None,
            controller_message=None,
            preview_text=preview_text,
        )
        draft.active_profile_name = record.profile_name or DEFAULT_PROFILE_KEY
        self.refresh_draft_source_defaults(draft)
        profile_definition = self.get_post_profile(
            user_id=requester.id,
            source_character_name=draft.source_character_name,
            profile_name=draft.active_profile_name,
        )
        if profile_definition is not None:
            draft.post_tag = normalize_post_tag(profile_definition.post_tag)
        draft.view = view
        self.drafts[key] = draft
        controller_message = await channel_message.channel.send(
            content=requester.mention,
            embed=self.build_draft_embed(draft),
            view=view,
        )
        draft.controller_message = controller_message

    async def open_edit_draft_ephemeral(
        self,
        channel_message: nextcord.Message,
        record: CharacterPostRecord,
        interaction: nextcord.Interaction,
    ):
        preview_text = await self.reconstruct_post_text(record)
        key = (interaction.user.id, interaction.channel.id if interaction.channel else record.channel_id)
        view = PostControllerView(
            self,
            key,
            interaction.user.id,
            "edit",
            can_manage_shared_profiles=self.user_is_post_director(interaction.user),
        )
        draft = self.build_initial_draft(
            user_id=interaction.user.id,
            channel_id=interaction.channel.id if interaction.channel else record.channel_id,
            source_character_name=record.source_character_name or record.character_name,
            character_name=record.character_name,
            avatar_url=record.avatar_url,
            bottom_image_url=record.bottom_image_url,
            embed_color=normalize_hex_color(record.embed_color),
            header_title=record.header_title,
            mode="edit",
            root_message_id=record.root_message_id,
            interaction=interaction,
            controller_message=None,
            preview_text=preview_text,
        )
        draft.active_profile_name = record.profile_name or DEFAULT_PROFILE_KEY
        self.refresh_draft_source_defaults(draft)
        profile_definition = self.get_post_profile(
            user_id=interaction.user.id,
            source_character_name=draft.source_character_name,
            profile_name=draft.active_profile_name,
        )
        if profile_definition is not None:
            draft.post_tag = normalize_post_tag(profile_definition.post_tag)
        draft.view = view
        self.drafts[key] = draft
        await interaction.response.send_message(
            embed=self.build_draft_embed(draft),
            view=view,
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot:
            return

        if message.guild is None:
            pending_root_id = self.pending_dm_edits.get(message.author.id)
            if pending_root_id and message.content and message.content.strip():
                if message.content.strip().upper() == "CANCEL":
                    self.pending_dm_edits.pop(message.author.id, None)
                    await message.channel.send("Edit canceled.")
                    return
                record = get_post(pending_root_id) or get_post_by_message_id(pending_root_id)
                if record is None:
                    self.pending_dm_edits.pop(message.author.id, None)
                    return
                await self.overwrite_post_record(record, message.content.strip())
                self.pending_dm_edits.pop(message.author.id, None)
                await message.channel.send("Post updated.")
            return

        content = (message.content or "").strip()
        if content.startswith("?") and len(content) > 1:
            token, _, remainder = content[1:].partition(" ")
            token_key = normalize_post_tag(token)
            if token_key and token_key.casefold() not in RESERVED_QUICK_POST_COMMANDS:
                post_body = remainder.strip()
                if post_body:
                    identity = None
                    if self.user_is_post_staff(message.author):
                        identity = self.resolve_staff_post_identity(
                            member=message.author,
                            channel_id=message.channel.id,
                            post_tag=token_key,
                        )
                    if identity is None and self.has_post_access(message.author):
                        identity = self.resolve_personal_post_identity_by_tag(
                            member=message.author,
                            post_tag=token_key,
                        )
                    if identity is not None:
                        await self.create_character_post_from_message(
                            message=message,
                            source_character_name=identity["source_character_name"],
                            profile_name=identity["profile_name"],
                            character_name=identity["character_name"],
                            avatar_url=identity["avatar_url"],
                            embed_color=identity["embed_color"],
                            body=post_body,
                        )
                        return

        if content.lower().startswith("?post"):
            if not self.has_post_access(message.author):
                return
            post_body = content[5:].strip()
            if not post_body:
                return
            identity = self.resolve_active_personal_post_identity(member=message.author, channel_id=message.channel.id)
            if identity is None:
                if len(self.get_personal_posting_sources_for_member(message.author)) > 1:
                    await message.channel.send(
                        content=message.author.mention,
                        embed=nextcord.Embed(
                            description="Use `/post` `character` option to select a character to post as, or switch to a new character.",
                            color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                        ),
                        delete_after=10,
                    )
                return
            await self.create_character_post_from_message(
                message=message,
                source_character_name=identity["source_character_name"],
                profile_name=identity["profile_name"],
                character_name=identity["character_name"],
                avatar_url=identity["avatar_url"],
                embed_color=identity["embed_color"],
                body=post_body,
                )
            return

        if content.lower().startswith("?edit") and message.reference and message.reference.message_id:
            record = get_post_by_message_id(message.reference.message_id)
            if record is None:
                return
            if not self.can_manage_post_record(message.author, record):
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    "You cannot manage posts belonging to another user.",
                    delete_after=5,
                )
                return
            try:
                await message.delete()
            except Exception:
                pass
            try:
                await self.send_dm_edit_prompt(message.author, record)
            except nextcord.Forbidden:
                await message.channel.send(
                    f"{message.author.mention} I couldn't DM you. Please enable DMs from this server to use `?edit`.",
                    delete_after=10,
                )
            return

        if content.lower() == "?revert" and message.reference and message.reference.message_id:
            record = get_post_by_message_id(message.reference.message_id)
            if record is None:
                return
            if not self.can_manage_post_record(message.author, record):
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    "You cannot manage posts belonging to another user.",
                    delete_after=5,
                )
                return
            try:
                await message.delete()
            except Exception:
                pass
            try:
                sent = await self.send_dm_revert_prompt(message.author, record)
                if not sent:
                    await message.channel.send(
                        f"{message.author.mention} No previous version is stored for this character in this thread.",
                        delete_after=10,
                    )
            except nextcord.Forbidden:
                await message.channel.send(
                    f"{message.author.mention} I couldn't DM you. Please enable DMs from this server to use `?revert`.",
                    delete_after=10,
                )
            return

        if content.lower() == "?manage" and message.reference and message.reference.message_id:
            record = get_post_by_message_id(message.reference.message_id)
            if record is None:
                return
            if not self.can_manage_post_record(message.author, record):
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    "You cannot manage posts belonging to another user.",
                    delete_after=5,
                )
                return
            referenced_message = message.reference.resolved if isinstance(message.reference.resolved, nextcord.Message) else message
            await self.open_post_action_menu(
                requester=message.author,
                channel_message=referenced_message,
                record=record,
                trigger_message=message,
            )
            return

        if content.lower() == "?cancel":
            key = (message.author.id, message.channel.id)
            draft = self.drafts.pop(key, None)
            if draft is None:
                return
            try:
                await message.delete()
            except Exception:
                pass
            await self.close_draft_controller(draft, message="Draft canceled.")
            return

        key = (message.author.id, message.channel.id)
        draft = self.drafts.get(key)
        if not draft or not draft.waiting_for_input:
            return

        direct_image_url = self._extract_direct_image_url(content) if not message.attachments else ""
        image_only_message = False
        resolved_profile_image_url = ""

        if message.attachments and not content:
            if len(message.attachments) != 1:
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    content=message.author.mention,
                    embed=nextcord.Embed(
                        description="Only one image can be used at a time.",
                        color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                    ),
                    delete_after=10,
                )
                return
            attachment = message.attachments[0]
            if not self._attachment_is_supported_profile_image(attachment):
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    content=message.author.mention,
                    embed=nextcord.Embed(
                        description="That file type can't be used as a profile image.",
                        color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                    ),
                    delete_after=10,
                )
                return
            resolved_profile_image_url = await self.upload_attachment_to_imgur(attachment) or ""
            if not resolved_profile_image_url:
                try:
                    await message.delete()
                except Exception:
                    pass
                await message.channel.send(
                    content=message.author.mention,
                    embed=nextcord.Embed(
                        description="I couldn't upload that image right now.",
                        color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                    ),
                    delete_after=10,
                )
                return
            image_only_message = True
        elif direct_image_url and not message.attachments:
            resolved_profile_image_url = direct_image_url
            image_only_message = True

        if image_only_message:
            try:
                await message.delete()
            except Exception:
                pass
            if draft.view.shared_profile_controls_locked(draft):
                await message.channel.send(
                    content=message.author.mention,
                    embed=nextcord.Embed(
                        description="Only Directors can edit shared Staff Profiles.",
                        color=int(DEFAULT_EMBED_COLOR.lstrip("#"), 16),
                    ),
                    delete_after=10,
                )
                return
            await self.prompt_profile_image_update(message, draft, resolved_profile_image_url)
            return

        if not content:
            try:
                await message.delete()
            except Exception:
                pass
            return

        draft.preview_text = content

        try:
            await message.delete()
        except Exception:
            pass

        await self.refresh_draft_controller(draft, status="Preview updated")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: nextcord.RawReactionActionEvent):
        if payload.user_id == getattr(self.bot.user, "id", None):
            return
        emoji = str(payload.emoji)
        if emoji != "📝":
            return
        record = get_post_by_message_id(payload.message_id)
        if record is None:
            return
        channel = self.bot.get_channel(payload.channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(payload.channel_id)
            except Exception:
                return
        requester = None
        guild = getattr(channel, "guild", None)
        if guild is not None:
            requester = guild.get_member(payload.user_id)
            if requester is None:
                try:
                    requester = await guild.fetch_member(payload.user_id)
                except Exception:
                    requester = None
        if requester is None:
            requester = self.bot.get_user(payload.user_id) or await self.bot.fetch_user(payload.user_id)
        if not self.can_manage_post_record(requester, record):
            return
        try:
            message = await channel.fetch_message(payload.message_id)
            await message.remove_reaction(payload.emoji, requester)
        except Exception:
            pass

        fake_message = await channel.fetch_message(payload.message_id)
        await self.open_post_action_menu(
            requester=requester,
            channel_message=fake_message,
            record=record,
        )

    @nextcord.slash_command(name="post", description="Post as one of your characters.")
    async def post_command(
        self,
        interaction: Interaction,
        name: Optional[str] = SlashOption(
            name="name",
            description="Choose character to post as",
            required=False,
            autocomplete=True,
        ),
        help: Optional[str] = SlashOption(
            name="help",
            description="Show how `/post`, profiles, and post editing work.",
            required=False,
            choices={"Show": "show"},
        ),
    ):
        if not self.has_post_access(interaction.user):
            await interaction.response.send_message(
                "You must have the Active Agents role to use this command.",
                ephemeral=True,
            )
            return
        if help == "show":
            await interaction.response.send_message(embed=self.build_post_help_embed(), ephemeral=True)
            return

        available = self.get_personal_posting_sources_for_member(interaction.user)
        selected_name = (name or "").strip()
        remembered_name = find_owned_character_name(available, get_last_character(interaction.user.id) or "")

        if not available:
            await interaction.response.send_message("You do not have any characters available for posting.", ephemeral=True)
            return

        if not selected_name:
            if len(available) == 1:
                selected_name = next(iter(available.keys()))
            elif remembered_name:
                selected_name = remembered_name
            else:
                await interaction.response.send_message(
                    "Please select a character with the `name` option to use this command. This will be your default setting until another character is selected.",
                    ephemeral=True,
                )
                return

        char_data = self.get_personal_posting_source_for_member(interaction.user, selected_name)
        if not char_data:
            await interaction.response.send_message(f'Character "{selected_name}" was not found under your posting access.', ephemeral=True)
            return

        defaults = self.get_source_defaults(user_id=interaction.user.id, source_character_name=selected_name)
        source_character_name = defaults["source_character_name"]
        default_character_name = defaults["default_character_name"]
        default_avatar_url = defaults["source_avatar_url"]
        default_bottom_image_url = defaults["default_bottom_image_url"]
        default_embed_color = defaults["default_embed_color"]
        default_header_title = defaults["default_header_title"]
        set_last_character(interaction.user.id, source_character_name)

        key = (interaction.user.id, interaction.channel.id if interaction.channel else 0)
        view = PostControllerView(
            self,
            key,
            interaction.user.id,
            "create",
            can_manage_shared_profiles=self.user_is_post_director(interaction.user),
        )
        draft = self.build_initial_draft(
            user_id=interaction.user.id,
            channel_id=interaction.channel.id if interaction.channel else 0,
            source_character_name=source_character_name,
            character_name=default_character_name,
            avatar_url=default_avatar_url,
            bottom_image_url=default_bottom_image_url,
            embed_color=default_embed_color,
            header_title=default_header_title,
            mode="create",
            root_message_id=None,
            interaction=interaction,
            controller_message=None,
            preview_text="> ...",
        )
        self.apply_saved_profile(
            user_id=interaction.user.id,
            channel_id=interaction.channel.id if interaction.channel else 0,
            source_character_name=source_character_name,
            draft=draft,
        )
        draft.view = view
        self.drafts[key] = draft

        await interaction.response.send_message(
            embed=self.build_draft_embed(draft, status="Waiting for your next message..."),
            view=view,
            ephemeral=True,
        )

    @nextcord.slash_command(name="post-staff", description="Post with shared Staff Profiles.")
    async def post_staff_command(
        self,
        interaction: Interaction,
        profile: Optional[str] = SlashOption(
            name="profile",
            description="Choose shared staff profile",
            required=False,
            autocomplete=True,
        ),
    ):
        if not self.user_is_post_staff(interaction.user):
            await interaction.response.send_message(
                "You must have the Supervisor or Director role to use this command.",
                ephemeral=True,
            )
            return

        self.ensure_staff_shared_profile_seed()
        selected_profile = (profile or "").strip()
        if selected_profile:
            saved_profile = self.get_post_profile(
                user_id=interaction.user.id,
                source_character_name=STAFF_PROFILES_SOURCE_NAME,
                profile_name=selected_profile,
            )
            if saved_profile is None:
                await interaction.response.send_message(
                    f'Staff profile "{selected_profile}" was not found.',
                    ephemeral=True,
                )
                return
            selected_profile = saved_profile.profile_name
        else:
            remembered_profile = get_thread_profile(
                interaction.user.id,
                interaction.channel.id if interaction.channel else 0,
                STAFF_PROFILES_SOURCE_NAME,
            )
            remembered = self.get_post_profile(
                user_id=interaction.user.id,
                source_character_name=STAFF_PROFILES_SOURCE_NAME,
                profile_name=remembered_profile,
            ) if remembered_profile else None
            selected_profile = remembered.profile_name if remembered is not None else STAFF_SHARED_PROFILE_NAME

        defaults = self.get_source_defaults(user_id=interaction.user.id, source_character_name=STAFF_PROFILES_SOURCE_NAME)
        key = (interaction.user.id, interaction.channel.id if interaction.channel else 0)
        view = PostControllerView(
            self,
            key,
            interaction.user.id,
            "create",
            can_manage_shared_profiles=self.user_is_post_director(interaction.user),
        )
        draft = self.build_initial_draft(
            user_id=interaction.user.id,
            channel_id=interaction.channel.id if interaction.channel else 0,
            source_character_name=defaults["source_character_name"],
            character_name=defaults["default_character_name"],
            avatar_url=defaults["source_avatar_url"],
            bottom_image_url=defaults["default_bottom_image_url"],
            embed_color=defaults["default_embed_color"],
            header_title=defaults["default_header_title"],
            mode="create",
            root_message_id=None,
            interaction=interaction,
            controller_message=None,
            preview_text="> ...",
        )
        draft.view = view
        self.drafts[key] = draft
        self.apply_profile_to_draft(draft, selected_profile)

        await interaction.response.send_message(
            embed=self.build_draft_embed(draft, status="Waiting for your next message..."),
            view=view,
            ephemeral=True,
        )

    @post_command.on_autocomplete("name")
    async def autocomplete_name(self, interaction: Interaction, current: str):
        try:
            if not self.has_post_access(interaction.user):
                await interaction.response.send_autocomplete([])
                return
            available = self.get_personal_posting_sources_for_member(interaction.user)
            if len(available) <= 1 and not (current or "").strip():
                await interaction.response.send_autocomplete([])
                return
            needle = (current or "").strip().lower()
            if needle:
                names = [name for name in available.keys() if needle in name.lower()]
            else:
                names = list(available.keys())
            names.sort(key=str.lower)
            await interaction.response.send_autocomplete(names[:25])
        except Exception:
            try:
                await interaction.response.send_autocomplete([])
            except Exception:
                pass

    @post_staff_command.on_autocomplete("profile")
    async def autocomplete_staff_profile(self, interaction: Interaction, current: str):
        try:
            if not self.user_is_post_staff(interaction.user):
                await interaction.response.send_autocomplete([])
                return
            self.ensure_staff_shared_profile_seed()
            needle = (current or "").strip().lower()
            profiles = self.list_post_profiles(user_id=interaction.user.id, source_character_name=STAFF_PROFILES_SOURCE_NAME)
            names = [profile.profile_name for profile in profiles if not needle or needle in profile.profile_name.lower()]
            names.sort(key=str.lower)
            await interaction.response.send_autocomplete(names[:25])
        except Exception:
            try:
                await interaction.response.send_autocomplete([])
            except Exception:
                pass


def setup(bot: commands.Bot):
    bot.add_cog(CharacterPostCog(bot))
