# Model danych

Model całego systemu na podstawie [założeń](za%C5%82o%C5%BCenia.md) i [event stormingu](event-storming.md). Tabele rdzenia (konta, słowniki, organizacje, akcje, zgłoszenia) są już w kodzie. Tabele realizacji, potwierdzeń, powiadomień i logów to propozycja dla modułów Huberta: autor modułu może je zmienić, a wtedy poprawia też ten diagram.

Nazwy w diagramie to nazwy modeli i pól w kodzie (`backend/`). Typ `point` to `geography(Point, 4326)` z PostGIS ([ADR-004](adr/004-baza-postgresql-postgis.md)).

## Diagram

```mermaid
erDiagram
    USER }o--o{ SKILL : "ma umiejętności"
    USER }o--o{ CATEGORY : "interesuje się"
    USER ||--o{ MEMBERSHIP : "jest organizatorem"
    ORGANIZATION ||--o{ MEMBERSHIP : "ma organizatorów"
    ORGANIZATION ||--o{ EVENT : "organizuje"
    CATEGORY ||--o{ EVENT : "określa rodzaj"
    EVENT }o--o{ SKILL : "wymaga"
    EVENT ||--o{ SIGNUP : "ma zgłoszenia"
    USER ||--o{ SIGNUP : "składa"
    SIGNUP ||--o| ATTENDANCE : "ma obecność"
    SIGNUP ||--o{ CERTIFICATE : "dostaje potwierdzenia"
    CERTIFICATE |o--o| CERTIFICATE : "zastępuje"
    USER ||--o{ FOLLOW : "obserwuje"
    ORGANIZATION ||--o{ FOLLOW : "jest obserwowana"
    USER ||--o{ NOTIFICATION : "otrzymuje"
    USER ||--o| NOTIFICATION_SETTINGS : "ustawia"
    USER |o--o{ APP_LOG : "wywołuje"

    USER {
        bigint id PK
        string email UK "logowanie"
        string password "Argon2"
        string first_name
        string last_name
        bool is_active "false: konto zablokowane"
        bool is_staff "administrator"
        string city
        point location "środek obszaru zainteresowania"
        int search_radius_km
        datetime terms_accepted_at
        bool location_consent
        datetime date_joined
        datetime deleted_at "pusta: konto nieusunięte"
    }
    SKILL {
        bigint id PK
        string name UK "bez względu na wielkość liter"
    }
    CATEGORY {
        bigint id PK
        string name UK "rodzaj wolontariatu, bez względu na wielkość liter"
    }
    ORGANIZATION {
        bigint id PK
        string name
        text description
        string logo "plik"
        string email
        string phone
        string website
        string address
        string city
        string nip
        string krs
        string status "pending, approved, rejected"
        text rejection_reason
        datetime decided_at
        datetime blocked_at "pusta: niezablokowana"
        datetime created_at
    }
    MEMBERSHIP {
        bigint id PK
        bigint organization_id FK
        bigint user_id FK
        datetime joined_at
    }
    EVENT {
        bigint id PK
        bigint organization_id FK
        bigint category_id FK
        string title
        text description
        string address
        string city
        point location "z geokodowania"
        datetime starts_at
        datetime ends_at "później niż starts_at"
        int capacity "co najmniej 1"
        string status "draft, published, finished, cancelled"
        datetime created_at
        datetime updated_at
    }
    SIGNUP {
        bigint id PK
        bigint event_id FK
        bigint volunteer_id FK
        string status "pending, approved, waitlisted, rejected, withdrawn"
        text comment "komentarz organizatora"
        datetime created_at "kolejność listy rezerwowej"
        datetime decided_at
    }
    ATTENDANCE {
        bigint signup_id PK, FK
        bool present
        decimal hours "domyślnie czas trwania akcji"
        bigint marked_by_id FK
        datetime marked_at
    }
    CERTIFICATE {
        bigint id PK
        bigint signup_id FK
        string number UK
        string verification_code UK "do kodu QR"
        int version
        bigint replaces_id FK "poprzednia wersja"
        string file "PDF"
        string sha256
        string volunteer_name "dane z chwili wystawienia"
        string organization_name
        string event_title
        decimal hours
        bigint issued_by_id FK
        datetime issued_at
        datetime revoked_at
    }
    FOLLOW {
        bigint id PK
        bigint user_id FK
        bigint organization_id FK
        datetime created_at
    }
    NOTIFICATION {
        bigint id PK
        bigint recipient_id FK
        string kind "np. signup_approved"
        string title
        text body
        string url
        datetime created_at
        datetime read_at
        datetime emailed_at
    }
    NOTIFICATION_SETTINGS {
        bigint user_id PK, FK
        bool in_app
        bool email
        string frequency "immediately, daily"
    }
    APP_LOG {
        bigint id PK
        datetime created_at
        string level
        string kind "np. organization_approved"
        text message
        bigint user_id FK
        string request_id
        json data "bez haseł i tokenów"
    }
```

## Moduły

| Moduł (aplikacja Django) | Tabele | Stan | Issue |
|---|---|---|---|
| `accounts` | USER | w kodzie | #12, #13 |
| `dictionaries` | SKILL, CATEGORY | w kodzie | #12 |
| `organizations` | ORGANIZATION, MEMBERSHIP | w kodzie | #12, #16 |
| `events` | EVENT | w kodzie | #12, #17 |
| `signups` | SIGNUP | w kodzie | #12, #18, #19 |
| realizacja i potwierdzenia | ATTENDANCE, CERTIFICATE | propozycja | #43, #44 |
| powiadomienia | FOLLOW, NOTIFICATION, NOTIFICATION_SETTINGS | propozycja | #53 |
| logi | APP_LOG | propozycja | #55 |

Rekomendacje (#22) i statystyki (#54) nie mają własnych tabel: liczą wyniki z pozostałych.

## Decyzje w modelu

- **Logowanie e-mailem.** Konto nie ma nazwy użytkownika, a adres e-mail jest unikalny bez względu na wielkość liter.
- **Profil w koncie.** Umiejętności, zainteresowania i obszar są polami użytkownika, bez osobnej tabeli profilu.
- **Punkt w profilu tylko za zgodą.** Bez `location_consent` nie da się go zapisać, a wycofanie zgody go usuwa. Miejscowość użytkownik wpisuje sam, więc zgody nie wymaga.
- **Obszar zainteresowania to jedno miejsce.** Zmiana miejscowości na inną bez nowego punktu usuwa stary punkt, tak jak zmiana adresu akcji.
- **Administrator to `is_staff`**, a blokada konta to `is_active = false`. Aktywację adresu e-mail obsłuży biblioteka kont (#11, #13).
- **Blokada konta odcina dostęp, ale nie zmienia danych.** Zgłoszenia zostają na swoich miejscach, a organizacje bez zmian, także gdy zablokowany był ich jedynym organizatorem. Odblokowanie przywraca więc stan sprzed blokady, razem z rolą administratora.
- **Nowe hasło kończy sesje.** Reset i zmiana hasła unieważniają wszystkie tokeny konta; przy zmianie zalogowana zostaje tylko bieżąca przeglądarka.
- **Administrator nie zmienia ani nie usuwa własnego konta**, dopóki inny administrator nie odbierze mu roli, więc zawsze zostaje co najmniej jeden. Kont superużytkowników (`is_superuser`, zakładane w konsoli) nie zmienia przez API nikt.
- **Używanej pozycji słownika nie można usunąć**, bo zniknęłaby z profili i akcji. Można zmienić jej nazwę.
- **Blokada organizacji jest osobno od statusu.** Odblokowanie przywraca stan sprzed blokady.
- **Odrzucona organizacja może się poprawić.** Po zmianie profilu przez organizatora wraca do statusu `pending`, bez zakładania nowej.
- **Lista rezerwowa to zgłoszenia ze statusem `waitlisted`**, w kolejności `created_at`. Osobna tabela kolejki nie jest potrzebna.
- **Nowe zgłoszenie nie wyprzedza listy rezerwowej.** Trafia na jej koniec, gdy zatwierdzonych jest komplet albo ktoś już na niej czeka.
- **Awans z listy rezerwowej nie zatwierdza.** Awansowany przechodzi do `pending` i czeka na decyzję organizatora, tak jak w [scenariuszu z person](persony.md#założenie-wspólnego-scenariusza).
- **Po zatwierdzeniu kompletu oczekujący trafiają na listę rezerwową** w kolejności zapisu, a nie są odrzucani. Gdy ktoś się wycofa, awansują bez ponownego zapisu.
- **Organizator nie omija kolejki.** Zatwierdza tylko oczekujących, a na liście rezerwowej liczy się czas zapisu.
- **Organizator decyduje do końca akcji**, bo ktoś może przyjść, zanim zdąży go zatwierdzić. Od rozpoczęcia akcji nikt nie awansuje sam, a wolne miejsce może dostać każdy z listy.
- **Zapisać się i wycofać można do rozpoczęcia akcji.** Późne wycofanie jest lepsze niż nieobecność bez słowa, a miejsce dostaje następna osoba.
- **Kolizja terminów wymaga zgody, ale nie blokuje.** Zapis na akcję w czasie innej przechodzi dopiero po potwierdzeniu przez wolontariusza.
- **Anulowanie akcji nie zmienia statusów zgłoszeń.** Zapisy, wycofania i awanse są wtedy zamknięte, a po zgłoszeniach widać, kogo powiadomić.
- **Jedno aktywne zgłoszenie na akcję.** Baza nie pozwoli na drugie zgłoszenie oczekujące, zatwierdzone albo na liście rezerwowej. Po wycofaniu albo odrzuceniu można zapisać się ponownie.
- **Konta z historią nie usuwamy.** Zgłoszenie, także wycofane, blokuje usunięcie konta, więc usunięcie na żądanie oznacza anonimizację, a potwierdzenia mają kopię danych z chwili wystawienia. Konto bez zgłoszeń znika całe.
- **Anonimowe konto ma `deleted_at`** i na zawsze zostaje nieaktywne. Z pól zostają tylko `id` i `date_joined`, a adres zastępuje losowy, więc na poprzedni można od razu założyć nowe konto.
- **Klucz do konta decyduje, co znika.** Dane z `CASCADE` (adresy e-mail, połączenie z Google, członkostwo) znikają zawsze, a z `PROTECT` (zgłoszenia) zostają przy anonimowym koncie. Komentarze organizatora czyścimy, bo mogły zawierać dane wolontariusza.
- **Usunięcie konta wycofuje zgłoszenia na nierozpoczęte akcje**, więc miejsce dostaje następna osoba z listy rezerwowej.
- **Nadchodząca akcja nie zostaje bez organizatora.** Jej jedyny organizator najpierw ją anuluje, a dopiero potem usuwa konto.
- **Organizacja bez organizatora zostaje tylko z historią.** Jeśli nie miała opublikowanych akcji, znika razem z kontem ostatniego organizatora, bo jej dane są często danymi tej osoby.
- **Akcja kończy się po rozpoczęciu i ma co najmniej jedno miejsce.** Pilnuje tego baza, nie tylko formularz.
- **Usunąć można tylko szkic akcji.** Opublikowaną można anulować, więc zapisani zawsze widzą, co się z nią stało.
- **Limitu miejsc nie można obniżyć** poniżej liczby zatwierdzonych zgłoszeń.
- **Akcja kończy się sama po terminie**, bez udziału organizatora. Sprawdza to co 5 minut zadanie okresowe.
- **Blokada organizacji ukrywa jej akcje**, ale nie zmienia ich statusu, więc odblokowanie je przywraca.
- **Polecamy tylko akcje, na które można się od razu zapisać:** z wolnym miejscem i pustą listą rezerwową, bo inaczej nowe zgłoszenie trafiłoby na jej koniec.
- **Rekomendacja zawsze ma powód.** Akcja, do której nic nie pasuje, nie jest polecana. Gdy nie pasuje żadna albo profil jest pusty, użytkownik dostaje najbliższe akcje bez powodów, żeby strona główna nie była pusta.
- **Akcja poza promieniem nie jest „blisko”**, ale może być polecona z innego powodu. Gdy brakuje punktu na mapie, porównujemy miejscowość.
- **Wcześniejsza aktywność to zakończone akcje z zatwierdzonym zgłoszeniem.** Gdy będzie ATTENDANCE (#43), można liczyć tylko te, na których wolontariusz był.

## Gorące punkty, od których zależy logika

Model pozwala na każdą odpowiedź na pytania z [event stormingu](event-storming.md#gorące-punkty); rozstrzygnięcia zmieniają tylko logikę modułów:

- 1: co z oczekującymi, gdy organizator zatwierdzi komplet: przyjęta propozycja jest wyżej, w decyzjach (#19);
- 2, 3 i 4: awans, kolizje terminów i wycofanie: przyjęte propozycje są wyżej, w decyzjach (#18);
- 5, 6, 7 i 10: usuwanie, zmniejszenie limitu, kończenie i blokada akcji: przyjęte propozycje są wyżej, w decyzjach (#17);
- 9: usunięcie konta: przyjęta propozycja jest wyżej, w decyzjach;
- 8 i 13: wydawanie i weryfikacja potwierdzeń (#44);
- 12: członkowie zespołu organizacji działają od razu, bo organizator to wpis w MEMBERSHIP.
