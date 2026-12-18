---
name: test-plan-jira
description: Tworzenie Test Planu i Test Case'ów w Jirze na podstawie zgłoszeń Jiry i stron Confluence. Użyj, gdy użytkownik prosi o plan testów, przypadki testowe albo scenariusze testów do zgłoszenia, wersji lub strony z wymaganiami.
license: MIT
metadata:
  plugin: jira-testy
---

# Test Plan w Jirze

## Kolejność pracy

1. Ustal z użytkownikiem: projekt Jira (np. ABC), rodzaj testów (tabela niżej), źródła
   (JQL albo klucze zgłoszeń, linki do stron Confluence). Nie zgaduj projektu.
   `assignee` (plan i przypadki) to `owner` zgłoszenia źródłowego z `jira_get_issues`
   (login osoby przypisanej, a gdy brak, twórcy, np. `jan.kowalski`); użytkownikowi
   pokazuj `owner_name`. Gdy brak `owner`, zostaw puste.
2. Czytaj krótko: `jira_get_issues`, potem `confluence_get_pages`. Gdy wynik ma
   `truncated: true`, wybierz z listy `sections` potrzebne nagłówki i pobierz je ponownie
   z `keywords`. Nie pobieraj wszystkiego naraz.
3. Wypisz wymagania (jedno zdanie każde) i do każdego dobierz przypadki.
4. Wywołaj `jira_create_test_plan` z `dry_run: true` i pokaż użytkownikowi podgląd.
5. Zapis (`dry_run: false`) tylko po wyraźnej zgodzie użytkownika. Po zapisie podaj klucz
   i link Test Planu oraz listę błędów, jeśli są.

## Rodzaje testów (`test_type`)

| Wartość | Na czym się skupić |
| --- | --- |
| `unit` | pojedyncza funkcja lub komponent; dane wejściowe, wartości brzegowe, wyjątki |
| `regresja` | dotychczasowe funkcje po zmianie; główne ścieżki użytkownika i znane błędy |
| `systemowe` | cały proces od początku do końca w gotowym systemie, role i uprawnienia |
| `wydajnosciowe` | czas odpowiedzi, liczba użytkowników, wolumen danych; w `expected` liczby i progi |
| `integracyjne` | wymiana danych między systemami, API, formaty, błędy i niedostępność drugiej strony |

Rodzaj testów trafia do etykiety planu (np. `Regresja`); narzędzie dodaje ją samo.

## Pokrycie

- Do każdego wymagania: co najmniej jeden przypadek `Pozytywny`.
- `Negatywny` dla błędnych danych, braku uprawnień, niedostępnych usług.
- `Graniczny` dla limitów: min, max, max+1, puste pole, długość tekstu, daty graniczne.
- Najwyżej 10 przypadków w jednym wywołaniu. Przy większym zakresie podziel na kilka planów.
- Nie wymyślaj wymagań, których nie ma w źródłach. Brakujące informacje wypisz w opisie planu.

## Nazewnictwo

Te reguły można zmienić tylko tutaj (narzędzie nie narzuca nazw).

- Test Plan: `[<rodzaj>] <obszar> – <źródło>`, np. `[regresja] Logowanie – ABC-123`
  albo `[systemowe] Eksport raportów – wersja 1.2`.
- Test Case: `<obszar>: <warunek> – <oczekiwany efekt>`, np.
  `Logowanie: hasło krótsze niż 8 znaków – komunikat o błędzie`. Do 120 znaków.
- Opis planu: zakres, źródła (klucze zgłoszeń, tytuły stron), założenia, czego nie testujemy.
- Opis przypadku: cel i warunki wstępne (dane, rola użytkownika, stan systemu).

## Kroki

- Jeden krok = jedna czynność testera (`action`).
- `input`: konkretne dane (wartości, pliki, parametry); pusty tekst, gdy brak danych.
- `expected`: sprawdzalny wynik (komunikat, stan, wartość, czas). Nie pisz „działa poprawnie”.

## Przykład wywołania

```json
{
  "project": "ABC",
  "summary": "[regresja] Logowanie – ABC-123",
  "description": "Zakres: logowanie hasłem (ABC-123). Źródła: ABC-123, strona Wymagania logowania.",
  "test_type": "regresja",
  "assignee": "jan.kowalski",
  "dry_run": true,
  "cases": [
    {
      "summary": "Logowanie: poprawny login i hasło – otwiera się pulpit",
      "description": "Konto aktywne, użytkownik wylogowany.",
      "type": "Pozytywny",
      "steps": [
        {"action": "Otwórz stronę logowania", "input": "", "expected": "Widoczny formularz logowania"},
        {"action": "Wpisz dane i zatwierdź", "input": "jan.kowalski / Haslo123!", "expected": "Pulpit użytkownika"}
      ]
    },
    {
      "summary": "Logowanie: hasło 7 znaków – komunikat o minimalnej długości",
      "description": "Wymaganie: hasło ma co najmniej 8 znaków.",
      "type": "Graniczny",
      "steps": [
        {"action": "Wpisz dane i zatwierdź", "input": "jan.kowalski / Abc123!", "expected": "Komunikat: hasło musi mieć co najmniej 8 znaków"}
      ]
    }
  ]
}
```
