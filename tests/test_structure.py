"""Struktura repo: marketplace, manifesty pluginów, skille, zależności i narzędzia."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from conftest import MARKETPLACE, ROOT, load_tools, marketplace, plugin_dirs, tool_files
from packaging.requirements import Requirement

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
PLUGINS = plugin_dirs()
IDS = [p.name for p in PLUGINS]


def _manifest(plugin: Path) -> dict:
    return json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))


def test_marketplace() -> None:
    data = marketplace()
    assert KEBAB.match(data["name"])
    assert data["owner"]["name"]
    names = [e["name"] for e in data["plugins"]]
    assert len(names) == len(set(names)), "powtórzona nazwa pluginu"
    for entry in data["plugins"]:
        assert entry["source"].startswith("./") and ".." not in entry["source"]
        assert entry.get("description")


def test_every_plugin_dir_in_marketplace() -> None:
    on_disk = {p.resolve() for p in (ROOT / "plugins").iterdir() if p.is_dir()}
    assert on_disk == set(PLUGINS), f"sprawdź {MARKETPLACE.relative_to(ROOT)}"


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_plugin_manifest(plugin: Path) -> None:
    data = _manifest(plugin)
    entry = next(e for e in marketplace()["plugins"] if (ROOT / e["source"]).resolve() == plugin)
    assert data["name"] == entry["name"] == plugin.name
    assert KEBAB.match(data["name"])
    if "version" in entry:
        assert entry["version"] == data.get("version")
    allowed = {
        "name",
        "version",
        "description",
        "author",
        "license",
        "keywords",
        "homepage",
        "repository",
        "skills",
        "agents",
        "mcpServers",
    }
    assert set(data) <= allowed, f"pola spoza standardu: {set(data) - allowed}"


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_skills(plugin: Path) -> None:
    from diy_agent_toolkit.core.skills import check_frontmatter

    for skill_md in sorted(plugin.glob("skills/*/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8")
        assert text.startswith("---"), f"{skill_md}: brak nagłówka YAML"
        front = yaml.safe_load(text.split("---", 2)[1])
        check = check_frontmatter(front, skill_md.parent.name)
        assert not check.errors, f"{skill_md}: {check.errors}"
        assert not check.warnings, f"{skill_md}: {check.warnings}"


def _requirements(plugin: Path) -> list[Requirement]:
    path = plugin / "requirements.txt"
    if not path.is_file():
        return []
    lines = (ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines())
    return [Requirement(ln) for ln in lines if ln]


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_requirements_in_pyproject(plugin: Path) -> None:
    import tomllib

    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "dependencies"
    ]
    declared = {Requirement(d).name.lower(): str(Requirement(d).specifier) for d in deps}
    for req in _requirements(plugin):
        assert req.name.lower() in declared, f"{req.name} brakuje w pyproject.toml"
        assert declared[req.name.lower()] == str(req.specifier), f"{req.name}: inne wersje"


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_tools_load_in_diy(plugin: Path) -> None:
    files = tool_files(plugin)
    tools = load_tools(plugin)
    if files:
        assert tools, f"{plugin.name}: pliki w tools/ bez żadnego narzędzia"
    for name, tool in tools.items():
        assert re.match(r"^[a-z][a-z0-9_]*$", name), name
        assert tool.description.strip(), f"{name}: brak opisu"


def test_tool_names_unique_in_repo() -> None:
    seen: dict[str, str] = {}
    for plugin in PLUGINS:
        for name in load_tools(plugin):
            assert name not in seen, f"narzędzie {name} jest w {seen.get(name)} i {plugin.name}"
            seen[name] = plugin.name


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_shared_code_imported_relatively(plugin: Path) -> None:
    local = {p.stem for p in (plugin / "tools").glob("*.py")}
    pattern = re.compile(r"^\s*(?:from|import)\s+(\w+)", re.MULTILINE)
    for path in sorted((plugin / "tools").glob("*.py")):
        for name in pattern.findall(path.read_text(encoding="utf-8")):
            assert name not in local, f"{path.name}: importuj {name} względnie (from .{name} ...)"


@pytest.mark.parametrize("plugin", PLUGINS, ids=IDS)
def test_tools_load_like_diy(plugin: Path) -> None:
    from diy_agent_toolkit.core.registry import load_module_tools, plugin_package

    package = plugin_package(plugin.name, plugin / "tools")
    names = {
        tool.name
        for path in tool_files(plugin)
        for tool in load_module_tools(path, f"plugin:{plugin.name}", package)
    }
    assert names == set(load_tools(plugin))
