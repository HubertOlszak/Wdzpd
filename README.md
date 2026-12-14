# Wdzpd: system do zarządzania wolontariatem i akcjami społecznymi

Projekt grupowy, wspólny dla trzech przedmiotów (Informatyka, semestr 5, Collegium Witelona):

| Przedmiot | Forma | Prowadzący | Co ocenia w projekcie |
|---|---|---|---|
| Projektowanie i programowanie systemów internetowych II (PPSI2) | projekt | mgr inż. K. Rewak | działający i wdrożony system: backend, API, konteneryzacja, testy |
| Projektowanie interfejsów graficznych (PIG) | projekt | mgr inż. K. Piech | projekt w Figmie, design system i biblioteka komponentów użyta w aplikacji |
| Wprowadzenie do zarządzania projektami deweloperskimi (WDZPD) | laboratorium | mgr inż. M. Tracz | proces i dokumentacja: PRD, user stories, sprinty, retrospektywy, ADR-y |

Wymagania prowadzących: [temat (PPSI2)](https://github.com/krzysztofrewak/cwup/blob/main/projects/ppsi2/2026.md#system-do-zarz%C4%85dzania-wolontariatem-i-akcjami-spo%C5%82ecznymi), [zasady PPSI2](https://github.com/krzysztofrewak/cwup/blob/main/projects/ppsi2.md), [zasady PIG](https://github.com/kamilpiech97/cwup-resources/blob/main/INF/2026-2027/s5/pig/zaliczenie-projektowe.md), [szablon WDZPD](https://github.com/collegiumwitelona/INF-s5-WDZPD-wprowadzenie-do-zarzadzania-projektami-deweloperskimi-template).

## Zespół

| Osoba | GitHub |
|---|---|
| Maciej Bułhak | [Bulileusz](https://github.com/Bulileusz) |
| Małgorzata Bułhak | [mbulhak](https://github.com/mbulhak) |
| Jakub Jagaczyński | do uzupełnienia |
| Hubert Olszak | [HubertOlszak](https://github.com/HubertOlszak) |

## Role

Każda osoba ma jedną rolę główną i co najmniej jedną dodatkową. Zadania na kolejne sprinty: [plan pracy](docs/plan-pracy.md).

| Osoba | Rola główna | Role dodatkowe |
|---|---|---|
| Maciej Bułhak | Backend A: rdzeń | Lider techniczny, project manager, devops |
| Hubert Olszak | Backend B: integracje | Product Owner |
| Małgorzata Bułhak | Frontend A: widoki i projekt UI | Scrum Master |
| Jakub Jagaczyński | Frontend B: biblioteka komponentów | Tester |

Skąd taki podział:
- PPSI2 wymaga co najmniej jednej osoby na backend, jednej na frontend i lidera. Role tester, PM i devops są opcjonalne, ale jeśli nikt ich nie ma, odpowiada za nie cały zespół (np. brak wdrożenia bez wskazanego devopsa obciąża wszystkich).
- WDZPD: Product Owner powinien być inną osobą niż Scrum Master.
- PIG: komponenty z biblioteki muszą być użyte w aplikacji z PPSI2, więc PIG robią głównie osoby od frontendu.
- Lider prowadzi też podział zadań i wdrożenie, bo szkielet aplikacji i serwer blokują pracę pozostałych osób.

### Role główne

| Rola | Zakres pracy | PPSI2 | PIG | WDZPD |
|---|---|---|---|---|
| **Backend A: rdzeń** | model danych, konta (e-mail i OAuth), organizacje zatwierdzane przez administratora, akcje, zapisy z listą rezerwową, zatwierdzanie zgłoszeń, rekomendacje akcji | programista backendu; specyfikacja OpenAPI i testy swoich endpointów | dane i endpointy pod ekrany z makiet | diagram ERD, przewodnik po API (autoryzacja) |
| **Backend B: integracje** | obecność i przepracowane godziny, potwierdzenia udziału w PDF z kodem QR, obserwowanie organizacji i powiadomienia, wyszukiwanie na mapie, statystyki organizacji, logi aplikacji dla administratora | programista backendu; testy swoich modułów | — | opis swoich modułów w dokumentacji technicznej |
| **Frontend A: widoki i projekt UI** | projekt w Figmie; w aplikacji strony, formularze, mapa i połączenie z API | programista frontendu | design system i co najmniej 4 ekrany hi-fi (mobile i desktop) ze stanami: pusty widok, ładowanie, błąd, sukces; link do Figmy w README; składa sprawozdanie PIG | persony, dokumentacja użytkownika (przewodnik, FAQ) |
| **Frontend B: biblioteka komponentów** | co najmniej 12 komponentów we wszystkich stanach (domyślny, hover, focus, wyłączony, błąd, ładowanie), Storybook, responsywność i kontrast | programista frontendu; komponenty użyte w widokach | biblioteka komponentów i instrukcja jej uruchomienia w README | — |

### Role dodatkowe

| Rola | Zakres pracy | PPSI2 | PIG | WDZPD |
|---|---|---|---|---|
| **Lider techniczny** | decyzje techniczne, kontakt z prowadzącymi, przegląd i scalanie PR | wymagana rola lidera; składa sprawozdanie PPSI2, pisze opis technologiczny | spójność makiet, biblioteki i aplikacji od strony kodu | Tech Lead: ADR-y, dokumentacja techniczna |
| **Devops** | Docker Compose, CI w GitHub Actions, serwer z HTTPS, domena, `/health`, kopie zapasowe bazy | odpowiada imiennie za wdrożenie; rozdział „instrukcja lokalnego i zdalnego uruchomienia” | — | instrukcja uruchomienia, opis środowiska, strona z dokumentacją i wyrenderowaną specyfikacją OpenAPI |
| **Product Owner** | PRD, user stories z kryteriami akceptacji, backlog i priorytety, odbiór zadań na przeglądzie sprintu | pilnuje, żeby zakres pokrył wymagania tematu; rozdział „opis funkcjonalny” | opis użytkowników i interesariuszy w sprawozdaniu | PRD, user stories, backlog |
| **Project manager** | podział zadań, tablica projektu, pilnowanie terminów | koordynowanie zadań; rozdział „podział obowiązków” | pilnuje regularnej pracy (oceniana jest historia repozytorium i Figmy) | metryki, `GROUP.md`, katalog `zaliczenie/` |
| **Scrum Master** | prowadzenie planowania sprintu, przeglądu i retrospektyw, zgłaszanie przeszkód | — | — | dokumentacja sprintów (zrzuty tablicy i opis), co najmniej 2 retrospektywy |
| **Tester** | strategia testów, testy end-to-end kluczowych scenariuszy, Definition of Done | koordynowanie testów automatycznych | testy stanów komponentów | Definition of Done |

### Obowiązki wspólne

- Testy do własnego kodu i regularne commity, bez dużych zmian tuż przed terminem.
- Własne wnioski w sprawozdaniach PPSI2 i PIG (oba wymagają wniosków od każdej osoby).
- Obecność całego zespołu przy oddaniu projektu na każdym z trzech przedmiotów.
- Każdy umie wyjaśnić swoje decyzje i swój kod; na prezentacji prowadzący pytają poszczególne osoby.

## Stos technologiczny

Propozycja w [ADR-ach](docs/adr/README.md), do zatwierdzenia przez zespół: Django z Django REST Framework, React z TypeScriptem, PostgreSQL z PostGIS, Celery z Redisem, Docker Compose.

## Projekt interfejsu

Link do pliku w Figmie (z prawem podglądu i komentowania dla prowadzącego): [Projekt interfejsu platformy wolontariatu w Figmie](https://www.figma.com/design/4poHa7eTLJUcSht9wN3WhN).

## Dokumentacja

- [Założenia](docs/za%C5%82o%C5%BCenia.md)
- [Decyzje architektoniczne (ADR)](docs/adr/README.md)
- [Event storming](docs/event-storming.md)
- [Plan pracy i sprinty](docs/plan-pracy.md)
