"""Wspólne fixtury: ścieżki pluginów, ładowanie narzędzi tak jak DIY, atrapa Jiry/Confluence."""

from __future__ import annotations

import importlib
import importlib.util
import json
import re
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
    (``from ._client import x``). Testy trzymają własny, stały pakiet (DIY tworzy świeży przy
    każdym wczytaniu rejestru), żeby atrapy podmienione w ``_client`` widziały też narzędzia.
    Zgodność z prawdziwym ładowaniem DIY sprawdza ``test_tools_load_like_diy``.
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


class FakeResponse:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body


class FakeHTTPError(Exception):
    """Jak ``requests.HTTPError``: ma ``response`` ze statusem i treścią JSON."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        super().__init__(f"{status} Client Error")
        self.response = FakeResponse(status, body)


class FakeJira:
    """Atrapa klienta Jiry (``get``/``post`` REST API v2) w pamięci."""

    def __init__(self, issues: list[dict[str, Any]] | None = None) -> None:
        self.issues = list(issues or [])
        self.created: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str, Any]] = []
        self.reject: set[str] = set()

    def get(self, path: str, params: dict[str, Any] | None = None, **_: Any) -> Any:
        self.calls.append(("GET", path, params))
        if path != "rest/api/2/search":
            raise FakeHTTPError(404, {"errorMessages": [f"brak {path}"]})
        params = params or {}
        jql = params.get("jql", "")
        found = self.issues
        if match := re.match(r"key in \((.+)\)", jql):
            keys = {k.strip() for k in match.group(1).split(",")}
            found = [i for i in found if i["key"] in keys]
        limit = int(params.get("maxResults", 50))
        wanted = set(str(params.get("fields", "*all")).split(","))
        if "*all" not in wanted:
            # Jak prawdziwa Jira: tylko pola, o które poproszono.
            found = [
                {**i, "fields": {k: v for k, v in i["fields"].items() if k in wanted}}
                for i in found
            ]
        return {"total": len(found), "issues": found[:limit]}

    def post(self, path: str, data: dict[str, Any] | None = None, **_: Any) -> Any:
        self.calls.append(("POST", path, data))
        fields = (data or {})["fields"]
        if fields["summary"] in self.reject:
            raise FakeHTTPError(400, {"errors": {"summary": "odrzucone przez atrapę"}})
        key = f"{fields['project']['key']}-{len(self.created) + 1}"
        self.created.append({"key": key, "fields": fields})
        return {"id": str(len(self.created)), "key": key}


class FakeConfluence:
    """Atrapa klienta Confluence (``get`` REST API) w pamięci."""

    def __init__(self, pages: list[dict[str, Any]] | None = None) -> None:
        self.pages = list(pages or [])
        self.calls: list[tuple[str, Any]] = []

    def add(self, page_id: str, space: str, title: str, html: str) -> dict[str, Any]:
        page = {
            "id": page_id,
            "title": title,
            "space": {"key": space},
            "body": {"storage": {"value": html}},
            "_links": {"webui": f"/pages/viewpage.action?pageId={page_id}"},
        }
        self.pages.append(page)
        return page

    def get(self, path: str, params: dict[str, Any] | None = None, **_: Any) -> Any:
        self.calls.append((path, params))
        params = params or {}
        if match := re.fullmatch(r"rest/api/content/(\d+)", path):
            for page in self.pages:
                if page["id"] == match.group(1):
                    return page
            raise FakeHTTPError(404, {"message": "No content found with id"})
        if path == "rest/api/content":
            found = [
                p
                for p in self.pages
                if p["space"]["key"] == params.get("spaceKey") and p["title"] == params.get("title")
            ]
            return {"results": found}
        if path == "rest/api/content/search":
            title = re.search(r'title = "(.+)"', params["cql"]).group(1).replace('\\"', '"')
            return {"results": [p for p in self.pages if p["title"] == title]}
        raise FakeHTTPError(404, {"message": f"brak {path}"})


@pytest.fixture
def fake_atlassian(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeJira, FakeConfluence]:
    """Podmienia klientów pluginu jira-testy na atrapy (bez sieci i bez tokenów)."""
    monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
    monkeypatch.setenv("CONFLUENCE_URL", "https://wiki.example.com")
    client_mod = plugin_module(ROOT / "plugins" / "jira-testy", "_client")

    jira, confluence = FakeJira(), FakeConfluence()
    monkeypatch.setitem(client_mod.FACTORIES, "jira", lambda: jira)
    monkeypatch.setitem(client_mod.FACTORIES, "confluence", lambda: confluence)
    return jira, confluence
