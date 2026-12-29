# ADR-009: Wdrożenie w Docker Compose na VPS, CI w GitHub Actions

- **Status:** Zaakceptowana (2026-12-26)
- **Data:** 2026-11-20
- **Autorzy:** Maciej Bułhak

---

## 1. Kontekst

- Wdrożenie w kontenerach (Docker, docker-compose), osobno frontend, backend i baza danych; konfiguracja przez zmienne środowiskowe (3.10).
- CI/CD z automatycznym uruchamianiem testów i lintera (3.10); testy jednostkowe, integracyjne i E2E kluczowych scenariuszy.
- PPSI2: projekt skonteneryzowany, z testami automatycznymi; na zaliczeniu prezentujemy działającą i wdrożoną aplikację.
- HTTPS (3.1), endpoint `/health` (3.7), cykliczne kopie zapasowe z procedurą odtworzenia (3.6).
- Frontend i backend w jednej domenie, żeby działało ciasteczko z refresh tokenem ([ADR-005](005-uwierzytelnianie-jwt-i-google.md)).
- Brak budżetu.

---

## 2. Rozważane opcje

### Opcja 1: Jeden VPS z Docker Compose i Caddy jako reverse proxy z automatycznym HTTPS

Serwer np. z kredytów dla studentów (GitHub Student Developer Pack).

- **Zalety:**
  - [+] Ten sam `docker-compose.yml` co lokalnie, więc najmniej różnic między środowiskami.
  - [+] Pełna kontrola: PostGIS, wolumeny na pliki PDF, cykliczne kopie bazy.
  - [+] Caddy sam pobiera i odnawia certyfikaty Let's Encrypt.
- **Wady:**
  - [-] Utrzymanie serwera (aktualizacje, firewall, kopie) spada na zespół.
  - [-] Potrzebna domena z subdomenami `app.` i `api.`.

### Opcja 2: Platforma PaaS (np. Render, Railway, Fly.io)

- **Zalety:**
  - [+] Wdrożenie prosto z repozytorium, bez administrowania serwerem.
- **Wady:**
  - [-] Darmowe plany usypiają usługi albo mają limity; PostGIS i trwałe wolumeny nie wszędzie są dostępne.
  - [-] Konfiguracja inna niż lokalny docker-compose.

### Opcja 3: Azure for Students (kontenery w App Service, Azure Database for PostgreSQL)

- **Zalety:**
  - [+] Kredyt dla studentów; zarządzana baza z kopiami zapasowymi i rozszerzeniem PostGIS.
- **Wady:**
  - [-] Wiele usług do skonfigurowania w portalu, kredyt jest ograniczony i łatwo go przekroczyć przy złej konfiguracji.

---

## 3. Decyzja

**Wybieramy VPS z Docker Compose (kontenery: `frontend` z nginx, `backend`, `worker` i `beat` z Celery, `redis`, `db` z PostGIS, `caddy`) oraz CI w GitHub Actions. Obrazy buduje serwer.**

Wybrane usługi (oferty sprawdzone 2026-12-26):
- serwer: maszyna wirtualna x86 z 4 GB pamięci, opłacana z kredytu Azure for Students. Używamy jej jak zwykłego VPS-a, bez innych usług Azure;
- domena: Name.com z GitHub Student Developer Pack, darmowa przez rok;
- kopie zapasowe: Azure Blob Storage w tej samej subskrypcji, ale w osobnej grupie zasobów i innym regionie niż serwer. Koszt to najwyżej kilkadziesiąt centów miesięcznie, a dzięki tożsamości zarządzanej na serwerze nie ma hasła do magazynu.

Potok CI dla każdego pull requesta:
- backend: Ruff (lint i formatowanie), testy jednostkowe i integracyjne w pytest-django na bazie PostGIS uruchomionej jako usługa w GitHub Actions;
- frontend: ESLint, sprawdzenie typów, testy (Vitest), budowanie aplikacji i Storybooka;
- testy E2E kluczowych scenariuszy (Playwright) na złożonym środowisku z docker-compose.

Po scaleniu do `main` serwer sam pobiera najnowszy commit z zielonym CI, buduje obrazy i je uruchamia, a przy błędzie wraca do poprzedniej wersji. GitHub Actions tylko sprawdza z zewnątrz, czy nowa wersja działa.

> **Zmiana (2026-12-28):** pierwotnie obrazy miały trafiać do GitHub Container Registry, a GitHub Actions miało wdrażać je przez SSH. Zmieniliśmy to, bo repozytorium jest na koncie osobistym, a wtedy tylko jego właściciel może:
> - udostępnić paczki z GHCR, które na początku są prywatne;
> - ograniczyć sekrety wdrożenia do gałęzi `main`. Bez tego klucz SSH do serwera mogłaby odczytać każda gałąź w repozytorium.
>
> Gdy serwer sam pobiera zmiany, sekrety w GitHubie i dodatkowy dostęp do serwera nie są potrzebne.

---

## 4. Uzasadnienie

Lokalnie i tak uruchamiamy system przez docker-compose, więc wdrożenie tego samego pliku na serwerze to najkrótsza droga do spełnienia 3.10 i do prezentacji na PPSI2. PaaS oszczędza administrację, ale darmowe plany usypiają aplikację i różnie wspierają PostGIS. Azure daje zarządzaną bazę, ale to dużo konfiguracji i ryzyko wyczerpania kredytu.

Sam serwer w Azure for Students nie wymaga karty, a gdy kredyt się skończy, Azure wyłącza maszynę, zamiast naliczać opłaty. Darmowy serwer z wystarczającą pamięcią w Oracle Cloud jest tylko na ARM, a obraz `postgis/postgis` działa wyłącznie na x86. DigitalOcean nie ma już w GitHub Student Developer Pack.

---

## 5. Konsekwencje

### Pozytywne
- Jedno źródło konfiguracji środowisk: `docker-compose.yml` z plikiem `.env`.
- Każdy pull request jest sprawdzony testami i linterem przed scaleniem.

### Negatywne
- Budowanie obrazów obciąża serwer, na którym działa aplikacja, a nowy commit serwer zauważa dopiero po maksymalnie 2 minutach.
- Kredyt wystarcza na kilka tygodni ciągłej pracy, więc po zaliczeniach serwer wyłączamy albo przenosimy. Domena po roku jest płatna, dlatego automatyczne odnawianie ma być wyłączone.
- Ktoś musi utrzymywać serwer. Mitygacja: przypisana rola devopsa (PPSI2 rozlicza z wdrożenia osobę o tej roli, a bez niej cały zespół).

### Neutralne (zadania)
- Ochrona gałęzi `main`: scalanie tylko przez pull request z zielonym CI (checklista startu projektu z WDZPD).
- Kopie: nocny `pg_dump` i kopia wolumenu z plikami poza serwer; procedura odtworzenia jest w [dokumentacji serwera](../serwer.md).
- Jeśli domena z Name.com nie będzie gotowa na czas, tymczasowo używamy darmowej subdomeny `dedyn.io` (deSEC). Zmiana domeny to nowa wartość `DOMAIN` w `.env` na serwerze, nowe rekordy DNS i nowy adres przekierowania w Google.
- Dostawca SMTP: [ADR-007](007-zadania-w-tle-celery-redis.md).
