"""Static checks of the panel script.

The panel has no browser tests, so these catch the mistakes that break it
silently: a method that is called but no longer exists, a button whose
action nobody handles, or a text missing in one language.
"""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess

import pytest

PANEL = (
    Path(__file__).parent.parent
    / "custom_components"
    / "nudoro"
    / "frontend"
    / "nudoro-panel.js"
)
SOURCE = PANEL.read_text(encoding="utf-8")


def _strings(language: str) -> set[str]:
    """Return the keys of one language in the STRINGS table."""
    table = SOURCE[SOURCE.index("const STRINGS = {") :]
    table = table[: table.index("\n};")]
    start = table.index(f"\n  {language}: {{")
    end = table.index("\n  },", start)
    return set(re.findall(r"^\s{4}([A-Za-z_][A-Za-z0-9_]*):", table[start:end], re.M))


def test_every_called_method_exists() -> None:
    called = set(re.findall(r"this\.(_[A-Za-z]+)\(", SOURCE))
    defined = set(re.findall(r"^  (?:async )?(_[A-Za-z]+)\(", SOURCE, re.M))
    assert called - defined == set()


def test_every_button_action_is_handled() -> None:
    actions = set(re.findall(r'data-action="([a-z-]+)"', SOURCE))
    handled = set(re.findall(r'action === "([a-z-]+)"', SOURCE))
    assert actions - handled == set()


def test_texts_exist_in_both_languages() -> None:
    english, german = _strings("en"), _strings("de")
    used = set(re.findall(r'this\._[et]\("([A-Za-z_][A-Za-z0-9_]*)"', SOURCE))
    assert used - english == set()
    assert used - german == set()
    assert english ^ german == set()


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_script_parses() -> None:
    subprocess.run(["node", "--check", str(PANEL)], check=True)


def _reasons(language: str) -> set[str]:
    """Return the reason texts the panel has for one language."""
    table = SOURCE[SOURCE.index("const REASONS = {") :]
    table = table[: table.index("\n};")]
    start = table.index(f"\n  {language}: {{")
    end = table.index("\n  },", start)
    return set(re.findall(r"^\s{4}([a-z_]+): \(d\)", table[start:end], re.M))


def _backend_reasons(language: str) -> set[str]:
    """Return the reason texts the integration has for one language."""
    texts = (PANEL.parents[1] / "core" / "texts.py").read_text(encoding="utf-8")
    table = texts[texts.index("_TEMPLATES: Final") : texts.index("_UI: Final")]
    start = table.index(f'\n    "{language}": {{')
    end = table.index("\n    },", start)
    return set(re.findall(r'^\s{8}"([a-z_]+)": lambda', table[start:end], re.M))


def test_panel_knows_every_reason() -> None:
    """Every text the integration writes is also written by the panel."""
    for language in ("en", "de"):
        backend = _backend_reasons(language)
        assert backend, language
        assert backend - _reasons(language) == set(), language
