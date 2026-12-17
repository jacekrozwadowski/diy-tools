"""Wspólny kod narzędzi pluginu jira-testy (plik z ``_`` nie jest skanowany jako narzędzie).

Adres i token czytamy wyłącznie ze zmiennych środowiska. DIY wczytuje je z
``~/.diy/.env`` albo z systemowego magazynu haseł (``diy keys set JIRA_PAT``), więc
w repozytorium nie ma żadnych adresów firmowych ani tokenów.

Zmienne:
    JIRA_URL, JIRA_PAT                 Jira Server/DC i jej Personal Access Token
    CONFLUENCE_URL, CONFLUENCE_PAT     Confluence Server/DC i jego PAT

Klienta tworzy ``FACTORIES[system]``; testy podmieniają je na atrapę, więc nie
potrzebują sieci ani prawdziwej Jiry.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

SYSTEMS = ("jira", "confluence")

# Domyślny limit znaków treści oddawanej modelowi (lokalne modele mają małe okno).
DEFAULT_LIMIT = 8000


class MissingConfig(RuntimeError):
    """Brak adresu albo tokena w zmiennych środowiska."""


def settings(system: str) -> tuple[str, str]:
    """Zwraca (url, token) dla ``jira`` albo ``confluence`` ze zmiennych środowiska."""
    if system not in SYSTEMS:
        raise ValueError(f"nieznany system {system!r}; dozwolone: {', '.join(SYSTEMS)}")
    prefix = system.upper()
    url = os.environ.get(f"{prefix}_URL", "").strip().rstrip("/")
    token = os.environ.get(f"{prefix}_PAT", "").strip()
    missing = [n for n, v in ((f"{prefix}_URL", url), (f"{prefix}_PAT", token)) if not v]
    if missing:
        hint = f"Dopisz do ~/.diy/.env albo użyj `diy keys set {missing[-1]}`."
        raise MissingConfig(f"Brak {', '.join(missing)}. {hint}")
    return url, token


def _jira() -> Any:
    from atlassian import Jira

    url, token = settings("jira")
    return Jira(url=url, token=token)


def _confluence() -> Any:
    from atlassian import Confluence

    url, token = settings("confluence")
    return Confluence(url=url, token=token)


FACTORIES: dict[str, Callable[[], Any]] = {"jira": _jira, "confluence": _confluence}


def client(system: str) -> Any:
    """Klient atlassian-python-api dla ``jira`` albo ``confluence``."""
    if system not in FACTORIES:
        raise ValueError(f"nieznany system {system!r}; dozwolone: {', '.join(SYSTEMS)}")
    return FACTORIES[system]()


def truncate(text: str, limit: int = DEFAULT_LIMIT) -> str:
    """Przycina tekst do ``limit`` znaków z czytelną informacją, ile pominięto."""
    if limit <= 0 or len(text) <= limit:
        return text
    skipped = len(text) - limit
    return f"{text[:limit].rstrip()}\n[... przycięto {skipped} znaków]"


def not_implemented(name: str) -> NotImplementedError:
    """Błąd dla narzędzi, które są na razie tylko szkieletem."""
    return NotImplementedError(
        f"{name}: narzędzie jest szkieletem, logika powstanie w kolejnym kroku."
    )
