import asyncio
import random
import re
import secrets
from typing import Optional

import aiohttp
import nextcord
from nextcord import Interaction, SlashOption
from nextcord.ext import commands

from character_storage import get_character_record, list_owned_characters, upsert_character_record
from character_repository import spend_character_influence

try:
    from character_v2_storage import get_profile as get_v2_character_profile
except ImportError:
    get_v2_character_profile = None

try:
    from cogs.character_v2_dawn.combat_storage import get_active_character as get_active_dawn_character_row
except ImportError:
    try:
        from character_v2_dawn.combat_storage import get_active_character as get_active_dawn_character_row
    except ImportError:
        get_active_dawn_character_row = None


ROLL_ICON_URL = "https://cdn-icons-png.flaticon.com/512/1804/1804046.png"
ROLL_EMBED_COLOR = 0xFF7A00
INFLUENCE_ICON_URL = "https://i.imgur.com/wwOykDE.png"
INFLUENCE_EMBED_COLOR = 0x8B5CF6
SUPERVISOR_ROLE_ID = 1488146586755272736
DIRECTOR_ROLE_ID = 1488146586755272738
IS_COMPONENTS_V2 = 1 << 15
HIT_THRESHOLD = 4
ALL_OUT_HIT_THRESHOLD = 3
DEFAULT_CRIT_THRESHOLD = 6
ALL_OUT_CRIT_THRESHOLD = 5
ALL_OUT_INFLUENCE_COST = 1
GO_ALL_OUT_TIMEOUT = 86400
RNG = random.SystemRandom()
EFFORT_TECHNIQUE_NAME = "Struggler"
ROLL_V2_CRIT_5_6 = "crit_5_6"
ROLL_V2_NO_CRIT = "no_crit"
ROLL_V2_BONUS_DAMAGE = "bonus_damage_from_crits"
ROLL_V2_TITANIC_HEAVE = "titanic_heave"

ROLL_V2_CRIT_5_OPTION_VALUES = {
    ROLL_V2_CRIT_5_6,
}
ROLL_V2_BONUS_DAMAGE_OPTION_VALUES = {
    ROLL_V2_BONUS_DAMAGE,
}


def build_interactive_button(label: str, custom_id: str, style: int, *, disabled: bool = False) -> dict:
    button = {
        "type": 2,
        "style": style,
        "label": label[:80],
        "custom_id": custom_id,
    }
    if disabled:
        button["disabled"] = True
    return button


def build_string_select(
    custom_id: str,
    placeholder: str,
    options: list[dict],
    *,
    min_values: int = 1,
    max_values: int = 1,
    disabled: bool = False,
) -> dict:
    select = {
        "type": 3,
        "custom_id": custom_id,
        "placeholder": placeholder[:150],
        "min_values": min_values,
        "max_values": max_values,
        "options": options[:25],
    }
    if disabled:
        select["disabled"] = True
    return select


def build_text(content: str) -> dict:
    text = str(content or "")
    if text == "":
        text = " "
    return {"type": 10, "content": text}


def build_separator() -> dict:
    return {"type": 14, "divider": True, "spacing": 1}


def build_thumbnail(url: str) -> dict:
    return {
        "type": 11,
        "media": {
            "url": str(url or "").strip(),
        },
    }


def user_is_roll_staff(member: nextcord.abc.User | nextcord.Member) -> bool:
    if not isinstance(member, nextcord.Member):
        return False
    return any(role.id in {SUPERVISOR_ROLE_ID, DIRECTOR_ROLE_ID} for role in member.roles)


def get_influence_value(record: dict) -> int:
    raw = str(record.get("Influence", "1") or "1").strip()
    try:
        return int(raw)
    except ValueError:
        return 1


def format_die_result(result: int, *, crit_threshold: int) -> str:
    if result >= crit_threshold:
        return f"**`{result}`**"
    return str(result)


def roll_v2_option_catalog() -> list[dict]:
    return [
        {
            "label": "Crit on 5-6",
            "value": ROLL_V2_CRIT_5_6,
            "description": "Crit on 5-6 instead of only 6.",
        },
        {
            "label": "Disable Crits",
            "value": ROLL_V2_NO_CRIT,
            "description": "Do not roll additional dice from crits",
        },
        {
            "label": "Deal additional damage equal to Crits Rolled",
            "value": ROLL_V2_BONUS_DAMAGE,
            "description": "Sniper 3 / Spellblade 2 / any other technique that lists this",
        },
        {
            "label": "Dragonslayer III // Titanic Heave",
            "value": ROLL_V2_TITANIC_HEAVE,
            "description": "Treat all rolled dice as Hits.",
            "technique_name": "Dragonslayer",
            "required_level": 3,
        },
    ]


def get_roll_v2_option_definition(value: str) -> Optional[dict]:
    target = str(value or "").strip()
    if not target:
        return None
    for option in roll_v2_option_catalog():
        if str(option.get("value", "")).strip() == target:
            return dict(option)
    return None


def build_roll_v2_select_options(selected_values: list[str]) -> list[dict]:
    selected_keys = {str(value) for value in list(selected_values or [])}
    options: list[dict] = []
    for option in roll_v2_option_catalog():
        select_option = {
            "label": str(option.get("label", ""))[:100],
            "value": str(option.get("value", ""))[:100],
            "description": str(option.get("description", ""))[:100],
        }
        if select_option["value"] in selected_keys:
            select_option["default"] = True
        options.append(select_option)
    return options


def roll_v2_option_display_text(selected_value: str) -> str:
    value = str(selected_value or "").strip()
    if value == ROLL_V2_BONUS_DAMAGE:
        return "Deal additional damage equal to Crits Rolled (`Sniper 3`; `Spellblade 2`)"
    if value == ROLL_V2_TITANIC_HEAVE:
        return "`Dragonslayer III // Titanic Heave`"
    if value == ROLL_V2_CRIT_5_6:
        return "`Crit on 5-6`"
    if value == ROLL_V2_NO_CRIT:
        return "`Disable Crits`"
    return f"`{value}`"


def summarize_roll_v2_options(selected_values: list[str]) -> str:
    selected = list(selected_values or [])
    if not selected:
        return ""
    return "; ".join(roll_v2_option_display_text(value) for value in selected)


def normalize_roll_v2_options(selected_values: list[str]) -> tuple[Optional[list[str]], Optional[str]]:
    values = []
    seen: set[str] = set()
    for raw_value in list(selected_values or []):
        value = str(raw_value or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        values.append(value)
    selected = set(values)
    if ROLL_V2_NO_CRIT in selected and (selected & ROLL_V2_CRIT_5_OPTION_VALUES):
        return None, "You cannot select both `Disable Crits` and a `Crit on 5-6` option."
    return values, None


def count_roll_crits(results: list[int], *, crit_threshold: Optional[int]) -> int:
    if crit_threshold is None:
        return 0
    return sum(1 for result in list(results or []) if int(result) >= crit_threshold)


def get_character_technique_level(character_name: str, technique_name: str) -> int:
    if get_v2_character_profile is None:
        return 0
    try:
        profile = get_v2_character_profile(character_name)
    except Exception:
        return 0
    if not profile:
        return 0
    target = str(technique_name or "").strip().casefold()
    for entry in list(profile.get("techniques") or []):
        if str((entry or {}).get("name", "")).strip().casefold() != target:
            continue
        try:
            return max(0, int((entry or {}).get("level", 0) or 0))
        except Exception:
            return 0
    return 0


def get_effort_candidates(owner_user_id: int) -> list[dict]:
    candidates: list[dict] = []
    for record in list_owned_characters(owner_user_id):
        name = str(record.get("Name", "")).strip()
        if not name:
            continue
        if get_character_technique_level(name, EFFORT_TECHNIQUE_NAME) >= 1:
            candidates.append(dict(record))
    return candidates


def apply_effort_to_roll(
    results: list[int],
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
) -> tuple[list[int], int, int, Optional[dict]]:
    adjusted_results = [int(result) for result in list(results or [])]
    try:
        converted_index = adjusted_results.index(1)
    except ValueError:
        hits = sum(1 for result in adjusted_results if result >= hit_threshold)
        return adjusted_results, hits, 0, None

    adjusted_results[converted_index] = 6
    extra_results: list[int] = []
    pending = 1
    exploded_dice = 1
    while pending > 0:
        pending -= 1
        result = RNG.randint(1, 6)
        adjusted_results.append(result)
        extra_results.append(result)
        if crit_threshold is not None and result >= crit_threshold:
            pending += 1
            exploded_dice += 1
    hits = sum(1 for result in adjusted_results if result >= hit_threshold)
    conversion = {
        "index": converted_index,
        "from": 1,
        "to": 6,
        "extra_results": extra_results,
    }
    return adjusted_results, hits, exploded_dice, conversion


def format_roll_result_text(
    results: list[int],
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
    effort_conversion: Optional[dict] = None,
    all_hits: bool = False,
) -> str:
    parts: list[str] = []
    converted_index = int((effort_conversion or {}).get("index", -1))
    converted_to = int((effort_conversion or {}).get("to", 0)) if effort_conversion else 0
    for index, result in enumerate(results):
        if effort_conversion is not None and index == converted_index:
            if crit_threshold is not None and converted_to >= crit_threshold:
                parts.append(f"~~1~~ → **`{converted_to}`**")
            else:
                parts.append(f"~~1~~ → `{converted_to}`")
            continue
        if not all_hits and int(result) < hit_threshold:
            parts.append(f"~~{result}~~")
        elif crit_threshold is not None:
            parts.append(format_die_result(int(result), crit_threshold=crit_threshold))
        else:
            parts.append(str(result))
    return ", ".join(parts)


def roll_dawn_pool_with_options(
    dice_count: int,
    *,
    crit_threshold: Optional[int],
    hit_threshold: int,
    explode_crits: bool,
    all_hits: bool,
) -> tuple[list[int], int, int]:
    pending = max(0, dice_count)
    results: list[int] = []
    hits = 0
    exploded_dice = 0

    while pending > 0:
        pending -= 1
        result = RNG.randint(1, 6)
        results.append(result)
        if all_hits or result >= hit_threshold:
            hits += 1
        if explode_crits and crit_threshold is not None and result >= crit_threshold:
            pending += 1
            exploded_dice += 1

    return results, hits, exploded_dice


def parse_thread_id(raw_value: str) -> Optional[int]:
    value = str(raw_value or "").strip()
    if not value:
        return None
    mention_match = re.fullmatch(r"<#(\d+)>", value)
    if mention_match:
        return int(mention_match.group(1))
    if value.isdigit():
        return int(value)
    link_match = re.search(r"discord\.com/channels/\d+/(\d+)", value, re.IGNORECASE)
    if link_match:
        return int(link_match.group(1))
    return None


def build_thread_url(raw_value: str) -> str:
    value = str(raw_value or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value
    thread_id = parse_thread_id(value)
    if thread_id:
        return f"https://discord.com/channels/@me/{thread_id}"
    return ""


def build_roll_v2_preroll_components(panel_id: str, panel_state: dict) -> list[dict]:
    advantage = max(0, int(panel_state.get("advantage", 0) or 0))
    disadvantage = max(0, int(panel_state.get("disadvantage", 0) or 0))
    requested_dice_count = max(1, int(panel_state.get("requested_dice_count", 1) or 1))
    flat_damage = int(panel_state.get("flat_modifier", 0) or 0)
    selected_options = list(panel_state.get("selected_options", []) or [])
    option_set = {str(value) for value in selected_options}
    rolling_parts = [f"`{requested_dice_count}d6`"]
    if advantage:
        rolling_parts.append(f"+ `{advantage} advantage`")
    if disadvantage:
        rolling_parts.append(f"- `{disadvantage} disadvantage`")
    lines = [
        f"## Rolling: {' '.join(rolling_parts)}",
    ]
    if flat_damage:
        lines.append(f"**Damage:** `{flat_damage}`")
    options_summary = summarize_roll_v2_options(selected_options)
    if options_summary:
        lines.append(f"**Options:** {options_summary}")
    if ROLL_V2_TITANIC_HEAVE in option_set:
        lines.extend(["", "**`Dragonslayer III // Titanic Heave`:** All rolled dice will count as Hits."])
    children: list[dict] = [
        build_text("\n".join(lines)),
        {
            "type": 1,
            "components": [
                build_string_select(
                    f"dawn_rollv2:options:{panel_id}",
                    "Crit and Damage Options...",
                    build_roll_v2_select_options(selected_options),
                    min_values=0,
                    max_values=len(roll_v2_option_catalog()),
                )
            ],
        },
        {
            "type": 1,
            "components": [
                build_interactive_button("Dice Rolled", f"dawn_rollv2:edit:dice:{panel_id}", 2),
                build_interactive_button("Damage", f"dawn_rollv2:edit:flat:{panel_id}", 2),
                build_interactive_button("Submit", f"dawn_rollv2:submit:{panel_id}", 3),
                build_interactive_button("Cancel", f"dawn_rollv2:cancel:{panel_id}", 4),
            ],
        },
    ]
    return children


def build_roll_v2_result_components(
    *,
    panel_id: str,
    roller: nextcord.abc.User,
    requested_dice_count: int,
    rolled_dice_count: int,
    advantage: int,
    disadvantage: int,
    flat_modifier: int,
    crit_threshold: Optional[int],
    results: list[int],
    rolled_hits: int,
    exploded_dice: int,
    crit_count: int,
    bonus_damage: int,
    selected_options: list[str],
    all_hits: bool,
    hit_threshold: int = HIT_THRESHOLD,
    all_out_character: Optional[str] = None,
    all_out_remaining_influence: Optional[int] = None,
    all_out_free: bool = False,
    effort_character: Optional[str] = None,
    effort_conversion: Optional[dict] = None,
) -> list[dict]:
    result_text = format_roll_result_text(
        results,
        crit_threshold=crit_threshold,
        hit_threshold=hit_threshold,
        effort_conversion=effort_conversion,
        all_hits=all_hits,
    )
    rolling_parts = [f"**{requested_dice_count}d6**"]
    if advantage:
        rolling_parts.append(f"(+{advantage} advantage)")
    if disadvantage:
        rolling_parts.append(f"(-{disadvantage} disadvantage)")
    rolled_line = f"Rolling {' '.join(rolling_parts)} → ({result_text}) = `{rolled_hits}` Hits"
    lines = [
        f"**Roller:** <@{int(getattr(roller, 'id', 0) or 0)}>",
    ]
    if all_out_character:
        lines.extend(
            [
                "",
                (
                    f"**All Out:** **{all_out_character}** rerolled this pool with **3+ as Hits**."
                    if all_out_free
                    else f"**All Out:** **{all_out_character}** spent **1** Influence to reroll this pool with **3+ as Hits**."
                ),
            ]
        )
        if all_out_remaining_influence is not None and not all_out_free:
            lines.append(f"**Influence Remaining:** `{all_out_remaining_influence}`")
    if effort_character:
        lines.extend(
            [
                "",
                f"**Struggler I // EFFORT:** **{effort_character}** treated one result of ~~1~~ as `6`.",
            ]
        )
    lines.extend(
        [
            "",
            rolled_line,
        ]
    )
    damage_parts: list[str] = []
    if flat_modifier:
        damage_parts.append(f"`{flat_modifier:+}` flat")
    if bonus_damage:
        damage_parts.append(f"`+{bonus_damage}` from crits")
    if damage_parts:
        lines.extend(["", f"**Damage:** {' // '.join(damage_parts)}"])
    options_summary = summarize_roll_v2_options(selected_options)
    if options_summary:
        lines.extend(["", f"**Options:** {options_summary}"])
    notes: list[str] = []
    if all_hits:
        notes.append("`Dragonslayer III // Titanic Heave` treated all rolled dice as Hits.")
    if crit_threshold is None:
        notes.append("Crits were disabled for this roll.")
    if notes:
        lines.extend(["", *[f"> {note}" for note in notes]])
    children: list[dict] = [
        build_text("\n".join(lines)),
        {
            "type": 1,
            "components": [
                build_string_select(
                    f"dawn_rollv2:result_options:{panel_id}",
                    "Roll options...",
                    [
                        {
                            "label": "Go All Out",
                            "value": "go_all_out",
                            "description": "Spend 1 Influence to reroll, treating 3+ as hits.",
                        },
                        {
                            "label": "Struggler I // EFFORT",
                            "value": "effort",
                            "description": "Treat one result of 1 as a 6. Struggler only.",
                        },
                    ],
                )
            ],
        },
    ]
    return children


class RollV2ValueModal(nextcord.ui.Modal):
    def __init__(
        self,
        cog: "DawnRollV2Cog",
        panel_id: str,
        field_key: str,
        label: str,
        current_value: int,
        *,
        min_value: int,
        max_value: int,
    ):
        super().__init__(f"Adjust {label}")
        self.cog = cog
        self.panel_id = panel_id
        self.field_key = field_key
        self.min_value = int(min_value)
        self.max_value = int(max_value)
        self.value_input = nextcord.ui.TextInput(
            label=label,
            style=nextcord.TextInputStyle.short,
            required=True,
            default_value=str(int(current_value)),
            max_length=5,
            placeholder=str(int(current_value)),
        )
        self.add_item(self.value_input)

    async def callback(self, interaction: nextcord.Interaction):
        panel_state = self.cog._roll_v2_panel_states.get(self.panel_id)
        if not panel_state:
            await interaction.response.send_message("This roll setup is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can update this roll setup.", ephemeral=True)
            return
        raw_value = str(self.value_input.value or "").strip()
        try:
            parsed_value = int(raw_value)
        except ValueError:
            await interaction.response.send_message("Enter a whole number.", ephemeral=True)
            return
        if parsed_value < self.min_value or parsed_value > self.max_value:
            await interaction.response.send_message(
                f"{self.value_input.label} must be between {self.min_value} and {self.max_value}.",
                ephemeral=True,
            )
            return
        panel_state = self.cog._capture_panel_interaction_target(panel_state, interaction)
        panel_state[self.field_key] = parsed_value
        self.cog._roll_v2_panel_states[self.panel_id] = panel_state
        await interaction.response.defer(ephemeral=True)
        await self.cog.refresh_roll_v2_panel_message(self.panel_id)


class DawnRollV2Cog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._http_session: Optional[aiohttp.ClientSession] = None
        self._roll_v2_panel_states: dict[str, dict] = {}
        self._roll_v2_result_panel_states: dict[str, dict] = {}
        self._roll_v2_prompt_states: dict[str, dict] = {}
        self._high_low_panel_states: dict[str, dict] = {}
        self._rng = random.SystemRandom()

    @staticmethod
    def _mark_interaction_responded(interaction: nextcord.Interaction):
        try:
            interaction.response._responded = True
        except Exception:
            pass

    @staticmethod
    def _capture_panel_interaction_target(panel_state: dict, interaction: nextcord.Interaction) -> dict:
        next_state = dict(panel_state or {})
        try:
            next_state["application_id"] = int(getattr(interaction, "application_id", 0) or 0)
        except Exception:
            next_state["application_id"] = 0
        next_state["response_token"] = str(getattr(interaction, "token", "") or "")
        try:
            next_state["channel_id"] = int(getattr(getattr(interaction, "channel", None), "id", 0) or 0)
        except Exception:
            pass
        return next_state

    async def get_http_session(self) -> aiohttp.ClientSession:
        session = self._http_session
        if session is None or session.closed:
            timeout = aiohttp.ClientTimeout(total=15)
            self._http_session = aiohttp.ClientSession(timeout=timeout)
        return self._http_session

    def cog_unload(self):
        session = self._http_session
        self._http_session = None
        if session is not None and not session.closed:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(session.close())
            except RuntimeError:
                pass

    def _bot_token(self) -> str:
        http_client = getattr(self.bot, "http", None)
        default_auth = str(getattr(http_client, "_default_auth", "") or "").strip()
        if default_auth.lower().startswith("bot "):
            return default_auth[4:].strip()
        direct_token = str(getattr(self.bot, "_token", "") or "").strip()
        if direct_token:
            return direct_token
        http_token = str(getattr(http_client, "token", "") or "").strip()
        if http_token:
            return http_token
        return ""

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
                raise RuntimeError(f"Roll V2 components response failed: {response.status} {body}")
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
                raise RuntimeError(f"Roll V2 components update failed: {response.status} {body}")
        self._mark_interaction_responded(interaction)

    async def send_components_v2_followup(
        self,
        interaction: nextcord.Interaction,
        *,
        components: list[dict],
        ephemeral: bool = False,
        allowed_mentions: Optional[dict] = None,
    ) -> dict:
        application_id = getattr(interaction, "application_id", None)
        if not application_id:
            raise RuntimeError("Interaction application id was not available for roll-v2 follow-up.")
        url = f"https://discord.com/api/v10/webhooks/{application_id}/{interaction.token}"
        payload = {
            "flags": IS_COMPONENTS_V2 | (64 if ephemeral else 0),
            "components": components,
        }
        if allowed_mentions is not None:
            payload["allowed_mentions"] = allowed_mentions
        session = await self.get_http_session()
        async with session.post(url, json=payload) as response:
            body = await response.json(content_type=None)
            if response.status not in {200, 204}:
                raise RuntimeError(f"Roll V2 components follow-up failed: {response.status} {body}")
            return body if isinstance(body, dict) else {}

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
                raise RuntimeError(f"Roll V2 original response edit failed: {response.status} {body}")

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
                raise RuntimeError(f"Roll V2 original response delete failed: {response.status} {body}")

    async def edit_components_v2_message_by_id(
        self,
        *,
        channel_id: int,
        message_id: int,
        components: list[dict],
    ):
        token = self._bot_token()
        if not token:
            raise RuntimeError("Bot token was not available for roll-v2 message edit.")
        url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
        payload = {
            "components": components,
        }
        headers = {
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
        }
        session = await self.get_http_session()
        async with session.patch(url, json=payload, headers=headers) as response:
            if response.status not in {200, 204}:
                body = await response.text()
                raise RuntimeError(f"Roll V2 components message edit failed: {response.status} {body}")

    async def create_components_v2_channel_message(
        self,
        *,
        channel_id: int,
        components: list[dict],
    ) -> dict:
        token = self._bot_token()
        if not token:
            raise RuntimeError("Bot token was not available for roll-v2 message create.")
        url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
        payload = {
            "flags": IS_COMPONENTS_V2,
            "content": "",
            "embeds": [],
            "attachments": [],
            "components": components,
        }
        headers = {
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
        }
        session = await self.get_http_session()
        async with session.post(url, json=payload, headers=headers) as response:
            body = await response.json(content_type=None)
            if response.status not in {200, 204}:
                raise RuntimeError(f"Roll V2 components message create failed: {response.status} {body}")
            return body if isinstance(body, dict) else {}

    async def refresh_roll_v2_panel_message(self, panel_id: str):
        panel_state = self._roll_v2_panel_states.get(panel_id)
        if not panel_state:
            return
        components = build_roll_v2_preroll_components(panel_id, panel_state)
        application_id = int(panel_state.get("application_id", 0) or 0)
        response_token = str(panel_state.get("response_token") or "").strip()
        if application_id and response_token:
            await self.edit_components_v2_original_response(
                application_id=application_id,
                interaction_token=response_token,
                components=components,
                ephemeral=True,
            )
            return
        channel_id = int(panel_state.get("channel_id", 0) or 0)
        message_id = int(panel_state.get("message_id", 0) or 0)
        if channel_id and message_id:
            await self.edit_components_v2_message_by_id(
                channel_id=channel_id,
                message_id=message_id,
                components=components,
            )

    def new_panel_id(self, prefix: str = "rollv2") -> str:
        return f"{prefix}_{secrets.token_hex(4)}"

    def new_high_low_panel_id(self) -> str:
        return f"highlow_{secrets.token_hex(4)}"

    def build_high_low_components(self, panel_id: str, panel_state: dict) -> list[dict]:
        selected_prediction = str(panel_state.get("selected_prediction") or "").strip()
        children: list[dict] = [
            {
                "type": 1,
                "components": [
                    {
                        "type": 3,
                        "custom_id": f"dawn_highlow:select:{panel_id}",
                        "placeholder": "Select...",
                        "min_values": 1,
                        "max_values": 1,
                        "options": [
                            {
                                "label": "Low Low Low, Baby",
                                "value": "low",
                                **({"default": True} if selected_prediction == "low" else {}),
                            },
                            {
                                "label": "Always High",
                                "value": "high",
                                **({"default": True} if selected_prediction == "high" else {}),
                            },
                        ],
                    }
                ],
            },
        ]
        return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]

    def build_high_low_result_components(
        self,
        *,
        roller: nextcord.abc.User,
        prediction: str,
        rolled_value: int,
    ) -> list[dict]:
        rolled_band = "low" if int(rolled_value) <= 3 else "high"
        prediction_label = "low low low, baby" if prediction == "low" else "always high"
        outcome_success = prediction == rolled_band
        outcome_text = "SUCCESS" if outcome_success else "FAILURE"
        lines = [
            "# DAWN // HIGH-LOW",
            f"**Roller:** {str(getattr(roller, 'display_name', None) or getattr(roller, 'name', 'Unknown User'))}",
            "",
            f"**Prediction:** `{prediction_label}`",
            f"**Result:** `{rolled_value}` ({'Low' if rolled_band == 'low' else 'High'})",
            f"**Outcome:** `{outcome_text}`",
        ]
        return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [{"type": 9, "components": [build_text('\n'.join(lines))], "accessory": build_thumbnail(ROLL_ICON_URL)}]}]

    def update_character_influence_record(self, character_name: str, influence: int):
        record = get_character_record(str(character_name or "").strip())
        if record is None:
            return
        updated = dict(record)
        updated["Influence"] = str(int(influence or 0))
        upsert_character_record(updated)

    async def resolve_character_thread(self, guild: Optional[nextcord.Guild], record: dict) -> Optional[nextcord.Thread]:
        if guild is None:
            return None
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

    def build_all_out_thread_embed(self, *, actor: nextcord.abc.User, record: dict, remaining_influence: int) -> nextcord.Embed:
        embed = nextcord.Embed(
            title="INFLUENCE SPENT",
            description=(
                f"**{record.get('Name', 'Unknown Character')}** spent **1** Influence to Go All Out on a roll.\n\n"
                f"**New Influence Total:** `{remaining_influence}`"
            ),
            color=INFLUENCE_EMBED_COLOR,
        )
        embed.set_thumbnail(url=INFLUENCE_ICON_URL)
        embed.set_footer(text="Federal Bureau of Control // Influence Tracking Division")
        return embed

    async def publish_roll_v2_panel_to_channel(
        self,
        *,
        channel_id: int,
        requester_id: int,
        roller_display_name: str,
        dice_rolled: int,
        advantage: int = 0,
        disadvantage: int = 0,
        flat_modifier: int = 0,
    ) -> Optional[int]:
        panel_id = self.new_panel_id()
        panel_state = {
            "requester_id": int(requester_id),
            "roller_display_name": str(roller_display_name or "Unknown User"),
            "requested_dice_count": int(dice_rolled),
            "advantage": max(0, int(advantage or 0)),
            "disadvantage": max(0, int(disadvantage or 0)),
            "flat_modifier": int(flat_modifier or 0),
            "selected_options": [],
            "application_id": 0,
            "response_token": "",
            "channel_id": int(channel_id or 0),
            "message_id": 0,
        }
        self._roll_v2_panel_states[panel_id] = panel_state
        created_message = await self.create_components_v2_channel_message(
            channel_id=int(channel_id or 0),
            components=build_roll_v2_preroll_components(panel_id, panel_state),
        )
        message_id = int(created_message.get("id", 0) or 0)
        panel_state["message_id"] = message_id
        self._roll_v2_panel_states[panel_id] = panel_state
        return message_id or None

    def build_roll_v2_prompt_components(self, prompt_id: str, prompt_state: dict) -> list[dict]:
        prompt_kind = str(prompt_state.get("prompt_kind") or "go_all_out")
        selected_name = str(prompt_state.get("selected_name") or "").strip()
        selected_mode = str(prompt_state.get("selected_mode") or "").strip()
        owned_characters = list(prompt_state.get("owned_characters", []) or [])
        if prompt_kind == "effort":
            lines = [
                "# DAWN // STRUGGLER I // EFFORT",
                "Choose which of your characters should use **Struggler I // EFFORT** on this roll.",
                "",
                "EFFORT treats one result of **1** as a **6**, then resolves the crit from that **6**.",
            ]
        else:
            lines = [
                "# DAWN // GO ALL OUT",
                "Choose which of your characters should spend **1** Influence to go all out.",
                "",
                "Going all out rerolls this same dice pool with **3+ as Hits** while keeping the original crit behavior.",
            ]
        options: list[dict] = []
        confirm_disabled = True
        selected_record = None
        for record in owned_characters[:25]:
            name = str(record.get("Name", "")).strip()
            influence = get_influence_value(record)
            if not name:
                continue
            options.append(
                {
                    "label": name[:100],
                    "value": f"char::{name}",
                    "description": f"Influence: {influence}"[:100],
                    **({"default": True} if selected_mode == "character" and selected_name.lower() == name.lower() else {}),
                }
            )
            if selected_mode == "character" and selected_name.lower() == name.lower():
                selected_record = dict(record)
        if prompt_kind != "effort" and prompt_state.get("allow_npc_roll"):
            options.append(
                {
                    "label": "NPC Roll",
                    "value": "npc",
                    "description": "Reroll with 3+ as hits without spending Influence."[:100],
                    **({"default": True} if selected_mode == "npc" else {}),
                }
            )

        if selected_mode == "npc":
            confirm_disabled = False
            lines.extend(
                [
                    "",
                    "**Selected Character:** **NPC Roll**",
                    "**Influence Cost:** `0`",
                ]
            )
        elif selected_record is not None:
            influence = get_influence_value(selected_record)
            confirm_disabled = influence < ALL_OUT_INFLUENCE_COST if prompt_kind != "effort" else False
            lines.extend(
                [
                    "",
                    f"**Selected Character:** **{selected_record['Name']}**",
                    f"**Current Influence:** `{influence}`" if prompt_kind != "effort" else "**Technique:** `Struggler I`",
                ]
            )
            if prompt_kind != "effort" and confirm_disabled:
                lines.extend(["", "This character does not have enough Influence to go all out."])

        children: list[dict] = [
            build_text("\n".join(lines)),
            build_separator(),
            {
                "type": 1,
                "components": [
                    build_string_select(
                        f"dawn_rollv2:prompt:select:{prompt_id}",
                        "Select a Character...",
                        options or [{"label": "No Available Options", "value": "none", "description": "No characters available.", "default": True}],
                        disabled=not bool(options),
                    )
                ],
            },
            {
                "type": 1,
                "components": [
                    build_interactive_button("Confirm", f"dawn_rollv2:prompt:confirm:{prompt_id}", 3, disabled=confirm_disabled),
                    build_interactive_button("Cancel", f"dawn_rollv2:prompt:cancel:{prompt_id}", 4),
                ],
            },
        ]
        return [{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": children}]

    def store_result_panel_state(self, panel_id: str, panel_state: dict):
        self._roll_v2_result_panel_states[str(panel_id)] = dict(panel_state or {})

    def drop_result_panel_state(self, panel_id: str):
        self._roll_v2_result_panel_states.pop(str(panel_id), None)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: nextcord.Interaction):
        data = getattr(interaction, "data", None) or {}
        custom_id = str(data.get("custom_id", "") or "")
        if not (custom_id.startswith("dawn_rollv2:") or custom_id.startswith("dawn_highlow:")):
            return
        try:
            if custom_id.startswith("dawn_rollv2:"):
                await self.handle_roll_v2_component(interaction, custom_id, data)
                return
            await self.handle_high_low_component(interaction, custom_id, data)
        except Exception as exc:
            try:
                if interaction.response.is_done():
                    await interaction.followup.send(str(exc), ephemeral=True)
                else:
                    await interaction.response.send_message(str(exc), ephemeral=True)
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if message.author.bot:
            return
        content = str(getattr(message, "content", "") or "").strip()
        if not content.lower().startswith("?roll"):
            return
        match = re.fullmatch(r"\?roll\s+(\d+)(?:\s*d\s*6)?\s*", content, flags=re.IGNORECASE)
        if not match:
            try:
                await message.channel.send("Usage: `?roll 6d6`")
            except Exception:
                pass
            return
        dice_rolled = max(1, min(200, int(match.group(1) or 1)))
        try:
            await self.publish_roll_v2_panel_to_channel(
                channel_id=int(getattr(message.channel, "id", 0) or 0),
                requester_id=int(getattr(message.author, "id", 0) or 0),
                roller_display_name=str(getattr(message.author, "display_name", None) or getattr(message.author, "name", "Unknown User")),
                dice_rolled=dice_rolled,
            )
        except Exception as exc:
            try:
                await message.channel.send(f"Unable to open that roll panel right now: {exc}")
            except Exception:
                pass

    async def handle_roll_v2_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        parts = custom_id.split(":")
        if len(parts) < 3:
            return
        action = parts[1]
        if action == "prompt":
            await self.handle_roll_v2_prompt_component(interaction, custom_id, data)
            return
        if action == "result_options":
            await self.handle_roll_v2_result_options_component(interaction, custom_id, data)
            return
        if action == "options":
            panel_id = parts[2]
            panel_state = self._roll_v2_panel_states.get(panel_id)
            if not panel_state:
                await interaction.response.send_message("This roll setup is no longer active.", ephemeral=True)
                return
            if interaction.user.id != int(panel_state.get("requester_id", 0)):
                await interaction.response.send_message("Only the original roller can update this roll setup.", ephemeral=True)
                return
            normalized, error_text = normalize_roll_v2_options([str(value) for value in data.get("values", [])])
            if error_text:
                await interaction.response.send_message(error_text, ephemeral=True)
                return
            panel_state = self._capture_panel_interaction_target(panel_state, interaction)
            panel_state["selected_options"] = list(normalized or [])
            self._roll_v2_panel_states[panel_id] = panel_state
            await self.update_components_v2_message(
                interaction,
                components=build_roll_v2_preroll_components(panel_id, panel_state),
            )
            return
        if action == "edit":
            if len(parts) < 4:
                return
            field_name = parts[2]
            panel_id = parts[3]
            panel_state = self._roll_v2_panel_states.get(panel_id)
            if not panel_state:
                await interaction.response.send_message("This roll setup is no longer active.", ephemeral=True)
                return
            if interaction.user.id != int(panel_state.get("requester_id", 0)):
                await interaction.response.send_message("Only the original roller can update this roll setup.", ephemeral=True)
                return
            config_map = {
                "dice": ("requested_dice_count", "Dice Rolled", 1, 200),
                "advantage": ("advantage", "Advantage", 0, 50),
                "disadvantage": ("disadvantage", "Disadvantage", 0, 50),
                "flat": ("flat_modifier", "Damage", -100, 100),
            }
            config = config_map.get(field_name)
            if config is None:
                await interaction.response.send_message("That roll value cannot be edited.", ephemeral=True)
                return
            field_key, label, min_value, max_value = config
            await interaction.response.send_modal(
                RollV2ValueModal(
                    self,
                    panel_id,
                    field_key,
                    label,
                    int(panel_state.get(field_key, 0) or 0),
                    min_value=min_value,
                    max_value=max_value,
                )
            )
            return
        panel_id = parts[2]
        panel_state = self._roll_v2_panel_states.get(panel_id)
        if not panel_state:
            await interaction.response.send_message("This roll setup is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can use this roll setup.", ephemeral=True)
            return
        panel_state = self._capture_panel_interaction_target(panel_state, interaction)
        if action == "cancel":
            self._roll_v2_panel_states.pop(panel_id, None)
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Roll canceled.")]}],
            )
            return
        if action != "submit":
            return

        selected_options = list(panel_state.get("selected_options", []) or [])
        normalized, error_text = normalize_roll_v2_options(selected_options)
        if error_text:
            await interaction.response.send_message(error_text, ephemeral=True)
            return
        selected_options = list(normalized or [])
        option_set = set(selected_options)
        requested_dice_count = max(1, int(panel_state.get("requested_dice_count", 1) or 1))
        advantage = max(0, int(panel_state.get("advantage", 0) or 0))
        disadvantage = max(0, int(panel_state.get("disadvantage", 0) or 0))
        flat_modifier = int(panel_state.get("flat_modifier", 0) or 0)
        rolled_dice_count = max(1, requested_dice_count + advantage - disadvantage)
        if ROLL_V2_NO_CRIT in option_set:
            crit_threshold: Optional[int] = None
        elif option_set & ROLL_V2_CRIT_5_OPTION_VALUES:
            crit_threshold = ALL_OUT_CRIT_THRESHOLD
        else:
            crit_threshold = DEFAULT_CRIT_THRESHOLD
        all_hits = ROLL_V2_TITANIC_HEAVE in option_set
        explode_crits = crit_threshold is not None
        results, rolled_hits, exploded_dice = roll_dawn_pool_with_options(
            rolled_dice_count,
            crit_threshold=crit_threshold,
            hit_threshold=HIT_THRESHOLD,
            explode_crits=explode_crits,
            all_hits=all_hits,
        )
        crit_count = count_roll_crits(results, crit_threshold=crit_threshold)
        bonus_damage = crit_count if option_set & ROLL_V2_BONUS_DAMAGE_OPTION_VALUES else 0
        result_panel_id = self.new_panel_id("rollv2result")
        self.store_result_panel_state(
            result_panel_id,
            {
                "requester_id": interaction.user.id,
                "requested_dice_count": requested_dice_count,
                "rolled_dice_count": rolled_dice_count,
                "advantage": advantage,
                "disadvantage": disadvantage,
                "flat_modifier": flat_modifier,
                "selected_options": selected_options,
                "results": list(results),
                "rolled_hits": int(rolled_hits),
                "exploded_dice": int(exploded_dice),
                "crit_threshold": crit_threshold,
                "hit_threshold": HIT_THRESHOLD,
                "all_hits": all_hits,
                "bonus_damage": int(bonus_damage),
            },
        )
        self._roll_v2_panel_states.pop(panel_id, None)
        await self.update_components_v2_message(
            interaction,
            components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Roll submitted.")]}],
        )
        await self.send_components_v2_followup(
            interaction,
            components=build_roll_v2_result_components(
                panel_id=result_panel_id,
                roller=interaction.user,
                requested_dice_count=requested_dice_count,
                rolled_dice_count=rolled_dice_count,
                advantage=advantage,
                disadvantage=disadvantage,
                flat_modifier=flat_modifier,
                crit_threshold=crit_threshold,
                results=results,
                rolled_hits=rolled_hits,
                exploded_dice=exploded_dice,
                crit_count=crit_count,
                bonus_damage=bonus_damage,
                selected_options=selected_options,
                all_hits=all_hits,
                hit_threshold=HIT_THRESHOLD,
            ),
            ephemeral=False,
            allowed_mentions={"parse": []},
        )

    async def handle_roll_v2_result_options_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        panel_id = custom_id.rsplit(":", 1)[-1]
        panel_state = self._roll_v2_result_panel_states.get(panel_id)
        if not panel_state:
            await interaction.response.send_message("This roll panel is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can use these roll options.", ephemeral=True)
            return
        values = [str(value) for value in data.get("values", [])]
        if not values:
            await interaction.response.send_message("Select a roll option first.", ephemeral=True)
            return
        selected = values[0]
        if selected not in {"go_all_out", "effort"}:
            await interaction.response.send_message("That roll option is not supported.", ephemeral=True)
            return

        if selected == "effort":
            existing_results = [int(result) for result in list(panel_state.get("results", []) or [])]
            if 1 not in existing_results:
                await interaction.response.send_message("This roll does not have a result of `1` to convert with EFFORT.", ephemeral=True)
                return
            eligible_characters = get_effort_candidates(interaction.user.id)
            if not eligible_characters:
                await interaction.response.send_message("None of your characters have Struggler I // EFFORT available.", ephemeral=True)
                return
            prompt_id = self.new_panel_id("rollv2prompt")
            self._roll_v2_prompt_states[prompt_id] = {
                "prompt_kind": "effort",
                "result_panel_id": panel_id,
                "requester_id": interaction.user.id,
                "requested_dice_count": int(panel_state.get("requested_dice_count", 1)),
                "rolled_dice_count": int(panel_state.get("rolled_dice_count", 1)),
                "advantage": int(panel_state.get("advantage", 0)),
                "disadvantage": int(panel_state.get("disadvantage", 0)),
                "flat_modifier": int(panel_state.get("flat_modifier", 0)),
                "selected_options": list(panel_state.get("selected_options", []) or []),
                "owned_characters": eligible_characters,
                "allow_npc_roll": False,
                "selected_name": "",
                "selected_mode": "",
                "results": existing_results,
                "rolled_hits": int(panel_state.get("rolled_hits", 0)),
                "exploded_dice": int(panel_state.get("exploded_dice", 0)),
                "crit_threshold": panel_state.get("crit_threshold"),
                "hit_threshold": int(panel_state.get("hit_threshold", HIT_THRESHOLD)),
                "all_hits": bool(panel_state.get("all_hits", False)),
            }
            await self.send_components_v2_response(
                interaction,
                components=self.build_roll_v2_prompt_components(prompt_id, self._roll_v2_prompt_states[prompt_id]),
                ephemeral=True,
            )
            return

        owned_characters = [dict(record) for record in list_owned_characters(interaction.user.id)]
        allow_npc_roll = user_is_roll_staff(interaction.user)
        if not owned_characters and not allow_npc_roll:
            await interaction.response.send_message("You do not have any characters available to spend Influence from.", ephemeral=True)
            return
        if not allow_npc_roll and not any(get_influence_value(record) >= ALL_OUT_INFLUENCE_COST for record in owned_characters):
            await interaction.response.send_message("None of your characters have enough Influence to go all out.", ephemeral=True)
            return

        prompt_id = self.new_panel_id("rollv2prompt")
        self._roll_v2_prompt_states[prompt_id] = {
            "prompt_kind": "go_all_out",
            "result_panel_id": panel_id,
            "requester_id": interaction.user.id,
            "requested_dice_count": int(panel_state.get("requested_dice_count", 1)),
            "rolled_dice_count": int(panel_state.get("rolled_dice_count", 1)),
            "advantage": int(panel_state.get("advantage", 0)),
            "disadvantage": int(panel_state.get("disadvantage", 0)),
            "flat_modifier": int(panel_state.get("flat_modifier", 0)),
            "selected_options": list(panel_state.get("selected_options", []) or []),
            "owned_characters": owned_characters,
            "allow_npc_roll": allow_npc_roll,
            "selected_name": "",
            "selected_mode": "",
            "results": list(panel_state.get("results", []) or []),
            "rolled_hits": int(panel_state.get("rolled_hits", 0)),
            "exploded_dice": int(panel_state.get("exploded_dice", 0)),
            "crit_threshold": panel_state.get("crit_threshold"),
            "hit_threshold": int(panel_state.get("hit_threshold", HIT_THRESHOLD)),
            "all_hits": bool(panel_state.get("all_hits", False)),
        }
        await self.send_components_v2_response(
            interaction,
            components=self.build_roll_v2_prompt_components(prompt_id, self._roll_v2_prompt_states[prompt_id]),
            ephemeral=True,
        )

    async def handle_roll_v2_prompt_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        action = parts[2]
        prompt_id = parts[3]
        prompt_state = self._roll_v2_prompt_states.get(prompt_id)
        if not prompt_state:
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("This reroll prompt is no longer active.")]}],
            )
            return
        if interaction.user.id != int(prompt_state.get("requester_id", 0)):
            await interaction.response.send_message("This reroll prompt is not for you.", ephemeral=True)
            return

        if action == "select":
            values = [str(value) for value in data.get("values", [])]
            if not values:
                await interaction.response.send_message("Select a character first.", ephemeral=True)
                return
            value = values[0]
            if value == "npc":
                prompt_state["selected_mode"] = "npc"
                prompt_state["selected_name"] = "NPC Roll"
            elif value.startswith("char::"):
                prompt_state["selected_mode"] = "character"
                prompt_state["selected_name"] = value.split("::", 1)[1].strip()
            self._roll_v2_prompt_states[prompt_id] = prompt_state
            await self.update_components_v2_message(
                interaction,
                components=self.build_roll_v2_prompt_components(prompt_id, prompt_state),
            )
            return

        if action == "cancel":
            self._roll_v2_prompt_states.pop(prompt_id, None)
            await self.update_components_v2_message(
                interaction,
                components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Reroll canceled.")]}],
            )
            return

        if action != "confirm":
            return

        prompt_kind = str(prompt_state.get("prompt_kind") or "go_all_out")
        selected_mode = str(prompt_state.get("selected_mode") or "")
        selected_name = str(prompt_state.get("selected_name") or "").strip()
        if not selected_mode or not selected_name:
            await interaction.response.send_message("Select a character first.", ephemeral=True)
            return

        live_record = None
        remaining_influence: Optional[int] = None
        all_out_character = selected_name
        all_out_free = selected_mode == "npc"
        effort_character: Optional[str] = None
        effort_conversion: Optional[dict] = None
        selected_options = list(prompt_state.get("selected_options", []) or [])
        option_set = set(selected_options)
        if prompt_kind == "effort":
            live_record = get_character_record(selected_name)
            if live_record is None:
                await interaction.response.send_message("That character could not be found.", ephemeral=True)
                return
            if get_character_technique_level(str(live_record.get("Name", "")).strip(), EFFORT_TECHNIQUE_NAME) < 1:
                await interaction.response.send_message("That character does not have Struggler I // EFFORT.", ephemeral=True)
                return
            if not any(int(result) == 1 for result in list(prompt_state.get("results", []) or [])):
                await interaction.response.send_message("This roll does not have a result of `1` to convert with EFFORT.", ephemeral=True)
                return
            effort_character = str(live_record.get("Name", "")).strip()
            results, rolled_hits, exploded_dice, effort_conversion = apply_effort_to_roll(
                list(prompt_state.get("results", []) or []),
                crit_threshold=prompt_state.get("crit_threshold"),
                hit_threshold=int(prompt_state.get("hit_threshold", HIT_THRESHOLD)),
            )
            hit_threshold = int(prompt_state.get("hit_threshold", HIT_THRESHOLD))
            crit_threshold = prompt_state.get("crit_threshold")
            all_hits = bool(prompt_state.get("all_hits", False))
        elif not all_out_free:
            live_record = get_character_record(selected_name)
            if live_record is None:
                await interaction.response.send_message("That character could not be found.", ephemeral=True)
                return
            current_influence = get_influence_value(live_record)
            if current_influence < ALL_OUT_INFLUENCE_COST:
                await interaction.response.send_message(
                    "That character does not have enough Influence to go all out.",
                    ephemeral=True,
                )
                return
            remaining_influence = current_influence - ALL_OUT_INFLUENCE_COST
            character_id = str(live_record.get("Character ID", "")).strip()
            if character_id:
                spend_character_influence(character_id, ALL_OUT_INFLUENCE_COST)
            live_record["Influence"] = str(remaining_influence)
            upsert_character_record(live_record)
            self.update_character_influence_record(str(live_record.get("Name", "")).strip(), remaining_influence)
            all_out_character = str(live_record.get("Name", "")).strip()
            crit_threshold = prompt_state.get("crit_threshold")
            all_hits = ROLL_V2_TITANIC_HEAVE in option_set
            results, rolled_hits, exploded_dice = roll_dawn_pool_with_options(
                int(prompt_state.get("rolled_dice_count", 1)),
                crit_threshold=crit_threshold,
                hit_threshold=ALL_OUT_HIT_THRESHOLD,
                explode_crits=crit_threshold is not None,
                all_hits=all_hits,
            )
            hit_threshold = ALL_OUT_HIT_THRESHOLD
        else:
            crit_threshold = prompt_state.get("crit_threshold")
            all_hits = ROLL_V2_TITANIC_HEAVE in option_set
            results, rolled_hits, exploded_dice = roll_dawn_pool_with_options(
                int(prompt_state.get("rolled_dice_count", 1)),
                crit_threshold=crit_threshold,
                hit_threshold=ALL_OUT_HIT_THRESHOLD,
                explode_crits=crit_threshold is not None,
                all_hits=all_hits,
            )
            hit_threshold = ALL_OUT_HIT_THRESHOLD

        crit_count = count_roll_crits(results, crit_threshold=crit_threshold)
        bonus_damage = crit_count if option_set & ROLL_V2_BONUS_DAMAGE_OPTION_VALUES else 0
        result_panel_id = self.new_panel_id("rollv2result")
        self.store_result_panel_state(
            result_panel_id,
            {
                "requester_id": interaction.user.id,
                "requested_dice_count": int(prompt_state.get("requested_dice_count", 1)),
                "rolled_dice_count": int(prompt_state.get("rolled_dice_count", 1)),
                "advantage": int(prompt_state.get("advantage", 0)),
                "disadvantage": int(prompt_state.get("disadvantage", 0)),
                "flat_modifier": int(prompt_state.get("flat_modifier", 0)),
                "selected_options": selected_options,
                "results": list(results),
                "rolled_hits": int(rolled_hits),
                "exploded_dice": int(exploded_dice),
                "crit_threshold": crit_threshold,
                "hit_threshold": int(hit_threshold),
                "all_hits": bool(all_hits),
                "bonus_damage": int(bonus_damage),
            },
        )
        self._roll_v2_prompt_states.pop(prompt_id, None)
        await self.update_components_v2_message(
            interaction,
            components=[{"type": 17, "accent_color": ROLL_EMBED_COLOR, "components": [build_text("Go All Out resolved." if prompt_kind != "effort" else "Struggler I // EFFORT resolved.")]}],
        )
        await self.send_components_v2_followup(
            interaction,
            components=build_roll_v2_result_components(
                panel_id=result_panel_id,
                roller=interaction.user,
                requested_dice_count=int(prompt_state.get("requested_dice_count", 1)),
                rolled_dice_count=int(prompt_state.get("rolled_dice_count", 1)),
                advantage=int(prompt_state.get("advantage", 0)),
                disadvantage=int(prompt_state.get("disadvantage", 0)),
                flat_modifier=int(prompt_state.get("flat_modifier", 0)),
                crit_threshold=crit_threshold,
                results=results,
                rolled_hits=rolled_hits,
                exploded_dice=exploded_dice,
                crit_count=crit_count,
                bonus_damage=bonus_damage,
                selected_options=selected_options,
                all_hits=bool(all_hits),
                hit_threshold=int(hit_threshold),
                all_out_character=all_out_character if prompt_kind != "effort" else None,
                all_out_remaining_influence=remaining_influence if prompt_kind != "effort" else None,
                all_out_free=all_out_free if prompt_kind != "effort" else False,
                effort_character=effort_character,
                effort_conversion=effort_conversion,
            ),
            ephemeral=False,
            allowed_mentions={"parse": []},
        )
        if live_record is not None and prompt_kind != "effort":
            thread = await self.resolve_character_thread(interaction.guild, live_record)
            if thread is not None:
                try:
                    await thread.send(
                        embed=self.build_all_out_thread_embed(
                            actor=interaction.user,
                            record=live_record,
                            remaining_influence=int(remaining_influence or 0),
                        )
                    )
                except Exception:
                    pass

    async def handle_high_low_component(self, interaction: nextcord.Interaction, custom_id: str, data: dict):
        parts = custom_id.split(":")
        if len(parts) < 3:
            return
        action = parts[1]
        panel_id = parts[2]
        panel_state = self._high_low_panel_states.get(panel_id)
        if not panel_state:
            await interaction.response.send_message("This high-low panel is no longer active.", ephemeral=True)
            return
        if interaction.user.id != int(panel_state.get("requester_id", 0)):
            await interaction.response.send_message("Only the original roller can use this high-low panel.", ephemeral=True)
            return
        if action == "select":
            values = [str(value) for value in data.get("values", [])]
            if not values:
                await interaction.response.send_message("Choose low or high first.", ephemeral=True)
                return
            selected_prediction = values[0].strip().lower()
            if selected_prediction not in {"low", "high"}:
                await interaction.response.send_message("That high-low option is not supported.", ephemeral=True)
                return
            panel_state["selected_prediction"] = selected_prediction
            rolled_value = int(self._rng.randint(1, 6))
            self._high_low_panel_states.pop(panel_id, None)
            await self.update_components_v2_message(
                interaction,
                components=self.build_high_low_result_components(
                    roller=interaction.user,
                    prediction=selected_prediction,
                    rolled_value=rolled_value,
                ),
            )

    @nextcord.slash_command(name="roll-v2", description="Open a DAWN pre-roll setup panel with crit and damage options.")
    async def roll_v2(
        self,
        interaction: Interaction,
        dice_rolled: int = SlashOption(
            name="dice_rolled",
            description="How many d6 to roll.",
            required=True,
            min_value=1,
            max_value=200,
        ),
        advantage: int = SlashOption(
            name="advantage",
            description="Add dice to the roll.",
            required=False,
            default=0,
            min_value=0,
            max_value=50,
        ),
        disadvantage: int = SlashOption(
            name="disadvantage",
            description="Remove dice from the roll.",
            required=False,
            default=0,
            min_value=0,
            max_value=50,
        ),
        flat_modifier: int = SlashOption(
            name="flat_modifier",
            description="Additional flat damage added after the roll.",
            required=False,
            default=0,
            min_value=-100,
            max_value=100,
        ),
    ):
        await interaction.response.defer(ephemeral=True)
        panel_id = self.new_panel_id()
        panel_state = {
            "requester_id": interaction.user.id,
            "roller_display_name": str(getattr(interaction.user, "display_name", None) or getattr(interaction.user, "name", "Unknown User")),
            "requested_dice_count": int(dice_rolled),
            "advantage": max(0, int(advantage or 0)),
            "disadvantage": max(0, int(disadvantage or 0)),
            "flat_modifier": int(flat_modifier or 0),
            "selected_options": [],
            "application_id": int(getattr(interaction, "application_id", 0) or 0),
            "response_token": str(getattr(interaction, "token", "") or ""),
            "channel_id": int(getattr(interaction.channel, "id", 0) or 0),
            "message_id": 0,
        }
        self._roll_v2_panel_states[panel_id] = panel_state
        components = build_roll_v2_preroll_components(panel_id, panel_state)
        await self.edit_components_v2_original_response(
            application_id=int(getattr(interaction, "application_id", 0) or 0),
            interaction_token=str(getattr(interaction, "token", "") or ""),
            components=components,
            ephemeral=True,
        )

    @nextcord.slash_command(name="high-low", description="Predict whether a d6 will land low or high.")
    async def high_low(self, interaction: Interaction):
        panel_id = self.new_high_low_panel_id()
        panel_state = {
            "requester_id": interaction.user.id,
            "roller_display_name": str(getattr(interaction.user, "display_name", None) or getattr(interaction.user, "name", "Unknown User")),
            "selected_prediction": "",
        }
        self._high_low_panel_states[panel_id] = panel_state
        components = self.build_high_low_components(panel_id, panel_state)
        await self.send_components_v2_response(interaction, components=components, ephemeral=False)


def setup(bot: commands.Bot):
    bot.add_cog(DawnRollV2Cog(bot))
