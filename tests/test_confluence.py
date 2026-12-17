"""confluence_get_pages: rozpoznawanie stron, Markdown, sekcje i przycinanie (atrapa)."""

from __future__ import annotations

import pytest
from conftest import ROOT, load_tools, plugin_module

PLUGIN = ROOT / "plugins" / "jira-testy"
HTML = """
<h1>Wymagania</h1>
<p>System <strong>loguje</strong> użytkownika.<br/>Druga linia.</p>
<ac:structured-macro ac:name="toc"><ac:parameter ac:name="maxLevel">2</ac:parameter>
</ac:structured-macro>
<ac:structured-macro ac:name="info"><ac:rich-text-body><p>Ważna uwaga</p>
</ac:rich-text-body></ac:structured-macro>
<ac:image><ri:attachment ri:filename="diagram.png"/></ac:image>
<h2>Logowanie</h2>
<ul><li>Login i hasło<ul><li>hasło min. 8 znaków</li></ul></li><li>Blokada po 3 próbach</li></ul>
<table><tbody><tr><th>Pole</th><th>Limit</th></tr><tr><td>login</td><td>32</td></tr></tbody>
</table>
<ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[POST /login]]>
</ac:plain-text-body></ac:structured-macro>
<h2>Raporty</h2>
<p>Eksport do CSV z <ac:link><ri:page ri:content-title="Formaty"/></ac:link>.</p>
"""


@pytest.fixture
def module():
    return plugin_module(PLUGIN, "confluence_read")


@pytest.fixture
def get_pages(fake_atlassian):
    return load_tools(PLUGIN)["confluence_get_pages"]


def test_markdown_from_storage() -> None:
    text = plugin_module(PLUGIN, "_confluence_text").storage_to_markdown(HTML)
    assert "# Wymagania" in text and "## Logowanie" in text
    assert "System loguje użytkownika. Druga linia." in text
    assert "Ważna uwaga" in text
    assert "maxLevel" not in text and "diagram.png" not in text
    assert "- Login i hasło\n  - hasło min. 8 znaków\n- Blokada po 3 próbach" in text
    assert "| Pole | Limit |" in text and "| login | 32 |" in text
    assert "```\nPOST /login\n```" in text
    assert "Eksport do CSV z Formaty." in text


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("12345", {"page_id": "12345"}),
        ("https://wiki.example.com/pages/viewpage.action?pageId=777", {"page_id": "777"}),
        ("https://wiki.example.com/spaces/ABC/pages/888/Tytul+strony", {"page_id": "888"}),
        (
            "https://wiki.example.com/display/ABC/Plan+test%C3%B3w",
            {"space": "ABC", "title": "Plan testów"},
        ),
        ("ABC:Plan testów", {"space": "ABC", "title": "Plan testów"}),
        ("Plan testów", {"space": "DEF", "title": "Plan testów"}),
    ],
)
def test_parse_page_ref(module, ref: str, expected: dict) -> None:
    result = module.parse_page_ref(ref, "DEF")
    for key, value in expected.items():
        assert getattr(result, key) == value


@pytest.mark.parametrize("page_id", [1, 255, 65536, 98307, 123456789, 2**40 + 7])
def test_tiny_link_roundtrip(module, page_id: int) -> None:
    code = module.encode_tiny_link(page_id)
    assert module.decode_tiny_link(code) == str(page_id)
    ref = module.parse_page_ref(f"https://wiki.example.com/x/{code}")
    assert ref.page_id == str(page_id)


def test_unknown_link(module) -> None:
    from langchain_core.tools import ToolException

    with pytest.raises(ToolException, match="Nie rozpoznaję"):
        module.parse_page_ref("https://wiki.example.com/dashboard.action")


def test_get_page_by_id_and_title(get_pages, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("10", "ABC", "Wymagania", HTML)
    by_id, by_title = get_pages.invoke({"pages": ["10", "ABC:Wymagania"]})
    assert by_id == by_title
    assert by_id["title"] == "Wymagania" and by_id["space"] == "ABC"
    assert by_id["url"] == "https://wiki.example.com/pages/viewpage.action?pageId=10"
    assert by_id["truncated"] is False and "sections" not in by_id


def test_keywords_keep_matching_sections(get_pages, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("10", "ABC", "Wymagania", HTML)
    [page] = get_pages.invoke({"pages": ["10"], "keywords": "csv"})
    assert "## Raporty" in page["content"] and "Logowanie" not in page["content"]
    assert page["truncated"] is True
    assert page["sections"] == ["Wymagania", "Logowanie", "Raporty"]


def test_no_matching_keywords(get_pages, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("10", "ABC", "Wymagania", HTML)
    [page] = get_pages.invoke({"pages": ["10"], "keywords": "faktury"})
    assert page["content"] == "" and "note" in page


def test_hard_limit(get_pages, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("11", "ABC", "Długa", "<p>" + "słowo " * 2000 + "</p>")
    [page] = get_pages.invoke({"pages": ["11"], "max_chars": 500})
    assert page["truncated"] is True
    assert "[... przycięto" in page["content"]
    assert len(page["content"]) < 600


def test_ambiguous_title(get_pages, fake_atlassian) -> None:
    _, wiki = fake_atlassian
    wiki.add("1", "ABC", "Plan", "<p>a</p>")
    wiki.add("2", "DEF", "Plan", "<p>b</p>")
    out = get_pages.invoke({"pages": ["Plan"]})
    assert "Kilka stron" in out and "ABC:Plan" in out and "DEF:Plan" in out


def test_missing_page_error_goes_to_model(get_pages) -> None:
    out = get_pages.invoke({"pages": ["999"]})
    assert "HTTP 404" in out and "999" in out


def test_too_many_pages(get_pages) -> None:
    out = get_pages.invoke({"pages": [str(i) for i in range(11)]})
    assert "Najwyżej 10" in out
