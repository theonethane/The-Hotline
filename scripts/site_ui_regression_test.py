from __future__ import annotations

import json
import sys
import tempfile
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PYTHON_ROOT = Path(r"C:\Python")
for candidate in (PYTHON_ROOT, ROOT):
    candidate_text = str(candidate)
    if candidate_text not in sys.path:
        sys.path.insert(0, candidate_text)

from cogs.altimit_site import AltimitSiteCog


class _DummyBot:
    guilds = []
    user = None
    _connection = None
    application_id = 0

    def get_guild(self, guild_id):
        return None

    def get_channel(self, channel_id):
        return None


def _build_debug_pages() -> tuple[Path, Path, Path]:
    cog = AltimitSiteCog(_DummyBot())
    payload = cog._preview_session_payload()
    temp_dir = Path(tempfile.mkdtemp(prefix="altimit-ui-regression-"))
    app_path = temp_dir / "app.html"
    fixture_path = temp_dir / "fixture.html"
    june_path = temp_dir / "june.html"
    app_path.write_text(cog._bureau_app_html(payload), encoding="utf-8")
    fixture_path.write_text(
        cog._directory_html(payload, "Preview Matrix", "", "global", module="structured", manage=True),
        encoding="utf-8",
    )
    june_path.write_text(
        cog._directory_html(payload, "June Valentine", "", "global", module="unstructured", manage=True),
        encoding="utf-8",
    )
    return app_path, fixture_path, june_path


@contextmanager
def _serve_debug_pages(root: Path):
    fixture_html = (root / "fixture.html").read_text(encoding="utf-8")
    june_html = (root / "june.html").read_text(encoding="utf-8")

    class _Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path.startswith("/directory/live-state"):
                payload = json.dumps({"influence": "0"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if self.path.startswith("/directory"):
                parsed = urlparse(self.path)
                params = parse_qs(parsed.query or "")
                agent = str((params.get("agent") or [""])[0] or "").strip().casefold()
                body_text = fixture_html if agent == "preview matrix" else june_html
                body = body_text.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            return super().do_GET()

        def do_POST(self):
            if self.path.startswith("/directory/state"):
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length > 0:
                    self.rfile.read(length)
                self.send_response(204)
                self.end_headers()
                return
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main() -> int:
    app_path, fixture_path, june_path = _build_debug_pages()
    page_errors: list[str] = []
    console_errors: list[str] = []

    with _serve_debug_pages(app_path.parent) as base_url, sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        app_page = browser.new_page(viewport={"width": 1600, "height": 1200})
        app_page.on("pageerror", lambda exc: page_errors.append(f"app: {exc}"))

        def handle_console(msg) -> None:
            if msg.type != "error":
                return
            text = msg.text
            if "hack-cross.com/assets/index-" in text or "Failed to load resource: net::ERR_FAILED" in text:
                return
            if 'URL scheme "file" is not supported' in text:
                return
            if "Failed to load resource: the server responded with a status of 404" in text:
                return
            console_errors.append(text)

        app_page.on("console", handle_console)
        app_page.goto(f"{base_url}/{app_path.name}", wait_until="load")
        app_page.wait_for_timeout(1200)
        before_theme = app_page.evaluate(
            """
() => ({
  theme: document.body.getAttribute('data-theme'),
  readout: (document.querySelector('[data-theme-readout]') || {}).textContent || ''
})
"""
        )
        app_page.click('[data-theme-choice="white_wolf"]')
        app_page.wait_for_timeout(250)
        after_theme = app_page.evaluate(
            """
() => ({
  theme: document.body.getAttribute('data-theme'),
  readout: (document.querySelector('[data-theme-readout]') || {}).textContent || ''
})
"""
        )
        if before_theme["theme"] != "sign_vintage":
            raise AssertionError(f"Expected initial theme sign_vintage, got {before_theme!r}")
        if after_theme["theme"] != "white_wolf" or after_theme["readout"].strip() != "WHITE_WOLF":
            raise AssertionError(f"Theme switch failed: {after_theme!r}")
        app_page.evaluate(
            """
() => {
  const shell = document.querySelector('.shell-content');
  if (!shell) {
    throw new Error('Missing .shell-content for theme rebind regression check.');
  }
  shell.innerHTML = shell.innerHTML;
}
"""
        )
        app_page.wait_for_timeout(150)
        app_page.click('[data-theme-choice="aida_corrupt"]')
        app_page.wait_for_timeout(250)
        after_shell_swap_theme = app_page.evaluate(
            """
() => ({
  theme: document.body.getAttribute('data-theme'),
  readout: (document.querySelector('[data-theme-readout]') || {}).textContent || ''
})
"""
        )
        if after_shell_swap_theme["theme"] != "aida_corrupt" or after_shell_swap_theme["readout"].strip() != "AIDA_CORRUPT":
            raise AssertionError(f"Theme switch failed after shell replacement: {after_shell_swap_theme!r}")

        fixture_page = browser.new_page(viewport={"width": 1600, "height": 1200})
        fixture_page.on("pageerror", lambda exc: page_errors.append(f"fixture: {exc}"))
        fixture_page.on("console", handle_console)
        fixture_page.goto(f"{base_url}/{fixture_path.name}", wait_until="load")
        fixture_page.wait_for_timeout(1600)

        fixture_page.click('[data-record-editor-open="portrait"]')
        fixture_page.wait_for_timeout(300)
        overlay_open = fixture_page.locator(".record-editor-overlay.open").count()
        if overlay_open != 1:
            raise AssertionError("Record editor overlay did not open from the portrait edit button.")
        fixture_page.locator("[data-record-editor-close]").click()
        fixture_page.wait_for_timeout(200)

        title_edit_alignment = fixture_page.evaluate(
            """
() => {
  return Array.from(document.querySelectorAll('.section-title-inline-group')).map((group) => {
    const title = group.querySelector('.section-title, .name');
    const button = group.querySelector('.section-edit-trigger');
    if (!title || !button) {
      return null;
    }
    const titleRect = title.getBoundingClientRect();
    const buttonRect = button.getBoundingClientRect();
    return {
      title: (title.textContent || '').trim(),
      gap: Math.round((buttonRect.left - titleRect.right) * 10) / 10,
      centerDelta: Math.round(Math.abs(((buttonRect.top + buttonRect.bottom) / 2) - ((titleRect.top + titleRect.bottom) / 2)) * 10) / 10,
    };
  }).filter(Boolean);
}
"""
        )
        if not title_edit_alignment:
            raise AssertionError("Expected inline title edit groups on the fixture page.")
        if any(row["gap"] < -1 or row["gap"] > 18 or row["centerDelta"] > 8 for row in title_edit_alignment):
            raise AssertionError(f"Fixture page title edit pencils are not inline with their titles: {title_edit_alignment!r}")

        basic_action_layout = fixture_page.evaluate(
            """
() => {
  const sidebar = document.querySelector('.basic-action-sidebar');
  const groups = sidebar ? Array.from(sidebar.querySelectorAll(':scope > .basic-action-group')) : [];
  const lines = sidebar ? Array.from(sidebar.querySelectorAll('.basic-action-line')) : [];
  return {
    columnCount: sidebar ? getComputedStyle(sidebar).gridTemplateColumns.split(' ').filter(Boolean).length : 0,
    directGroupCount: groups.length,
    packedGaps: groups.map((group, index) => {
      const rect = group.getBoundingClientRect();
      const previousRect = index > 0 ? groups[index - 1].getBoundingClientRect() : null;
      return previousRect ? Math.round((rect.top - previousRect.bottom) * 10) / 10 : null;
    }).filter((value) => value !== null),
    costOverflow: lines.map((line) => {
      const main = line.querySelector('.basic-action-main');
      const cost = line.querySelector('.cost');
      if (!main || !cost) {
        return null;
      }
      const mainRect = main.getBoundingClientRect();
      const costRect = cost.getBoundingClientRect();
      return Math.round((costRect.right - mainRect.right) * 10) / 10;
    }).filter((value) => value !== null),
  };
}
"""
        )
        if not basic_action_layout or basic_action_layout["columnCount"] != 1:
            raise AssertionError(f"Basic Actions should render as a single internal column, got {basic_action_layout!r}")
        if basic_action_layout["directGroupCount"] < 3:
            raise AssertionError(f"Expected direct Basic Actions groups in a single stack, got {basic_action_layout!r}")
        packed_gaps = basic_action_layout["packedGaps"]
        if not packed_gaps or any(gap < 8 or gap > 14 for gap in packed_gaps):
            raise AssertionError(f"Basic Actions groups are not packed with consistent vertical gaps: {basic_action_layout!r}")
        if any(overflow > 0.5 for overflow in basic_action_layout["costOverflow"]):
            raise AssertionError(f"Basic Actions cost labels are overflowing their row bounds: {basic_action_layout!r}")

        fixture_page.click('[data-tab-button="bonds"]')
        fixture_page.wait_for_timeout(300)
        bond_tag_alignment = fixture_page.evaluate(
            """
() => {
  const row = document.querySelector('.bond-sheet-tags');
  const label = row ? row.querySelector('.bond-sheet-tags-label') : null;
  const list = row ? row.querySelector('.bond-sheet-tags-list') : null;
  if (!row || !label || !list) {
    return { present: false };
  }
  const labelRect = label.getBoundingClientRect();
  const listRect = list.getBoundingClientRect();
  return {
    present: true,
    gap: Math.round((listRect.left - labelRect.right) * 10) / 10,
    centerDelta: Math.round(Math.abs(((listRect.top + listRect.bottom) / 2) - ((labelRect.top + labelRect.bottom) / 2)) * 10) / 10,
    listTopDelta: Math.round((listRect.top - labelRect.top) * 10) / 10,
  };
}
"""
        )
        if bond_tag_alignment and bond_tag_alignment.get("present") and (
            bond_tag_alignment["gap"] < 0 or bond_tag_alignment["centerDelta"] > 10 or bond_tag_alignment["listTopDelta"] > 8
        ):
            raise AssertionError(f"Bond tags no longer stay inline with the TAGS label: {bond_tag_alignment!r}")
        fixture_page.click('[data-tab-button="structured"]')
        fixture_page.wait_for_timeout(300)

        tooltip_report = fixture_page.evaluate(
            """
() => {
  const granted = Array.from(document.querySelectorAll('.tech-granted-indicator.is-inline-name'));
  const grantedSummary = Array.from(document.querySelectorAll('.tech-accordion summary')).find((summary) =>
    !!summary.querySelector('.tech-granted-indicator.is-inline-name')
  );
  return {
    grantedCount: granted.length,
    grantedSummaryTooltipCount: grantedSummary ? grantedSummary.querySelectorAll('.tooltip-popout').length : -1,
    grantedSummaryHasOuterTooltip: grantedSummary ? grantedSummary.classList.contains('tooltip-anchor') : null,
  };
}
"""
        )
        if tooltip_report["grantedCount"] < 1:
            raise AssertionError(f"Expected at least one granted technique indicator, got {tooltip_report!r}")
        if tooltip_report["grantedSummaryTooltipCount"] != 1:
            raise AssertionError(f"Granted technique tooltip duplicated again: {tooltip_report!r}")
        if tooltip_report["grantedSummaryHasOuterTooltip"]:
            raise AssertionError(f"Granted technique summary still has an outer tooltip anchor: {tooltip_report!r}")

        advancement_report = fixture_page.evaluate(
            """
() => {
  const markers = Array.from(document.querySelectorAll('.advancement-marker[data-choice-kind="character_rank"], .advancement-marker[data-choice-kind="skill_or_ability"]'));
  return {
    markerCount: markers.length,
    strayChoiceCount: markers.filter((button) => !!(button.parentElement && button.parentElement.querySelector('.advancement-static-choice'))).length,
  };
}
"""
        )
        if advancement_report["markerCount"] < 1:
            raise AssertionError(f"Expected at least one character-rank advancement marker, got {advancement_report!r}")
        if advancement_report["strayChoiceCount"] != 0:
            raise AssertionError(f"Character-rank advancements still render a blank static choice strip: {advancement_report!r}")

        fixture_page.click('[aria-label="Edit Structured Attributes"]')
        fixture_page.wait_for_timeout(300)
        structured_editor_fields = fixture_page.evaluate(
            """
() => {
  const overlay = document.querySelector('.record-editor-overlay.open');
  if (!overlay) {
    return null;
  }
  return Array.from(overlay.querySelectorAll('.record-editor-field-label')).map((node) => (node.textContent || '').trim());
}
"""
        )
        if not structured_editor_fields:
            raise AssertionError("Structured attributes editor did not open or had no fields.")
        if any(label in {"Starting Focus", "Max Focus", "Base Armor", "Base Speed", "Starting Evasion", "Starting Action Points", "Max Health"} for label in structured_editor_fields):
            raise AssertionError(f"Structured attributes editor still exposes direct starting/max fields: {structured_editor_fields!r}")
        required_modifier_labels = {"Max Health Misc Modifier", "Starting Focus Misc Modifier", "Base Armor Misc Modifier", "Base Speed Misc Modifier", "Starting Evasion Misc Modifier", "Starting Action Points Misc Modifier"}
        if not required_modifier_labels.issubset(set(structured_editor_fields)):
            raise AssertionError(f"Structured attributes editor is missing expected misc modifier fields: {structured_editor_fields!r}")
        fixture_page.locator("[data-record-editor-close]").click()
        fixture_page.wait_for_timeout(200)

        dynamic_clock_report = fixture_page.evaluate(
            """
() => {
  const root = document.querySelector('[data-clock-card-root]');
  if (!root) {
    return null;
  }
  return {
    key: root.getAttribute('data-clock-card-root'),
    current: root.getAttribute('data-clock-card-current'),
  };
}
"""
        )
        if not dynamic_clock_report or not dynamic_clock_report["key"]:
            raise AssertionError(f"Expected at least one structured dynamic clock card, got {dynamic_clock_report!r}")
        fixture_page.locator(
            f'[data-clock-card-root="{dynamic_clock_report["key"]}"] [data-clock-card-segment="0"]'
        ).click()
        fixture_page.wait_for_timeout(300)
        dynamic_clock_after = fixture_page.evaluate(
            f"""
() => {{
  const root = document.querySelector('[data-clock-card-root="{dynamic_clock_report["key"]}"]');
  return root ? root.getAttribute('data-clock-card-current') : null;
}}
"""
        )
        if dynamic_clock_after != "0":
            raise AssertionError(
                f"Structured dynamic clock segment click failed: before={dynamic_clock_report!r} after={dynamic_clock_after!r}"
            )

        structured_stat_layout = fixture_page.evaluate(
            """
() => {
  const cards = Array.from(document.querySelectorAll('.structured-stat-card[data-structured-stat]')).filter((card) =>
    ['focus', 'armor', 'evasion', 'speed', 'action points'].includes(card.getAttribute('data-structured-stat') || '')
  );
  const shell = document.querySelector('[data-character-editor-shell]');
  if (!cards.length || !shell || typeof shell.__fitStructuredClockCards !== 'function') {
    return null;
  }
  cards.forEach((card) => {
    card.style.width = '300px';
    card.style.maxWidth = '300px';
    card.style.justifySelf = 'start';
  });
  shell.__fitStructuredClockCards(shell);
  return cards.map((card) => {
    const label = card.querySelector('.label');
    const metrics = card.querySelector('.structured-stat-metrics');
    return {
      key: card.getAttribute('data-structured-stat'),
      singleLineLabel: card.classList.contains('is-single-line-label'),
      metricRows: metrics
        ? new Set(Array.from(metrics.children).filter((node) => !node.hidden).map((node) => Math.round(node.getBoundingClientRect().top))).size
        : 0,
      valueFont: metrics && metrics.querySelector('.metric-value') ? getComputedStyle(metrics.querySelector('.metric-value')).fontSize : null,
      keyFont: metrics && metrics.querySelector('.metric-key') ? getComputedStyle(metrics.querySelector('.metric-key')).fontSize : null,
      labelHeight: label ? Math.round(label.getBoundingClientRect().height) : null,
      metricGroupWidth: metrics ? Math.round(metrics.getBoundingClientRect().width) : null,
    };
  });
}
"""
        )
        if not structured_stat_layout:
            raise AssertionError(
                f"Structured stat cards did not report layout data under constrained width: {structured_stat_layout!r}"
            )
        if any(entry["metricRows"] != 1 for entry in structured_stat_layout):
            raise AssertionError(
                f"Structured stat metric boxes did not stay on one row under constrained width: {structured_stat_layout!r}"
            )
        action_points_constrained = next(
            (entry for entry in structured_stat_layout if entry["key"] == "action points"),
            None,
        )
        focus_constrained = next(
            (entry for entry in structured_stat_layout if entry["key"] == "focus"),
            None,
        )
        if not action_points_constrained:
            raise AssertionError(
                f"Action Points constrained layout data is missing: {structured_stat_layout!r}"
            )
        if not focus_constrained:
            raise AssertionError(
                f"Focus constrained layout data is missing: {structured_stat_layout!r}"
            )
        if action_points_constrained["singleLineLabel"]:
            raise AssertionError(
                f"Action Points should not force a one-line title in constrained desktop width: {structured_stat_layout!r}"
            )
        if abs((action_points_constrained["metricGroupWidth"] or 0) - (focus_constrained["metricGroupWidth"] or 0)) > 12:
            raise AssertionError(
                f"Action Points metric group width no longer matches normal structured stat cards: {structured_stat_layout!r}"
            )
        action_points_wrap_probe = fixture_page.evaluate(
            """
() => {
  const card = document.querySelector('.structured-stat-card[data-structured-stat="action points"]');
  const shell = document.querySelector('[data-character-editor-shell]');
  if (!card || !shell || typeof shell.__fitStructuredClockCards !== 'function') {
    return null;
  }
  card.style.width = '236px';
  card.style.maxWidth = '236px';
  card.style.justifySelf = 'start';
  shell.__fitStructuredClockCards(shell);
  return {
    singleLineLabel: card.classList.contains('is-single-line-label'),
    labelHeight: Math.round((card.querySelector('.label') || card).getBoundingClientRect().height),
  };
}
"""
        )
        if not action_points_wrap_probe or action_points_wrap_probe["singleLineLabel"]:
            raise AssertionError(f"Action Points title did not wrap when the card was narrowed: {action_points_wrap_probe!r}")

        strain_clock_geometry = fixture_page.evaluate(
            """
() => {
  const card = document.querySelector('.attribute-strain-clock-card');
  const shell = card ? card.querySelector('.attribute-strain-clock-shell') : null;
  const visual = shell ? shell.querySelector('.attribute-strain-clock-visual') : null;
  if (!card || !shell || !visual) {
    return null;
  }
  const cardRect = card.getBoundingClientRect();
  const shellRect = shell.getBoundingClientRect();
  const visualRect = visual.getBoundingClientRect();
  return {
    cardOverflow: getComputedStyle(card).overflow,
    shellOverflowY: getComputedStyle(shell).overflowY,
    topOverhang: Math.round((cardRect.top - visualRect.top) * 10) / 10,
    bottomOverhang: Math.round((visualRect.bottom - cardRect.bottom) * 10) / 10,
    centerDelta: Math.round(Math.abs(((visualRect.top + visualRect.bottom) / 2) - ((shellRect.top + shellRect.bottom) / 2)) * 10) / 10,
    rightInset: Math.round((cardRect.right - visualRect.right) * 10) / 10,
  };
}
"""
        )
        if not strain_clock_geometry:
            raise AssertionError("Strain clock geometry data was unavailable.")
        if strain_clock_geometry["cardOverflow"] != "visible" or strain_clock_geometry["shellOverflowY"] != "visible":
            raise AssertionError(f"Strain clock still uses a clipping overflow mode: {strain_clock_geometry!r}")
        if strain_clock_geometry["topOverhang"] <= 0 or strain_clock_geometry["bottomOverhang"] <= 0:
            raise AssertionError(f"Strain clock no longer extends beyond both card edges: {strain_clock_geometry!r}")
        if strain_clock_geometry["centerDelta"] > 1.5:
            raise AssertionError(f"Strain clock is not vertically centered in its shell: {strain_clock_geometry!r}")
        if strain_clock_geometry["rightInset"] < 3:
            raise AssertionError(f"Strain clock is still too tight against the right edge: {strain_clock_geometry!r}")

        fixture_mobile_page = browser.new_page(viewport={"width": 430, "height": 932})
        fixture_mobile_page.on("pageerror", lambda exc: page_errors.append(f"fixture-mobile: {exc}"))
        fixture_mobile_page.on("console", handle_console)
        fixture_mobile_page.goto(f"{base_url}/{fixture_path.name}", wait_until="load")
        fixture_mobile_page.wait_for_timeout(1800)
        mobile_action_points = fixture_mobile_page.evaluate(
            """
() => {
  const card = document.querySelector('.structured-stat-card[data-structured-stat="action points"]');
  const metrics = card ? card.querySelector('.structured-stat-metrics') : null;
  const label = card ? card.querySelector('.label') : null;
  const focusCard = document.querySelector('.structured-stat-card[data-structured-stat="focus"]');
  const focusMetrics = focusCard ? focusCard.querySelector('.structured-stat-metrics') : null;
  if (!card || !metrics || !label || !focusCard || !focusMetrics) {
    return null;
  }
  const actionPointMetricWidths = Array.from(metrics.children)
    .filter((node) => !node.hidden)
    .map((node) => Math.round(node.getBoundingClientRect().width));
  const focusMetricWidths = Array.from(focusMetrics.children)
    .filter((node) => !node.hidden)
    .map((node) => Math.round(node.getBoundingClientRect().width));
  const cardRect = card.getBoundingClientRect();
  const focusCardRect = focusCard.getBoundingClientRect();
  const labelRect = label.getBoundingClientRect();
  const metricsRect = metrics.getBoundingClientRect();
  return {
    singleLineLabel: card.classList.contains('is-single-line-label'),
    metricRows: new Set(Array.from(metrics.children).filter((node) => !node.hidden).map((node) => Math.round(node.getBoundingClientRect().top))).size,
    actionPointMetricWidths,
    focusMetricWidths,
    widthDeltaFromFocus: Math.round((cardRect.width - focusCardRect.width) * 10) / 10,
    metricsBelowLabel: metricsRect.top >= labelRect.bottom - 1,
  };
}
"""
        )
        if not mobile_action_points or not mobile_action_points["singleLineLabel"] or mobile_action_points["metricRows"] != 1:
            raise AssertionError(f"Mobile Action Points layout is wrong: {mobile_action_points!r}")
        if not mobile_action_points["metricsBelowLabel"]:
            raise AssertionError(f"Mobile Action Points metrics should sit below the title: {mobile_action_points!r}")
        if mobile_action_points["widthDeltaFromFocus"] > 20:
            raise AssertionError(f"Mobile Action Points card is still spanning too wide compared with other stat cards: {mobile_action_points!r}")
        if (
            len(mobile_action_points["actionPointMetricWidths"]) >= 2
            and len(mobile_action_points["focusMetricWidths"]) >= 2
            and any(
                abs(ap_width - focus_width) > 6
                for ap_width, focus_width in zip(
                    mobile_action_points["actionPointMetricWidths"],
                    mobile_action_points["focusMetricWidths"],
                )
            )
        ):
            raise AssertionError(f"Mobile Action Points metrics are still over-expanding compared with Focus: {mobile_action_points!r}")
        mobile_health_row = fixture_mobile_page.evaluate(
            """
() => {
  const row = document.querySelector('.structured-health-row');
  const pill = row ? row.querySelector('.health-value-pill') : null;
  const track = row ? row.querySelector('.health-segment-track') : null;
  const current = pill ? pill.querySelector('input[data-structured-current-display], [data-structured-current-display]:not(input)') : null;
  if (!row || !pill || !track || !current) {
    return null;
  }
  const pillRect = pill.getBoundingClientRect();
  const trackRect = track.getBoundingClientRect();
  const currentRect = current.getBoundingClientRect();
  return {
    rowColumns: getComputedStyle(row).gridTemplateColumns,
    currentTag: current.tagName,
    currentDisplay: getComputedStyle(current).display,
    currentVisibility: getComputedStyle(current).visibility,
    currentWidth: Math.round(currentRect.width * 10) / 10,
    currentHeight: Math.round(currentRect.height * 10) / 10,
    currentValue: current.tagName === 'INPUT' ? current.value : (current.textContent || '').trim(),
    stacked: trackRect.top - pillRect.bottom >= 8,
  };
}
"""
        )
        if not mobile_health_row:
            raise AssertionError("Mobile health row data was unavailable.")
        if mobile_health_row["currentDisplay"] == "none" or mobile_health_row["currentVisibility"] == "hidden":
            raise AssertionError(f"Mobile health current display is hidden: {mobile_health_row!r}")
        if mobile_health_row["currentWidth"] <= 0 or mobile_health_row["currentHeight"] <= 0:
            raise AssertionError(f"Mobile health current display has no visible box: {mobile_health_row!r}")
        if not mobile_health_row["currentValue"]:
            raise AssertionError(f"Mobile health current display lost its value: {mobile_health_row!r}")
        if not mobile_health_row["stacked"]:
            raise AssertionError(f"Mobile health row did not collapse into stacked pill/track rows: {mobile_health_row!r}")
        mobile_balance_label = fixture_mobile_page.evaluate(
            """
() => {
  const balanceCard = Array.from(document.querySelectorAll('.structured-clock-card')).find((card) => !card.hidden);
  const balanceLabel = balanceCard ? balanceCard.querySelector('.label') : null;
  const focusCard = document.querySelector('.structured-stat-card[data-structured-stat="focus"]');
  const focusLabel = focusCard ? focusCard.querySelector('.label') : null;
  if (!balanceCard || !balanceLabel || !focusCard || !focusLabel) {
    return null;
  }
  const balanceCardRect = balanceCard.getBoundingClientRect();
  const balanceLabelRect = balanceLabel.getBoundingClientRect();
  const focusCardRect = focusCard.getBoundingClientRect();
  const focusLabelRect = focusLabel.getBoundingClientRect();
  return {
    balanceFontSize: getComputedStyle(balanceLabel).fontSize,
    focusFontSize: getComputedStyle(focusLabel).fontSize,
    balanceIndent: Math.round((balanceLabelRect.left - balanceCardRect.left) * 10) / 10,
    focusIndent: Math.round((focusLabelRect.left - focusCardRect.left) * 10) / 10,
  };
}
"""
        )
        if not mobile_balance_label:
            raise AssertionError("Mobile balance label data was unavailable.")
        if mobile_balance_label["balanceFontSize"] != mobile_balance_label["focusFontSize"]:
            raise AssertionError(f"Mobile Balance label font size no longer matches structured stat labels: {mobile_balance_label!r}")
        if abs(mobile_balance_label["balanceIndent"] - mobile_balance_label["focusIndent"]) > 3:
            raise AssertionError(f"Mobile Balance label indent no longer matches structured stat labels: {mobile_balance_label!r}")
        fixture_mobile_page.close()

        def run_june_checks(*, label: str, viewport: dict[str, int], mobile: bool) -> None:
            june_context = browser.new_context(viewport=viewport)
            june_page = june_context.new_page()
            june_page.on("pageerror", lambda exc: page_errors.append(f"{label}: {exc}"))
            june_page.on("console", handle_console)
            june_page.goto(f"{base_url}/{june_path.name}", wait_until="load")
            june_page.wait_for_timeout(1800)

            before = june_page.evaluate(
                """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  const portrait = shell ? shell.querySelector('[data-record-editor-open="portrait"]') : null;
  const clockRoot = shell ? shell.querySelector('[data-strain-clock-root]') : null;
  const clockShell = shell ? shell.querySelector('.attribute-strain-clock-shell') : null;
  const readout = shell ? shell.querySelector('[data-strain-clock-readout-value]') : null;
  const activeTab = shell ? shell.querySelector('[data-tab-button].active') : null;
  return {
    name: shell ? shell.getAttribute('data-character-name') : null,
    activeTab: activeTab ? activeTab.getAttribute('data-tab-button') : null,
    portraitExists: !!portrait,
    adjustDisplays: shell ? Array.from(shell.querySelectorAll('[data-strain-clock-adjust]')).map((button) => getComputedStyle(button).display) : [],
    clockShellDisplay: clockShell ? getComputedStyle(clockShell).display : null,
    strainCurrent: clockRoot ? clockRoot.getAttribute('data-strain-clock-current') : null,
    strainMax: clockRoot ? clockRoot.getAttribute('data-strain-clock-max') : null,
    strainReadout: readout ? readout.textContent : null,
    healthDisabled: shell ? shell.querySelectorAll('[data-health-track] .health-segment.disabled').length : -1,
    debugErrors: window.__altimitDebugErrors || [],
  };
}
"""
            )
            if before["name"] != "June Valentine":
                raise AssertionError(f"{label}: expected June Valentine shell, got {before!r}")
            if before["activeTab"] != "unstructured":
                raise AssertionError(f"{label}: expected to start on unstructured tab, got {before!r}")
            if not before["portraitExists"]:
                raise AssertionError(f"{label}: portrait edit button missing: {before!r}")
            if before["debugErrors"]:
                raise AssertionError(f"{label}: debug errors present before interaction: {before['debugErrors']!r}")
            june_url = june_page.url
            for tab_name in ("structured", "advancements", "journal", "unstructured"):
                june_page.click(f'[data-tab-button="{tab_name}"]')
                june_page.wait_for_timeout(300)
                tab_state = june_page.evaluate(
                    """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  const activeButton = shell ? shell.querySelector('[data-tab-button].active') : null;
  const activePanel = shell ? shell.querySelector('.tab-panel.active') : null;
  return {
    url: window.location.href,
    activeTab: activeButton ? activeButton.getAttribute('data-tab-button') : null,
    activePanel: activePanel ? activePanel.getAttribute('data-tab-panel') : null,
    debugErrors: window.__altimitDebugErrors || [],
  };
}
"""
                )
                if tab_state["url"] != june_url:
                    raise AssertionError(f"{label}: tab switch to {tab_name} changed the page URL instead of staying in-page: {tab_state!r}")
                if tab_state["activeTab"] != tab_name or tab_state["activePanel"] != tab_name:
                    raise AssertionError(f"{label}: tab switch to {tab_name} did not activate the expected panel: {tab_state!r}")
                if tab_state["debugErrors"]:
                    raise AssertionError(f"{label}: debug errors appeared while switching to {tab_name}: {tab_state['debugErrors']!r}")
            title_edit_alignment = june_page.evaluate(
                """
() => {
  return Array.from(document.querySelectorAll('.section-title-inline-group')).map((group) => {
    const title = group.querySelector('.section-title, .name');
    const button = group.querySelector('.section-edit-trigger');
    if (!title || !button) {
      return null;
    }
    const titleRect = title.getBoundingClientRect();
    const buttonRect = button.getBoundingClientRect();
    if (!titleRect.width || !buttonRect.width) {
      return null;
    }
    return {
      title: (title.textContent || '').trim(),
      gap: Math.round((buttonRect.left - titleRect.right) * 10) / 10,
      centerDelta: Math.round(Math.abs(((buttonRect.top + buttonRect.bottom) / 2) - ((titleRect.top + titleRect.bottom) / 2)) * 10) / 10,
    };
  }).filter(Boolean);
}
"""
            )
            if not title_edit_alignment:
                raise AssertionError(f"{label}: expected inline title edit groups on June's page.")
            if any(row["gap"] < -1 or row["gap"] > 18 or row["centerDelta"] > 8 for row in title_edit_alignment):
                raise AssertionError(f"{label}: title edit pencils are not inline with their titles: {title_edit_alignment!r}")
            before_current = int(before["strainCurrent"] or "0")
            if mobile:
                if any(display == "none" for display in before["adjustDisplays"]):
                    raise AssertionError(f"{label}: mobile strain +/- controls are not visible: {before!r}")
                if before["clockShellDisplay"] != "none":
                    raise AssertionError(f"{label}: mobile strain clock should be replaced by +/- controls: {before!r}")
                skill_gap_report = june_page.evaluate(
                    """
() => {
  const line = document.querySelector('.tab-panel.active[data-tab-panel="unstructured"] .skill-line');
  const copy = line ? line.querySelector('.skill-copy') : null;
  const metrics = line ? line.querySelector('.skill-metrics') : null;
  if (!line || !copy || !metrics) {
    return null;
  }
  const copyRect = copy.getBoundingClientRect();
  const metricsRect = metrics.getBoundingClientRect();
  return {
    gap: Math.round((metricsRect.left - copyRect.right) * 10) / 10,
    lineWidth: Math.round(line.getBoundingClientRect().width * 10) / 10,
    copyWidth: Math.round(copyRect.width * 10) / 10,
    metricsWidth: Math.round(metricsRect.width * 10) / 10,
  };
}
"""
                )
                if not skill_gap_report or skill_gap_report["gap"] > 12:
                    raise AssertionError(f"{label}: mobile skill row gap is still too wide: {skill_gap_report!r}")
                strain_readout_alignment = june_page.evaluate(
                    """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  const title = shell ? shell.querySelector('.attribute-strain-clock-card .attribute-entry-name') : null;
  const readout = shell ? shell.querySelector('.attribute-strain-clock-card [data-strain-clock-readout]') : null;
  if (!title || !readout) {
    return null;
  }
  const titleRect = title.getBoundingClientRect();
  const readoutRect = readout.getBoundingClientRect();
                return {
    gap: Math.round((readoutRect.left - titleRect.right) * 10) / 10,
    centerDelta: Math.round(Math.abs(((readoutRect.top + readoutRect.bottom) / 2) - ((titleRect.top + titleRect.bottom) / 2)) * 10) / 10,
    topDelta: Math.round((readoutRect.top - titleRect.top) * 10) / 10,
  };
}
"""
                )
                if (
                    not strain_readout_alignment
                    or strain_readout_alignment["gap"] < 0
                    or strain_readout_alignment["centerDelta"] > 8
                    or strain_readout_alignment["topDelta"] < 0
                ):
                    raise AssertionError(f"{label}: mobile strain readout is not inline with the title: {strain_readout_alignment!r}")
            else:
                if any(display != "none" for display in before["adjustDisplays"]):
                    raise AssertionError(f"{label}: desktop strain +/- controls should stay hidden: {before!r}")
                if before["clockShellDisplay"] == "none":
                    raise AssertionError(f"{label}: desktop strain clock should remain visible: {before!r}")

            june_page.click('[data-record-editor-open="portrait"]')
            june_page.wait_for_timeout(300)
            overlay_open = june_page.locator(".record-editor-overlay.open").count()
            if overlay_open != 1:
                raise AssertionError(f"{label}: portrait editor did not open before touching Structured.")
            june_page.locator("[data-record-editor-close]").click()
            june_page.wait_for_timeout(200)

            june_page.click('[data-ability-details-trigger]')
            june_page.wait_for_timeout(250)
            ability_overlay_state = june_page.evaluate(
                """
() => {
  const overlay = document.querySelector('[data-ability-details-overlay]');
  const trigger = document.querySelector('[data-ability-details-trigger]');
  if (!overlay || !trigger) {
    return null;
  }
  const style = getComputedStyle(trigger);
  return {
    open: overlay.classList.contains('open'),
    display: getComputedStyle(overlay).display,
    expanded: trigger.getAttribute('aria-expanded'),
    borderRadius: style.borderRadius,
  };
}
"""
            )
            if (
                not ability_overlay_state
                or not ability_overlay_state["open"]
                or ability_overlay_state["display"] == "none"
                or ability_overlay_state["expanded"] != "true"
                or ability_overlay_state["borderRadius"] != "6px"
            ):
                raise AssertionError(f"{label}: ability details button did not open its popout or lost shared button styling: {ability_overlay_state!r}")
            june_page.locator('[data-ability-details-cancel]').click()
            june_page.wait_for_timeout(200)

            if not mobile:
                june_page.click('[data-record-editor-open="attributes"]')
                june_page.wait_for_timeout(300)
                overlay_open = june_page.locator(".record-editor-overlay.open").count()
                if overlay_open != 1:
                    raise AssertionError(f"{label}: attributes editor did not open from the owner sheet.")
                june_page.locator("[data-record-editor-close]").click()
                june_page.wait_for_timeout(200)

            if mobile:
                june_page.locator('.attribute-strain-clock-readout [data-strain-clock-adjust="1"]').click()
            else:
                june_page.locator('[data-strain-clock-segment="2"]').first.click()
            june_page.wait_for_timeout(300)

            after = june_page.evaluate(
                """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  const clockRoot = shell ? shell.querySelector('[data-strain-clock-root]') : null;
  const readout = shell ? shell.querySelector('[data-strain-clock-readout-value]') : null;
  return {
    strainCurrent: clockRoot ? clockRoot.getAttribute('data-strain-clock-current') : null,
    strainMax: clockRoot ? clockRoot.getAttribute('data-strain-clock-max') : null,
    strainReadout: readout ? readout.textContent : null,
    healthDisabled: shell ? shell.querySelectorAll('[data-health-track] .health-segment.disabled').length : -1,
    debugErrors: window.__altimitDebugErrors || [],
  };
}
"""
            )
            if after["debugErrors"]:
                raise AssertionError(f"{label}: debug errors present after interaction: {after['debugErrors']!r}")
            if mobile:
                expected_current = min(4, before_current + 1)
            else:
                expected_current = 2 if 2 < before_current else 3
            readout_source = str(after["strainReadout"] or before["strainReadout"] or "").strip()
            expected_max = int(readout_source.split("/")[-1].strip() or "4") if "/" in readout_source else 4
            expected_readout = f"{expected_current} / {expected_max}"
            if (
                after["strainCurrent"] != str(expected_current)
                or str(after["strainReadout"] or "").strip() != expected_readout
                or after["healthDisabled"] != expected_current
            ):
                raise AssertionError(f"{label}: strain/HP did not update from unstructured sheet: {after!r}")
            june_page.close()
            june_context.close()

        run_june_checks(label="june-desktop", viewport={"width": 1600, "height": 1200}, mobile=False)
        run_june_checks(label="june-mobile", viewport={"width": 430, "height": 932}, mobile=True)

        saved_state_context = browser.new_context(viewport={"width": 1600, "height": 1200})
        saved_state_page = saved_state_context.new_page()
        saved_state_page.on("pageerror", lambda exc: page_errors.append(f"june-saved-state: {exc}"))
        saved_state_page.on("console", handle_console)
        saved_state_page.goto(f"{base_url}/directory?scope=mine&agent=June%20Valentine&module=unstructured", wait_until="load")
        saved_state_page.wait_for_timeout(1800)
        saved_state_page.evaluate(
            """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  const characterId = shell ? String(shell.getAttribute('data-character-id') || '').trim() : '';
  if (!characterId) {
    throw new Error('Missing June character id for saved-state regression.');
  }
  localStorage.setItem(
    'altimit-character-editor::' + characterId,
    JSON.stringify({
      techniques: [
        { name: 'Braggart', level: 1 },
        { name: 'Creator', level: 0 }
      ]
    })
  );
}
"""
        )
        saved_state_page.reload(wait_until="load")
        saved_state_page.wait_for_timeout(1800)
        saved_state_errors = saved_state_page.evaluate("() => window.__altimitDebugErrors || []")
        if saved_state_errors:
            raise AssertionError(f"June saved-state init still throws: {saved_state_errors!r}")
        saved_state_techniques = saved_state_page.evaluate(
            """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  if (!shell || typeof shell.__getCharacterEditorState !== 'function') {
    return null;
  }
  const state = shell.__getCharacterEditorState() || {};
  return Array.isArray(state.techniques) ? state.techniques : null;
}
"""
        )
        if saved_state_techniques != [{"name": "Braggart", "level": 1}]:
            raise AssertionError(f"Rank 0 techniques were not stripped from saved state: {saved_state_techniques!r}")
        saved_state_page.click('[data-record-editor-open="portrait"]')
        saved_state_page.wait_for_timeout(300)
        if saved_state_page.locator(".record-editor-overlay.open").count() != 1:
            raise AssertionError("June saved-state portrait editor did not open.")
        saved_state_page.close()
        saved_state_context.close()

        fallback_page = browser.new_page(viewport={"width": 1600, "height": 1200})
        fallback_page.on("pageerror", lambda exc: page_errors.append(f"june-fallback: {exc}"))
        fallback_page.on("console", handle_console)
        fallback_page.goto(f"{base_url}/directory?scope=mine&agent=June%20Valentine&module=unstructured", wait_until="load")
        fallback_page.wait_for_timeout(1800)
        fallback_page.evaluate(
            """
() => {
  const shell = document.querySelector('[data-character-editor-shell]');
  if (!shell) {
    throw new Error('Missing June shell for record-editor fallback check.');
  }
  shell.__openCharacterRecordEditor = function () {
    return false;
  };
}
"""
        )
        fallback_page.click('[data-record-editor-open="portrait"]')
        fallback_page.wait_for_url("**editor=portrait**", timeout=5000)
        fallback_page.wait_for_timeout(400)
        if fallback_page.locator(".record-editor-overlay.open").count() != 1:
            raise AssertionError("Record-editor fallback navigation did not reopen the portrait editor.")
        fallback_page.close()

        browser.close()

    if page_errors:
        raise AssertionError(f"Page errors detected: {json.dumps(page_errors, ensure_ascii=False)}")
    if console_errors:
        raise AssertionError(f"Console errors detected: {json.dumps(console_errors, ensure_ascii=False)}")

    print("OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, PlaywrightTimeoutError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
