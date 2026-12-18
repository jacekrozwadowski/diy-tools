"""Wspólny kod narzędzi pluginu jira-testy (pliki z ``_`` nie są skanowane jako narzędzia).

Adres i token czytamy wyłącznie ze zmiennych środowiska. DIY wczytuje je z
``~/.diy/.env`` albo z systemowego magazynu haseł (``diy keys set JIRA_PAT``), więc
w repozytorium nie ma żadnych adresów firmowych ani tokenów.

Zmienne:
    JIRA_URL, JIRA_PAT                 Jira Server/DC i jej Personal Access Token
    CONFLUENCE_URL, CONFLUENCE_PAT     Confluence Server/DC i jego PAT
    JIRA_VERIFY_SSL, CONFLUENCE_VERIFY_SSL
                                       ``false`` wyłącza sprawdzanie certyfikatu (self-signed)
    JIRA_USER, CONFLUENCE_USER         login: wtedy logowanie Basic (login + PAT jako hasło)
    JIRA_USE_PROXY, CONFLUENCE_USE_PROXY
                                       ``true`` kieruje ruch przez proxy z [network] DIY

Certyfikat firmowy (``ca_bundle``) bierzemy z sekcji ``[network]`` konfiguracji DIY
(``~/.diy/config.toml``).

Klienta tworzy ``FACTORIES[system]``; testy podmieniają je na atrapę, więc nie
potrzebują sieci ani prawdziwej Jiry. Narzędzia korzystają tylko z ``get``/``post``
klienta (REST API v2 Jiry i REST API Confluence), więc działają z atlassian-python-api 4 i 5.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from langchain_core.tools import BaseTool, ToolException

SYSTEMS = ("jira", "confluence")

# Domyślny limit znaków treści oddawanej modelowi (lokalne modele mają małe okno).
DEFAULT_LIMIT = 8000

FALSE_VALUES = {"0", "false", "no", "nie", "off"}
TRUE_VALUES = {"1", "true", "yes", "tak", "on"}


class MissingConfig(ToolException):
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


def verify_ssl(system: str) -> bool:
    """``False``, gdy ``<SYSTEM>_VERIFY_SSL`` wyłącza sprawdzanie certyfikatu."""
    value = os.environ.get(f"{system.upper()}_VERIFY_SSL", "").strip().lower()
    return value not in FALSE_VALUES


def _network() -> Any:
    """Sekcja [network] z konfiguracji DIY albo ``None`` (bez DIY lub bez ustawień)."""
    try:
        from diy_agent_toolkit.core import config

        config.load_env_files()
        network = config.load_settings().network
    except Exception:
        return None
    if network is None or network.is_default:
        return None
    return network


def _proxy_url(proxy: str, auth: tuple[str, str] | None) -> str:
    if not auth:
        return proxy
    parts = urlsplit(proxy)
    user, password = (quote(v, safe="") for v in auth)
    return urlunsplit(parts._replace(netloc=f"{user}:{password}@{parts.netloc}"))


def connection_kwargs(system: str) -> dict[str, Any]:
    """Argumenty połączenia dla klienta atlassian-python-api (``verify_ssl``, ``proxies``).

    - ``verify_ssl``: ``False`` przy ``<SYSTEM>_VERIFY_SSL=false``, ścieżka ``ca_bundle``
      z sekcji [network] DIY, a przy ``system_certs`` bez ``ca_bundle`` magazyn systemowy.
    - ``proxies``: serwery Jira/Confluence są zwykle wewnętrzne, więc proxy z [network] DIY
      jest używane tylko przy ``<SYSTEM>_USE_PROXY=true``. Bez tego działają zwykłe
      zmienne HTTPS_PROXY/NO_PROXY.
    """
    network = _network()
    kwargs: dict[str, Any] = {}
    if not verify_ssl(system):
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        kwargs["verify_ssl"] = False
    elif network is not None and network.ca_bundle:
        kwargs["verify_ssl"] = os.path.expanduser(network.ca_bundle)
    elif network is not None and network.system_certs:
        import truststore

        truststore.inject_into_ssl()
    use_proxy = os.environ.get(f"{system.upper()}_USE_PROXY", "").strip().lower()
    if network is not None and network.proxy and use_proxy in TRUE_VALUES:
        url = _proxy_url(network.proxy, network.proxy_auth())
        kwargs["proxies"] = {"http": url, "https": url}
    return kwargs


def auth_kwargs(system: str, token: str) -> dict[str, Any]:
    """Logowanie: PAT jako Bearer albo, gdy ustawiono ``<SYSTEM>_USER``, Basic z loginem
    i tokenem jako hasłem (niektóre instancje Confluence przyjmują PAT tylko tak)."""
    user = os.environ.get(f"{system.upper()}_USER", "").strip()
    if user:
        return {"username": user, "password": token}
    return {"token": token}


def _jira() -> Any:
    from atlassian import Jira

    url, token = settings("jira")
    return Jira(url=url, **auth_kwargs("jira", token), **connection_kwargs("jira"))


def _confluence() -> Any:
    from atlassian import Confluence

    url, token = settings("confluence")
    return Confluence(
        url=url, **auth_kwargs("confluence", token), **connection_kwargs("confluence")
    )


FACTORIES: dict[str, Callable[[], Any]] = {"jira": _jira, "confluence": _confluence}


def client(system: str) -> Any:
    """Klient atlassian-python-api dla ``jira`` albo ``confluence``."""
    if system not in FACTORIES:
        raise ValueError(f"nieznany system {system!r}; dozwolone: {', '.join(SYSTEMS)}")
    return FACTORIES[system]()


def base_url(system: str) -> str:
    """Adres serwera do budowania linków (pusty, gdy brak konfiguracji)."""
    return os.environ.get(f"{system.upper()}_URL", "").strip().rstrip("/")


def describe_error(exc: BaseException) -> str:
    """Czytelny opis błędu HTTP z Jiry/Confluence (errorMessages, errors, message)."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    details: list[str] = []
    if response is not None:
        try:
            body = response.json()
        except Exception:
            body = None
        if isinstance(body, dict):
            details += [str(m) for m in body.get("errorMessages") or []]
            details += [f"{k}: {v}" for k, v in (body.get("errors") or {}).items()]
            if body.get("message"):
                details.append(str(body["message"]))
    text = "; ".join(details) or str(exc).strip() or type(exc).__name__
    return f"HTTP {status}: {text}" if status else text


def fail(message: str) -> ToolException:
    """Błąd zwracany modelowi jako wynik narzędzia (zamiast przerywać rozmowę)."""
    return ToolException(message)


def call(action: str, func: Callable[[], Any]) -> Any:
    """Wywołuje API i zamienia błędy sieci/HTTP na ``ToolException`` z opisem."""
    try:
        return func()
    except ToolException:
        raise
    except Exception as exc:
        raise fail(f"{action}: {describe_error(exc)}") from exc


def tool_errors_to_model(tool: BaseTool) -> BaseTool:
    """Błędy ``ToolException`` trafiają do modelu jako treść wyniku, a nie przerywają pracy."""
    tool.handle_tool_error = True
    return tool


def truncate(text: str, limit: int = DEFAULT_LIMIT) -> str:
    """Przycina tekst do ``limit`` znaków z czytelną informacją, ile pominięto."""
    if limit <= 0 or len(text) <= limit:
        return text
    skipped = len(text) - limit
    return f"{text[:limit].rstrip()}\n[... przycięto {skipped} znaków]"


def squeeze(text: str) -> str:
    """Usuwa nadmiarowe puste linie i spacje na końcach linii."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
