"""Plugin jira-testy: konfiguracja, przycinanie, schematy narzędzi (bez sieci)."""

from __future__ import annotations

import pytest
from conftest import ROOT, load_tools, plugin_module

from diy_agent_toolkit.core.registry import is_risky

PLUGIN = ROOT / "plugins" / "jira-testy"


@pytest.fixture
def tools() -> dict:
    return load_tools(PLUGIN)


def test_tool_set(tools: dict) -> None:
    assert set(tools) == {"jira_get_issues", "confluence_get_pages", "jira_create_test_plan"}


def test_only_write_is_risky(tools: dict) -> None:
    assert is_risky(tools["jira_create_test_plan"])
    assert not is_risky(tools["jira_get_issues"])
    assert not is_risky(tools["confluence_get_pages"])


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    monkeypatch.setenv("JIRA_URL", "https://jira.example.com/")
    monkeypatch.setenv("JIRA_PAT", "token")
    assert client_mod.settings("jira") == ("https://jira.example.com", "token")


def test_missing_config(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    monkeypatch.delenv("CONFLUENCE_URL", raising=False)
    monkeypatch.delenv("CONFLUENCE_PAT", raising=False)
    with pytest.raises(client_mod.MissingConfig, match="CONFLUENCE_URL, CONFLUENCE_PAT"):
        client_mod.settings("confluence")


def test_truncate() -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    assert client_mod.truncate("abc", 10) == "abc"
    result = client_mod.truncate("a" * 30, 10)
    assert result.startswith("a" * 10) and "przycięto 20 znaków" in result


def test_fake_replaces_real_client(fake_atlassian) -> None:
    client_mod = plugin_module(PLUGIN, "_client")

    jira, confluence = fake_atlassian
    assert client_mod.client("jira") is jira
    assert client_mod.client("confluence") is confluence


def test_verify_ssl_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")
    monkeypatch.setattr(client_mod, "_network", lambda: None)
    monkeypatch.delenv("JIRA_VERIFY_SSL", raising=False)
    assert client_mod.verify_ssl("jira")
    assert client_mod.connection_kwargs("jira") == {}
    monkeypatch.setenv("JIRA_VERIFY_SSL", "false")
    assert not client_mod.verify_ssl("jira")
    assert client_mod.connection_kwargs("jira") == {"verify_ssl": False}


def test_ca_bundle_from_diy(monkeypatch: pytest.MonkeyPatch) -> None:
    from diy_agent_toolkit.core.network import NetworkSettings

    client_mod = plugin_module(PLUGIN, "_client")
    net = NetworkSettings(proxy="http://proxy.example.com:8080", ca_bundle="/certs/firma.pem")
    monkeypatch.setattr(client_mod, "_network", lambda: net)
    monkeypatch.delenv("JIRA_VERIFY_SSL", raising=False)
    monkeypatch.delenv("JIRA_USE_PROXY", raising=False)
    # Proxy z [network] nie jest używane domyślnie (serwery wewnętrzne).
    assert client_mod.connection_kwargs("jira") == {"verify_ssl": "/certs/firma.pem"}


def test_proxy_on_request(monkeypatch: pytest.MonkeyPatch) -> None:
    from diy_agent_toolkit.core.network import NetworkSettings

    client_mod = plugin_module(PLUGIN, "_client")
    net = NetworkSettings(proxy="http://proxy.example.com:8080")
    monkeypatch.setattr(client_mod, "_network", lambda: net)
    monkeypatch.setenv("JIRA_USE_PROXY", "true")
    monkeypatch.setenv("DIY_PROXY_USER", "jan")
    monkeypatch.setenv("DIY_PROXY_PASSWORD", "p@ss")
    proxies = client_mod.connection_kwargs("jira")["proxies"]
    assert proxies["https"] == "http://jan:p%40ss@proxy.example.com:8080"


def test_real_client_gets_kwargs(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")
    monkeypatch.setattr(client_mod, "_network", lambda: None)
    monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
    monkeypatch.setenv("JIRA_PAT", "token")
    monkeypatch.setenv("JIRA_VERIFY_SSL", "false")
    jira = client_mod._jira()
    assert jira.url == "https://jira.example.com" and jira.verify_ssl is False


def test_confluence_basic_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    client_mod = plugin_module(PLUGIN, "_client")
    monkeypatch.setattr(client_mod, "_network", lambda: None)
    monkeypatch.setenv("CONFLUENCE_URL", "https://wiki.example.com")
    monkeypatch.setenv("CONFLUENCE_PAT", "tajny")
    monkeypatch.delenv("CONFLUENCE_USER", raising=False)
    assert client_mod.auth_kwargs("confluence", "tajny") == {"token": "tajny"}
    monkeypatch.setenv("CONFLUENCE_USER", "jan.kowalski")
    wiki = client_mod._confluence()
    assert (wiki.username, wiki.password) == ("jan.kowalski", "tajny")
    assert wiki.session.auth == ("jan.kowalski", "tajny")


def test_describe_error() -> None:
    from conftest import FakeHTTPError

    client_mod = plugin_module(PLUGIN, "_client")
    err = FakeHTTPError(400, {"errorMessages": ["Zły JQL"], "errors": {"labels": "zła"}})
    assert client_mod.describe_error(err) == "HTTP 400: Zły JQL; labels: zła"


def test_missing_config_reaches_model(monkeypatch: pytest.MonkeyPatch, tools: dict) -> None:
    monkeypatch.delenv("JIRA_URL", raising=False)
    monkeypatch.delenv("JIRA_PAT", raising=False)
    out = tools["jira_get_issues"].invoke({"jql": "project = ABC"})
    assert "Brak JIRA_URL, JIRA_PAT" in out
