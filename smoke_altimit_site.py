from __future__ import annotations

import asyncio
from dataclasses import dataclass
from types import MethodType

from aiohttp import web

from cogs.altimit_site import AltimitSiteCog, DIRECTOR_ROLE_ID, SUPERVISOR_ROLE_ID
from reference_storage import list_techniques


class _DummyBot:
    guilds = []

    def get_guild(self, _guild_id):
        return None

    def get_channel(self, _channel_id):
        return None


@dataclass
class DetailCall:
    editable: bool
    manage_mode: bool
    changelog_manage: bool


def _member_payload(user_id: str = "111") -> dict:
    return {
        "user_id": user_id,
        "display_name": "Member User",
        "global_name": "Member User",
        "avatar_url": "",
        "role_ids": [],
        "owned_character_count": 1,
        "safety_lock": False,
        "is_director": False,
    }


def _reviewer_payload(user_id: str = "222") -> dict:
    payload = _member_payload(user_id)
    payload["display_name"] = "Reviewer User"
    payload["global_name"] = "Reviewer User"
    payload["role_ids"] = [SUPERVISOR_ROLE_ID, DIRECTOR_ROLE_ID]
    payload["is_director"] = True
    return payload


def _make_record(name: str, owner: str) -> dict:
    return {
        "Name": name,
        "Owner": owner,
        "Character Sheet": "",
    }


def _patch_directory_context(cog: AltimitSiteCog, record: dict, calls: list[DetailCall]) -> None:
    def _scoped_records(self, _session_payload, _scope_key):
        return [record]

    def _sheet_profile(self, _record):
        return {
            "personal_details": [],
        }

    def _detail_panel(self, _record, _snapshot, **kwargs):
        calls.append(
            DetailCall(
                editable=bool(kwargs.get("editable")),
                manage_mode=bool(kwargs.get("manage_mode")),
                changelog_manage=bool(kwargs.get("changelog_manage")),
            )
        )
        return "<div data-smoke-detail>detail</div>"

    cog._directory_scoped_records = MethodType(_scoped_records, cog)
    cog._directory_sheet_profile = MethodType(_sheet_profile, cog)
    cog._directory_detail_panel = MethodType(_detail_panel, cog)


def _minimal_snapshot() -> dict:
    return {
        "outlooks": [],
        "outlook_catalog": {},
        "techniques": [],
        "attribute_rows": [
            {"label": "Body", "value": "3", "role": "Primary", "modifier": "+1"},
            {"label": "Talent", "value": "2", "role": "Secondary", "modifier": "0"},
            {"label": "Spirit", "value": "2", "role": "Tertiary", "modifier": "0"},
            {"label": "Mind", "value": "3", "role": "Tertiary", "modifier": "+1"},
        ],
        "attribute_extras": [
            {"label": "Influence", "value": "0"},
            {"label": "Resonance", "value": "0"},
            {"label": "Tier", "value": "1"},
        ],
        "personal_details": [
            {"label": "CodeNAME", "value": "SMOKE"},
            {"label": "Age / DOB", "value": "25 / Unknown"},
            {"label": "Place Of Birth", "value": "Unknown"},
            {"label": "Pronouns", "value": "They/Them"},
            {"label": "Civil Status", "value": "Unlisted"},
        ],
        "selected_boons": [],
        "skills": [],
        "ability": {
            "summary": "Smoke ability summary.",
            "details": "Smoke ability details.",
            "keywords": [{"term": "Echo", "cost": "4"}],
            "rank_label": "Rank 1",
            "total_ranks": "10",
            "used_ranks": "4",
        },
        "bond_actions": [],
        "structured_stats": [
            {"label": "Health", "current": "14", "maximum": "14"},
            {"label": "Focus", "current": "2", "starting": "2", "maximum": ""},
            {"label": "Armor", "current": "0", "starting": "0"},
            {"label": "Evasion", "current": "1"},
            {"label": "Speed", "current": "3", "starting": "3"},
            {"label": "Action Points", "current": "3"},
        ],
        "basic_actions": [],
        "status_effects": [],
        "advancement_summary": {"chosen": "0", "total": "0"},
        "advancement_options": [],
        "advancement_tiers": [],
        "advancement_rows": [],
        "inventory_items": [],
        "journal_entries": [],
    }


def _followup_audit() -> tuple[set[str], set[str]]:
    implemented = {
        "Blade Smith",
        "Weaponsmith",
        "Spellcrafter",
        "Dual Wielder",
        "Warring Ascendant",
    }
    candidate_names: set[str] = set()
    for row in list_techniques():
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        combined = " || ".join(
            str(row.get(key, "")).strip()
            for key in ["level_1_description", "level_2_description", "level_3_description"]
        ).casefold()
        if any(
            needle in combined
            for needle in [
                "choose two npc types",
                "choose one of the two npcs",
                "choose an acquired weapon technique",
                "primary form",
                "secondary form",
                "choose two of the options below as effects",
                "gain one of the ‘augments’",
                "gain an additional augment",
                "choose a technique with the “weapon” tag",
                "choose one other technique of any kind",
                "you get 6 functions, and can create 3 builds",
                "choose an option from the list below to determine the effect",
            ]
        ):
            candidate_names.add(name)
    missing = candidate_names.difference(implemented)
    return implemented, missing


async def _run() -> None:
    cog = AltimitSiteCog(_DummyBot())
    cog._load_dossier_state = MethodType(lambda self, _name: {}, cog)
    cog._onboard_reference_data = MethodType(lambda self: {"boon_catalog": {}}, cog)

    member_html = cog._bureau_app_html(_member_payload(), show_boot=False)
    assert "Admin Dashboard" not in member_html, "member hub should not show admin dashboard"

    reviewer_html = cog._bureau_app_html(_reviewer_payload(), show_boot=False)
    assert "Admin Dashboard" in reviewer_html, "reviewer hub should show admin dashboard"
    assert "/directory?scope=global&manage=1" in reviewer_html, "reviewer admin panel should expose manage link"

    async def _refresh_member(self, _request):
        return _member_payload()

    async def _refresh_reviewer(self, _request):
        return _reviewer_payload()

    cog._refresh_session_payload = MethodType(_refresh_member, cog)
    try:
        await cog._handle_admin(None)
        raise AssertionError("member /admin should redirect, not render")
    except web.HTTPFound as redirect:
        assert redirect.location == "/app", "member /admin should redirect to /app"

    cog._refresh_session_payload = MethodType(_refresh_reviewer, cog)
    reviewer_admin_response = await cog._handle_admin(None)
    assert isinstance(reviewer_admin_response, web.Response), "reviewer /admin should render a response"
    admin_text = reviewer_admin_response.text
    assert admin_text and "Site Controls" in admin_text, "reviewer /admin should render site controls"

    target_record = _make_record("Smoke Character", owner="owner-123")

    member_calls: list[DetailCall] = []
    _patch_directory_context(cog, target_record, member_calls)
    member_directory_html = cog._directory_html(
        _member_payload(user_id="viewer-999"),
        selected_name="Smoke Character",
        scope="global",
        manage=True,
    )
    assert "data-smoke-detail" in member_directory_html, "member selected dossier should render detail panel"
    assert member_calls, "member selected dossier should invoke detail panel"
    assert member_calls[-1] == DetailCall(editable=False, manage_mode=False, changelog_manage=False), (
        "member should not get manage-mode editing on someone else's dossier"
    )

    reviewer_calls: list[DetailCall] = []
    _patch_directory_context(cog, target_record, reviewer_calls)
    reviewer_directory_html = cog._directory_html(
        _reviewer_payload(user_id="reviewer-777"),
        selected_name="Smoke Character",
        scope="global",
        manage=True,
    )
    assert "data-smoke-detail" in reviewer_directory_html, "reviewer selected dossier should render detail panel"
    assert reviewer_calls, "reviewer selected dossier should invoke detail panel"
    assert reviewer_calls[-1] == DetailCall(editable=True, manage_mode=True, changelog_manage=True), (
        "reviewer manage mode should unlock editing for other characters"
    )

    owner_calls: list[DetailCall] = []
    _patch_directory_context(cog, target_record, owner_calls)
    owner_directory_html = cog._directory_html(
        _member_payload(user_id="owner-123"),
        selected_name="Smoke Character",
        scope="global",
        manage=False,
    )
    assert "data-smoke-detail" in owner_directory_html, "owner selected dossier should render detail panel"
    assert owner_calls, "owner selected dossier should invoke detail panel"
    assert owner_calls[-1] == DetailCall(editable=True, manage_mode=False, changelog_manage=False), (
        "owner should be able to edit their own dossier without manage mode"
    )

    render_cog = AltimitSiteCog(_DummyBot())
    render_cog._load_dossier_state = MethodType(lambda self, _name: {}, render_cog)
    render_cog._onboard_reference_data = MethodType(lambda self: {"boon_catalog": {}}, render_cog)
    record = _make_record("Render Smoke", owner="owner-123")
    record["Image"] = ""
    snapshot = _minimal_snapshot()

    member_detail_html = render_cog._directory_detail_panel(
        record,
        snapshot,
        scope="global",
        active_module="bonds",
        editable=False,
        manage_mode=False,
        changelog_manage=False,
    )
    assert 'data-tab-button="bonds"' in member_detail_html, "detail panel should render bonds tab button"
    assert "Manage in Discord with /bond" in member_detail_html, "bonds tab should explain /bond ownership"
    assert "Basic Tags" in member_detail_html and "Common Tags" in member_detail_html, "bonds tab should render tag reference groups"
    assert 'data-record-editor-open=' not in member_detail_html, "non-editable detail should not render editor buttons"
    assert 'data-inline-field-edit=' not in member_detail_html, "non-editable detail should not render inline edit fields"

    owner_detail_html = render_cog._directory_detail_panel(
        record,
        snapshot,
        scope="global",
        active_module="structured",
        editable=True,
        manage_mode=False,
        changelog_manage=False,
    )
    assert 'data-structured-shell' in owner_detail_html, "structured detail should render structured shell"
    assert 'data-selected-options-shell' in owner_detail_html, "structured detail should render selected options shell"
    assert 'data-technique-list' in owner_detail_html, "structured detail should render technique list root"
    assert 'data-record-editor-open=' in owner_detail_html, "editable detail should render section editor buttons"
    assert 'data-inline-field-edit=' in owner_detail_html, "editable detail should render inline personal fields"

    alt_focus_profile = render_cog._active_alt_focus_profile(
        [{"name": "Knife Juggler", "level": 1}],
        {"body": 2, "talent": 2, "spirit": 2, "mind": 3},
    )
    assert alt_focus_profile is not None, "Knife Juggler should resolve an alt-focus profile"
    assert alt_focus_profile["resource_name"] == "Weapons", "Knife Juggler should rename Focus to Weapons"
    assert alt_focus_profile["starting_value"] == 4, "Knife Juggler should start Weapons at 4"
    assert alt_focus_profile["maximum_value"] is None, "Weapons should not expose a max value"

    modified_meister_profile = render_cog._technique_resource_profile(
        "Modified Meister",
        1,
        {"body": 2, "talent": 2, "spirit": 2, "mind": 3},
    )
    assert modified_meister_profile is not None, "Modified Meister should resolve a resource profile"
    assert modified_meister_profile["resource_name"] == "Heat", "Modified Meister should use Heat"
    assert modified_meister_profile["maximum_value"] == 5, "Heat should expose a max value of 5"

    health_widths = render_cog._health_segment_fill_widths(9, 14, 1)
    assert len(health_widths) == 4, "health should always render four segments"
    assert health_widths[0] == 1.0 and health_widths[1] == 1.0, "left enabled health segments should stay full"
    assert abs(health_widths[2] - (9 / 14)) < 1e-9, "rightmost enabled health segment should take the partial fill"
    assert health_widths[3] == 0.0, "strained segment should be disabled"

    clock_widths = render_cog._clock_segment_fill_widths(3, 8)
    assert clock_widths == [1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0], "clock fill should expand from the left one segment at a time"

    alt_focus_snapshot = _minimal_snapshot()
    alt_focus_snapshot["techniques"] = [
        {"name": "Knife Juggler", "level": 1, "archetype": "Vagabond", "tagline": "", "details_by_level": ["", "", ""]}
    ]
    alt_focus_detail_html = render_cog._directory_detail_panel(
        record,
        alt_focus_snapshot,
        scope="global",
        active_module="structured",
        editable=False,
        manage_mode=False,
        changelog_manage=False,
    )
    assert '"label": "Weapons"' in alt_focus_detail_html, "structured render should serialize Weapons as the active focus label"
    assert '"starting": "4"' in alt_focus_detail_html, "structured render should serialize the correct alt-resource starting value"
    assert '"maximum": ""' in alt_focus_detail_html, "pool-style alt resources should serialize without a max value"

    source_text = open(r"C:\Control Bot\cogs\altimit_site.py", "r", encoding="utf-8", errors="ignore").read()
    for marker in [
        "Blade Smith Arsenal",
        "Weaponsmith Forms",
        "Spellcrafter Augments",
        "Dual Wielder",
        "Warring Ascendant",
        "Spellcrafter requires one augment choice per learned level.",
        "Weaponsmith requires a Primary Form selection.",
        "Blade Smith requires one additional weapon technique choice per learned level.",
        "Dual Wielder III requires both effect selections.",
        "Warring Ascendant requires a Lvl 3 Technique selection.",
    ]:
        assert marker in source_text, f"technique follow-up flow should still include {marker!r}"

    implemented_followups, missing_followups = _followup_audit()
    assert {"Bestial Ascendant", "Grease Monkey", "Will-O-Wisp"}.issubset(missing_followups), (
        "follow-up audit should keep flagging the currently unimplemented technique-choice systems"
    )

    print("ALTIMIT SMOKE PASS")
    print(" - member hub hides admin dashboard")
    print(" - reviewer hub shows admin dashboard + manage link")
    print(" - member /admin redirects to /app")
    print(" - reviewer /admin renders site controls")
    print(" - member cannot edit another character via manage=1")
    print(" - reviewer can edit another character via manage=1")
    print(" - owner can edit their own dossier")
    print(" - non-editable dossier hides sheet editors")
    print(" - editable dossier renders structured + selected-options shells")
    print(" - bonds tab renders bond settings/reference content")
    print(" - alt-focus profiles and resource maxima serialize correctly")
    print(" - health and clock segment math matches the current sheet rules")
    print(" - current technique follow-up flows are still present in the editor source")
    print(f" - follow-up techniques implemented: {', '.join(sorted(implemented_followups))}")
    print(f" - follow-up techniques still missing: {', '.join(sorted(missing_followups))}")


if __name__ == "__main__":
    asyncio.run(_run())
