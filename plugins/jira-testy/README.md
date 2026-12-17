# jira-testy

Plugin do DIY Agent Toolkit: na podstawie zgłoszeń Jiry i stron Confluence przygotowuje
Test Plan i Test Case'y i zapisuje je w Jirze przez API. Działa z Jirą i Confluence
Server/Data Center z Personal Access Token (PAT). Przeznaczony dla modelu lokalnego.

Wymaga DIY 1.3 (`diy plugins add`). **Stan: szkielet.** Narzędzia mają opisy i parametry, ale zgłaszają `NotImplementedError`.

## Zawartość

| Element | Ścieżka | Opis |
| --- | --- | --- |
| Narzędzie | `tools/jira_read.py` | `jira_get_issues` (odczyt) |
| Narzędzie | `tools/confluence_read.py` | `confluence_get_pages` (odczyt, przycinanie) |
| Narzędzie | `tools/jira_write.py` | `jira_create_test_plan` (`risky=True`, domyślnie dry-run) |
| Wspólny kod | `tools/_client.py` | konfiguracja, klient, przycinanie |
| Skill | `skills/test-plan-jira/` | reguły tworzenia planu |
| Zależności | `requirements.txt` | `atlassian-python-api` |

## Konfiguracja

Adresy i tokeny tylko w `~/.diy/.env` (albo w magazynie haseł przez `diy keys set`),
nigdy w repozytorium:

```
JIRA_URL=https://jira.example.com
JIRA_PAT=...
CONFLUENCE_URL=https://confluence.example.com
CONFLUENCE_PAT=...
```
