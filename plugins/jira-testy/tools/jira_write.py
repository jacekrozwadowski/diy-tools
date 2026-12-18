"""Zapis Test Planu i Test Case'ów w Jirze. Ryzykowne: w czacie każde wywołanie czeka na zgodę."""

from __future__ import annotations

import re
from typing import Annotated, Any, get_args

from pydantic import ValidationError

from diy_agent_toolkit import tool

from ._client import base_url, call, client, describe_error, fail, tool_errors_to_model
from ._test_plan import (
    MAX_CASES,
    CaseInput,
    PlanConfig,
    TestType,
    case_fields,
    normalize_test_type,
    plan_fields,
)

PLAN_KEY_PLACEHOLDER = "<klucz Test Planu>"
PREVIEW_KEYS = ("project", "summary", "labels", "assignee")


def _validation_message(exc: ValidationError, index: int | None = None) -> str:
    where = f"przypadek {index + 1}: " if index is not None else ""
    problems = [
        f"{where}{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
    ]
    return "; ".join(problems)


def validate_cases(cases: list[Any]) -> list[CaseInput]:
    """Sprawdza przypadki; zbiera błędy wszystkich naraz, żeby model poprawił je za jednym razem."""
    if not cases:
        raise fail("Podaj co najmniej jeden przypadek testowy.")
    if len(cases) > MAX_CASES:
        raise fail(f"Najwyżej {MAX_CASES} przypadków naraz (podano {len(cases)}).")
    valid: list[CaseInput] = []
    errors: list[str] = []
    for index, case in enumerate(cases):
        data = case.model_dump() if isinstance(case, CaseInput) else case
        try:
            valid.append(CaseInput.model_validate(data))
        except ValidationError as exc:
            errors.append(_validation_message(exc, index))
    if errors:
        raise fail("Popraw przypadki testowe: " + " | ".join(errors))
    return valid


def _preview(plan: dict[str, Any], cases: list[CaseInput], sample: dict[str, Any]) -> dict:
    return {
        "dry_run": True,
        "message": "Nic nie zapisano. Pokaż podgląd użytkownikowi; zapis: dry_run=false.",
        "test_plan": {k: plan[k] for k in PREVIEW_KEYS if k in plan},
        "test_cases": [
            {"summary": c.summary, "type": c.type, "steps": len(c.steps)} for c in cases
        ],
        "sample_case_fields": sample,
    }


@tool(risky=True)
def jira_create_test_plan(
    project: Annotated[str, "Klucz projektu Jira, np. ABC"],
    summary: Annotated[str, "Tytuł Test Planu"],
    description: Annotated[str, "Opis Test Planu: zakres, źródła (zgłoszenia, strony)"],
    test_type: Annotated[
        str, "Rodzaj testów: unit, regresja, systemowe, wydajnosciowe albo integracyjne"
    ],
    cases: Annotated[
        list[CaseInput],
        "Przypadki testowe: summary, description, type (Pozytywny/Negatywny/Graniczny), "
        "steps (lista {action, input, expected})",
    ],
    assignee: Annotated[
        str, "Login osoby przypisanej do planu i przypadków: owner zgłoszenia z jira_get_issues"
    ] = "",
    dry_run: Annotated[bool, "True = tylko podgląd, bez zapisu w Jirze"] = True,
) -> dict[str, Any]:
    """Tworzy w Jirze Test Plan i podpięte pod niego Test Case'y.

    Domyślnie dry_run: zwraca podgląd bez zapisu. Zapis (dry_run=false) dopiero po
    akceptacji podglądu przez użytkownika.
    """
    project_key = project.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]+", project_key):
        raise fail(f"Niepoprawny klucz projektu {project!r} (np. ABC).")
    if not summary.strip():
        raise fail("Podaj tytuł Test Planu.")
    kind = normalize_test_type(test_type)
    if kind not in get_args(TestType):
        allowed = ", ".join(get_args(TestType))
        raise fail(f"Nieznany rodzaj testów {test_type!r}; dozwolone: {allowed}.")
    valid_cases = validate_cases(list(cases))
    config = PlanConfig.from_env()
    plan = plan_fields(project_key, summary.strip(), description.strip(), kind, config, assignee)

    if dry_run:
        sample = case_fields(
            project_key, PLAN_KEY_PLACEHOLDER, valid_cases[0], kind, config, assignee
        )
        return _preview(plan, valid_cases, sample)

    api = client("jira")
    created = call(
        "Tworzenie Test Planu", lambda: api.post("rest/api/2/issue", data={"fields": plan})
    )
    plan_key = (created or {}).get("key")
    if not plan_key:
        raise fail(f"Jira nie zwróciła klucza Test Planu: {created!r}")
    browse = f"{base_url('jira')}/browse/" if base_url("jira") else ""
    result: dict[str, Any] = {
        "dry_run": False,
        "test_plan": {"key": plan_key, "url": f"{browse}{plan_key}" if browse else ""},
        "test_cases": [],
        "errors": [],
    }
    for case in valid_cases:
        fields = case_fields(project_key, plan_key, case, kind, config, assignee)
        try:
            done = api.post("rest/api/2/issue", data={"fields": fields})
            result["test_cases"].append({"key": done.get("key"), "summary": case.summary})
        except Exception as exc:
            result["errors"].append(f"{case.summary}: {describe_error(exc)}")
    if not result["errors"]:
        del result["errors"]
    return result


tool_errors_to_model(jira_create_test_plan)
