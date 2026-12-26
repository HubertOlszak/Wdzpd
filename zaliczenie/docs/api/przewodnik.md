---
sidebar_label: Przewodnik po API
---

# Przewodnik po API

Backend udostępnia REST API w formacie JSON pod `/api/v1/`. Ten przewodnik opisuje to, co wspólne dla wszystkich endpointów: konta, logowanie, błędy i listy. Same endpointy są w [specyfikacji OpenAPI](https://hubertolszak.github.io/Wdzpd/api/specyfikacja/).

Przykłady używają adresu backendu z [uruchomienia lokalnego](https://github.com/HubertOlszak/Wdzpd#uruchomienie-lokalne), `http://localhost:8000`, i powłoki bash (w Windows: Git Bash). Bez pisania poleceń te same zapytania można wysłać w Swagger UI pod <http://localhost:8000/docs>.

## Szybki start

Listy akcji, organizacji i słowników są publiczne:

```bash
curl http://localhost:8000/api/v1/events/
```

Reszta wymaga konta i zalogowania. `curl` zapisuje ciasteczka z tokenami w pliku (`-c`) i odsyła je w kolejnych zapytaniach (`-b`), tak jak robi to przeglądarka:

```bash
curl -c ciasteczka.txt http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email": "ola@example.com", "password": "dlugie-haslo-testowe"}'

curl -b ciasteczka.txt http://localhost:8000/api/v1/auth/user/
```

## Rejestracja i aktywacja

Konto zakładamy adresem e-mail i hasłem podanym dwa razy. Hasło ma co najmniej 10 znaków, a `terms_accepted` (akceptacja regulaminu) musi być `true`.

```bash
curl http://localhost:8000/api/v1/auth/registration/ \
  -H "Content-Type: application/json" \
  -d '{"email": "ola@example.com", "password1": "dlugie-haslo-testowe", "password2": "dlugie-haslo-testowe", "terms_accepted": true}'
```

Odpowiedź 201 oznacza, że konto powstało, ale jeszcze nie działa. Na podany adres idzie link do frontendu, `…/aktywacja/<klucz>`. Lokalnie wszystkie e-maile są w Mailpit pod <http://localhost:8025>. Klucz, czyli ostatnią część linku, wysyłamy do API:

```bash
curl http://localhost:8000/api/v1/auth/registration/verify-email/ \
  -H "Content-Type: application/json" \
  -d '{"key": "KLUCZ_Z_LINKU"}'
```

- Klucz działa raz. Zły albo zużyty daje 404.
- Logowanie przed aktywacją daje 400 z komunikatem „Email nie został zweryfikowany.”.
- Nowy link wysyła `POST /api/v1/auth/registration/resend-email/` z polem `email`. Odpowiedź jest taka sama także dla nieznanego adresu.

## Logowanie i tokeny

`POST /api/v1/auth/login/` przyjmuje `email` i `password`, a w odpowiedzi ustawia dwa ciasteczka z tokenami JWT:

| Ciasteczko | Ważne | Wysyłane do | Do czego służy |
|---|---|---|---|
| `access` | 15 minut | całego API | potwierdza, kto wysyła zapytanie |
| `refresh` | 7 dni | tylko `/api/v1/auth/` | daje nowy token `access` |

Oba są `HttpOnly`, więc JavaScript ich nie odczyta, i `SameSite=Lax`, więc przeglądarka nie dołącza ich do żądań POST z obcych stron. Na serwerze mają też `Secure`, czyli działają tylko przez HTTPS. Uzasadnienie jest w [ADR-005](../adr/005-uwierzytelnianie-jwt-i-google.md).

Treść odpowiedzi:

```json
{
  "access": "eyJhbGciOiJIUzI1NiIs…",
  "refresh": "",
  "user": { "id": 1, "email": "ola@example.com", "first_name": "", "last_name": "" },
  "access_expiration": "2026-12-26T13:36:20.079589+01:00",
  "refresh_expiration": "2027-01-02T13:21:20.079591+01:00"
}
```

Pole `refresh` jest zawsze puste, bo ten token jest tylko w ciasteczku.

**Frontend** nie zapisuje tokenów. Przeglądarka sama wysyła ciasteczka, bo aplikacja i API są pod tym samym adresem.

**Klient bez ciasteczek**, np. skrypt, może wysłać token `access` w nagłówku. Nagłówek ma pierwszeństwo przed ciasteczkiem:

```http
GET /api/v1/auth/user/ HTTP/1.1
Host: localhost:8000
Authorization: Bearer eyJhbGciOiJIUzI1NiIs…
```

### Odświeżanie tokenu

Po 15 minutach API odpowiada 401. Nowy token daje zapytanie bez treści, z ciasteczkiem `refresh`:

```bash
curl -b ciasteczka.txt -c ciasteczka.txt -X POST http://localhost:8000/api/v1/auth/token/refresh/
```

Odpowiedź ustawia oba ciasteczka od nowa, więc przy regularnym korzystaniu nie trzeba logować się ponownie. Każdy token `refresh` działa raz, a zużyty daje 401.

Klient postępuje więc tak:

```mermaid
sequenceDiagram
    participant K as Klient
    participant A as API
    K->>A: zapytanie z ciasteczkiem access
    A-->>K: 401 (token wygasł)
    K->>A: POST /api/v1/auth/token/refresh/
    alt token refresh jest ważny
        A-->>K: 200 i nowe ciasteczka
        K->>A: to samo zapytanie jeszcze raz
        A-->>K: 200
    else token refresh wygasł albo jest zużyty
        A-->>K: 401
        K->>K: strona logowania
    end
```

- Gdy kilka zapytań naraz dostanie 401, odświeżamy token raz i czekają na to wszystkie. Drugie odświeżenie tym samym tokenem skończyłoby się 401.
- Przeglądarka usuwa wygasłe ciasteczko, więc publiczne endpointy nie dają wtedy 401, tylko odpowiadają jak gościowi, np. organizator dostaje 404 zamiast szkicu swojej akcji. Dlatego na stronach dla zalogowanych odświeżamy token przed upływem `access_expiration`.

### Wylogowanie

`POST /api/v1/auth/logout/` usuwa oba ciasteczka i unieważnia token `refresh`. Gdy tego tokenu nie ma albo jest już unieważniony, odpowiedź to 401, ale ciasteczka i tak znikają, więc użytkownik jest wylogowany.

### Reset i zmiana hasła

Gdy użytkownik nie pamięta hasła:

1. `POST /api/v1/auth/password/reset/` z polem `email`. Odpowiedź 200 przychodzi także dla nieznanego adresu, żeby nie zdradzać, kto ma konto.
2. Link z e-maila prowadzi do `…/nowe-haslo/<uid>/<token>`.
3. `POST /api/v1/auth/password/reset/confirm/` z polami `uid`, `token`, `new_password1` i `new_password2`. Link działa raz.

Zalogowany użytkownik zmienia hasło przez `POST /api/v1/auth/password/change/` z polami `old_password`, `new_password1` i `new_password2`.

Nowe hasło kończy wszystkie sesje konta: wcześniejsze tokeny `access` i `refresh` od razu dają 401. Po zmianie hasła odpowiedź ustawia nowe ciasteczka, więc bieżąca przeglądarka zostaje zalogowana. Klient z tokenem w nagłówku musi zalogować się ponownie, tak jak każdy po resecie.

## Logowanie przez Google

Daje te same ciasteczka co logowanie e-mailem. Kod od Google wymienia na dane konta backend, więc sekret klienta nie trafia do przeglądarki.

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as API
    participant G as Google
    F->>A: GET /api/v1/auth/google/
    A-->>F: authorization_url i state
    F->>F: zapamiętuje state
    F->>G: przekierowanie na authorization_url
    G-->>F: powrót na /logowanie/google z code i state
    F->>F: sprawdza, czy state się zgadza
    F->>A: POST /api/v1/auth/google/ z code
    A->>G: wymiana code na dane konta
    G-->>A: imię, nazwisko, potwierdzony e-mail
    A-->>F: 200 i ciasteczka access, refresh
```

- Pierwsze logowanie zakłada konto, od razu aktywne. Przycisk musi informować, że kontynuacja oznacza akceptację regulaminu.
- Jeśli konto z tym adresem już istnieje, Google loguje do niego i zostaje z nim połączone.
- Zły albo zużyty kod i zablokowane konto dają 400, a konto Google bez potwierdzonego adresu 403.

Konfiguracja klienta OAuth jest opisana w [README](https://github.com/HubertOlszak/Wdzpd#logowanie-przez-google).

## Dane osobowe

`GET /api/v1/auth/user/export/` zwraca plik JSON ze wszystkimi danymi zalogowanego użytkownika: konto i profil, zgody, połączone konta Google, zgłoszenia i organizacje.

```bash
curl -b ciasteczka.txt -o moje-dane.json http://localhost:8000/api/v1/auth/user/export/
```

`POST /api/v1/auth/user/delete/` usuwa konto od razu i bez możliwości cofnięcia. Wymaga potwierdzenia hasłem:

```bash
curl -b ciasteczka.txt http://localhost:8000/api/v1/auth/user/delete/ \
  -H "Content-Type: application/json" \
  -d '{"password": "dlugie-haslo-testowe"}'
```

- Konto bez hasła (`"has_password": false` w `/api/v1/auth/user/`) wysyła zamiast niego `code` z ponownego [logowania przez Google](#logowanie-przez-google).
- Odpowiedź 204 usuwa ciasteczka. Złe hasło albo kod daje 400.
- 409 oznacza konto administratora albo jedynego organizatora nadchodzących akcji. Powód jest w `detail`.
- Zgłoszenia na nierozpoczęte akcje zostają wycofane. Konto z historią zgłoszeń zostaje jako anonimowe „Konto usunięte” ([model danych](../model-danych.md#decyzje-w-modelu)).
- Na ten sam adres można od razu założyć nowe, puste konto.

## Błędy

Rodzaj błędu określa kod HTTP:

| Kod | Znaczenie | Co zrobić |
|---|---|---|
| 400 | błędne dane w zapytaniu, także złe hasło przy logowaniu | poprawić dane |
| 401 | brak tokenu albo token nieważny | odświeżyć token, a gdy to też da 401, zalogować się |
| 403 | zalogowany użytkownik nie ma uprawnień | nie ponawiać |
| 404 | obiekt nie istnieje albo użytkownik nie może go zobaczyć | nie ponawiać |
| 409 | operacja nie pasuje do obecnego stanu, np. drugi zapis na tę samą akcję | odświeżyć dane i pokazać komunikat |
| 429 | za dużo prób logowania | odczekać tyle sekund, ile podaje nagłówek `Retry-After` |

Błędy pól (400) mają nazwę pola i listę komunikatów, a błędy całego formularza są w `non_field_errors`:

```json
{
  "email": ["Podaj poprawny adres e-mail."],
  "terms_accepted": ["To pole jest wymagane."]
}
```

```json
{ "non_field_errors": ["Podane dane uwierzytelniające nie pozwalają na zalogowanie."] }
```

Pole złożone, np. punkt na mapie, ma błędy w środku: `{"location": {"lat": ["…"]}}`.

Pozostałe błędy mają komunikat w `detail`:

```json
{ "detail": "Masz już zgłoszenie na tę akcję." }
```

Kolizja terminów przy zapisie to też 409, ale z listą `collisions`. Po zgodzie użytkownika wysyłamy zapis jeszcze raz z `"accept_collisions": true`.

Limit to 30 zapytań na minutę z jednego adresu, wspólnie dla logowania (także przez Google i do panelu admina), rejestracji i resetu hasła. Nie ma znaczenia, czy klient jest zalogowany. Wylogowanie, zmiana hasła i usunięcie konta mają osobny licznik, 30 zapytań na minutę na konto.

## Listy i stronicowanie

Każda lista ma po 20 pozycji na stronie i ten sam układ:

```json
{
  "count": 25,
  "next": "http://localhost:8000/api/v1/events/?page=2",
  "previous": null,
  "results": []
}
```

- `count` to liczba wszystkich pozycji, a `results` zawiera jedną stronę.
- Kolejną stronę pobieramy z adresu `next`, aż będzie `null`. Strona spoza zakresu daje 404.
- Rozmiaru strony nie da się zmienić.
- Filtry i sortowanie łączymy z numerem strony, np. `?status=approved&page=2`. Dostępne filtry każdej listy są w specyfikacji.

## Daty

Daty i godziny są w formacie ISO 8601 ze strefą czasową, np. `2027-01-02T13:00:00+01:00`.
