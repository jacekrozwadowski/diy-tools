"""Plugin jira-testy: konfiguracja, przycinanie, schematy narzędzi (bez sieci)."""

from __future__ import annotations

import pytest
from conftest import ROOT, load_tools, plugin_module

from diy_agent_toolkit.core.registry import is_risky

PLUGIN = ROOT / "plugins" / "jira-testy"


@pytest.fixture
def tools() -> dict:
    return load_tools(PLUGIN)


def test_tool_set(tools: dict) -> None:
    assert set(tools) == {"jira_get_issues", "confluence_get_pages", "jira_create_test_plan"}


def test_only_write_is_risky(tools: dict) -> None:
    assert is_risky(tools["jira_create_test_plan"])
    assert not is_risky(tools["jira_get_issues"])
    assert not is_risky(tools["confluence_get_pages"])


def test_write_defaults_to_dry_run(tools: dict) -> None:
    props = tools["jira_create_test_plan"].args_schema.model_json_schema()["properties"]
    assert props["dry_run"]["default"] is True
    assert set(props["test_type"]["enum"]) == {
        "unit",
        "regresja",
        "systemowe",
        "wydajnosciowe",
        "integracyjne",
    }


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    monkeypatch.setenv("JIRA_URL", "https://jira.example.com/")
    monkeypatch.setenv("JIRA_PAT", "token")
    assert client_mod.settings("jira") == ("https://jira.example.com", "token")


def test_missing_config(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    monkeypatch.delenv("CONFLUENCE_URL", raising=False)
    monkeypatch.delenv("CONFLUENCE_PAT", raising=False)
    with pytest.raises(client_mod.MissingConfig, match="CONFLUENCE_URL, CONFLUENCE_PAT"):
        client_mod.settings("confluence")


def test_truncate() -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    assert client_mod.truncate("abc", 10) == "abc"
    result = client_mod.truncate("a" * 30, 10)
    assert result.startswith("a" * 10) and "przycięto 20 znaków" in result


def test_fake_replaces_real_client(fake_atlassian) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    jira, confluence = fake_atlassian
    assert client_mod.client("jira") is jira
    assert client_mod.client("confluence") is confluence
    assert jira.create_issue({"project": {"key": "ABC"}})["key"] == "ABC-1"


def test_skeleton_raises_not_implemented(tools: dict) -> None:
    with pytest.raises(NotImplementedError, match="szkieletem"):
        tools["jira_get_issues"].invoke({"jql": "project = ABC"})
