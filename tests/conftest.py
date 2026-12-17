"""Wspólne fixtury: ścieżki pluginów, ładowanie narzędzi tak jak DIY, atrapa Jiry/Confluence."""

from __future__ import annotations

import importlib
import importlib.util
import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"


def marketplace() -> dict[str, Any]:
    return json.loads(MARKETPLACE.read_text(encoding="utf-8"))


def plugin_dirs() -> list[Path]:
    return [(ROOT / entry["source"]).resolve() for entry in marketplace()["plugins"]]


def tool_files(plugin: Path) -> list[Path]:
    """Pliki narzędzi według tych samych reguł co DIY (bez ``_*``, ``test_*``, conftest)."""
    from diy_agent_toolkit.core.registry import _tool_files

    tools = plugin / "tools"
    return _tool_files(tools) if tools.is_dir() else []


def package_name(plugin: Path) -> str:
    return "diy_tools_test_plugins." + plugin.name.replace("-", "_")


def load_package(plugin: Path) -> str:
    """Rejestruje ``tools/`` pluginu jako osobny pakiet (jak DIY 1.3) i zwraca jego nazwę.

    DIY 1.3 ładuje każdy plugin jako pakiet, więc wspólny kod importuje się względnie
    (``from ._client import x``). Wydanie 1.2 z pyproject tego jeszcze nie umie, dlatego
    pakiet tworzymy tutaj, a moduły zbieramy tą samą regułą co DIY.
    """
    if "diy_tools_test_plugins" not in sys.modules:
        root = types.ModuleType("diy_tools_test_plugins")
        root.__path__ = []
        sys.modules["diy_tools_test_plugins"] = root
    name = package_name(plugin)
    if name not in sys.modules:
        tools = plugin / "tools"
        spec = importlib.util.spec_from_file_location(
            name, tools / "__init__.py", submodule_search_locations=[str(tools)]
        )
        assert spec is not None
        package = importlib.util.module_from_spec(spec)
        sys.modules[name] = package
    return name


def load_tools(plugin: Path) -> dict[str, Any]:
    """Narzędzia pluginu: obiekty ``BaseTool`` z modułów ``tools/*.py`` (reguły DIY)."""
    from langchain_core.tools import BaseTool

    package = load_package(plugin)
    found: dict[str, Any] = {}
    for path in tool_files(plugin):
        module = importlib.import_module(f"{package}.{path.stem}")
        for attr, value in vars(module).items():
            if not attr.startswith("_") and isinstance(value, BaseTool):
                found[value.name] = value
    return found


def plugin_module(plugin: Path, module: str) -> types.ModuleType:
    """Moduł pluginu, np. wspólny ``_client``."""
    return importlib.import_module(f"{load_package(plugin)}.{module}")


class FakeJira:
    """Atrapa ``atlassian.Jira`` w pamięci: zapisuje utworzone zgłoszenia."""

    def __init__(self, issues: list[dict[str, Any]] | None = None) -> None:
        self.issues = list(issues or [])
        self.created: list[dict[str, Any]] = []

    def jql(self, jql: str, limit: int = 50, **_: Any) -> dict[str, Any]:
        return {"total": len(self.issues), "issues": self.issues[:limit]}

    def create_issue(self, fields: dict[str, Any], **_: Any) -> dict[str, Any]:
        key = f"{fields['project']['key']}-{len(self.created) + 1}"
        self.created.append({"key": key, "fields": fields})
        return {"key": key}


class FakeConfluence:
    """Atrapa ``atlassian.Confluence``: strony po (space, title) i po id."""

    def __init__(self, pages: list[dict[str, Any]] | None = None) -> None:
        self.pages = list(pages or [])

    def get_page_by_title(self, space: str, title: str, **_: Any) -> dict[str, Any] | None:
        return next(
            (p for p in self.pages if p.get("space") == space and p.get("title") == title), None
        )

    def get_page_by_id(self, page_id: str, **_: Any) -> dict[str, Any] | None:
        return next((p for p in self.pages if p.get("id") == page_id), None)


@pytest.fixture
def fake_atlassian(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeJira, FakeConfluence]:
    """Podmienia klientów pluginu jira-testy na atrapy (bez sieci i bez tokenów)."""
    client_mod = plugin_module(ROOT / "plugins" / "jira-testy", "_client")

    jira, confluence = FakeJira(), FakeConfluence()
    monkeypatch.setitem(client_mod.FACTORIES, "jira", lambda: jira)
    monkeypatch.setitem(client_mod.FACTORIES, "confluence", lambda: confluence)
    return jira, confluence
