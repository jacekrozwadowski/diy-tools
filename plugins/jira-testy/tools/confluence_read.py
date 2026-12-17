"""Odczyt stron z Confluence Server/DC, przycinanych do rozmiaru okna lokalnego modelu."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import parse_qs, unquote, unquote_plus, urlsplit

from diy_agent_toolkit import tool

from ._client import (
    DEFAULT_LIMIT,
    base_url,
    call,
    client,
    fail,
    squeeze,
    tool_errors_to_model,
    truncate,
)
from ._confluence_text import filter_sections, parse_keywords, split_sections, storage_to_markdown

MAX_PAGES = 10
EXPAND = "body.storage,space,version"


@dataclass(frozen=True)
class PageRef:
    """Wskazanie strony: identyfikator albo przestrzeń i tytuł."""

    page_id: str = ""
    space: str = ""
    title: str = ""


def decode_tiny_link(code: str) -> str:
    """Identyfikator strony z krótkiego linku Confluence ``/x/<kod>``."""
    padded = code + "A" * (-len(code) % 4)
    raw = base64.b64decode(padded, altchars=b"_-")
    return str(int.from_bytes(raw, "little"))


def encode_tiny_link(page_id: int) -> str:
    """Odwrotność :func:`decode_tiny_link` (do testów)."""
    raw = page_id.to_bytes((page_id.bit_length() + 7) // 8 or 1, "little")
    return base64.b64encode(raw, altchars=b"_-").decode().rstrip("=").rstrip("A")


def parse_page_ref(ref: str, default_space: str = "") -> PageRef:
    """Rozpoznaje ID, link (``/pages/<id>``, ``pageId=``, ``/display/SPACE/Tytuł``, ``/x/<kod>``),
    zapis ``SPACE:Tytuł`` albo sam tytuł (w ``default_space`` lub szukany we wszystkich)."""
    text = ref.strip()
    if not text:
        raise fail("Puste wskazanie strony.")
    if text.isdigit():
        return PageRef(page_id=text)
    if re.match(r"^https?://", text, re.IGNORECASE):
        parts = urlsplit(text)
        query = parse_qs(parts.query)
        if query.get("pageId"):
            return PageRef(page_id=query["pageId"][0])
        path = unquote(parts.path)
        if match := re.search(r"/pages/(\d+)(?:/|$)", path):
            return PageRef(page_id=match.group(1))
        if match := re.search(r"/x/([A-Za-z0-9_-]+)/?$", parts.path):
            return PageRef(page_id=decode_tiny_link(match.group(1)))
        if match := re.search(r"/display/([^/]+)/([^/]+)/?$", parts.path):
            return PageRef(space=unquote(match.group(1)), title=unquote_plus(match.group(2)))
        if query.get("spaceKey") and query.get("title"):
            return PageRef(space=query["spaceKey"][0], title=query["title"][0])
        raise fail(f"Nie rozpoznaję linku do strony Confluence: {text}")
    if match := re.match(r"^([A-Za-z0-9~_]+):(.+)$", text):
        return PageRef(space=match.group(1), title=match.group(2).strip())
    return PageRef(space=default_space.strip(), title=text)


def _space_key(page: dict[str, Any]) -> str:
    return (page.get("space") or {}).get("key", "?")


def _find_by_title(api: Any, ref: PageRef) -> dict[str, Any]:
    if ref.space:
        found = call(
            f"Szukanie strony {ref.space}:{ref.title}",
            lambda: api.get(
                "rest/api/content",
                params={
                    "spaceKey": ref.space,
                    "title": ref.title,
                    "type": "page",
                    "expand": EXPAND,
                },
            ),
        )
        results = (found or {}).get("results") or []
        if not results:
            raise fail(f"Brak strony {ref.title!r} w przestrzeni {ref.space}.")
        return results[0]
    title = ref.title.replace('"', '\\"')
    found = call(
        f"Szukanie strony {ref.title!r}",
        lambda: api.get(
            "rest/api/content/search",
            params={"cql": f'type = page and title = "{title}"', "limit": 5, "expand": EXPAND},
        ),
    )
    results = (found or {}).get("results") or []
    if not results:
        raise fail(f"Brak strony o tytule {ref.title!r}. Podaj link albo PRZESTRZEŃ:Tytuł.")
    if len(results) > 1:
        options = ", ".join(
            f"{(r.get('space') or {}).get('key', '?')}:{r['title']}" for r in results
        )
        raise fail(f"Kilka stron o tytule {ref.title!r}: {options}. Podaj PRZESTRZEŃ:Tytuł.")
    return results[0]


def _fetch(api: Any, ref: PageRef) -> dict[str, Any]:
    if ref.page_id:
        page = call(
            f"Pobieranie strony {ref.page_id}",
            lambda: api.get(f"rest/api/content/{ref.page_id}", params={"expand": EXPAND}),
        )
        if not page:
            raise fail(f"Brak strony o ID {ref.page_id}.")
        return page
    return _find_by_title(api, ref)


def page_summary(page: dict[str, Any], keywords: list[str], max_chars: int) -> dict[str, Any]:
    """Strona jako zwięzły słownik: tytuł, link, spis sekcji i przycięta treść."""
    html = ((page.get("body") or {}).get("storage") or {}).get("value", "")
    sections = split_sections(storage_to_markdown(html))
    kept = filter_sections(sections, keywords)
    content = squeeze("\n\n".join(s.render() for s in kept))
    total = len(squeeze("\n\n".join(s.render() for s in sections)))
    webui = (page.get("_links") or {}).get("webui", "")
    result: dict[str, Any] = {
        "id": str(page.get("id", "")),
        "title": page.get("title", ""),
        "space": (page.get("space") or {}).get("key", ""),
        "url": f"{base_url('confluence')}{webui}" if webui else "",
        "content": truncate(content, max_chars),
        "chars_total": total,
        "truncated": len(content) > max_chars or len(kept) < len(sections),
    }
    if result["truncated"]:
        result["sections"] = [s.heading for s in sections if s.heading]
    if keywords and not kept:
        result["note"] = "Żadna sekcja nie zawiera słów kluczowych; zobacz listę sections."
    return result


@tool
def confluence_get_pages(
    pages: Annotated[
        list[str],
        "Strony: link, ID, PRZESTRZEŃ:Tytuł albo sam tytuł (najwyżej 10 naraz)",
    ],
    keywords: Annotated[
        str,
        "Słowa kluczowe po przecinku; zostają tylko sekcje, które je zawierają (puste = całość)",
    ] = "",
    space: Annotated[str, "Domyślna przestrzeń dla samych tytułów, np. ABC"] = "",
    max_chars: Annotated[int, "Limit znaków treści jednej strony"] = DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Zwraca strony Confluence jako zwięzły Markdown (bez obrazów i makr technicznych).

    Długie strony są przycinane; wtedy wynik ma listę nagłówków `sections`, a kolejne
    wywołanie z `keywords` (np. nazwą sekcji) zwraca tylko potrzebne fragmenty.
    """
    if not pages:
        raise fail("Podaj co najmniej jedną stronę.")
    if len(pages) > MAX_PAGES:
        raise fail(f"Najwyżej {MAX_PAGES} stron naraz (podano {len(pages)}).")
    refs = [parse_page_ref(p, space) for p in pages]
    api = client("confluence")
    words = parse_keywords(keywords)
    limit = max(500, max_chars)
    return [page_summary(_fetch(api, ref), words, limit) for ref in refs]


tool_errors_to_model(confluence_get_pages)
