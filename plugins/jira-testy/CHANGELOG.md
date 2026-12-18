# Zmiany w pluginie jira-testy

Wydania mają tagi `jira-testy-v<wersja>`; wersja musi zgadzać się z `plugin.json`.

## [0.1.0] - 2026-12-18

Pierwsze wydanie, sprawdzone z Jirą i Confluence Server/DC.

- `jira_get_issues`: zgłoszenia po JQL albo kluczach, przycięte opisy, osoba odpowiedzialna
  (`owner`: assignee, a gdy brak, creator).
- `confluence_get_pages`: strony po linku, ID albo tytule; Markdown bez obrazów i makr,
  sekcje, słowa kluczowe, twardy limit znaków.
- `jira_create_test_plan`: Test Plan i Test Case'y (etykieta z rodzajem testów, assignee,
  kroki w polu niestandardowym), domyślnie podgląd `dry_run`.
- Skill `test-plan-jira` i przepływ `jira-test-plan`.
- Logowanie PAT (Bearer) albo login + PAT (`<SYSTEM>_USER`), certyfikat z `[network]` DIY.
