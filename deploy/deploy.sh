#!/usr/bin/env bash
# Wdrożenie na serwerze (README, „Nowa wersja”).
#
#   deploy/deploy.sh          najnowszy commit z main z zielonym CI; tak uruchamia go timer
#   deploy/deploy.sh COMMIT   wskazany commit z main, bez patrzenia na CI: ponowienie po błędzie,
#                             wdrożenie awaryjne albo powrót do starszej wersji
#
# Gdy nowa wersja nie wstanie, wraca poprzednia, razem z bazą, jeśli zaczęły się migracje.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

runs_url="https://api.github.com/repos/HubertOlszak/Wdzpd/actions/workflows/ci.yml/runs"
images="wdzpd-backend-prod wdzpd-frontend-prod"
# Ta sama ścieżka jest w README. Kopie sprzed wdrożeń mają przedrostek „przed-”.
backups=~/kopie
keep_backups=10

step() { echo "== $*"; }

# Jedno wdrożenie naraz, także gdy ktoś uruchomi skrypt ręcznie obok timera.
exec 9>.git/deploy.lock
flock --nonblock 9 || { echo "Trwa inne wdrożenie albo kopia zapasowa."; exit 0; }

caddy_reload() { docker compose exec -T caddy caddy reload --config /etc/caddy/Caddyfile; }

# Tak jak z przeglądarki, przez Caddy i HTTPS, ale bez wychodzenia z serwera.
request() {
  curl --silent --show-error --fail --max-time 10 --retry 5 --retry-delay 3 --retry-all-errors \
    --resolve "$1.$domain:443:127.0.0.1" "https://$1.$domain$2"
}

# Zapisy są już zatrzymane, więc w kopii jest wszystko, co zdążyli zapisać użytkownicy.
backup() {
  local file
  file="$backups/przed-$(date +%Y%m%d-%H%M%S)-${target:0:7}.dump"
  install --directory --mode 700 "$backups"
  install --mode 600 /dev/null "$file"
  docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' </dev/null >"$file"
  dump=$file
  # Nazwy zaczynają się od daty, więc najstarsze są na początku listy.
  printf '%s\n' "$backups"/przed-*.dump | head -n "-$keep_backups" | xargs -r rm --
}

# Do osobnej bazy i dopiero potem zamiana, więc nieudane odtwarzanie niczego nie psuje.
restore() {
  docker compose exec -T db sh -ec '
    export PGUSER="$POSTGRES_USER"
    dropdb --if-exists odtwarzana
    createdb --template template0 odtwarzana
    pg_restore --exit-on-error --dbname odtwarzana
    dropdb --force "$POSTGRES_DB"
    psql --quiet --dbname postgres --command "ALTER DATABASE odtwarzana RENAME TO \"$POSTGRES_DB\""
  ' <"$dump"
}

rollback() {
  set +e
  trap '' TERM INT HUP
  step "Nie udało się. Ostatnie logi:"
  docker compose logs --tail 40 backend worker beat caddy
  step "Powrót do ${previous:0:7}"
  # Timer nie próbuje tego commita drugi raz; następny wdroży normalnie.
  git update-ref refs/deploy/skip "$target"
  git checkout --quiet -B main "$previous"
  for image in $images; do docker tag "$image:poprzedni" "$image:latest"; done
  if [ -n "$dump" ]; then
    step "Odtwarzanie bazy z $dump"
    docker compose stop backend worker beat
    restore || step "BAZA NIEODTWORZONA, zostaje po migracjach"
  fi
  if docker compose up -d --remove-orphans --wait --wait-timeout 180 && caddy_reload && request api /health >/dev/null; then
    step "Działa poprzednia wersja, ${previous:0:7}"
  else
    step "POPRZEDNIA WERSJA TEŻ NIE DZIAŁA, potrzebna ręczna naprawa"
  fi
}

# Także po sygnale, np. gdy systemd przerwie zbyt długie wdrożenie.
finish() {
  local status=$?
  if [ "$status" -ne 0 ] && [ -n "$deploying" ]; then rollback; fi
  exit "$status"
}
deploying=
dump=
trap finish EXIT
trap 'exit 1' TERM INT HUP

git fetch --quiet origin main
# Ostatnie udane wdrożenie; puste przed pierwszym. Kontenery tego nie powiedzą, bo po przerwanym
# wdrożeniu mogą już być z nowej wersji.
current=$(git rev-parse --verify --quiet refs/deploy/current || true)

if [ $# -gt 0 ]; then
  target=$(git rev-parse --verify --quiet "$1^{commit}") || { echo "Nie ma commita $1."; exit 1; }
  git merge-base --is-ancestor "$target" origin/main || { echo "Tego commita nie ma na main."; exit 1; }
else
  [ "$current" != "$(git rev-parse origin/main)" ] || exit 0
  # API bez logowania pozwala na 60 zapytań na godzinę, dlatego pytamy dopiero, gdy na main jest coś nowego.
  target=$(curl --silent --show-error --fail --max-time 20 \
    "$runs_url?branch=main&event=push&status=success&per_page=1" | jq --raw-output '.workflow_runs[0].head_sha')
  git merge-base --is-ancestor "$target" origin/main
  [ "$target" != "$current" ] || exit 0
  # Nigdy wstecz: CI najnowszego commita mogło się jeszcze nie skończyć.
  git merge-base --is-ancestor HEAD "$target" || exit 0
  if [ "$target" = "$(git rev-parse --verify --quiet refs/deploy/skip)" ]; then
    echo "Pomijam ${target:0:7}, bo się nie wdrożył albo został wycofany. Ponowienie: deploy/deploy.sh ${target:0:7}"
    exit 0
  fi
fi

previous=${current:-$(git rev-parse HEAD)}
domain=$(docker compose config --format json | jq --raw-output .services.caddy.environment.DOMAIN)
step "Wdrażanie ${target:0:7}, wcześniej ${previous:0:7}"

# Po przerwanym wdrożeniu `latest` też może już być nowszy; wtedy zostaje wcześniejszy `poprzedni`.
revision=$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' wdzpd-backend-prod:latest)
if [ "$revision" = "$current" ]; then
  for image in $images; do docker tag "$image:latest" "$image:poprzedni"; done
fi

deploying=1
git checkout --quiet -B main "$target"

step "Budowanie obrazów (stara wersja nadal działa)"
export APP_VERSION=$target
# Druga próba na wypadek chwilowych kłopotów z pobieraniem pakietów.
docker compose build </dev/null || { sleep 30; docker compose build </dev/null; }

if ! docker compose run --rm --no-deps -T backend python manage.py migrate --check </dev/null; then
  step "Są nowe migracje, więc najpierw kopia bazy"
  docker compose stop beat worker backend
  backup
fi

step "Uruchamianie"
docker compose up -d --remove-orphans --wait --wait-timeout 180
caddy_reload

step "Sprawdzenie"
[ "$(request api /health | jq --raw-output .version)" = "$target" ]
request app / >/dev/null
deploying=

# Po powrocie do starszej wersji timer nie wdroży od razu z powrotem tej, którą wycofano.
if [ -n "$current" ] && [ "$target" != "$current" ] && git merge-base --is-ancestor "$target" "$current"; then
  git update-ref refs/deploy/skip "$current"
fi
git update-ref refs/deploy/current "$target"

step "Sprzątanie"
docker image prune --force --filter label=com.docker.compose.project=wdzpd | tail -n 1
docker builder prune --force --max-used-space 4GB | tail -n 1
step "Działa ${target:0:7}"
