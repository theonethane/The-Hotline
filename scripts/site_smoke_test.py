from __future__ import annotations

import sys
import time
from urllib.parse import quote

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


BASE_URL = "http://127.0.0.1:8788"


def wait_for_server(page, url: str, timeout_ms: int = 20000) -> None:
    deadline = time.time() + (timeout_ms / 1000.0)
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            return
        except Exception as exc:  # pragma: no cover - smoke helper
            last_error = exc
            time.sleep(0.5)
    raise RuntimeError(f"Server did not become ready for {url!r}: {last_error}")


def main() -> int:
    temp_name = f"Smoke Test {int(time.time())}"
    temp_codename = "SMOKE-CODE"
    page_errors: list[str] = []
    console_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        def handle_console(msg) -> None:
            if msg.type != "error":
                return
            text = msg.text
            if "hack-cross.com/assets/index-" in text or "Failed to load resource: net::ERR_FAILED" in text:
                return
            console_errors.append(text)

        page.on("console", handle_console)

        wait_for_server(page, f"{BASE_URL}/app")

        page.click('[data-hub-toggle="resources"]')
        if page.locator('[data-hub-panel="resources"]:not([hidden])').count() != 1:
            raise AssertionError("System Resources popout failed to open.")
        page.locator('[data-hub-panel="resources"] [data-hub-panel-close]').click()
        if page.locator('[data-hub-panel="resources"][hidden]').count() != 1:
            raise AssertionError("System Resources popout failed to close.")

        page.click('[data-hub-toggle="admin"]')
        if page.locator('[data-hub-panel="admin"]:not([hidden])').count() != 1:
            raise AssertionError("Admin Dashboard popout failed to open.")
        page.locator('[data-hub-panel="admin"] [data-hub-panel-close]').click()
        if page.locator('[data-hub-panel="admin"][hidden]').count() != 1:
            raise AssertionError("Admin Dashboard popout failed to close.")

        wait_for_server(page, f"{BASE_URL}/directory?scope=mine&onboard=1")
        page.fill('input[name="legal_name"]', temp_name)
        page.fill('input[name="codename"]', temp_codename)
        page.click('button[name="intent"][value="save"]')
        page.wait_for_load_state("networkidle")

        saved_name = page.locator('input[name="legal_name"]').input_value()
        saved_codename = page.locator('input[name="codename"]').input_value()
        if saved_name != temp_name:
            raise AssertionError(f"Legal name did not persist after save: {saved_name!r}")
        if saved_codename != temp_codename:
            raise AssertionError(f"Codename did not persist after save: {saved_codename!r}")

        page.reload(wait_until="networkidle")
        reloaded_name = page.locator('input[name="legal_name"]').input_value()
        reloaded_codename = page.locator('input[name="codename"]').input_value()
        if reloaded_name != temp_name:
            raise AssertionError(f"Legal name did not persist after reload: {reloaded_name!r}")
        if reloaded_codename != temp_codename:
            raise AssertionError(f"Codename did not persist after reload: {reloaded_codename!r}")

        if page.locator('[data-onboard-build-nav="details"]').count() != 1:
            raise AssertionError("Onboarding step navigation did not render.")
        page.click('[data-onboard-build-nav="ranks"]')
        page.wait_for_timeout(150)
        active_ranks = page.locator('[data-onboard-build-page="ranks"].is-active').count()
        if active_ranks != 1:
            raise AssertionError("Onboarding wizard failed to activate the ranks page.")

        wait_for_server(page, f"{BASE_URL}/directory?scope=global&agent=June%20Valentine&module=structured")

        health_field = page.locator('[data-structured-current-edit="health"]')
        health_field.click()
        health_field.press("Control+A")
        health_field.fill("3")
        health_field.press("Tab")
        page.wait_for_timeout(250)
        if health_field.input_value().strip() != "3":
            raise AssertionError("Structured health field did not keep the edited value before reload.")
        page.reload(wait_until="networkidle")
        if page.locator('[data-structured-current-edit="health"]').input_value().strip() != "3":
            raise AssertionError("Structured health field did not persist after reload.")

        clock_cards = page.locator('[data-clock-card]')
        if clock_cards.count() >= 1:
            first_clock = clock_cards.first
            clock_key = first_clock.get_attribute('data-clock-card') or ''
            clock_segments = page.locator(f'[data-clock-card-root="{clock_key}"] [data-clock-card-segment]')
            if clock_key and clock_segments.count() >= 1:
                clock_readout = page.locator(f'[data-clock-card="{clock_key}"] .structured-clock-readout .metric-value')
                before_clock = clock_readout.inner_text().strip()
                target_index = min(3, clock_segments.count() - 1)
                page.locator(f'[data-clock-card-root="{clock_key}"] [data-clock-card-segment="{target_index}"]').click(force=True)
                page.wait_for_timeout(250)
                after_clock = clock_readout.inner_text().strip()
                if after_clock == before_clock:
                    raise AssertionError(f"Clock click did not change the {clock_key!r} readout: {before_clock!r}")
                page.reload(wait_until="networkidle")
                reloaded_clock = page.locator(f'[data-clock-card="{clock_key}"] .structured-clock-readout .metric-value').inner_text().strip()
                if reloaded_clock != after_clock:
                    raise AssertionError(f"Clock readout did not persist after reload: {after_clock!r} -> {reloaded_clock!r}")

        browser.close()

    if page_errors:
        raise AssertionError(f"Page errors detected: {page_errors}")
    if console_errors:
        raise AssertionError(f"Console errors detected: {console_errors}")

    print("OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, PlaywrightTimeoutError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
