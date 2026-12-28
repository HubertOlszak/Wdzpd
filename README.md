# Wdzpd: system do zarządzania wolontariatem i akcjami społecznymi

Projekt grupowy, wspólny dla trzech przedmiotów (Informatyka, semestr 5, Collegium Witelona):

| Przedmiot | Forma | Prowadzący | Co ocenia w projekcie |
|---|---|---|---|
| Projektowanie i programowanie systemów internetowych II (PPSI2) | projekt | mgr inż. K. Rewak | działający i wdrożony system: backend, API, konteneryzacja, testy |
| Projektowanie interfejsów graficznych (PIG) | projekt | mgr inż. K. Piech | projekt w Figmie, design system i biblioteka komponentów użyta w aplikacji |
| Wprowadzenie do zarządzania projektami deweloperskimi (WDZPD) | laboratorium | mgr inż. M. Tracz | proces i dokumentacja: PRD, user stories, sprinty, retrospektywy, ADR-y |

Wymagania prowadzących: [temat (PPSI2)](https://github.com/krzysztofrewak/cwup/blob/main/projects/ppsi2/2026.md#system-do-zarz%C4%85dzania-wolontariatem-i-akcjami-spo%C5%82ecznymi), [zasady PPSI2](https://github.com/krzysztofrewak/cwup/blob/main/projects/ppsi2.md), [zasady PIG](https://github.com/kamilpiech97/cwup-resources/blob/main/INF/2026-2027/s5/pig/zaliczenie-projektowe.md), [szablon WDZPD](https://github.com/collegiumwitelona/INF-s5-WDZPD-wprowadzenie-do-zarzadzania-projektami-deweloperskimi-template).

## Działająca aplikacja

| Adres | Co |
|---|---|
| <https://app.wolontariat.dev> | aplikacja |
| <https://api.wolontariat.dev/docs> | dokumentacja API (Swagger UI) |
| <https://api.wolontariat.dev/health> | stan backendu i połączenia z bazą oraz commit, który działa na serwerze |

## Uruchomienie lokalne

Potrzebne są [Git](https://git-scm.com/) i [Docker Desktop](https://www.docker.com/products/docker-desktop/) (musi być włączony). Do pracy nad frontendem i stroną dokumentacji także [Node.js 24](https://nodejs.org/).

```
git clone https://github.com/HubertOlszak/Wdzpd.git
cd Wdzpd
cp .env.example .env
docker compose up -d --build --wait
```

Pierwsze uruchomienie trwa kilka minut, bo Docker pobiera obrazy. Migracje bazy wykonują się same przy starcie backendu. Gdy polecenie się skończy, działają:

| Adres | Co |
|---|---|
| <http://localhost:8080> | aplikacja (frontend) |
| <http://localhost:8000/docs> | dokumentacja API (Swagger UI) |
| <http://localhost:8000/health> | stan backendu i połączenia z bazą |
| <http://localhost:8000/admin/> | panel admina Django |
| <http://localhost:8025> | Mailpit: wszystkie e-maile wysłane przez aplikację |

Do panelu admina i do zapisu przez API potrzebne jest konto administratora:

```
docker compose exec backend python manage.py createsuperuser
```

Pozostałe przydatne polecenia:

| Polecenie | Co robi |
|---|---|
| `docker compose up -d --build --wait` | uruchamia wszystko; powtórz po każdym `git pull` |
| `docker compose logs -f backend` | pokazuje logi backendu |
| `docker compose logs -f worker` | pokazuje logi zadań w tle |
| `docker compose down` | wyłącza wszystko, dane w bazie zostają |
| `docker compose down -v` | wyłącza wszystko i **kasuje bazę** oraz kolejkę zadań |

## Wdrożenie na serwer

Na serwerze działa ten sam `docker-compose.yml` z nakładką `docker-compose.prod.yml` ([ADR-009](zaliczenie/docs/adr/009-wdrozenie-docker-compose-i-ci.md)). Nakładka podmienia `runserver` na Gunicorna, wyłącza Mailpit i dodaje Caddy, który jako jedyny jest dostępny z internetu i sam pobiera certyfikaty HTTPS.

`DOMENA` w tej sekcji to u nas `wolontariat.dev`.

| Adres | Co |
|---|---|
| `https://app.DOMENA` | aplikacja, razem z API pod `/api`, żeby ciasteczka logowania działały bez CORS |
| `https://api.DOMENA` | backend: `/health`, dokumentacja API (`/docs`), panel admina (`/admin/`) |

Potrzebne są: serwer x86 z Ubuntu i co najmniej 2 GB pamięci (obraz PostGIS nie ma wersji na ARM), otwarte porty 22, 80 i 443, [Docker](https://docs.docker.com/engine/install/ubuntu/) oraz rekordy DNS typu A dla `app` i `api` z adresem serwera.

### Pierwsze uruchomienie

```
git clone https://github.com/HubertOlszak/Wdzpd.git
cd Wdzpd
cp .env.prod.example .env
chmod 600 .env
nano .env
docker compose up -d --build --wait
docker compose exec backend python manage.py createsuperuser
```

W `.env` uzupełniamy domenę, sekrety i dane SMTP według komentarzy w pliku. Rekordy DNS muszą działać przed `docker compose up`, bo Caddy od razu prosi o certyfikaty. Panel admina jest publiczny. Próby logowania do niego liczą się do tego samego limitu co logowanie przez API, 30 na minutę z jednego adresu, ale z wielu adresów da się próbować dalej, więc hasło administratora musi być długie i losowe.

### Nowa wersja

Po scaleniu do `main` nic nie trzeba robić. Serwer co 2 minuty sprawdza, czy na `main` jest nowszy commit z zielonym CI, i sam go wdraża (`deploy/deploy.sh`). Zwykle trwa to kilka minut od scalenia, z kilkusekundową przerwą w działaniu.

Wynik widać w GitHub Actions, w przebiegu „Wdrożenie”: jest zielony, gdy `/health` pokazuje nowy commit, a czerwony, gdy się nie doczekał. GitHub nie ma dostępu do serwera ani żadnych jego sekretów.

Przed migracjami skrypt zapisuje kopię bazy w `~/kopie` (zostaje 10 ostatnich). Gdy nowa wersja się nie zbuduje albo nie wstanie, wraca poprzednia, a jeśli były migracje, to także baza z tej kopii. Takiego commita serwer drugi raz nie próbuje: poprawkę wdroży po następnym scaleniu.

Włączenie automatu, raz na serwerze, z konta z `sudo` (`wdrozenia` to użytkownik z dostępem do Dockera, w którego katalogu jest repozytorium):

```
sudo -u wdrozenia git -C /home/wdrozenia/Wdzpd pull
sudo cp /home/wdrozenia/Wdzpd/deploy/wdzpd-deploy.service /home/wdrozenia/Wdzpd/deploy/wdzpd-deploy.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wdzpd-deploy.timer
```

### Wdrożenie ręczne

Awaryjnie, na serwerze, w katalogu repozytorium jako `wdrozenia`:

| Polecenie | Co robi |
|---|---|
| `deploy/deploy.sh` | od razu to samo co automat |
| `deploy/deploy.sh COMMIT` | wdraża wskazany commit z `main` bez patrzenia na CI, np. ponownie po nieudanym wdrożeniu albo `origin/main`, gdy GitHub Actions nie działa |
| `deploy/deploy.sh STARSZY_COMMIT` | wraca do starszej wersji; automat nie wdroży tej wycofanej, tylko dopiero następną. Baza zostaje bez zmian |

Przebieg wdrożeń pokazuje `sudo journalctl -u wdzpd-deploy`, a automat zatrzymuje `sudo systemctl disable --now wdzpd-deploy.timer`.

### Dobrze wiedzieć

- Dane są w wolumenach Dockera: `db-data` (baza), `media` (wgrane pliki), `caddy-data` (certyfikaty) i `redis-data` (kolejka). `docker compose down` ich nie rusza, a `docker compose down -v` **kasuje wszystkie**.
- Z `media/` publiczne są tylko loga organizacji. Inne pliki, np. PDF-y potwierdzeń, oddaje dopiero widok API, który sprawdza uprawnienia.
- Błędy aplikacji są w `docker compose logs backend` i `docker compose logs worker`.
- Próba na swoim komputerze: osobny klon repozytorium, w `.env` `DOMAIN=localhost`, a w Windows także `COMPOSE_PATH_SEPARATOR=:`. Aplikacja działa wtedy pod <https://app.localhost>, a przeglądarka ostrzega o certyfikacie, bo wystawił go lokalny Caddy.

## Praca nad kodem

Zadania są na [tablicy projektu](https://github.com/users/Bulileusz/projects/1), z osobnym widokiem dla każdego sprintu. Nowe issue trzeba do niej dodać ręcznie: w issue po prawej stronie, Projects → Wdzpd.

1. Zadanie z tablicy przesuń do kolumny „W toku” i załóż dla niego gałąź z aktualnego `main`, np. `feat/lista-akcji`.
2. Zmiany razem z testami. Przed wysłaniem uruchom sprawdzenia z tabel niżej; te same robi CI.
3. Pull request do `main` z numerem issue w opisie, np. `Closes #17`, a zadanie w kolumnie „Do przeglądu”. Po scaleniu issue zamyka się i samo przechodzi do „Gotowe”.
4. Scalamy, gdy CI jest zielone. Do `main` nie wysyłamy nic bezpośrednio.

### Backend

Kod z `backend/` jest podłączony do kontenera, więc zmiany widać od razu. Wyjątkiem są zadania w tle: po zmianie ich kodu, także funkcji, które wywołują, uruchom `docker compose restart worker beat`. Polecenia uruchamiamy w kontenerze, bo GeoDjango wymaga bibliotek, których nie ma w Windows.

| Polecenie | Co robi |
|---|---|
| `docker compose exec backend pytest` | testy |
| `docker compose exec backend ruff format .` | formatowanie |
| `docker compose exec backend ruff check .` | lint |
| `docker compose exec backend python manage.py makemigrations` | nowa migracja po zmianie modeli |
| `docker compose exec backend python manage.py migrate` | wykonanie migracji |
| `docker compose exec backend uv add NAZWA` | nowa biblioteka |

Nowy moduł najłatwiej zrobić na wzór `backend/dictionaries/` (model, serializer, widok, adresy, testy):

1. Utwórz katalog modułu z takim samym układem plików, także `migrations/__init__.py`.
2. Dopisz moduł do `INSTALLED_APPS` w `backend/config/settings.py`, a jego `urls.py` do `api_v1` w `backend/config/urls.py`.
3. Uruchom `makemigrations` i `migrate`.

Widoki są domyślnie dostępne tylko po zalogowaniu. Publiczny widok musi to jawnie zadeklarować przez `permission_classes`.

### Frontend

Przy uruchomionym Docker Compose, w katalogu `frontend/`:

```
npm install
npm run dev
```

Aplikacja działa wtedy pod <http://localhost:5173> i odświeża się po każdej zmianie. Wersja pod <http://localhost:8080> zmienia się dopiero po przebudowaniu obrazu.

| Polecenie | Co robi |
|---|---|
| `npm test` | testy |
| `npm run lint` | lint |
| `npm run typecheck` | sprawdzenie typów |
| `npm install NAZWA` | nowa biblioteka |

Adresy API budujemy przez `apiUrl()` z `frontend/src/api/client.ts`.

### Zadania w tle i e-maile

To, co trwa albo może się nie udać za pierwszym razem (e-maile, PDF-y, powiadomienia), wykonuje Celery poza żądaniem HTTP ([ADR-007](zaliczenie/docs/adr/007-zadania-w-tle-celery-redis.md)). W Docker Compose odpowiadają za to trzy usługi: `redis` trzyma kolejkę, `worker` wykonuje zadania, a `beat` dodaje do kolejki zadania okresowe.

**E-maile** wysyłamy zwykłym `send_mail` z Django. Wiadomość sama trafia do kolejki po zatwierdzeniu transakcji, a gdy serwer pocztowy nie odpowiada, worker ponawia wysyłkę przez około 45 minut. Załączników nie obsługujemy, w wiadomości podajemy link do pliku.

**Nowe zadanie** piszemy w `tasks.py` swojego modułu; Celery samo je znajdzie:

```python
from celery import shared_task

from .models import Certificate


@shared_task
def generate_certificate(certificate_id):
    certificate = Certificate.objects.get(pk=certificate_id)
    ...
```

- Zadanie dodajemy do kolejki przez `generate_certificate.delay_on_commit(certificate.pk)`. Zwykłe `delay` w środku transakcji uruchomiłoby je, zanim dane będą w bazie. W odbiorcach naszych sygnałów (`event_changed`, `signup_changed`, `organization_decided`, `user_changed`) wystarczy `delay`, bo wychodzą one już po zatwierdzeniu.
- Zadanie dostaje id, a nie obiekt, i samo czyta aktualne dane z bazy.
- Zadanie może wykonać się drugi raz, np. po ponowieniu, więc najpierw sprawdza, czy praca nie jest już zrobiona.
- Gdy zadanie zależy od czegoś, co bywa niedostępne, dodajemy ponawianie, jak w `backend/core/tasks.py`.
- Jedno zadanie może trwać najwyżej 5 minut (`CELERY_TASK_TIME_LIMIT`).

**Zadanie okresowe** dopisujemy do `CELERY_BEAT_SCHEDULE` w `backend/config/settings.py`. Wzór to kończenie akcji po terminie, co 5 minut, w `backend/events/tasks.py`.

**W testach** zadania wykonują się od razu i bez Redisa, a ich błąd przerywa test. Zadanie dodane przez `delay_on_commit` wykona się w teście z fixture `django_capture_on_commit_callbacks(execute=True)`, a e-maile są w `django.core.mail.outbox`.

### Konta i logowanie

Konta obsługuje django-allauth, wystawiony w API przez dj-rest-auth, a tokeny JWT daje simplejwt ([ADR-005](zaliczenie/docs/adr/005-uwierzytelnianie-jwt-i-google.md)). Endpointy są pod `/api/v1/auth/`, w Swagger UI w grupie „auth”. Całą ścieżkę da się przejść w Swagger UI:

1. Rejestracja: `POST /api/v1/auth/registration/` z adresem e-mail, hasłem podanym dwa razy i `"terms_accepted": true`.
2. Aktywacja: w Mailpit jest link `http://localhost:8080/aktywacja/<klucz>`. Klucz, czyli ostatnią część linku, wysyłamy do `POST /api/v1/auth/registration/verify-email/`. Przed aktywacją konto nie może się zalogować.
3. Logowanie: `POST /api/v1/auth/login/`. Backend ustawia ciasteczka HttpOnly `access` (token na 15 minut) i `refresh` (na 7 dni, wysyłane tylko do `/api/v1/auth/`), więc kolejne zapytania z tej przeglądarki są już zalogowane.
4. Reset hasła: `POST /api/v1/auth/password/reset/`, w Mailpit link `http://localhost:8080/nowe-haslo/<uid>/<token>`, a uid, token i nowe hasło idą do `POST /api/v1/auth/password/reset/confirm/`.
5. Zmiana hasła po zalogowaniu: `POST /api/v1/auth/password/change/` ze starym hasłem (`old_password`) i nowym podanym dwa razy.

Reset i zmiana hasła wylogowują konto wszędzie: wydane wcześniej tokeny, także `access`, od razu przestają działać. Przy zmianie hasła bieżąca przeglądarka dostaje nowe ciasteczka i zostaje zalogowana. Hasło ustawione w panelu admina Django działa tak samo jak reset. W kodzie nowe hasło zapisujemy tylko przez `set_password` z `backend/accounts/services.py`.

Konto założone przez `createsuperuser` ma od razu potwierdzony adres, więc loguje się także przez API.

Dla frontendu:
- tokenów nie zapisujemy w JavaScripcie (np. w `localStorage`). Przeglądarka sama wysyła ciasteczka, bo frontend i API są pod tym samym adresem dzięki proxy w Vite i nginx;
- gdy API odpowie 401, wywołujemy `POST /api/v1/auth/token/refresh/` bez treści i powtarzamy zapytanie. Jeśli odświeżenie też da 401, trzeba zalogować się ponownie;
- frontend potrzebuje stron `/aktywacja/:klucz` i `/nowe-haslo/:uid/:token`, bo do nich prowadzą linki z e-maili. Adres frontendu w linkach ustawia `FRONTEND_URL` w `.env`; przy `npm run dev` wpisz `http://localhost:5173` i uruchom ponownie `docker compose up -d`.

#### Logowanie przez Google

Logowanie i rejestracja kontem Google dają te same ciasteczka co logowanie e-mailem:

1. Frontend pobiera `GET /api/v1/auth/google/`, zapamiętuje `state` (np. w `sessionStorage`) i przekierowuje przeglądarkę na `authorization_url`.
2. Po zalogowaniu Google wraca na `FRONTEND_URL/logowanie/google?code=…&state=…`. Frontend sprawdza, czy `state` się zgadza, i wysyła `code` do `POST /api/v1/auth/google/`.

Zasady kont:
- przy pierwszym logowaniu powstaje nowe konto z imieniem, nazwiskiem i adresem z Google, bez hasła i bez e-maila aktywacyjnego. Przy przycisku Google trzeba napisać, że kontynuacja oznacza akceptację regulaminu, bo backend zapisuje ją przy zakładaniu konta;
- jeśli konto e-mailowe z tym samym adresem już istnieje, logowanie przez Google loguje do niego i trwale je łączy. Gdy adres tego konta nie był potwierdzony, hasło zostaje skasowane, bo mógł je ustawić ktoś, kto założył konto na cudzy adres;
- konta Google bez adresu potwierdzonego przez Google nie są przyjmowane, a zablokowane konta nie logują się wcale.

Do działania potrzebny jest klient OAuth z [Google Cloud Console](https://console.cloud.google.com/apis/credentials): typ „Aplikacja internetowa”, autoryzowane identyfikatory URI przekierowania `http://localhost:8080/logowanie/google` i `http://localhost:5173/logowanie/google`, a dla serwera `https://app.DOMENA/logowanie/google`. Dopóki aplikacja Google jest w trybie testowym, logować się mogą tylko konta dopisane jako użytkownicy testowi na ekranie zgody. Identyfikator i sekret klienta wpisujemy do `.env` jako `GOOGLE_CLIENT_ID` i `GOOGLE_CLIENT_SECRET`; sekretu nie commitujemy. Klient projektu już istnieje i ma go Maciej (devops): klucze do testów lokalnych przekazuje prywatnie, nie w repo ani w issue.

Bez frontendu da się to sprawdzić w przeglądarce: otwórz `authorization_url`, zaloguj się w Google, skopiuj `code` z adresu, na który wróciła przeglądarka (z `%2F` zamienionym na `/`), i wyślij go w Swagger UI do `POST /api/v1/auth/google/`. Kod działa raz i tylko kilka minut.

### Profil wolontariusza

Profil jest częścią konta: `GET /api/v1/auth/user/` go zwraca, a `PATCH` zmienia wysłane pola. Te same dane są w polu `user` w odpowiedzi na logowanie.

| Pole | W żądaniu | W odpowiedzi |
|---|---|---|
| `first_name`, `last_name`, `city` | tekst, może być pusty | tekst |
| `skills`, `categories` (interesujące rodzaje wolontariatu) | lista id z `GET /api/v1/skills/` i `GET /api/v1/categories/`; zastępuje poprzednią | lista z id i nazwami |
| `location`, `search_radius_km` | środek obszaru zainteresowania, np. `{"lat": 51.207, "lng": 16.161}`, i promień w km, co najmniej 1; oba mogą być `null` | tak samo |
| `location_consent` | zgoda na użycie lokalizacji | tak samo |
| `has_password` | tylko do odczytu | `false` dla konta tylko z Google: zamiast zmiany hasła pokazujemy mu reset, a usunięcie konta potwierdza przez Google |
| `is_staff` | tylko do odczytu | `true` dla administratora, np. żeby pokazać mu panel |

- Punkt można zapisać tylko ze zgodą, wyrażoną wcześniej albo w tym samym żądaniu; bez niej jest 400. Wycofanie zgody usuwa punkt. Miejscowość i promień nie wymagają zgody.
- Zmiana miejscowości na inną bez nowego punktu usuwa stary, bo wskazywałby poprzednią okolicę. Dopisanie miejscowości do samego punktu go nie rusza.
- Adresu e-mail tu nie zmienimy.

### Dane osobowe

`GET /api/v1/auth/user/export/` zwraca plik `wdzpd-moje-dane.json` ze wszystkim, co system wie o zalogowanym użytkowniku: konto i profil, zgody (`terms_accepted_at`, `location_consent`), połączone konta Google, zgłoszenia i organizacje. Razem z `GET /api/v1/auth/user/` realizuje to prawo do wglądu i eksportu z założeń (3.4).

`POST /api/v1/auth/user/delete/` od razu i nieodwracalnie usuwa konto zalogowanego użytkownika. Żądanie zawiera potwierdzenie, jedno z dwóch:
- `{"password": "…"}` z obecnym hasłem;
- `{"code": "…"}` z ponownego logowania połączonym kontem Google. Frontend zdobywa kod tak samo jak do [logowania](#logowanie-przez-google), tylko zapamiętuje (np. w `sessionStorage`), że po powrocie ma go wysłać tutaj.

Co się dzieje z danymi:

| Co | Po usunięciu konta |
|---|---|
| konto bez zgłoszeń | znika całe |
| konto z co najmniej jednym zgłoszeniem, także wycofanym | zostaje anonimowe: bez adresu, imienia, profilu i zgód, jako „Konto usunięte” z adresem `usuniete-…@konto.invalid`. Nie da się na nie zalogować ani go odblokować, a administrator nie widzi go w API |
| zgłoszenia na akcje, które się nie zaczęły | są wycofywane, więc zwalniają miejsce, a pierwsza osoba z listy rezerwowej awansuje |
| pozostałe zgłoszenia | zostają w historii organizacji, bez komentarza organizatora, bo mógł zawierać dane wolontariusza |
| połączenie z Google | znika; dostęp aplikacji użytkownik może też cofnąć w ustawieniach konta Google |
| organizacja, którą prowadzi też ktoś inny | bez zmian |
| organizacja, której nie prowadzi nikt inny | znika razem ze szkicami akcji, a gdy ma opublikowane kiedyś akcje, zostaje bez organizatora; nowego przypisuje superużytkownik w panelu admina Django |

- Jedyny organizator nadchodzącej akcji dostaje 409 i musi ją najpierw anulować, żeby zapisani wiedzieli, na czym stoją. Zablokowany współorganizator się nie liczy. Akcje zablokowanej organizacji nie przeszkadzają, bo i tak są ukryte, a organizator nie może ich zmienić.
- Administrator też dostaje 409: rolę musi mu najpierw odebrać inny administrator, więc zawsze zostaje co najmniej jeden.
- Na ten sam adres i to samo konto Google można od razu założyć nowe konto. Nie wraca do niego nic z poprzedniego. E-mail aktywacyjny na jeden adres wychodzi najwyżej raz na 3 minuty, co widać tylko przy szybkich testach.
- Zablokowany użytkownik nie usunie konta sam, bo się nie zaloguje. Jego prośbę obsługuje administrator, np. zdejmując blokadę.

Moduł, który zapisuje nowe dane o użytkowniku:
- dopisuje je do `UserExportSerializer` w `backend/accounts/export_serializers.py`; nowe pola profilu trafiają do eksportu same;
- wybiera `on_delete` klucza do konta: `CASCADE` dla danych prywatnych (np. powiadomienia), które znikają razem z kontem, także anonimizowanym, a `PROTECT` dla historii, która ma zostać przy anonimowym koncie. Danych osobowych z takiej historii pozbywa się `_anonymise` w `backend/accounts/services.py`;
- nie wysyła niczego do kont z `is_active = False`.

Na usunięcie konta można zareagować (np. w logach) przez sygnał `account_deleted` z `backend/accounts/signals.py`. Dostaje `user_id` i `anonymised`, bez danych osobowych.

### Organizacje

Endpointy są pod `/api/v1/organizations/`, w Swagger UI w grupie „organizacje”.

| Kto | Co może |
|---|---|
| wszyscy, także goście | lista i profile organizacji zatwierdzonych i niezablokowanych |
| zalogowany użytkownik | zgłosić organizację (`POST`); zostaje jej organizatorem, a organizacja ma status `pending` |
| organizator | swoje organizacje w każdym stanie (`GET …/mine/`) i zmiana profilu (`PATCH`), dopóki organizacja nie jest zablokowana |
| administrator | wszystkie organizacje z filtrami `status` i `blocked` oraz decyzje: `approve`, `reject` (z polem `reason`), `block`, `unblock` |

- Kolejka do weryfikacji to `GET /api/v1/organizations/?status=pending&ordering=created_at`.
- Odrzucona organizacja wraca do kolejki, gdy organizator zapisze poprawiony profil. Uzasadnienie widzi do następnej decyzji w `rejection_reason`.
- Decyzja, która nie pasuje do stanu (np. zatwierdzenie zatwierdzonej), daje 409.
- Logo wysyłamy jako `multipart/form-data`: PNG, JPG albo WebP do 2 MB; `"logo": null` je usuwa.
- W panelu admina Django status i blokada są tylko do odczytu. Decyzje podejmujemy przez API, bo każda wysyła zdarzenie.

Moduł, który ma reagować na decyzję (powiadomienia, logi), podłącza się do sygnału `organization_decided` z `backend/organizations/signals.py`. Dostaje `organization` i `decision` już po zapisaniu decyzji w bazie, a jego błąd jej nie cofa.

### Akcje

Endpointy są pod `/api/v1/events/`, w Swagger UI w grupie „akcje”.

| Kto | Co może |
|---|---|
| wszyscy, także goście | lista opublikowanych akcji, które się jeszcze nie skończyły, i szczegóły każdej akcji poza szkicami |
| organizator | akcje swoich organizacji w każdym statusie (`GET …/mine/`, filtry `status` i `organization`), nowa akcja (`POST`), zmiana (`PATCH`), publikacja (`publish`), anulowanie (`cancel`), usunięcie szkicu (`DELETE`) |

Nowa akcja jest szkicem (`draft`). Dozwolone przejścia:

| Z | Do | Kiedy |
|---|---|---|
| `draft` | `published` | organizacja jest zatwierdzona i niezablokowana, a termin jest w przyszłości |
| `published` | `cancelled` | do końca akcji; anulowania nie da się cofnąć |
| `published` | `finished` | po terminie, samo, w ciągu 5 minut ([zadanie okresowe](#zadania-w-tle-i-e-maile)); od razu przez `docker compose exec backend python manage.py finish_events` |

- Zmiana, która nie pasuje do statusu (np. edycja anulowanej akcji), daje 409. Usunąć można tylko szkic.
- W żądaniach podajemy id: `category` z `GET /api/v1/categories/`, `required_skills` z `GET /api/v1/skills/`. W odpowiedziach wracają razem z nazwami.
- Miejsce to `address`, `city` i opcjonalny punkt `location`, np. `{"lat": 51.207, "lng": 16.161}`. Zmiana adresu bez nowego punktu usuwa stary. Dopóki nie ma geokodowania (#52), punkt bywa pusty (`null`).
- Limit miejsc nie może spaść poniżej liczby zatwierdzonych zgłoszeń. Podniesienie go awansuje osoby z listy rezerwowej, a obniżenie do liczby zatwierdzonych przenosi na nią oczekujących.
- `free_places` to limit bez zatwierdzonych zgłoszeń, a `waitlist_count` to liczba osób na liście rezerwowej. Gdy ktoś na niej czeka, nowy zapis trafi za nim, nawet jeśli są wolne miejsca.
- Zablokowanie organizacji ukrywa jej akcje, a odblokowanie je przywraca.

Moduł, który ma reagować na zmiany akcji, podłącza się do sygnału `event_changed` z `backend/events/signals.py`. Dostaje `event`, `change` (`published`, `updated`, `cancelled`, `finished`) i `previous`. `updated` wychodzi tylko przy zmianie terminu albo miejsca opublikowanej akcji, a `previous` ma wtedy poprzednie wartości zmienionych pól. W panelu admina Django status jest tylko do odczytu, a zmiana terminu albo limitu w panelu nie wysyła sygnału i nie awansuje nikogo z listy rezerwowej.

### Zapisy

Endpointy są w Swagger UI w grupie „zapisy” i wymagają zalogowania. Wolontariusz pod `/api/v1/signups/` widzi tylko własne zgłoszenia:

| Co | Jak |
|---|---|
| zapis na akcję | `POST /api/v1/signups/` z `{"event": 5}` |
| wycofanie zgłoszenia | `POST …/{id}/withdraw/` |
| moje zgłoszenia, od najnowszego | `GET /api/v1/signups/`, filtry `event` i `status` |

Organizator akcji, dopóki organizacja nie jest zablokowana:

| Co | Jak |
|---|---|
| zgłoszenia do akcji, w kolejności zapisu | `GET /api/v1/events/{id}/signups/`, filtr `status` |
| zatwierdzenie albo odrzucenie | `POST /api/v1/signups/{id}/approve/` albo `…/reject/`, opcjonalnie z `{"comment": "…"}` |

Nowe zgłoszenie ma status `pending` (czeka na decyzję organizatora) albo `waitlisted` (lista rezerwowa, z miejscem w kolejce w `waitlist_position`).

- Limit liczy się względem zgłoszeń zatwierdzonych, więc oczekujących może być więcej niż miejsc. Gdy organizator zatwierdzi komplet, pozostali oczekujący przechodzą na listę rezerwową w kolejności zapisu.
- Na listę rezerwową trafia zgłoszenie, gdy zatwierdzonych jest komplet albo ktoś już na niej czeka. Nowa osoba nie wyprzedza więc kolejki, nawet gdy miejsce właśnie się zwolniło.
- Gdy zwolni się miejsce, pierwsza osoba z listy przechodzi do `pending` i czeka na decyzję organizatora.
- Zatwierdzić można tylko oczekujące zgłoszenie, więc kolejki nie da się ominąć. Odrzucić można też zatwierdzone i to z listy rezerwowej. Komentarz widzi wolontariusz.
- Zapisać się i wycofać można do rozpoczęcia akcji, potem jest 409. Po wycofaniu albo odrzuceniu można zapisać się ponownie, na koniec kolejki.
- Organizator decyduje do końca akcji. Od jej rozpoczęcia nikt już nie awansuje sam, a wolne miejsce może dostać każdy z listy rezerwowej.
- Organizator widzi imię, nazwisko, e-mail i umiejętności wolontariusza. Imię i nazwisko mogą być puste, bo rejestracja ich nie wymaga.
- Drugi zapis na tę samą akcję daje 409. Przy kolizji z inną akcją odpowiedź 409 ma też listę `collisions`; po potwierdzeniu przez użytkownika wysyłamy zapis jeszcze raz z `"accept_collisions": true`.

Moduł, który ma reagować na zgłoszenia, podłącza się do sygnału `signup_changed` z `backend/signups/signals.py`. Dostaje `signup` i `change` (`submitted`, `waitlisted`, `promoted`, `approved`, `rejected`, `withdrawn`). `waitlisted` wychodzi przy zapisie i wtedy, gdy oczekujący trafia na listę po komplecie. Kto zmienia zgłoszenia w kodzie, najpierw blokuje wiersz akcji (`select_for_update`), a potem woła `refresh_waitlist` z `backend/signups/services.py`. W panelu admina Django zgłoszenia są tylko do odczytu.

### Rekomendacje

`GET /api/v1/recommendations/`, w Swagger UI w grupie „rekomendacje”, wymaga zalogowania. Zwraca akcje polecane użytkownikowi, od najlepiej dopasowanej, po 20 na stronie. Każda pozycja to `event`, czyli akcja w tej samej postaci co na liście akcji, i `reasons`, czyli powody od najważniejszego:

```json
{"event": {"id": 5, "title": "Sprzątanie parku", "...": "..."}, "reasons": [{"code": "nearby", "text": "blisko Ciebie"}]}
```

Polecamy tylko opublikowane, jeszcze nierozpoczęte akcje z wolnymi miejscami i pustą listą rezerwową, na które użytkownik nie ma aktywnego zgłoszenia.

| `code` | `text` | Kiedy | Najwięcej punktów |
|---|---|---|---|
| `interests` | pasuje do Twoich zainteresowań | rodzaj wolontariatu jest w profilu | 3 |
| `nearby` | blisko Ciebie | akcja jest w promieniu z profilu; w środku obszaru 3 punkty, na granicy 1,5 | 3 |
| `skills` | pasuje do Twoich umiejętności | użytkownik ma co najmniej jedną z wymaganych umiejętności; punkty według tego, jaką ich część ma | 2 |
| `known_organization` | znasz już tę organizację | użytkownik ma za sobą akcję tej organizacji | 1 |
| `similar_events` | podobna do Twoich poprzednich akcji | użytkownik ma za sobą akcję tego rodzaju | 1 |

- Punkty się sumują, a przy remisie pierwsza jest wcześniejsza akcja. Wagi i domyślny promień (30 km, gdy profil ma punkt bez promienia) są w `RECOMMENDATIONS` w `backend/config/settings.py`; waga 0 wyłącza kryterium.
- Gdy akcja albo profil nie ma punktu na mapie, porównujemy miejscowość, a ta sama daje pełne 3 punkty. Punktu z profilu używamy tylko ze zgodą na lokalizację.
- Akcja, którą użytkownik ma za sobą, to zakończona akcja z jego zatwierdzonym zgłoszeniem.
- Akcji bez żadnego powodu nie ma na liście. Gdy nic nie pasuje, np. przy pustym profilu, lista zawiera wszystkie dostępne akcje od najbliższego terminu, z pustym `reasons`. Frontend może wtedy zatytułować je „Najbliższe akcje” i zachęcić do uzupełnienia profilu.

### Administracja

Administrator to konto z `is_staff`. Pierwsze zakłada polecenie `createsuperuser` ([wyżej](#uruchomienie-lokalne)), a kolejnym rolę nadaje się przez API. Panel administratora korzysta z tych endpointów:

| Co | Gdzie |
|---|---|
| konta | `GET /api/v1/users/` z wyszukiwaniem `search` (e-mail, imię, nazwisko) i filtrami `blocked`, `role` (`administrator`, `organizer`) i `organization` (organizatorzy jednej organizacji); szczegóły pod `…/{id}/` |
| blokada i rola administratora | `POST /api/v1/users/{id}/block/`, `…/unblock/`, `…/grant-admin/`, `…/revoke-admin/` |
| organizacje | `GET /api/v1/organizations/?status=pending` i `?blocked=true`; decyzje są w opisie [organizacji](#organizacje) |
| słowniki | `POST`, `PUT`, `PATCH` i `DELETE` pod `/api/v1/skills/` i `/api/v1/categories/` |

Podgląd logów (#55) dojdzie jako osobny moduł pod `/api/v1/logs/`, też tylko dla administratora.

Konta:
- Blokada działa od razu, także z ważnym access tokenem: następne żądanie dostaje 401, a refresh tokeny są unieważnione. Po odblokowaniu trzeba zalogować się od nowa; tylko access token sprzed blokady zadziała do końca swoich 15 minut.
- Blokada nie zmienia danych. Zgłoszenia zajmują swoje miejsca, a organizacje i ich akcje zostają widoczne. Przed blokadą warto sprawdzić `organizations` w szczegółach konta: przy `"only_organizer": true` nie będzie komu prowadzić organizacji, więc w razie potrzeby blokujemy ją osobno.
- Odebranie roli administratora też działa od razu. Blokada nie odbiera roli, więc wraca ona razem z odblokowaniem.
- Administrator nie zablokuje siebie i nie odbierze sobie roli, dzięki czemu zawsze zostaje co najmniej jeden.
- Kont superużytkowników, czyli tych z `createsuperuser`, API nie zmienia. Żeby takie konto zablokować, inny superużytkownik najpierw odznacza mu status superużytkownika w panelu admina Django.
- Decyzja niezgodna z tymi regułami albo ze stanem konta (np. blokada zablokowanego) daje 409.
- W panelu admina Django blokada i rola są tylko do odczytu, bo tam nie unieważniałyby tokenów i nie wysyłały zdarzenia.

Słowniki:
- Pozycji użytej w akcji albo w czyimś profilu nie da się usunąć (409 z liczbą użyć). Można zmienić jej nazwę, a nowa pokaże się wszędzie.
- Nazwy różniące się tylko wielkością liter albo spacjami to duplikat (400).

Moduł, który ma reagować na decyzje o kontach (logi), podłącza się do sygnału `user_changed` z `backend/accounts/signals.py`. Dostaje `user`, `change` (`blocked`, `unblocked`, `admin_granted`, `admin_revoked`) i `administrator`, czyli kto zdecydował.

## Zespół

| Osoba | GitHub |
|---|---|
| Maciej Bułhak | [Bulileusz](https://github.com/Bulileusz) |
| Małgorzata Bułhak | [mbulhak](https://github.com/mbulhak) |
| Jakub Jagaczyński | [MorderousGodd](https://github.com/MorderousGodd) |
| Hubert Olszak | [HubertOlszak](https://github.com/HubertOlszak) |

## Role

Każda osoba ma jedną rolę główną i co najmniej jedną dodatkową. Zadania na kolejne sprinty: [plan pracy](zaliczenie/docs/plan-pracy.md).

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

Django z Django REST Framework, React z TypeScriptem, PostgreSQL z PostGIS, Celery z Redisem, Docker Compose. Uzasadnienie i status każdej decyzji są w [ADR-ach](zaliczenie/docs/adr/README.md).

## Projekt interfejsu

Link do pliku w Figmie (z prawem podglądu i komentowania dla prowadzącego): [Projekt interfejsu platformy wolontariatu w Figmie](https://www.figma.com/design/4poHa7eTLJUcSht9wN3WhN).

## Dokumentacja

Całość, razem ze specyfikacją OpenAPI, jest na stronie <https://hubertolszak.github.io/Wdzpd/>. Strona powstaje w Docusaurusie z katalogu `zaliczenie/` i aktualizuje się po każdym scaleniu do `main`. Najważniejsze dokumenty:

- [Założenia](zaliczenie/docs/za%C5%82o%C5%BCenia.md)
- [Decyzje architektoniczne (ADR)](zaliczenie/docs/adr/README.md)
- [Event storming](zaliczenie/docs/event-storming.md)
- [Model danych](zaliczenie/docs/model-danych.md)
- [Przewodnik po API](zaliczenie/docs/api/przewodnik.md)
- [Plan pracy i sprinty](zaliczenie/docs/plan-pracy.md)
- [Tablica projektu](https://github.com/users/Bulileusz/projects/1)

Podgląd na swoim komputerze, w katalogu `zaliczenie/`, za pierwszym razem po `npm install`:

| Polecenie | Co robi |
|---|---|
| `npm start` | podgląd pod <http://localhost:3000/Wdzpd/>, odświeża się po każdej zmianie |
| `npm run openapi` | pobiera z backendu specyfikację API do podglądu; wymaga włączonego Docker Desktop |
| `npm run build` | buduje stronę tak jak CI; martwy link kończy się błędem |

Dokumenty to zwykły Markdown w `zaliczenie/docs/`. `prd.md`, `user-stories.md`, `definition-of-done.md` i pliki w katalogach `sprinty/` i `uzytkownik/` same trafiają do menu, a inne nowe dopisujemy w `zaliczenie/sidebars.js`.
