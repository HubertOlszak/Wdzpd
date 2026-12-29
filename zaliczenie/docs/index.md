---
slug: /
sidebar_label: Strona główna
---

# Dokumentacja projektu Wdzpd

System do zarządzania wolontariatem i akcjami społecznymi: łączy wolontariuszy z organizacjami, obsługuje zapisy na akcje i potwierdza udział. To projekt grupowy z Informatyki w Collegium Witelona. Kod, zespół i podział ról są w [repozytorium na GitHubie](https://github.com/HubertOlszak/Wdzpd).

## Produkt i projekt

Co budujemy, dla kogo i w jakiej kolejności.

- [Założenia](założenia.md): role, funkcje i wymagania niefunkcjonalne
- [Persony](persony.md): wolontariuszka i organizator akcji
- [Event storming](event-storming.md): procesy, zdarzenia i gorące punkty
- [Plan pracy](plan-pracy.md): terminy, sprinty i zadania; bieżący stan jest na [tablicy projektu](https://github.com/users/Bulileusz/projects/1)

## Dokumentacja techniczna

Jak system jest zbudowany i jak go uruchomić.

- [Uruchomienie i praca z kodem](https://github.com/HubertOlszak/Wdzpd#uruchomienie-lokalne): instrukcja w README repozytorium
- [Serwer](serwer.md): uruchomienie od zera, kopie zapasowe i odtwarzanie danych
- [Model danych](model-danych.md): diagram ERD i decyzje w modelu
- [Decyzje architektoniczne (ADR)](adr/README.md): wybrane technologie z uzasadnieniem

## Dokumentacja API

Jak korzystać z REST API.

- [Przewodnik po API](api/przewodnik.md): konta, logowanie, tokeny, błędy i stronicowanie
- [Specyfikacja OpenAPI](https://hubertolszak.github.io/Wdzpd/api/specyfikacja/): wszystkie endpointy, z aktualnego kodu
