"""Odczyt stron z Confluence Server/DC, przycinanych do rozmiaru okna lokalnego modelu."""

from typing import Annotated, Any

from diy_agent_toolkit import tool

from ._client import DEFAULT_LIMIT, not_implemented


@tool
def confluence_get_pages(
    space: Annotated[str, "Klucz przestrzeni Confluence, np. ABC"],
    title: Annotated[str, "Tytuł strony (puste = szukaj po page_id)"] = "",
    page_id: Annotated[str, "Identyfikator strony (gdy brak tytułu)"] = "",
    max_chars: Annotated[int, "Limit znaków treści jednej strony"] = DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Zwraca strony Confluence jako zwykły tekst (tytuł, adres, przycięta treść)."""
    raise not_implemented("confluence_get_pages")
