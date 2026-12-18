"""Model danych Test Planu i Test Case'ów oraz budowanie pól zgłoszeń Jiry.

Model językowy podaje prosty JSON (tytuł, opis, typ, kroki akcja/dane/oczekiwany wynik),
a ten moduł go sprawdza (Pydantic, z wyrozumiałością dla typowych pomyłek lokalnych modeli)
i składa pola Jiry, w tym tabelę kroków w polu niestandardowym.

Nazwy pól i typów zgłoszeń zależą od instancji Jiry, więc można je zmienić zmiennymi
środowiska (wartości domyślne w ``PlanConfig``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, Field, field_validator

TestType = Literal["unit", "regresja", "systemowe", "wydajnosciowe", "integracyjne"]
CaseType = Literal["Pozytywny", "Negatywny", "Graniczny"]

TEST_TYPE_ALIASES = {
    "unit": "unit",
    "unitowe": "unit",
    "jednostkowe": "unit",
    "unit tests": "unit",
    "regresja": "regresja",
    "regresyjne": "regresja",
    "regression": "regresja",
    "systemowe": "systemowe",
    "system": "systemowe",
    "wydajnosciowe": "wydajnosciowe",
    "wydajnościowe": "wydajnosciowe",
    "wydajnosc": "wydajnosciowe",
    "wydajność": "wydajnosciowe",
    "performance": "wydajnosciowe",
    "integracyjne": "integracyjne",
    "integracja": "integracyjne",
    "integration": "integracyjne",
}
CASE_TYPE_ALIASES = {
    "pozytywny": "Pozytywny",
    "positive": "Pozytywny",
    "pozytywne": "Pozytywny",
    "negatywny": "Negatywny",
    "negative": "Negatywny",
    "negatywne": "Negatywny",
    "graniczny": "Graniczny",
    "boundary": "Graniczny",
    "edge": "Graniczny",
    "brzegowy": "Graniczny",
    "graniczne": "Graniczny",
}
# Etykieta Test Planu dla rodzaju testów.
TEST_TYPE_LABELS = {
    "unit": "Unit",
    "regresja": "Regresja",
    "systemowe": "Systemowe",
    "wydajnosciowe": "Wydajnosciowe",
    "integracyjne": "Integracyjne",
}
STEP_COLUMNS = ("Action", "Input", "Expected result")
MAX_CASES = 50


def normalize_test_type(value: Any) -> Any:
    if isinstance(value, str):
        return TEST_TYPE_ALIASES.get(value.strip().lower(), value.strip().lower())
    return value


class StepInput(BaseModel):
    """Krok przypadku testowego."""

    action: str = Field(min_length=1, description="Co robi tester")
    input: str = Field(
        default="",
        validation_alias=AliasChoices("input", "test_input", "data", "dane"),
        description="Dane wejściowe (może być puste)",
    )
    expected: str = Field(
        min_length=1,
        validation_alias=AliasChoices("expected", "expected_result", "result", "oczekiwany"),
        description="Oczekiwany wynik",
    )


class CaseInput(BaseModel):
    """Przypadek testowy podany przez model."""

    summary: str = Field(min_length=1, description="Tytuł przypadku testowego")
    description: str = Field(default="", description="Opis: cel i warunki wstępne")
    type: CaseType = Field(
        default="Pozytywny",
        validation_alias=AliasChoices("type", "case_type", "typ"),
        description="Pozytywny, Negatywny albo Graniczny",
    )
    steps: list[StepInput] = Field(min_length=1, description="Kroki: action, input, expected")

    @field_validator("type", mode="before")
    @classmethod
    def _case_type(cls, value: Any) -> Any:
        if isinstance(value, str):
            return CASE_TYPE_ALIASES.get(value.strip().lower(), value)
        return value


def _env(name: str, default: str) -> str:
    return os.environ.get(name, "").strip() or default


@dataclass(frozen=True)
class PlanConfig:
    """Nazwy pól i typów zgłoszeń w Jirze (zmienne środowiska nadpisują wartości domyślne)."""

    plan_issue_type: str = "Test Plan"
    case_issue_type: str = "Test Case"
    priority: str = "Low"
    case_type_field: str = "customfield_10411"
    steps_field: str = "customfield_10208"
    case_type_as_option: bool = False
    extra_labels: tuple[str, ...] = field(default_factory=tuple)
    assignee: str = ""

    @classmethod
    def from_env(cls) -> PlanConfig:
        option = _env("JIRA_TEST_CASE_TYPE_AS_OPTION", "false").lower() in {"1", "true", "tak"}
        return cls(
            plan_issue_type=_env("JIRA_TEST_PLAN_ISSUE_TYPE", cls.plan_issue_type),
            case_issue_type=_env("JIRA_TEST_CASE_ISSUE_TYPE", cls.case_issue_type),
            priority=_env("JIRA_TEST_PRIORITY", cls.priority),
            case_type_field=_env("JIRA_TEST_CASE_TYPE_FIELD", cls.case_type_field),
            steps_field=_env("JIRA_TEST_STEPS_FIELD", cls.steps_field),
            case_type_as_option=option,
            extra_labels=tuple(
                x.strip() for x in _env("JIRA_TEST_LABELS", "").split(",") if x.strip()
            ),
            assignee=_env("JIRA_TEST_ASSIGNEE", ""),
        )


def labels(test_type: str, config: PlanConfig) -> list[str]:
    """Etykiety planu i przypadków: rodzaj testów (np. Regresja) i dodatkowe z JIRA_TEST_LABELS."""
    first = TEST_TYPE_LABELS.get(test_type, test_type)
    return list(dict.fromkeys([first, *config.extra_labels]))


def plan_fields(
    project: str,
    summary: str,
    description: str,
    test_type: str,
    config: PlanConfig,
    assignee: str = "",
) -> dict[str, Any]:
    """Pola zgłoszenia Test Plan: etykiety z :func:`labels` i osoba przypisana (login Jiry)."""
    fields: dict[str, Any] = {
        "project": {"key": project},
        "summary": summary,
        "description": description,
        "issuetype": {"name": config.plan_issue_type},
        "labels": labels(test_type, config),
        "priority": {"name": config.priority},
    }
    fields.update(assignee_field(assignee, config))
    return fields


def steps_value(steps: list[StepInput]) -> dict[str, Any]:
    """Tabela kroków w formacie pola niestandardowego (kolumny Action, Input, Expected result)."""
    return {
        "stepsVersion": 1,
        "stepsRows": [{"cells": [s.action, s.input, s.expected]} for s in steps],
        "stepsColumns": [{"name": name, "size": 150} for name in STEP_COLUMNS],
    }


def assignee_field(assignee: str, config: PlanConfig) -> dict[str, Any]:
    """``{"assignee": {"name": login}}`` albo pusty słownik, gdy nikogo nie wskazano."""
    who = assignee.strip() or config.assignee
    return {"assignee": {"name": who}} if who else {}


def case_fields(
    project: str,
    plan_key: str,
    case: CaseInput,
    test_type: str,
    config: PlanConfig,
    assignee: str = "",
) -> dict[str, Any]:
    """Pola zgłoszenia Test Case podpiętego pod Test Plan (``parent``)."""
    case_type: Any = {"value": case.type} if config.case_type_as_option else case.type
    return {
        "project": {"key": project},
        "summary": case.summary,
        "description": case.description,
        "issuetype": {"name": config.case_issue_type},
        "parent": {"key": plan_key},
        "labels": labels(test_type, config),
        "priority": {"name": config.priority},
        config.case_type_field: case_type,
        config.steps_field: steps_value(case.steps),
        **assignee_field(assignee, config),
    }
