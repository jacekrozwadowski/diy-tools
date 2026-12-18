"""jira_create_test_plan: walidacja, pola Jiry, dry-run i zapis (atrapa Jiry)."""

from __future__ import annotations

import pytest
from conftest import ROOT, load_tools

from diy_agent_toolkit.core.registry import is_risky

PLUGIN = ROOT / "plugins" / "jira-testy"

CASES = [
    {
        "summary": "Logowanie poprawnym hasłem",
        "description": "Użytkownik istnieje",
        "type": "Pozytywny",
        "steps": [
            {"action": "Otwórz stronę logowania", "input": "", "expected": "Formularz"},
            {"action": "Zaloguj się", "input": "jan / Haslo123", "expected": "Pulpit"},
        ],
    },
    {
        "summary": "Hasło za krótkie",
        "type": "negative",
        "steps": [{"action": "Zaloguj się", "test_input": "abc", "expected_result": "Błąd"}],
    },
]
ARGS = {
    "project": "abc",
    "summary": "Plan testów logowania",
    "description": "Zakres: ABC-1",
    "test_type": "Regresja",
    "cases": CASES,
}


@pytest.fixture
def create(fake_atlassian):
    return load_tools(PLUGIN)["jira_create_test_plan"]


def test_risky_and_dry_run_default(create) -> None:
    assert is_risky(create)
    props = create.args_schema.model_json_schema()["properties"]
    assert props["dry_run"]["default"] is True


def test_dry_run_writes_nothing(create, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    out = create.invoke(ARGS)
    assert jira.calls == []
    assert out["dry_run"] is True
    assert out["test_plan"] == {
        "project": {"key": "ABC"},
        "summary": "Plan testów logowania",
        "labels": ["Regresja"],
    }
    assert out["test_cases"] == [
        {"summary": "Logowanie poprawnym hasłem", "type": "Pozytywny", "steps": 2},
        {"summary": "Hasło za krótkie", "type": "Negatywny", "steps": 1},
    ]
    assert out["sample_case_fields"]["parent"] == {"key": "<klucz Test Planu>"}


def test_create_plan_and_cases(create, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    out = create.invoke({**ARGS, "dry_run": False})
    assert out == {
        "dry_run": False,
        "test_plan": {"key": "ABC-1", "url": "https://jira.example.com/browse/ABC-1"},
        "test_cases": [
            {"key": "ABC-2", "summary": "Logowanie poprawnym hasłem"},
            {"key": "ABC-3", "summary": "Hasło za krótkie"},
        ],
    }
    plan, first, second = (c["fields"] for c in jira.created)
    assert plan == {
        "project": {"key": "ABC"},
        "summary": "Plan testów logowania",
        "description": "Zakres: ABC-1",
        "issuetype": {"name": "Test Plan"},
        "labels": ["Regresja"],
        "priority": {"name": "Low"},
    }
    assert first["issuetype"] == {"name": "Test Case"}
    assert first["parent"] == {"key": "ABC-1"}
    assert first["labels"] == ["Regresja"]
    assert first["priority"] == {"name": "Low"}
    assert first["customfield_10411"] == "Pozytywny"
    assert first["customfield_10208"] == {
        "stepsVersion": 1,
        "stepsRows": [
            {"cells": ["Otwórz stronę logowania", "", "Formularz"]},
            {"cells": ["Zaloguj się", "jan / Haslo123", "Pulpit"]},
        ],
        "stepsColumns": [
            {"name": "Action", "size": 150},
            {"name": "Input", "size": 150},
            {"name": "Expected result", "size": 150},
        ],
    }
    assert second["customfield_10411"] == "Negatywny"
    assert second["customfield_10208"]["stepsRows"] == [{"cells": ["Zaloguj się", "abc", "Błąd"]}]


def test_config_from_env(create, fake_atlassian, monkeypatch) -> None:
    jira, _ = fake_atlassian
    monkeypatch.setenv("JIRA_TEST_CASE_TYPE_FIELD", "customfield_1")
    monkeypatch.setenv("JIRA_TEST_STEPS_FIELD", "customfield_2")
    monkeypatch.setenv("JIRA_TEST_CASE_TYPE_AS_OPTION", "true")
    monkeypatch.setenv("JIRA_TEST_PRIORITY", "Medium")
    create.invoke({**ARGS, "dry_run": False})
    case = jira.created[1]["fields"]
    assert case["customfield_1"] == {"value": "Pozytywny"}
    assert "customfield_2" in case and case["priority"] == {"name": "Medium"}


def test_assignee_and_extra_labels(create, fake_atlassian, monkeypatch) -> None:
    jira, _ = fake_atlassian
    monkeypatch.setenv("JIRA_TEST_ASSIGNEE", "domyslny")
    monkeypatch.setenv("JIRA_TEST_LABELS", "TestAutomation, Sprint7")
    preview = create.invoke(ARGS)
    assert preview["test_plan"]["assignee"] == {"name": "domyslny"}
    create.invoke({**ARGS, "assignee": "jan.kowalski", "dry_run": False})
    plan = jira.created[0]["fields"]
    assert plan["assignee"] == {"name": "jan.kowalski"}
    assert plan["labels"] == ["Regresja", "TestAutomation", "Sprint7"]
    assert jira.created[1]["fields"]["assignee"] == {"name": "jan.kowalski"}
    assert jira.created[1]["fields"]["labels"] == ["Regresja", "TestAutomation", "Sprint7"]


def test_no_assignee_by_default(create, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    create.invoke({**ARGS, "dry_run": False})
    assert "assignee" not in jira.created[0]["fields"]


def test_case_error_does_not_stop_others(create, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    jira.reject = {"Logowanie poprawnym hasłem"}
    out = create.invoke({**ARGS, "dry_run": False})
    assert [c["key"] for c in out["test_cases"]] == ["ABC-2"]
    assert out["errors"] == [
        "Logowanie poprawnym hasłem: HTTP 400: summary: odrzucone przez atrapę"
    ]


def test_plan_error_goes_to_model(create, fake_atlassian) -> None:
    jira, _ = fake_atlassian
    jira.reject = {"Plan testów logowania"}
    out = create.invoke({**ARGS, "dry_run": False})
    assert out.startswith("Tworzenie Test Planu: HTTP 400")
    assert len(jira.created) == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"project": "a b"}, "Niepoprawny klucz projektu"),
        ({"test_type": "smoke"}, "Nieznany rodzaj testów"),
        ({"cases": []}, "co najmniej jeden"),
    ],
)
def test_invalid_arguments(create, change: dict, message: str) -> None:
    assert message in create.invoke({**ARGS, **change})


def test_invalid_cases_reported_together(create) -> None:
    from langchain_core.tools import ToolException

    module = __import__(create.func.__module__, fromlist=["validate_cases"])
    bad = [
        {"summary": "A", "type": "dziwny", "steps": [{"action": "x", "expected": "y"}]},
        {"summary": "B", "steps": []},
    ]
    with pytest.raises(ToolException) as exc:
        module.validate_cases(bad)
    assert "przypadek 1: type" in str(exc.value) and "przypadek 2: steps" in str(exc.value)


def test_schema_shows_case_fields(create) -> None:
    schema = create.args_schema.model_json_schema()
    case = schema["$defs"]["CaseInput"]["properties"]
    assert set(case) == {"summary", "description", "type", "steps"}
    assert case["type"]["enum"] == ["Pozytywny", "Negatywny", "Graniczny"]
