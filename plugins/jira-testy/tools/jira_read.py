"""Odczyt zgłoszeń z Jiry Server/DC (narzędzie tylko do odczytu, bez zgody w czacie)."""

from typing import Annotated, Any

from diy_agent_toolkit import tool

from ._client import DEFAULT_LIMIT, not_implemented


@tool
def jira_get_issues(
    jql: Annotated[str, "Zapytanie JQL, np. project = ABC AND fixVersion = 1.2"],
    max_results: Annotated[int, "Najwięcej zgłoszeń do zwrócenia (1-50)"] = 20,
    max_chars: Annotated[int, "Limit znaków opisu jednego zgłoszenia"] = DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Zwraca zgłoszenia z Jiry pasujące do JQL: klucz, typ, tytuł, status i przycięty opis."""
    raise not_implemented("jira_get_issues")
