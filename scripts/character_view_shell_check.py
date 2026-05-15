from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ALTIMIT_SITE_PATH = ROOT / "cogs" / "altimit_site.py"


def _fail(message: str) -> int:
    print(f"[character-view-shell-check] {message}", file=sys.stderr)
    return 1


def _load_source() -> str:
    return ALTIMIT_SITE_PATH.read_text(encoding="utf-8")


def _extract_build_version(source_text: str) -> str:
    match = re.search(r'ALTIMIT_SHELL_BUILD_VERSION\s*=\s*"([^"]+)"', source_text)
    if not match:
        raise RuntimeError("Unable to locate ALTIMIT_SHELL_BUILD_VERSION in altimit_site.py")
    return str(match.group(1) or "").strip()


def _check_source_fragments(source_text: str) -> list[str]:
    required_fragments = [
        "window.__altimitOpenRecordEditorFromButton",
        "__applyAbilityFields",
        "__syncAbilityKeywordLayouts",
        'data-tab-button="advancements"',
        'data-tab-button="journal"',
        "normalizedMode === 'portrait'",
        "normalizedMode === 'attributes'",
        "data-strain-clock-root",
        "data-character-editor-shell",
    ]
    return [fragment for fragment in required_fragments if fragment not in source_text]


def _fetch(url: str, *, timeout: float = 8.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def _check_served_shell(build_version: str) -> tuple[bool, str]:
    shell_url = f"http://127.0.0.1:8788/assets/altimit-shell.js?v={build_version}"
    try:
        shell_text = _fetch(shell_url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return False, f"Unable to fetch served shell asset {shell_url!r}: {error}"

    required_js_fragments = [
        "window.__altimitOpenRecordEditorFromButton",
        "__applyAbilityFields",
        "__syncAbilityKeywordLayouts",
        "data-tab-button",
        "data-strain-clock-root",
    ]
    missing_js = [fragment for fragment in required_js_fragments if fragment not in shell_text]
    if missing_js:
        return False, f"Served shell asset is missing required character-view bindings: {missing_js!r}"

    with tempfile.TemporaryDirectory(prefix="altimit-character-shell-") as temp_dir:
        shell_path = Path(temp_dir) / f"altimit-shell-{build_version}.js"
        shell_path.write_text(shell_text, encoding="utf-8")
        result = subprocess.run(
            ["node", "--check", str(shell_path)],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=20,
        )
    if result.returncode != 0:
        stderr = (result.stderr or result.stdout or "").strip()
        return False, f"Served shell JS failed syntax check.\n{stderr}"

    return True, f"served_js_bytes={len(shell_text)}"


def main() -> int:
    source_text = _load_source()
    build_version = _extract_build_version(source_text)

    missing_source = _check_source_fragments(source_text)
    if missing_source:
        return _fail(f"Source file is missing required character-view hooks: {missing_source!r}")

    served_ok, served_message = _check_served_shell(build_version)
    if not served_ok:
        return _fail(served_message)

    print(
        "[character-view-shell-check] OK "
        f"(build={build_version}, source_bytes={len(source_text)}, {served_message})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
