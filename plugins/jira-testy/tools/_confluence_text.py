"""Zamiana treści stron Confluence (format storage, XHTML) na zwięzły Markdown i przycinanie.

Lokalny model ma małe okno, więc z treści wycinamy wszystko, co nie niesie wymagań:
obrazy, załączniki, makra techniczne (spis treści, listy stron, wykresy), formatowanie.
Bloki kodu i treść paneli (info, uwaga, rozwijane sekcje) zostają. Potem stronę dzielimy
na sekcje po nagłówkach, opcjonalnie zostawiamy tylko sekcje ze słowami kluczowymi,
a na końcu tniemy do twardego limitu znaków.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from bs4 import BeautifulSoup, NavigableString, Tag

# Makra, których treść (ac:rich-text-body) zostaje w tekście.
KEEP_BODY_MACROS = {
    "info",
    "note",
    "tip",
    "warning",
    "panel",
    "expand",
    "details",
    "section",
    "column",
    "excerpt",
    "ui-expand",
    "ui-tab",
    "ui-tabs",
    "div",
    "span",
}
# Makra z kodem lub tekstem w ac:plain-text-body.
CODE_MACROS = {"code", "noformat", "sql", "json", "xml"}
BLOCK_TAGS = {"p", "div", "blockquote", "section", "article", "body", "html", "tbody", "thead"}


@dataclass
class Section:
    """Fragment strony: nagłówek (pusty dla wstępu) i treść w Markdown."""

    heading: str
    level: int
    text: str

    def render(self) -> str:
        head = f"{'#' * self.level} {self.heading}" if self.heading else ""
        return "\n".join(p for p in (head, self.text) if p).strip()


def _text(node: Any) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ") if isinstance(node, Tag) else str(node)).strip()


def _simplify_macros(soup: BeautifulSoup) -> None:
    for macro in soup.find_all(["ac:structured-macro", "ac:macro"]):
        if macro.parent is None:
            continue
        name = (macro.get("ac:name") or "").lower()
        if name in CODE_MACROS:
            body = macro.find("ac:plain-text-body")
            pre = soup.new_tag("pre")
            pre.string = body.get_text() if body else ""
            macro.replace_with(pre)
        elif name == "status":
            title = macro.find("ac:parameter", attrs={"ac:name": "title"})
            macro.replace_with(f"[{_text(title)}]" if title else "")
        elif name in KEEP_BODY_MACROS:
            body = macro.find("ac:rich-text-body")
            if body is None:
                macro.decompose()
            else:
                body.name = "div"
                macro.replace_with(body)
        else:
            macro.decompose()
    for link in soup.find_all("ac:link"):
        label = link.find(["ac:plain-text-link-body", "ac:link-body"])
        page = link.find("ri:page")
        text = _text(label) if label else (page.get("ri:content-title", "") if page else "")
        link.replace_with(text)
    for tag in soup.find_all(["ac:image", "ac:emoticon", "ac:placeholder", "ac:parameter"]):
        tag.decompose()
    for tag in soup.find_all(re.compile(r"^ri:")):
        tag.decompose()
    for tag in soup.find_all("time"):
        tag.replace_with(tag.get("datetime", "") or _text(tag))
    for tag in soup.find_all(["img", "script", "style", "colgroup"]):
        tag.decompose()


def _table(table: Tag) -> str:
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [_text(c).replace("|", "\\|") for c in tr.find_all(["th", "td"], recursive=False)]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _list(node: Tag, depth: int) -> list[str]:
    ordered = node.name == "ol"
    lines: list[str] = []
    for index, item in enumerate(node.find_all("li", recursive=False), start=1):
        nested = [c for c in item.children if isinstance(c, Tag) and c.name in ("ul", "ol")]
        for child in nested:
            child.extract()
        bullet = f"{index}." if ordered else "-"
        text = _inline(item)
        if text:
            lines.append(f"{'  ' * depth}{bullet} {text}")
        for child in nested:
            lines += _list(child, depth + 1)
    return lines


def _inline(node: Tag) -> str:
    parts: list[str] = []
    for child in node.descendants:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif child.name == "br":
            parts.append("\n")
    lines = (re.sub(r"[ \t\xa0]+", " ", line).strip() for line in "".join(parts).split("\n"))
    return " ".join(line for line in lines if line)


def _blocks(node: Tag) -> list[str]:
    out: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        text = re.sub(r"\s+", " ", "".join(buffer)).strip()
        if text:
            out.append(text)
        buffer.clear()

    for child in node.children:
        if isinstance(child, NavigableString):
            buffer.append(str(child))
            continue
        name = child.name or ""
        if re.fullmatch(r"h[1-6]", name):
            flush()
            out.append(f"{'#' * int(name[1])} {_text(child)}")
        elif name in ("ul", "ol"):
            flush()
            out.append("\n".join(_list(child, 0)))
        elif name == "table":
            flush()
            out.append(_table(child))
        elif name == "pre":
            flush()
            out.append("```\n" + child.get_text().strip("\n") + "\n```")
        elif name == "br":
            buffer.append(" ")
        elif name in BLOCK_TAGS or name.startswith("ac:"):
            flush()
            out += _blocks(child)
        elif name == "hr":
            flush()
        else:
            buffer.append(child.get_text(" "))
    flush()
    return [b for b in out if b.strip()]


def storage_to_markdown(html: str) -> str:
    """Zamienia treść strony (body.storage lub body.view) na zwięzły Markdown."""
    soup = BeautifulSoup(html or "", "html.parser")
    _simplify_macros(soup)
    return "\n\n".join(_blocks(soup)).strip()


HEADING = re.compile(r"^(#{1,6}) (.+)$")


def split_sections(markdown: str) -> list[Section]:
    """Dzieli Markdown na sekcje po nagłówkach (nagłówki w blokach kodu są pomijane)."""
    sections = [Section("", 0, "")]
    body: list[list[str]] = [[]]
    in_code = False
    for line in markdown.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match:
            sections.append(Section(match.group(2).strip(), len(match.group(1)), ""))
            body.append([])
        else:
            body[-1].append(line)
    for section, lines in zip(sections, body, strict=True):
        section.text = "\n".join(lines).strip()
    return [s for s in sections if s.heading or s.text]


def parse_keywords(keywords: str) -> list[str]:
    """Słowa kluczowe rozdzielone przecinkami lub średnikami (frazy wielowyrazowe dozwolone)."""
    return [k.strip().lower() for k in re.split(r"[,;\n]", keywords or "") if k.strip()]


def filter_sections(sections: list[Section], keywords: list[str]) -> list[Section]:
    """Sekcje, w których nagłówku lub treści występuje którekolwiek słowo kluczowe."""
    if not keywords:
        return sections
    return [s for s in sections if any(k in f"{s.heading}\n{s.text}".lower() for k in keywords)]
