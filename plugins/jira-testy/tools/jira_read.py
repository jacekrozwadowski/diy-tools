"""Odczyt zgłoszeń z Jiry Server/DC (narzędzie tylko do odczytu, bez zgody w czacie)."""

from __future__ import annotations

import re
from typing import Annotated, Any

from diy_agent_toolkit import tool

from ._client import base_url, call, client, fail, squeeze, tool_errors_to_model, truncate

MAX_RESULTS = 50
DEFAULT_DESCRIPTION_CHARS = 1500
TOTAL_CHARS = 15000
BASE_FIELDS = [
    "summary",
    "issuetype",
    "status",
    "priority",
    "assignee",
    "creator",
    "labels",
    "components",
    "fixVersions",
    "description",
]
KEYS = re.compile(r"^\s*[A-Z][A-Z0-9_]+-\d+(\s*[,; ]\s*[A-Z][A-Z0-9_]+-\d+)*\s*$")


def to_jql(query: str) -> str:
    """Lista kluczy (``ABC-1, ABC-2``) staje się ``key in (...)``; reszta to zwykły JQL."""
    if KEYS.match(query):
        keys = re.split(r"[\s,;]+", query.strip())
        return f"key in ({', '.join(keys)})"
    return query.strip()


def clean_wiki(text: str) -> str:
    """Odchudza opis w notacji wiki Jiry: bez obrazów, makr kolorów i zbędnych pustych linii."""
    text = re.sub(r"![^!\n]+!", "", text or "")
    text = re.sub(r"\{color(:[^}]*)?\}", "", text)
    text = re.sub(r"\[~([^\]]+)\]", r"@\1", text)
    return squeeze(text)


def _value(field: Any) -> Any:
    if isinstance(field, dict):
        for key in ("name", "value", "displayName", "key"):
            if key in field:
                return field[key]
        return None
    if isinstance(field, list):
        return [v for v in (_value(f) for f in field) if v not in (None, "")]
    return field


def owner(fields: dict[str, Any]) -> dict[str, str]:
    """Osoba odpowiedzialna za zgłoszenie: przypisana (assignee), a gdy brak, twórca (creator).

    ``owner`` to login (pole ``name``), którego Jira Server/DC wymaga przy zapisie,
    a ``owner_name`` to nazwa wyświetlana (``displayName``) do pokazania użytkownikowi.
    """
    for key in ("assignee", "creator"):
        user = fields.get(key)
        if isinstance(user, dict) and user.get("name"):
            return {"owner": user["name"], "owner_name": user.get("displayName", "")}
    return {}


def issue_summary(issue: dict[str, Any], extra: list[str], max_chars: int) -> dict[str, Any]:
    """Zgłoszenie jako zwięzły słownik z przyciętym opisem."""
    fields = issue.get("fields") or {}
    key = issue.get("key", "")
    result: dict[str, Any] = {
        "key": key,
        "url": f"{base_url('jira')}/browse/{key}" if base_url("jira") else "",
        "type": _value(fields.get("issuetype")),
        "status": _value(fields.get("status")),
        "priority": _value(fields.get("priority")),
        **owner(fields),
        "summary": fields.get("summary", ""),
        "labels": fields.get("labels") or [],
        "components": _value(fields.get("components") or []),
        "fix_versions": _value(fields.get("fixVersions") or []),
        "description": truncate(clean_wiki(fields.get("description") or ""), max_chars),
    }
    for name in extra:
        value = fields.get(name)
        result[name] = (
            truncate(clean_wiki(value), max_chars) if isinstance(value, str) else (_value(value))
        )
    return {k: v for k, v in result.items() if v not in (None, "", [])}


@tool
def jira_get_issues(
    jql: Annotated[
        str, "Zapytanie JQL (np. project = ABC AND fixVersion = 1.2) albo klucze: ABC-1, ABC-2"
    ],
    max_results: Annotated[int, "Najwięcej zgłoszeń do zwrócenia (1-50)"] = 20,
    max_chars: Annotated[int, "Limit znaków opisu jednego zgłoszenia"] = DEFAULT_DESCRIPTION_CHARS,
    extra_fields: Annotated[
        str, "Dodatkowe pola po przecinku, np. customfield_10100 (kryteria akceptacji)"
    ] = "",
) -> dict[str, Any]:
    """Zwraca zgłoszenia z Jiry: klucz, typ, status, tytuł i przycięty opis.

    Przy wielu zgłoszeniach dalsze opisy są pomijane (pole `descriptions_skipped`);
    wtedy pobierz je osobno po kluczach.
    """
    query = to_jql(jql)
    if not query:
        raise fail("Podaj zapytanie JQL albo klucze zgłoszeń.")
    limit = min(max(1, max_results), MAX_RESULTS)
    extra = [f.strip() for f in extra_fields.split(",") if f.strip()]
    api = client("jira")
    found = call(
        "Wyszukiwanie w Jirze",
        lambda: api.get(
            "rest/api/2/search",
            params={"jql": query, "maxResults": limit, "fields": ",".join(BASE_FIELDS + extra)},
        ),
    )
    issues = (found or {}).get("issues") or []
    result: dict[str, Any] = {"jql": query, "total": (found or {}).get("total", len(issues))}
    budget = TOTAL_CHARS
    items: list[dict[str, Any]] = []
    skipped: list[str] = []
    for issue in issues:
        item = issue_summary(issue, extra, max(200, max_chars))
        size = len(item.get("description", ""))
        if size > budget:
            item.pop("description", None)
            skipped.append(item["key"])
        else:
            budget -= size
        items.append(item)
    result["returned"] = len(items)
    result["issues"] = items
    if skipped:
        result["descriptions_skipped"] = skipped
    return result


tool_errors_to_model(jira_get_issues)
