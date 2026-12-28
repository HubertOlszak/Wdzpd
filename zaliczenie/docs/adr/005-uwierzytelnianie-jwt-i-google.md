# ADR-005: Uwierzytelnianie: krótki JWT z refresh tokenem i logowanie przez Google (OIDC)

- **Status:** Zaakceptowana (2026-12-26)
- **Data:** 2026-11-20, uzupełniona 2026-12-19 o wybór biblioteki ([próba](#6-próba-bibliotek-2026-12-19))
- **Autorzy:** Maciej Bułhak, Hubert Olszak (przegląd)

---

## 1. Kontekst

- Rejestracja e-mailem i hasłem z aktywacją linkiem, reset hasła przez e-mail, edycja i usunięcie konta (2.1).
- Rejestracja i logowanie przez zewnętrznego dostawcę OAuth 2.0 / OIDC, np. Google (2.1); wymóg tematu z PPSI2.
- REST API ma być bezstanowe, a frontend i backend wdrażane osobno (3.1).
- Hasła haszowane algorytmem adaptacyjnym (bcrypt lub Argon2), z wymaganą minimalną siłą (3.3).
- Role: wolontariusz, organizator (członek konkretnej organizacji), administrator; kontrola własności zasobów, np. organizacja edytuje tylko własne akcje (3.3).
- Zablokowany użytkownik albo organizacja muszą stracić dostęp (2.3, 2.11).
- Backend w Django z Django REST Framework ([ADR-002](002-backend-django-rest-framework.md)).

---

## 2. Rozważane opcje

### Opcja 1: JWT z krótkim czasem życia i refresh token w ciasteczku HttpOnly; konta i Google przez django-allauth

Access token JWT (djangorestframework-simplejwt) żyje około 15 minut. Refresh token jest rotowany przy każdym użyciu, a zużyte trafiają na czarną listę. Refresh token leży w ciasteczku HttpOnly. Rejestrację, aktywację e-mailem, reset hasła i logowanie przez Google (authorization code flow po stronie backendu) obsługuje django-allauth, wystawione przez API.

- **Zalety:**
  - [+] API pozostaje bezstanowe, zgodnie z 3.1.
  - [+] allauth i simplejwt to sprawdzone biblioteki; nie piszemy własnej kryptografii ani obsługi OAuth.
  - [+] Refresh token w ciasteczku HttpOnly jest niedostępny dla JavaScriptu, więc trudniej go wykraść przez XSS.
  - [+] Argon2 to wbudowany hasher Django (wystarczy go ustawić jako pierwszy), a siłę hasła sprawdzają wbudowane walidatory.
- **Wady:**
  - [-] Access tokenu nie da się unieważnić przed wygaśnięciem, stąd krótki czas życia.
  - [-] allauth trzeba połączyć z JWT: przez tryb headless allauth albo przez dj-rest-auth. Po próbie obu wybraliśmy dj-rest-auth ([sekcja 6](#6-próba-bibliotek-2026-12-19)).

### Opcja 2: Sesje Django w ciasteczku

- **Zalety:**
  - [+] Najprostsze w Django (tak działał projekt z PPSI1), natychmiastowe wylogowanie i blokada.
- **Wady:**
  - [-] Stan po stronie serwera, niezgodny z bezstanowym API z założeń.
  - [-] Wymaga ochrony CSRF i dopilnowania ciasteczek między domeną frontendu a backendu.

### Opcja 3: Zewnętrzny serwer tożsamości (Keycloak albo usługa typu Auth0)

- **Zalety:**
  - [+] Gotowe logowanie, rejestracja, OAuth i panel zarządzania kontami.
- **Wady:**
  - [-] Dodatkowy kontener do skonfigurowania (Keycloak) albo zależność od dostawcy z limitami darmowego planu.
  - [-] Trudniej dopasować ekrany logowania do design systemu z PIG.

---

## 3. Decyzja

**Wybieramy opcję 1: konta i logowanie przez Google w django-allauth, hasła w Argon2, krótki JWT jako access token i rotowany refresh token w ciasteczku HttpOnly (djangorestframework-simplejwt z czarną listą). allauth łączymy z JWT przez dj-rest-auth.**

---

## 4. Uzasadnienie

Opcja 1 jako jedyna spełnia jednocześnie bezstanowe API i osobne wdrożenia frontendu i backendu, a najtrudniejsze części (aktywacja e-mailem, reset hasła, OAuth z Google, haszowanie) dają gotowe biblioteki. Sesje są w Django najprostsze, ale łamią założenie 3.1. Zewnętrzny serwer tożsamości to sporo dodatkowej konfiguracji przy jednym dostawcy logowania.

---

## 5. Konsekwencje

### Pozytywne
- Jeden mechanizm autoryzacji dla kont e-mailowych i kont z Google.
- Blokada użytkownika działa od razu, bo każde żądanie z access tokenem i tak odczytuje konto z bazy; jego refresh tokeny trafiają na czarną listę.
- Reset i zmiana hasła też kończą sesje od razu: token zawiera skrót zapisanego hasła, sprawdzany przy każdym żądaniu, a refresh tokeny trafiają na czarną listę.

### Negatywne
- Ciasteczko z refresh tokenem wymaga, żeby frontend i backend były w tej samej domenie (np. subdomeny `app.` i `api.`). Inaczej przeglądarki mogą je blokować jako ciasteczko stron trzecich. Uwzględniamy to w [ADR-009](009-wdrozenie-docker-compose-i-ci.md).

### Neutralne (zadania)
- Rejestracja aplikacji w Google Cloud Console: klient OAuth i adresy przekierowań dla środowiska lokalnego i produkcji. Sekrety tylko w zmiennych środowiskowych, nigdy w repozytorium.
- Role globalne (użytkownik, administrator) plus członkostwo w organizacji z rolą organizatora, sprawdzane klasami uprawnień DRF.
- Do ustalenia: łączenie konta e-mailowego z kontem Google o tym samym, zweryfikowanym adresie.
- Wersje dj-rest-auth i django-allauth przypięte w `uv.lock`; aktualizacja allauth tylko razem z testami logowania, bo dj-rest-auth korzysta z jego wewnętrznych ustawień (sekcja 6).

---

## 6. Próba bibliotek (2026-12-19)

Oba sposoby podłączyliśmy na próbę do backendu z `main` (Django 5.2, model użytkownika logowanego e-mailem) i przeszliśmy tę samą ścieżkę w teście: rejestracja, link aktywacyjny z e-maila, logowanie, wywołanie naszego API z tokenem, odświeżenie tokenu, reset hasła, wylogowanie, słabe hasło, logowanie przez Google w konfiguracji i dokumentacja API.

| | allauth w trybie headless (65.23) | dj-rest-auth 7.2 z simplejwt 5.5 |
|---|---|---|
| Rejestracja, aktywacja, logowanie, reset hasła | działa bez własnego kodu | działa po dopisaniu ok. 20 linii (niżej) |
| Link w e-mailu prowadzi do frontendu | ustawienie `HEADLESS_FRONTEND_URLS` | własny adapter allauth (5 linii) |
| Gdzie trafiają tokeny | w treści odpowiedzi; frontend musi je sam przechowywać | w ciasteczkach HttpOnly, `SameSite=Lax`, jak zakłada ta decyzja |
| Rotacja refresh tokenu, stary odrzucony | tak | tak, z czarną listą simplejwt |
| Wylogowanie | unieważnia refresh token; access token działa do wygaśnięcia | usuwa oba ciasteczka |
| Nasze API (DRF) z tokenem | tak (`JWTTokenAuthentication`) | tak (`JWTCookieAuthentication`, ciasteczko albo nagłówek) |
| Endpointy w naszej dokumentacji `/docs` | nie: osobna specyfikacja pod `/_allauth/openapi.json` | tak, razem z resztą API, bez ostrzeżeń drf-spectacular |
| Logowanie przez Google | wbudowane | widok `SocialLoginView` z allauth (8 linii) |
| Komunikaty po polsku | tak | tak |
| Utrzymanie | 27 wydań w 2026, ostatnie 17.12 | 4 wydania w 2026, ostatnie w marcu; ostrzeżenia o przestarzałych ustawieniach allauth |

Własny kod potrzebny przy dj-rest-auth:
- formularz rejestracji bez pola `username`, bo dj-rest-auth uznaje je za wymagane, gdy nie ma go w `ACCOUNT_SIGNUP_FIELDS` (błąd biblioteki);
- adapter allauth, który kieruje link aktywacyjny do frontendu;
- nazwana ścieżka `password_reset_confirm`, która przekierowuje link z e-maila resetu hasła do frontendu;
- widok logowania przez Google.

**Wybór: dj-rest-auth z simplejwt.** Spełnia tę decyzję bez zmian: refresh token w ciasteczku HttpOnly, czarna lista zużytych tokenów po rotacji, a endpointy logowania są w tej samej specyfikacji OpenAPI co reszta API, której wymagają PPSI2 i WDZPD. Allauth w trybie headless jest lepiej utrzymany i nie wymaga własnego kodu, ale oddaje tokeny w treści odpowiedzi, więc przechowanie ich bezpiecznie po stronie frontendu wymagałoby więcej pracy niż obejścia w dj-rest-auth. Ryzyko słabszego utrzymania ograniczamy przypięciem wersji. Konta, adresy e-mail i konta Google zapisuje w obu przypadkach allauth, więc ewentualna zmiana na tryb headless nie wymaga migracji danych.
