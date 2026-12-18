# jira-testy

Plugin do DIY Agent Toolkit: na podstawie zgłoszeń Jiry i stron Confluence przygotowuje
Test Plan i Test Case'y i zapisuje je w Jirze przez API. Działa z Jirą i Confluence
Server/Data Center z Personal Access Token (PAT). Przeznaczony dla modelu lokalnego,
więc wszystko, co trafia do modelu, jest odchudzone i przycięte.

Wymaga DIY 1.3 (`diy plugins add`, `diy plugins deps jira-testy`).
**Stan:** narzędzia, skill i przepływ gotowe; czekają na test z prawdziwą Jirą.

## Narzędzia

| Narzędzie | Zgoda | Co robi |
| --- | --- | --- |
| `jira_get_issues` | nie | Zgłoszenia po JQL albo kluczach (`ABC-1, ABC-2`): typ, status, tytuł, przycięty opis, opcjonalnie dodatkowe pola (`extra_fields`). Przy wielu zgłoszeniach dalsze opisy są pomijane (`descriptions_skipped`). |
| `confluence_get_pages` | nie | Strony po linku (`/pages/<id>`, `pageId=`, `/display/PRZESTRZEŃ/Tytuł`, krótki `/x/...`), ID, `PRZESTRZEŃ:Tytuł` albo tytule. Treść jako Markdown bez obrazów i makr technicznych; `keywords` zostawia tylko pasujące sekcje, `max_chars` to twardy limit. |
| `jira_create_test_plan` | tak | Test Plan i podpięte pod niego Test Case'y. Domyślnie `dry_run`: tylko podgląd. Przypadki są sprawdzane przed zapisem, błąd jednego przypadku nie zatrzymuje pozostałych. |

Błędy (brak konfiguracji, HTTP, zły JQL, złe dane) wracają do modelu jako treść wyniku,
więc model może je poprawić albo wyjaśnić użytkownikowi.

## Skill i przepływ

- Skill `test-plan-jira`: kolejność pracy, rodzaje testów, pokrycie (Pozytywny, Negatywny,
  Graniczny), nazewnictwo planu i przypadków, zasady kroków i przykład JSON dla modelu.
- Przepływ `jira-test-plan`: krótkie kroki pod model lokalny. Kod pobiera zgłoszenia
  i strony, agent (bez narzędzi, ze skillem) pisze przypadki jako JSON, kod robi podgląd,
  a zapis tylko z `save=true`.

```
diy run jira-test-plan --input project=ABC --input test_type=regresja --input jql="ABC-1, ABC-2"
diy run jira-test-plan --input project=ABC --input test_type=systemowe --input pages=https://confluence.example.com/x/AbCd --input keywords="logowanie, hasło"
# po obejrzeniu podglądu ten sam przebieg z zapisem:
diy run jira-test-plan ... --input save=true
```

Przy `save=true` agent pisze przypadki od nowa, więc zapisany plan może się trochę różnić
od podglądu. Jeśli to przeszkadza, zapisz plan w czacie: podgląd i zapis tego samego JSON-a.

## Konfiguracja

Adresy i tokeny tylko w `~/.diy/.env` (albo w magazynie haseł przez `diy keys set`),
nigdy w repozytorium:

```
JIRA_URL=https://jira.example.com
JIRA_PAT=...
CONFLUENCE_URL=https://confluence.example.com
CONFLUENCE_PAT=...
# Gdy Confluence przyjmuje PAT tylko jako hasło (logowanie Basic):
# CONFLUENCE_USER=twoj.login
# Opcjonalnie dla certyfikatów self-signed:
# JIRA_VERIFY_SSL=false
# CONFLUENCE_VERIFY_SSL=false
```

Certyfikat firmowy (`ca_bundle`) jest brany z sekcji `[network]` w `~/.diy/config.toml`.
Proxy z `[network]` nie jest domyślnie używane, bo Jira i Confluence są zwykle w sieci
wewnętrznej; włącza je `JIRA_USE_PROXY=true` / `CONFLUENCE_USE_PROXY=true`.

Pola Jiry (opcjonalnie, wartości domyślne w nawiasach):

| Zmienna | Znaczenie |
| --- | --- |
| `JIRA_TEST_PLAN_ISSUE_TYPE` | typ zgłoszenia planu (`Test Plan`) |
| `JIRA_TEST_CASE_ISSUE_TYPE` | typ zgłoszenia przypadku (`Test Case`) |
| `JIRA_TEST_LABELS` | dodatkowe etykiety planu i przypadków po przecinku (brak) |
| `JIRA_TEST_ASSIGNEE` | domyślny login osoby przypisanej do planu (brak) |
| `JIRA_TEST_PRIORITY` | priorytet (`Low`) |
| `JIRA_TEST_CASE_TYPE_FIELD` | pole typu przypadku (`customfield_10411`) |
| `JIRA_TEST_CASE_TYPE_AS_OPTION` | `true`: typ wysyłany jako `{"value": ...}` (pole wyboru) |
| `JIRA_TEST_STEPS_FIELD` | pole tabeli kroków (`customfield_10208`) |

Test Plan dostaje etykietę z rodzajem testów (`Unit`, `Regresja`, `Systemowe`,
`Wydajnosciowe`, `Integracyjne`) i `assignee`: osobę przypisaną do zgłoszenia źródłowego, a gdy jej brak, jego twórcę
(`jira_get_issues` zwraca ją jako `owner` = login i `owner_name` = nazwa wyświetlana;
w przepływie z pierwszego zgłoszenia z `jql`, w czacie podaje ją model), parametr
`assignee` albo `JIRA_TEST_ASSIGNEE`. Ten sam `assignee` dostają Test Case'y. Test Case ma tę samą etykietę, `parent` = klucz planu,
typ `Pozytywny`/`Negatywny`/`Graniczny` i kroki (Action, Input, Expected result).

## Pliki

| Plik | Zawartość |
| --- | --- |
| `tools/jira_read.py` | `jira_get_issues` |
| `tools/confluence_read.py` | `confluence_get_pages`, rozpoznawanie linków |
| `tools/jira_write.py` | `jira_create_test_plan` |
| `tools/_client.py` | konfiguracja, sesja HTTP (proxy, certyfikaty), błędy, przycinanie |
| `tools/_confluence_text.py` | XHTML Confluence → Markdown, sekcje, filtr słów kluczowych |
| `tools/_test_plan.py` | walidacja przypadków (Pydantic) i pola Jiry |
| `skills/test-plan-jira/` | reguły tworzenia planu |
| `flows/jira-test-plan.yaml` | przepływ: odczyt, przypadki, podgląd, zapis |
