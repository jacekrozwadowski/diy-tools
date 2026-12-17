# diy-tools

Zbiór pluginów z narzędziami dla [DIY Agent Toolkit](https://github.com/jacekrozwadowski/diy-agent-toolkit).
Repozytorium ma układ marketplace'u pluginów Claude Code, rozszerzony o narzędzia Python
(`tools/`), przepływy (`flows/`) i zależności (`requirements.txt`) czytane przez DIY.
Opis formatu: [docs/format-pluginu.md](docs/format-pluginu.md).

## Pluginy

| Plugin | Opis | Stan |
| --- | --- | --- |
| [jira-testy](plugins/jira-testy/) | Test Plan i Test Case w Jirze z Jiry i Confluence (Server/DC, PAT) | narzędzia gotowe, skill i przepływ w toku |

## Instalacja w DIY

Od DIY 1.3 (w przygotowaniu):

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
