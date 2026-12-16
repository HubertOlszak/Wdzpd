# Obraz deweloperski. Wariant produkcyjny dochodzi z wdrożeniem (issue #10).
FROM python:3.12-slim-trixie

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
RUN uv sync --locked
COPY . .

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
