"""jira_get_issues: JQL, klucze, przycinanie opisów i budżet znaków (atrapa Jiry)."""

from __future__ import annotations

import pytest
from conftest import ROOT, load_tools, plugin_module

PLUGIN = ROOT / "plugins" / "jira-testy"


def issue(key: str, description: str = "Opis", **extra) -> dict:
    fields = {
        "summary": f"Zgłoszenie {key}",
        "issuetype": {"name": "Story"},
        "status": {"name": "Open"},
        "priority": {"name": "Major"},
        "creator": {"name": "jan.kowalski", "displayName": "Jan Kowalski"},
        "labels": ["web"],
        "components": [{"name": "Logowanie"}],
        "fixVersions": [{"name": "1.2"}],
        "description": description,
        **extra,
    }
    return {"key": key, "fields": fields}


@pytest.fixture
def get_issues(fake_atlassian):
    return load_tools(PLUGIN)["jira_get_issues"]


def test_keys_become_jql() -> None:
    module = plugin_module(PLUGIN, "jira_read")
    assert module.to_jql("ABC-1, ABC-22 DEF-3") == "key in (ABC-1, ABC-22, DEF-3)"
    assert module.to_jql(" project = ABC ") == "project = ABC"


def test_clean_wiki() -> None:
    module = plugin_module(PLUGIN, "jira_read")
    text = "Zobacz !zrzut.png|thumbnail!\n\n\n\n{color:red}Uwaga{color} [~jan.k]"
    assert module.clean_wiki(text) == "Zobacz\n\nUwaga @jan.k"


def test_issues_compact(get_issues, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    jira.issues = [issue("ABC-1"), issue("ABC-2")]
    out = get_issues.invoke({"jql": "ABC-2"})
    assert out["jql"] == "key in (ABC-2)" and out["returned"] == 1
    item = out["issues"][0]
    assert item == {
        "key": "ABC-2",
        "url": "https://jira.example.com/browse/ABC-2",
        "type": "Story",
        "status": "Open",
        "priority": "Major",
        "owner": "jan.kowalski",
        "owner_name": "Jan Kowalski",
        "summary": "Zgłoszenie ABC-2",
        "labels": ["web"],
        "components": ["Logowanie"],
        "fix_versions": ["1.2"],
        "description": "Opis",
    }


def test_extra_fields_and_limit(get_issues, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    jira.issues = [issue("ABC-1", customfield_1="Kryteria " * 400)]
    out = get_issues.invoke(
        {"jql": "project = ABC", "max_chars": 300, "extra_fields": "customfield_1"}
    )
    item = out["issues"][0]
    assert "[... przycięto" in item["customfield_1"]
    _, path, params = jira.calls[0]
    assert path == "rest/api/2/search" and params["fields"].endswith(",customfield_1")
    assert {"assignee", "creator"} <= set(params["fields"].split(","))


def test_owner_prefers_assignee() -> None:
    module = plugin_module(PLUGIN, "jira_read")
    both = {
        "assignee": {"name": "anna.nowak", "displayName": "Anna Nowak"},
        "creator": {"name": "jan.kowalski", "displayName": "Jan Kowalski"},
    }
    assert module.owner(both) == {"owner": "anna.nowak", "owner_name": "Anna Nowak"}
    assert module.owner({**both, "assignee": None})["owner"] == "jan.kowalski"
    assert module.owner({}) == {}


def test_max_results_capped(get_issues, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    get_issues.invoke({"jql": "project = ABC", "max_results": 500})
    assert jira.calls[0][2]["maxResults"] == 50


def test_total_budget_skips_descriptions(get_issues, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    jira.issues = [issue(f"ABC-{i}", "x" * 1400) for i in range(1, 16)]
    out = get_issues.invoke({"jql": "project = ABC"})
    assert out["returned"] == 15
    assert out["descriptions_skipped"] == ["ABC-11", "ABC-12", "ABC-13", "ABC-14", "ABC-15"]
    assert "description" not in out["issues"][-1]


def test_http_error_goes_to_model(get_issues, fake_atlassian, monkeypatch) -> None:
    jira, _ = fake_atlassian
    from conftest import FakeHTTPError

    def bad(*_a, **_k):
        raise FakeHTTPError(400, {"errorMessages": ["Błąd w JQL"]})

    monkeypatch.setattr(jira, "get", bad)
    out = get_issues.invoke({"jql": "project = "})
    assert out == "Wyszukiwanie w Jirze: HTTP 400: Błąd w JQL"
