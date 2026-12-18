"""scripts/pack_plugin.py: tag, zgodność wersji, zawartość zipa i opis wydania."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest
from conftest import ROOT

SPEC = importlib.util.spec_from_file_location("pack_plugin", ROOT / "scripts" / "pack_plugin.py")
assert SPEC is not None and SPEC.loader is not None
pack_plugin = importlib.util.module_from_spec(SPEC)
sys.modules["pack_plugin"] = pack_plugin
SPEC.loader.exec_module(pack_plugin)


def _version(plugin: str) -> str:
    path = ROOT / "plugins" / plugin / ".claude-plugin" / "plugin.json"
    return json.loads(path.read_text(encoding="utf-8"))["version"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Kopia repo (marketplace + plugin) do zmian w testach."""
    shutil.copytree(ROOT / ".claude-plugin", tmp_path / ".claude-plugin")
    shutil.copytree(
        ROOT / "plugins", tmp_path / "plugins", ignore=shutil.ignore_patterns("__pycache__")
    )
    return tmp_path


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("jira-testy-v0.1.0", ("jira-testy", "0.1.0")),
        ("abc-v1.2.3-rc.1", ("abc", "1.2.3-rc.1")),
    ],
)
def test_parse_tag(tag: str, expected: tuple[str, str]) -> None:
    assert pack_plugin.parse_tag(tag) == expected


@pytest.mark.parametrize("tag", ["v0.1.0", "jira-testy-0.1.0", "jira-testy-v1", "Jira-v1.0.0"])
def test_bad_tag(tag: str) -> None:
    with pytest.raises(pack_plugin.ReleaseError, match="nie ma postaci"):
        pack_plugin.parse_tag(tag)


def test_current_version_packs(repo: Path, tmp_path: Path) -> None:
    version = _version("jira-testy")
    release = pack_plugin.find_release(f"jira-testy-v{version}", repo)
    (release.plugin_dir / "tools" / "__pycache__").mkdir(exist_ok=True)
    (release.plugin_dir / "tools" / "__pycache__" / "x.pyc").write_bytes(b"x")
    target = pack_plugin.pack(release, tmp_path / "dist")
    assert target.name == f"jira-testy-{version}.zip"
    names = zipfile.ZipFile(target).namelist()
    assert "jira-testy/.claude-plugin/plugin.json" in names
    assert "jira-testy/tools/_client.py" in names
    assert "jira-testy/skills/test-plan-jira/SKILL.md" in names
    assert not [n for n in names if "__pycache__" in n]
    # Ten sam plugin daje ten sam zip.
    first = target.read_bytes()
    assert pack_plugin.pack(release, tmp_path / "dist").read_bytes() == first


def test_version_mismatch(repo: Path) -> None:
    with pytest.raises(pack_plugin.ReleaseError, match="plugin.json"):
        pack_plugin.find_release("jira-testy-v9.9.9", repo)


def test_marketplace_version_mismatch(repo: Path) -> None:
    path = repo / ".claude-plugin" / "marketplace.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["plugins"][0]["version"] = "0.0.1"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(pack_plugin.ReleaseError, match="marketplace.json"):
        pack_plugin.find_release(f"jira-testy-v{_version('jira-testy')}", repo)


def test_unknown_plugin(repo: Path) -> None:
    with pytest.raises(pack_plugin.ReleaseError, match="Brak pluginu 'nieznany'"):
        pack_plugin.find_release("nieznany-v0.1.0", repo)


def test_release_notes_from_changelog(repo: Path) -> None:
    version = _version("jira-testy")
    release = pack_plugin.find_release(f"jira-testy-v{version}", repo)
    notes = pack_plugin.release_notes(release)
    assert "jira_get_issues" in notes and "## [" not in notes
    (release.plugin_dir / "CHANGELOG.md").unlink()
    assert pack_plugin.release_notes(release) == f"Plugin jira-testy {version}."


def test_changelog_has_current_version() -> None:
    text = (ROOT / "plugins" / "jira-testy" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{_version('jira-testy')}]" in text
