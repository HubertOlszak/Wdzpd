#!/usr/bin/env bash
# Kopia bazy i plików z media/ do Azure Blob Storage. Co noc uruchamia ją timer
# (instrukcja: zaliczenie/docs/serwer.md).
#
# Serwer przedstawia się tożsamością zarządzaną maszyny, więc nie ma tu żadnego hasła. Wolno mu tylko
# dodawać nowe pliki: nie odczyta, nie nadpisze ani nie skasuje wcześniejszych kopii.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
umask 077

# Adres kontenera: https://KONTO.blob.core.windows.net/kopie
url=$(sed -n 's/^BACKUP_URL=//p' .env)
[ -n "$url" ] || { echo "Brak BACKUP_URL w .env."; exit 1; }

# Blokada z deploy.sh: kopia czeka na koniec wdrożenia, a wdrożenie ruszy po niej.
exec 9>.git/deploy.lock
flock --timeout 2700 9 || { echo "Wdrożenie trwa za długo, kopia się nie zaczęła."; exit 1; }

name=$(date +%Y%m%d-%H%M%S)
files=$(mktemp --directory)
trap 'rm -rf "$files"' EXIT

token=$(curl --silent --show-error --fail --max-time 10 --retry 5 --header 'Metadata: true' \
  'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fstorage.azure.com%2F' \
  | jq --exit-status --raw-output .access_token) || { echo "Azure nie wydał tokenu: maszyna nie ma tożsamości wdzpd-kopie?"; exit 1; }

# Dzięki sumie kontrolnej Azure odrzuci plik uszkodzony po drodze. Token idzie przez wejście,
# żeby nie było go widać na liście procesów.
upload() {
  printf 'Authorization: Bearer %s' "$token" | curl --silent --show-error --fail-with-body --retry 3 \
    --header @- --header 'x-ms-version: 2023-11-03' --header 'x-ms-blob-type: BlockBlob' \
    --header "Content-MD5: $(openssl md5 -binary "$files/$1" | base64)" \
    --upload-file "$files/$1" "$url/$name-$1"
  echo "Wysłano $name-$1, $(stat --format %s "$files/$1") B"
}

docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' </dev/null >"$files/baza.dump"
# Czy zrzut da się odczytać.
docker compose exec -T db pg_restore --list <"$files/baza.dump" >/dev/null
upload baza.dump

# Po bazie, żeby w kopii były wszystkie pliki, o których baza wie.
docker compose exec -T backend tar -czf - -C media --exclude ./status . </dev/null >"$files/media.tar.gz"
upload media.tar.gz

# Datę ostatniej udanej kopii Caddy pokazuje pod api.DOMENA/backup, a GitHub Actions pilnuje, czy jest świeża.
date --utc +%FT%TZ | docker compose exec -T backend sh -c 'mkdir -p media/status && cat >media/status/backup'
