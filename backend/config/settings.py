"""Ustawienia Django. Wszystko, co zależy od środowiska, pochodzi ze zmiennych z `.env.example`."""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()

# Bez wartości domyślnej: brak klucza ma zatrzymać start aplikacji.
SECRET_KEY = env("DJANGO_SECRET_KEY")
# Commit, z którego zbudowano obraz produkcyjny; lokalnie pusty.
APP_VERSION = env("APP_VERSION", default="")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    "core",
    "accounts",
    "dictionaries",
    "organizations",
    "events",
    "signups",
    "recommendations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env("POSTGRES_DB"),
        "USER": env("POSTGRES_USER"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST", default="localhost"),
        "PORT": env.int("POSTGRES_PORT", default=5432),
        # Przy niedostępnej bazie /health ma odpowiedzieć szybko, a nie wisieć.
        "OPTIONS": {"connect_timeout": 5},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# Pierwszy hasher służy do zapisu nowych haseł.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Czasy są w bazie w UTC, a strefa dotyczy wyświetlania (ADR-004).
LANGUAGE_CODE = "pl"
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# Tu `collectstatic` zbiera pliki panelu admina przy budowaniu obrazu produkcyjnego.
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Liczniki limitów logowania. Na serwerze backend działa w kilku procesach, więc są wspólne,
# w Redisie. Bez CACHE_URL (lokalnie i w testach) wystarcza pamięć procesu.
CACHES = {"default": env.cache_url("CACHE_URL", default="locmemcache://")}

# Django oddaje e-maile do kolejki, a wysyła je worker przez EMAIL_TRANSPORT_BACKEND.
EMAIL_BACKEND = "core.mail.QueuedEmailBackend"
EMAIL_TRANSPORT_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
# Lokalnie Mailpit z Docker Compose; na serwerze SMTP dostawcy z loginem i TLS.
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=1025)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Wdzpd <no-reply@localhost>")

# Zadania w tle (ADR-007): kolejka w Redisie, wykonuje je usługa `worker`.
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
# Gdy Redis nie odpowiada, żądanie ma się po kilku sekundach skończyć błędem, a nie wisieć.
# Jedno ponowienie wystarcza na połączenie zerwane przez restart Redisa.
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 3}
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 1, "interval_start": 0}
# Wyników nie zapisujemy: to, co ma zostać, zadanie zapisuje w bazie.
CELERY_TASK_IGNORE_RESULT = True
# Zawieszone zadanie nie może blokować workera.
CELERY_TASK_TIME_LIMIT = 5 * 60
CELERY_TIMEZONE = TIME_ZONE
# Zadania okresowe; dodaje je do kolejki usługa `beat`. Godziny są w czasie polskim.
CELERY_BEAT_SCHEDULE = {
    "finish-ended-events": {
        "task": "events.tasks.finish_ended_events",
        "schedule": crontab(minute="*/5"),
        # Po przerwie w pracy workera nie ma czego nadrabiać, wystarczy najnowsze uruchomienie.
        "options": {"expires": 5 * 60},
    },
}

# Strona frontendu, do której prowadzą linki z e-maili (aktywacja konta, nowe hasło).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:8080").rstrip("/")

# Rekomendacje akcji (issue #22). Waga to najwięcej punktów, jakie daje kryterium; 0 je wyłącza.
RECOMMENDATIONS = {
    "WEIGHTS": {
        "interests": 3,
        "nearby": 3,
        "skills": 2,
        "known_organization": 1,
        "similar_events": 1,
    },
    # Gdy użytkownik wskazał punkt na mapie, ale nie podał promienia.
    "DEFAULT_RADIUS_KM": 30,
}

REST_FRAMEWORK = {
    # JWT z ciasteczka albo z nagłówka Authorization (ADR-005). Sesja zostaje dla zalogowanych
    # w panelu admina, żeby mogli od razu używać Swagger UI.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "dj_rest_auth.jwt_auth.JWTCookieAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Domyślnie zamknięte: widok publiczny musi to jawnie zadeklarować.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Limit tylko dla widoków logowania i rejestracji (throttle_scope w dj-rest-auth),
    # żeby utrudnić zgadywanie haseł i zalewanie skrzynek e-mailami. Obejmuje też
    # logowanie do panelu admina (accounts/admin.py).
    "DEFAULT_THROTTLE_CLASSES": ["accounts.throttling.AddressThrottle"],
    "DEFAULT_THROTTLE_RATES": {"dj_rest_auth": "30/min"},
    # Przed backendem stoi jedno proxy (nginx albo Caddy). Adres klienta to ostatni wpis
    # w X-Forwarded-For; wcześniejsze klient mógł dopisać sam, żeby obejść limit.
    "NUM_PROXIES": 1,
}

# Konta w django-allauth, wystawione w API przez dj-rest-auth (ADR-005, sekcja 6).
ACCOUNT_ADAPTER = "accounts.adapters.AccountAdapter"
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Wdzpd] "

# Logowanie przez Google (issue #15). Klient OAuth zakłada się w Google Cloud Console;
# identyfikator i sekret tylko w zmiennych środowiskowych.
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAccountAdapter"
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": env("GOOGLE_CLIENT_ID", default=""),
            "secret": env("GOOGLE_CLIENT_SECRET", default=""),
        },
        "SCOPE": ["openid", "email", "profile"],
        # Google potwierdza adresy e-mail, więc logowanie kontem Google z adresem istniejącego
        # konta loguje do tego konta. Gdy jego adres nie był potwierdzony, adapter kasuje hasło
        # (accounts/adapters.py), żeby ktoś, kto założył konto na cudzy adres, stracił dostęp.
        "EMAIL_AUTHENTICATION": True,
    }
}
# Po takim logowaniu konto Google zostaje połączone z kontem e-mailowym na stałe.
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True

REST_AUTH = {
    "USE_JWT": True,
    "SESSION_LOGIN": False,
    "TOKEN_MODEL": None,
    "JWT_AUTH_COOKIE": "access",
    "JWT_AUTH_REFRESH_COOKIE": "refresh",
    # Refresh token trafia tylko do endpointów logowania (odświeżenie, wylogowanie).
    "JWT_AUTH_REFRESH_COOKIE_PATH": "/api/v1/auth/",
    "JWT_AUTH_HTTPONLY": True,
    # Lax nie wysyła ciasteczek przy żądaniach POST z obcych stron, co chroni przed CSRF.
    "JWT_AUTH_SAMESITE": "Lax",
    "JWT_AUTH_SECURE": not DEBUG,
    "JWT_AUTH_RETURN_EXPIRATION": True,
    "OLD_PASSWORD_FIELD_ENABLED": True,
    "REGISTER_SERIALIZER": "accounts.serializers.RegisterSerializer",
    "PASSWORD_RESET_SERIALIZER": "accounts.serializers.PasswordResetSerializer",
    "PASSWORD_RESET_CONFIRM_SERIALIZER": "accounts.serializers.PasswordResetConfirmSerializer",
    "PASSWORD_CHANGE_SERIALIZER": "accounts.serializers.PasswordChangeSerializer",
    "USER_DETAILS_SERIALIZER": "accounts.serializers.UserSerializer",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    # Token pamięta skrót zapisanego hasła, więc po zmianie hasła nie działa żaden starszy.
    "CHECK_REVOKE_TOKEN": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Wdzpd API",
    "DESCRIPTION": "REST API systemu do zarządzania wolontariatem i akcjami społecznymi.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # Bez jawnych tagów grupą w Swagger UI jest część adresu po /api/v1 (np. auth), a nie „api”.
    "SCHEMA_PATH_PREFIX": r"/api/v[0-9]+",
    # Osobne opisy zapytań i odpowiedzi: logo wysyła się jako plik, a wraca jako adres.
    "COMPONENT_SPLIT_REQUEST": True,
    # Pole `status` ma kilka modułów, każdy z innymi wartościami. Bez tego dostają nazwy
    # w rodzaju Status609Enum, które zmieniają się przy każdym nowym module.
    "ENUM_NAME_OVERRIDES": {
        "OrganizationStatusEnum": "organizations.models.Organization.Status",
        "EventStatusEnum": "events.models.Event.Status",
        "SignupStatusEnum": "signups.models.Signup.Status",
        "RecommendationReasonEnum": "recommendations.services.Reason",
    },
}

# Serwer: HTTPS obsługuje Caddy, który przekazuje zapytania do Gunicorna (docker-compose.prod.yml).
if not DEBUG:
    # Caddy zawsze ustawia ten nagłówek sam, więc klient nie może go podrobić.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Pliki panelu admina wystawia sama aplikacja; lokalnie robi to runserver.
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    # Bez tego Django przy wyłączonym DEBUG nie zapisuje nigdzie błędów 500.
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"console": {"class": "logging.StreamHandler"}},
        "root": {"handlers": ["console"]},
    }
