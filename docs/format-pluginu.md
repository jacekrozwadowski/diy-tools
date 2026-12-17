# Format pluginu diy-tools

Repozytorium jest **marketplace'em pluginów w formacie Claude Code** z rozszerzeniami
DIY Agent Toolkit. Te same katalogi czyta Claude Code (części standardowe) i
`diy plugins add` (części standardowe + rozszerzenia DIY). Claude Code nieznane
katalogi pomija, więc rozszerzenia niczego w nim nie psują.

Wersja formatu: **1** (2026-12-17).

## Układ repozytorium

```
.claude-plugin/marketplace.json     spis pluginów (standard Claude Code)
plugins/<plugin>/                   jeden katalog na plugin
docs/, tests/, pyproject.toml       tylko dla repo (testy, CI); nie są częścią pluginów
```

`marketplace.json`: wymagane `name`, `owner.name`, `plugins[]`. Każdy wpis ma `name`
(taka sama jak w `plugin.json`), `source` jako ścieżkę względną od katalogu głównego
(`./plugins/<plugin>`, bez `..`), `description` i `version`.

## Układ pluginu

```
plugins/<plugin>/
  .claude-plugin/plugin.json        WYMAGANY. Standard Claude Code.
  skills/<skill>/SKILL.md           standard (agentskills.io); name = nazwa katalogu
  agents/<agent>.md                 standard Claude Code; DIY pomija nazwy narzędzi CC, mcp__srv__x → srv__x,
                                    rozszerzenia DIY we frontmatter: skills, subagents, approve, read_only, profile
  agents/<agent>.toml               ROZSZERZENIE DIY: agent w formacie .diy/agents
  .mcp.json                         standard: {"mcpServers": {...}}; zmienne ${CLAUDE_PLUGIN_ROOT},
                                    ${CLAUDE_PLUGIN_DATA}, ${DIY_PYTHON} (Python, w którym działa DIY)
  tools/*.py                        ROZSZERZENIE DIY: narzędzia Python
  flows/*.yaml                      ROZSZERZENIE DIY: przepływy (format jak .diy/flows)
  requirements.txt                  ROZSZERZENIE DIY: zależności pip narzędzi z tools/
  README.md                         opis, konfiguracja (zmienne środowiska)
```

Każdy element poza `plugin.json` jest opcjonalny.

### plugin.json

Tylko pola standardu Claude Code: `name` (kebab-case, wymagane, = nazwa katalogu), `version`,
`description`, `author.name`, `license`, `keywords`, opcjonalnie `skills`/`agents`/`mcpServers` jak w CC. Rozszerzenia DIY wynikają z obecności katalogów,
a nie z dodatkowych pól (Claude Code ostrzega o nieznanych polach).

### tools/ (rozszerzenie DIY)

Wymaga DIY 1.3. Każdy plugin ładuje się jako osobny pakiet Pythona:

- narzędziem jest każdy obiekt `BaseTool` na poziomie modułu, zwykle funkcja z
  `@tool` z `diy_agent_toolkit` (`risky=True` = zgoda w czacie, `mcp=False` = ukryte przed `diy mcp`);
- pliki zaczynające się od `_` lub `test_` oraz `conftest.py` nie są skanowane;
- wspólny kod trzymamy w plikach `_*.py` i importujemy **względnie**: `from ._client import x`
  (import bez kropki działa, ale DIY ostrzega o możliwej kolizji);
- pakiety pluginów są od siebie odizolowane, więc wspólne moduły różnych pluginów mogą mieć
  te same nazwy (`_client.py`), a pliki w `tools/` nie zasłaniają pakietów z PyPI;
- **nazwy narzędzi są unikalne w całym repo** i mają prefiks systemu (`jira_`, `confluence_`);
- `tools/test_*.py` to testy bez sieci w stylu `diy tools test` (opcjonalnie).

### requirements.txt (rozszerzenie DIY)

Zależności narzędzi w PEP 508, tylko pakiety z gotowymi wheelami (N-02). Komentarze `#`
dozwolone. Instaluje je `diy plugins deps <plugin>`. Testy repo pilnują, żeby każda
pozycja była też w `pyproject.toml`.

### flows/ (rozszerzenie DIY)

Pliki `*.yaml` w formacie przepływów DIY (`.diy/flows`). Kroki odwołują się do narzędzi
pluginu po nazwie.

## Polecenia DIY (1.3)

```
diy plugins add <git-url|zip|folder> [--plugin X] [--link] [-g]
diy plugins list | remove | update | deps <plugin>
```

## Język

Kod po angielsku: nazwy plików, modułów, funkcji, klas, zmiennych, parametrów narzędzi
i testów. Opisy po polsku: docstringi, opisy narzędzi i parametrów (widzi je model),
komentarze, komunikaty błędów, skille i dokumentacja. Wartości danych przekazywane do
Jiry (np. etykiety, typy przypadków) zostają takie, jakich wymaga Jira.

## Sekrety

Adresy firmowe i tokeny wyłącznie w zmiennych środowiska (`~/.diy/.env` albo `diy keys set`).
Plugin opisuje potrzebne zmienne w swoim README. W repo tylko `example.com`.

## Nowy plugin

1. `plugins/<nazwa>/.claude-plugin/plugin.json` i wpis w `.claude-plugin/marketplace.json`.
2. Narzędzia w `tools/`, zależności w `requirements.txt` i w `pyproject.toml`.
3. `pytest` (testy struktury sprawdzają manifesty, skille, nazwy i ładowanie narzędzi przez DIY).
