"""Zapis Test Planu i Test Case'ów w Jirze. Ryzykowne: w czacie każde wywołanie czeka na zgodę."""

from typing import Annotated, Any, Literal

from diy_agent_toolkit import tool

from ._client import not_implemented

TestType = Literal["unit", "regresja", "systemowe", "wydajnosciowe", "integracyjne"]


@tool(risky=True)
def jira_create_test_plan(
    project: Annotated[str, "Klucz projektu Jira, np. ABC"],
    summary: Annotated[str, "Tytuł Test Planu"],
    description: Annotated[str, "Opis Test Planu"],
    test_type: Annotated[TestType, "Rodzaj testów (trafia do etykiet)"],
    cases: Annotated[
        list[dict[str, Any]],
        "Przypadki testowe: summary, description, typ (Pozytywny/Negatywny/Graniczny), "
        "steps (lista {action, input, expected})",
    ],
    dry_run: Annotated[bool, "True = tylko pokaż, co powstanie, bez zapisu w Jirze"] = True,
) -> dict[str, Any]:
    """Tworzy w Jirze Test Plan i podpięte pod niego Test Case'y (domyślnie dry-run)."""
    raise not_implemented("jira_create_test_plan")
