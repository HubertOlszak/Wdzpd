#!/usr/bin/env bash
# Odtworzenie z kopii pobranej z Azure (instrukcja: zaliczenie/docs/serwer.md).
#
#   deploy/restore.sh BAZA.dump [MEDIA.tar.gz]
#
# Zastępuje bazę działającej aplikacji, a dotychczasowa zostaje obok jako `przed_odtworzeniem`.
# Pliki z kopii trafiają do media/; tych, których w kopii nie ma, skrypt nie usuwa.
set -euo pipefail
[ $# -ge 1 ] || { echo "Użycie: deploy/restore.sh BAZA.dump [MEDIA.tar.gz]"; exit 1; }
dump=$(readlink -e "$1") || { echo "Nie ma pliku $1."; exit 1; }
media=
if [ $# -ge 2 ]; then media=$(readlink -e "$2") || { echo "Nie ma pliku $2."; exit 1; }; fi
cd "$(dirname "$(readlink -f "$0")")/.."

# Ta sama blokada co w deploy.sh i backup.sh.
exec 9>.git/deploy.lock
flock --timeout 2700 9 || { echo "Trwa wdrożenie albo kopia."; exit 1; }

echo "== Wczytywanie do osobnej bazy (aplikacja działa)"
docker compose exec -T db sh -ec '
  export PGUSER="$POSTGRES_USER"
  dropdb --if-exists odtwarzana
  createdb --template template0 odtwarzana
  pg_restore --exit-on-error --no-owner --dbname odtwarzana
' <"$dump"

echo "== Zamiana baz"
# Także po błędzie aplikacja ma wstać. Przy starcie backend wykona migracje nowsze niż kopia.
trap 'docker compose up -d --wait' EXIT
docker compose stop backend worker beat
docker compose exec -T db sh -ec '
  export PGUSER="$POSTGRES_USER"
  dropdb --if-exists przed_odtworzeniem
  psql --quiet --set ON_ERROR_STOP=1 --dbname postgres \
    --command "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO przed_odtworzeniem" \
    --command "ALTER DATABASE odtwarzana RENAME TO \"$POSTGRES_DB\""
' </dev/null

if [ -n "$media" ]; then
  echo "== Pliki"
  docker compose run --rm --no-deps -T backend tar -xzf - -C media <"$media"
fi
echo "== Uruchamianie"
