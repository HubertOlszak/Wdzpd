# Plan pracy

Stan na 2026-12-14. Role i ich zakres opisuje [README](https://github.com/HubertOlszak/Wdzpd#role). Zadania z tego planu są na [tablicy projektu](https://github.com/users/Bulileusz/projects/1) jako issues przypisane do osób; tablica jest źródłem prawdy o stanie prac.

## Terminy

| Data | Co |
|---|---|
| 19–20.12 | zjazd: zajęcia z PIG, WDZPD i PPSI2, cały zespół na uczelni; przegląd sprintu 1 i retrospektywa 1 |
| 16.01 | ostatnie zajęcia z PIG; ostateczny termin zaliczenia WDZPD, obecny cały zespół |
| 17.01 | ostatnie zajęcia z PPSI2 |

Aplikacja ma być wdrożona, a dokumenty kompletne do **15.01**. PIG obniża ocenę za pracę zrobioną jednorazowo tuż przed terminem, więc każdy commituje i aktualizuje Figmę na bieżąco.

## Sprinty

| Sprint | Daty | Cel | Retrospektywa |
|---|---|---|---|
| 1 | 15.12–20.12 | fundament: szkielet aplikacji, wdrożony szkielet, design system w Figmie, PRD i backlog | 20.12, na uczelni |
| 2 | 21.12–04.01 | główny przepływ: konta, organizacje, akcje, zapisy, obecność, PDF; ekrany hi-fi; biblioteka komponentów | 04.01, online |
| 3 | 05.01–14.01 | pozostałe funkcje, testy end-to-end, dokumentacja, sprawozdania | 14.01, online |
| — | 15.01 | zamrożenie zmian, próba prezentacji online | — |

## Sprint 1 (15.12–20.12)

### Maciej (lider, project manager, devops, backend A)

- [ ] Szkielet repozytorium: `backend/` (Django, Django REST Framework, specyfikacja OpenAPI pod `/docs`), `frontend/` (React, TypeScript, Vite), `docker-compose.yml` (PostgreSQL z PostGIS), GitHub Actions z testami obu części. Do **17.12**.
- [ ] README: instrukcja lokalnego uruchomienia. Do 17.12.
- [ ] Tablica projektu w GitHub Projects, issues z tego planu przypisane do osób. Do 18.12.
- [ ] Wdrożenie szkieletu na serwerze z HTTPS. Do 20.12.
- [ ] ADR-y: zmiana statusów na „Zaakceptowana” po przeglądzie na labie WDZPD. 20.12.
- [ ] Start backendu A: model danych (ERD), rejestracja e-mailem.

### Hubert (Product Owner, backend B)

- [ ] Ustawienia, które w repozytorium na koncie osobistym może zmienić tylko właściciel: dodanie Jakuba jako współpracownika, ochrona gałęzi `main` (scalanie przez PR). Do **15.12**.
- [ ] PRD na podstawie [założeń](za%C5%82o%C5%BCenia.md), według szablonu z laboratorium WDZPD. Do 19.12.
- [ ] User stories z kryteriami akceptacji dla głównego przepływu (rejestracja, organizacja, akcja, zapis, obecność, potwierdzenie), uporządkowane w backlogu według priorytetu. Do 20.12, przegląd na labie WDZPD.

### Małgorzata (frontend A, projekt UI, Scrum Master)

- [ ] Plik projektu w Figmie z dostępem do podglądu i komentowania dla prowadzącego; link w README. Do **16.12**.
- [ ] Design system: paleta z kolorami semantycznymi, typografia, odstępy, pierwsze komponenty Figmy. Do 19.12, zajęcia z PIG.
- [ ] Wireframe'y 4 kluczowych ekranów: lista akcji z mapą, szczegóły akcji z zapisem, profil wolontariusza, panel organizatora. Do 20.12.
- [ ] Persony (2–3) według szablonu z laboratorium WDZPD. Do 20.12.
- [ ] Retrospektywa 1 i opis sprintu 1 (zrzut tablicy i krótki opis). 20.12.

### Jakub (frontend B, tester)

- [ ] Login GitHub przekazany zespołowi; uruchomienie projektu lokalnie według README. Do 18.12.
- [ ] Lista co najmniej 12 komponentów biblioteki uzgodniona z Małgorzatą, np. przycisk, pole tekstowe, lista wyboru, pole wyboru, karta akcji, etykieta statusu, okno modalne, powiadomienie, zakładki, paginacja, awatar, wskaźnik ładowania, pusty widok. Do 19.12.
- [ ] Storybook w `frontend/` i pierwsze dwa komponenty we wszystkich stanach. Do 20.12.
- [ ] Definition of Done i strategia testów (co testujemy jednostkowo, co end-to-end). Do 20.12, przegląd na labie WDZPD.

## Sprint 2 (21.12–04.01)

| Osoba | Zadania |
|---|---|
| Maciej | logowanie przez Google i JWT; organizacje z zatwierdzaniem przez administratora; akcje (tworzenie, edycja, statusy); zapisy z listą rezerwową; zatwierdzanie i odrzucanie zgłoszeń; dokumentacja na GitHub Pages ze specyfikacją OpenAPI |
| Hubert | oznaczanie obecności i przepracowane godziny; historia aktywności wolontariusza; potwierdzenie udziału w PDF z kodem QR; user stories na sprint 3 |
| Małgorzata | 4 ekrany hi-fi w wersji mobile i desktop ze stanami (pusty widok, ładowanie, błąd, sukces); widoki logowania i rejestracji, listy i szczegółów akcji; retrospektywa 2 i opis sprintu 2 |
| Jakub | 12 komponentów w Storybooku we wszystkich stanach; testy komponentów; pierwsze testy end-to-end (rejestracja, zapis na akcję) w CI |

## Sprint 3 (05.01–14.01)

| Osoba | Zadania |
|---|---|
| Maciej | rekomendacje akcji; panel administratora (użytkownicy, organizacje, logi aplikacji); instrukcja zdalnego uruchomienia; składanie sprawozdania PPSI2 |
| Hubert | wyszukiwanie akcji z filtrami i na mapie; obserwowanie organizacji i powiadomienia; statystyki organizacji; opis funkcjonalny do sprawozdania PPSI2 |
| Małgorzata | widoki profilu, panelu organizatora i mapy; dokumentacja użytkownika (przewodnik, FAQ); składanie sprawozdania PIG; retrospektywa 3 |
| Jakub | testy end-to-end kluczowych scenariuszy; poprawki komponentów po testach; opis biblioteki do sprawozdania PIG |
| wszyscy | własne wnioski do sprawozdań PPSI2 i PIG; dokumenty w katalogu `zaliczenie/`; próba prezentacji 15.01 |
