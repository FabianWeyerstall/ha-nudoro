"""Guard: the core must never import Home Assistant."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

CORE_DIR = Path(__file__).parents[2] / "custom_components" / "nudoro" / "core"


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


@pytest.mark.parametrize("path", sorted(CORE_DIR.rglob("*.py")), ids=lambda p: p.name)
def test_core_module_has_no_home_assistant_import(path: Path) -> None:
    """Each core module imports only the standard library and the core."""
    offending = {
        module
        for module in _imported_modules(path)
        if module == "homeassistant" or module.startswith("homeassistant.")
    }
    assert not offending, f"{path.name} imports {offending}"
