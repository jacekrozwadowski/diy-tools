"""Przepływ jira-test-plan: poprawność pliku i przebieg z atrapą Jiry i agenta."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import ROOT, load_tools

PLUGIN = ROOT / "plugins" / "jira-testy"
FLOW = PLUGIN / "flows" / "jira-test-plan.yaml"
AGENT_ANSWER = {
    "summary": "[regresja] Logowanie – ABC-1",
    "description": "Zakres: ABC-1",
    "cases": [
        {
            "summary": "Logowanie: poprawne hasło – pulpit",
            "type": "Pozytywny",
            "steps": [{"action": "Zaloguj się", "input": "jan / Haslo123!", "expected": "Pulpit"}],
        }
    ],
}


@pytest.fixture
def engine(fake_atlassian, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from diy_agent_toolkit.core import config, flow_runner
    from diy_agent_toolkit.core.registry import Registry, ToolEntry, is_risky, load_skill

    monkeypatch.setenv("DIY_HOME", str(tmp_path / "home"))
    registry = Registry(workspace=tmp_path)
    for tool in load_tools(PLUGIN).values():
        registry.tools[tool.name] = ToolEntry(tool, "plugin", str(PLUGIN), is_risky(tool))
    for skill_dir in sorted((PLUGIN / "skills").iterdir()):
        skill = load_skill(skill_dir, "plugin")
        registry.skills[skill.name] = skill
    prompts: list[str] = []

    def fake_agent(self, step, prompt, record):
        prompts.append(prompt)
        return "```json\n" + json.dumps(AGENT_ANSWER, ensure_ascii=False) + "\n```"

    monkeypatch.setattr(flow_runner.FlowEngine, "_run_agent", fake_agent)
    result = flow_runner.FlowEngine(
        workspace=tmp_path, settings=config.load_settings(), registry=registry, log=False
    )
    result.prompts = prompts
    result.registry_for_tests = registry
    return result


@pytest.fixture
def flow():
    from diy_agent_toolkit.core.flows import load_flow

    return load_flow(FLOW)


def test_flow_file_is_valid(flow) -> None:
    assert flow.name == "jira-test-plan"
    assert [s.id for s in flow.steps] == ["issues", "pages", "cases", "preview", "save"]


def test_flow_validates_against_tools(engine, flow) -> None:
    from diy_agent_toolkit.core.flows import validate

    report = validate(flow, engine.registry_for_tests)
    assert report.errors == [] and report.warnings == []


def test_preview_by_default(engine, flow, fake_atlassian) -> None:
    jira, wiki = fake_atlassian
    jira.issues = [
        {
            "key": "ABC-1",
            "fields": {
                "summary": "Logowanie",
                "description": "Hasło",
                "assignee": None,
                "creator": {"name": "anna.nowak", "displayName": "Anna Nowak"},
            },
        }
    ]
    run = engine.run(flow, {"project": "ABC", "test_type": "regresja", "jql": "ABC-1"})
    assert run.exit_code == 0, run
    assert run.output["dry_run"] is True
    assert run.output["test_plan"]["labels"] == ["Regresja"]
    assert run.output["test_plan"]["assignee"] == {"name": "anna.nowak"}
    assert jira.created == []
    assert "Logowanie" in engine.prompts[0] and "Strony Confluence:\nbrak" in engine.prompts[0]


def test_save_creates_issues(engine, flow, fake_atlassian) -> None:
    jira, wiki = fake_atlassian
    wiki.add("5", "ABC", "Wymagania", "<p>Hasło min. 8 znaków</p>")
    run = engine.run(
        flow,
        {
            "project": "ABC",
            "test_type": "regresja",
            "pages": ["5"],
            "assignee": "jan.kowalski",
            "save": True,
        },
    )
    assert run.exit_code == 0, run
    assert run.output["test_plan"]["key"] == "ABC-1"
    assert [c["key"] for c in run.output["test_cases"]] == ["ABC-2"]
    assert jira.created[0]["fields"]["assignee"] == {"name": "jan.kowalski"}
    assert jira.created[1]["fields"]["assignee"] == {"name": "jan.kowalski"}
    assert "Hasło min. 8 znaków" in engine.prompts[0]


def test_no_source_no_assignee(engine, flow, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("5", "ABC", "Wymagania", "<p>Hasło</p>")
    run = engine.run(flow, {"project": "ABC", "test_type": "unit", "pages": ["5"]})
    assert run.exit_code == 0, run
    assert "assignee" not in run.output["test_plan"]
    assert run.output["test_plan"]["labels"] == ["Unit"]
