---
name: test-plan-jira
description: Tworzenie Test Planu i Test Case'ów w Jirze na podstawie zgłoszeń Jiry i stron Confluence. Użyj, gdy użytkownik prosi o plan testów, przypadki testowe albo scenariusze testów do zgłoszenia lub wersji.
license: MIT
---

# Test Plan w Jirze

> Szkielet. Szczegółowe reguły i szablon powstaną razem z logiką narzędzi.

## Narzędzia

- `jira_get_issues`: zgłoszenia z Jiry (JQL), opis przycięty do limitu znaków.
- `confluence_get_pages`: strony Confluence jako tekst, przycięte do limitu znaków.
- `jira_create_test_plan`: zapis Test Planu i Test Case'ów. Najpierw zawsze `dry_run=true`,
  pokaż wynik użytkownikowi, zapis dopiero po jego zgodzie.

## Kolejność pracy

1. Ustal z użytkownikiem zakres (JQL albo klucze zgłoszeń, strony Confluence) i rodzaj testów:
   unit, regresja, systemowe, wydajnosciowe albo integracyjne.
2. Czytaj krótkimi porcjami: najpierw lista zgłoszeń, potem pojedyncze strony.
3. Dla każdego wymagania przygotuj przypadki Pozytywny, Negatywny i Graniczny tam, gdzie mają sens.
4. Każdy przypadek ma kroki: akcja, dane wejściowe, oczekiwany wynik.
5. Wywołaj `jira_create_test_plan` z `dry_run=true`, a po akceptacji z `dry_run=false`.
