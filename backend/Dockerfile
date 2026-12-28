# Trzy etapy: wspólna podstawa, obraz produkcyjny i obraz deweloperski. Ostatni jest domyślny,
# więc bez `--target` (lokalnie i w CI) powstaje deweloperski.
FROM python:3.12-slim-trixie AS base

COPY --from=ghcr.io/astral-sh/uv:0.11.29 /uv /usr/local/bin/uv

# GeoDjango ładuje biblioteki systemowe; gdal-bin pociąga GDAL, GEOS i PROJ.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin \
    && rm -rf /var/lib/apt/lists/*

# Środowisko poza /app, żeby nie przykrył go podmontowany katalog z kodem.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app
COPY pyproject.toml uv.lock ./
EXPOSE 8000


FROM base AS production
RUN uv sync --locked --no-dev --compile-bytecode
COPY . .
# Ustawienia wymagają tych zmiennych, ale collectstatic ich nie używa i w obrazie nie zostają.
RUN DJANGO_SECRET_KEY=- POSTGRES_DB=- POSTGRES_USER=- POSTGRES_PASSWORD=- \
    python manage.py collectstatic --noinput
# Zapisywać można tylko w media/. Nowy wolumen przejmuje właściciela tego katalogu.
RUN useradd --no-create-home --uid 10001 app \
    && install -d -o app -g app media media/organizations media/organizations/logos
USER app
# Commit, z którego powstał obraz: zmienną pokazuje /health, a etykietę czyta deploy/deploy.sh.
# Na końcu, żeby nowy commit nie unieważniał pamięci podręcznej wcześniejszych warstw.
ARG APP_VERSION=""
ENV APP_VERSION=$APP_VERSION
LABEL org.opencontainers.image.revision=$APP_VERSION
# Ustawienia serwera są w gunicorn.conf.py.
CMD ["gunicorn"]


FROM base AS development
RUN uv sync --locked
COPY . .
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
