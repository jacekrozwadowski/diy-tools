# diy-tools

Zbiór pluginów z narzędziami dla [DIY Agent Toolkit](https://github.com/jacekrozwadowski/diy-agent-toolkit).
Repozytorium ma układ marketplace'u pluginów Claude Code, rozszerzony o narzędzia Python
(`tools/`), przepływy (`flows/`) i zależności (`requirements.txt`) czytane przez DIY.
Opis formatu: [docs/format-pluginu.md](docs/format-pluginu.md).

## Pluginy

| Plugin | Opis | Stan |
| --- | --- | --- |
| [jira-testy](plugins/jira-testy/) | Test Plan i Test Case w Jirze z Jiry i Confluence (Server/DC, PAT) | gotowy, przed testem z prawdziwą Jirą |

## Instalacja w DIY

Od DIY 1.3.0:

```
diy plugins add https://github.com/jacekrozwadowski/diy-tools --plugin jira-testy
diy plugins add <ścieżka>\diy-tools --plugin jira-testy --link   # praca na żywo z repo
diy plugins deps jira-testy                                            # zależności z requirements.txt
```

W Claude Code działają części standardowe (skille, agenci, `.mcp.json`):

```
claude plugin marketplace add jacekrozwadowski/diy-tools
claude plugin install jira-testy@diy-tools
```

## Wydanie pluginu

Każdy plugin ma własne wydania z tagiem `<plugin>-v<wersja>`:

1. Podnieś `version` w `plugins/<plugin>/.claude-plugin/plugin.json` i we wpisie w
   `.claude-plugin/marketplace.json`, dopisz sekcję `## [<wersja>]` w `plugins/<plugin>/CHANGELOG.md`.
2. Commit na `main`, potem tag i push: `git tag jira-testy-v0.1.0` i `git push origin jira-testy-v0.1.0`.
3. CI uruchamia testy, sprawdza zgodność wersji z tagiem (`scripts/pack_plugin.py`), pakuje
   plugin do `jira-testy-0.1.0.zip` i tworzy wydanie w GitHub Releases z opisem z CHANGELOG.

Instalacja z wydania: `diy plugins add <adres zipa z wydania>` albo pobrany plik `.zip`.

## Praca nad repo

```
python -m venv .venv
.venv\Scripts\activate            # Windows (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
ruff check .
```

`pyproject.toml` instaluje DIY Agent Toolkit z wydania na GitHubie i zależności wszystkich
pluginów, żeby testy mogły załadować narzędzia tak jak DIY.

Kod (nazwy plików, funkcji, zmiennych, testów) piszemy po angielsku, a opisy (docstringi,
opisy narzędzi, komentarze, komunikaty, dokumentacja) po polsku.

## Licencja

MIT, zob. [LICENSE](LICENSE).
