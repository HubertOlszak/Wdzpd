# Serwer: uruchomienie od zera i kopie zapasowe

Instrukcja dla osoby, która ma postawić system na nowym serwerze albo odzyskać dane po awarii. Codzienne wdrażanie nowych wersji jest opisane w [README](https://github.com/HubertOlszak/Wdzpd#wdrożenie-na-serwer), a wybór rozwiązań w [ADR-009](adr/009-wdrozenie-docker-compose-i-ci.md).

## Co jest gdzie

| Element | Gdzie | Dostęp |
|---|---|---|
| Kod i konfiguracja serwera | [repozytorium](https://github.com/HubertOlszak/Wdzpd) | publiczny |
| Baza i wgrane pliki | wolumeny Dockera na serwerze, kopie w Azure Blob Storage | Maciej |
| Serwer i magazyn kopii | Azure for Students | Maciej |
| Sekrety | plik `.env` na serwerze | Maciej |
| Domena i rekordy DNS | Name.com | Maciej |
| Wysyłanie e-maili | Resend | Maciej |
| Logowanie przez Google | Google Cloud Console, osobny klient dla serwera | Maciej |

**W kopii zapasowej są tylko baza i pliki z `media/`.** Reszty nie trzeba odtwarzać, tylko ustawić na nowo:

- `.env`: nowy klucz Django i hasło bazy można wygenerować, bo hasła użytkowników od nich nie zależą. Nowy klucz Django tylko wyloguje wszystkich. Klucz Resend i dane klienta Google trzeba wygenerować albo skopiować z ich paneli;
- certyfikaty HTTPS: Caddy pobierze nowe;
- kolejka zadań w Redisie: przepadają tylko e-maile, które akurat czekały na wysłanie.

## Serwer od zera

Całość zajmuje ok. godziny. Polecenia `az` wykonujemy na swoim komputerze ([Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), najpierw `az login`), pozostałe na serwerze. Serwer nie musi być w Azure: wystarczy maszyna x86 (obraz PostGIS nie ma wersji na ARM) z Ubuntu 24.04 i co najmniej 2 GB pamięci, ale kopie wymagają wtedy innego sposobu logowania do magazynu.

### 1. Maszyna

```
az group create --name wdzpd --location swedencentral
az vm create --resource-group wdzpd --name wdzpd --image Ubuntu2404 \
  --size Standard_B2als_v2 --storage-sku StandardSSD_LRS --os-disk-size-gb 32 \
  --public-ip-sku Standard --public-ip-address-allocation static --nsg-rule SSH \
  --admin-username maciej --ssh-key-values ~/.ssh/id_ed25519.pub
az vm open-port --resource-group wdzpd --name wdzpd --port 80,443
```

Drugie polecenie wypisuje publiczny adres IP. Azure for Students pozwala tylko na kilka regionów; ich listę pokazuje portal, w zasadach (Policy) subskrypcji.

### 2. DNS

W Name.com ustawiamy rekordy typu A dla `app` i `api` na adres serwera. Muszą działać przed krokiem 5, bo Caddy od razu prosi o certyfikaty: `nslookup app.wolontariat.dev`.

### 3. Docker, użytkownik i zabezpieczenia

Na serwerze, z konta `maciej`:

```
curl -fsSL https://get.docker.com | sudo sh
sudo adduser --disabled-password --gecos "" wdrozenia
sudo usermod -aG docker wdrozenia
sudo install -d -m 700 -o wdrozenia -g wdrozenia /home/wdrozenia/.ssh
sudo install -m 600 -o wdrozenia -g wdrozenia ~/.ssh/authorized_keys /home/wdrozenia/.ssh/

# Pamięć wymiany na czas budowania obrazów
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# SSH tylko z kluczem, bez konta root; z internetu tylko SSH, HTTP i HTTPS
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/10-wdzpd.conf
sudo sshd -t && sudo systemctl reload ssh
sudo ufw allow 22/tcp && sudo ufw allow 80/tcp && sudo ufw allow 443
sudo ufw --force enable
```

Przed wylogowaniem sprawdzamy w drugim oknie, że logowanie kluczem nadal działa.

### 4. Kod i `.env`

Jako `wdrozenia`, który ma dostęp do Dockera, ale nie ma `sudo`:

```
git clone https://github.com/HubertOlszak/Wdzpd.git
cd Wdzpd
cp .env.prod.example .env
chmod 600 .env
nano .env
```

W `.env` uzupełniamy domenę, sekrety i dane SMTP według komentarzy w pliku. `BACKUP_URL` to adres kontenera na kopie; bez niego aplikacja działa, ale kopie nie powstają.

Późniejszą zmianę w `.env` wczytuje to samo polecenie, które uruchamia aplikację. `flock` czeka na koniec wdrożenia albo kopii, żeby się z nimi nie zderzyć:

```
flock .git/deploy.lock docker compose up -d --wait
```

### 5. Start

```
docker compose up -d --build --wait
```

Jeśli odtwarzamy system po awarii, teraz [odtwarzamy dane z kopii](#odtworzenie-z-kopii). Jeśli zaczynamy z pustą bazą, zakładamy administratora:

```
docker compose exec backend python manage.py createsuperuser
```

Panel admina jest publiczny. Próby logowania do niego liczą się do tego samego limitu co logowanie przez API, 30 na minutę z jednego adresu, ale z wielu adresów da się próbować dalej, więc hasło administratora musi być długie i losowe.

### 6. Automatyczne wdrożenia i kopie

Kopie wymagają najpierw magazynu, a na nowej maszynie podpięcia do niej tożsamości ([niżej](#magazyn-w-azure)). Potem, z konta `maciej`:

```
sudo cp /home/wdrozenia/Wdzpd/deploy/wdzpd-{deploy,backup}.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wdzpd-deploy.timer wdzpd-backup.timer
sudo systemctl start wdzpd-backup.service
```

Ostatnie polecenie od razu robi pierwszą kopię.

### 7. Sprawdzenie

- <https://app.wolontariat.dev> się otwiera, a logowanie działa;
- <https://api.wolontariat.dev/health> pokazuje `"status":"ok"` i po pierwszym automatycznym wdrożeniu numer commita;
- <https://api.wolontariat.dev/backup> pokazuje datę kopii sprzed chwili.

## Kopie zapasowe

Co noc o 01:30 UTC serwer wysyła do prywatnego kontenera w Azure zrzut bazy i archiwum plików z `media/` (`deploy/backup.sh`). Aplikacja cały czas działa. Kopia czeka, jeśli akurat trwa wdrożenie.

| Zagrożenie | Zabezpieczenie |
|---|---|
| awaria albo skasowanie serwera | kopie są w osobnej grupie zasobów i w innym regionie |
| włamanie na serwer | serwer może tylko dodawać nowe pliki: nie odczyta, nie nadpisze ani nie skasuje wcześniejszych kopii, a hasła do magazynu na nim nie ma |
| skasowanie kopii przez pomyłkę | da się je przywrócić przez 14 dni, a samego magazynu nie pozwala usunąć blokada |
| kopia się nie zrobiła | przebieg „Kopie zapasowe” w GitHub Actions codziennie sprawdza datę pod `/backup`; gdy ma ponad dobę, jest czerwony i GitHub wysyła e-mail |

Kopie znikają same po 30 dniach. Zawierają dane osobowe, więc dane usuniętego konta zostają w nich jeszcze ok. 45 dni (30 dni i 14 dni na przywrócenie).

Dodatkowa kopia, np. przed ryzykowną zmianą, z konta `maciej`: `sudo systemctl start wdzpd-backup.service`. Przebieg pokazuje `sudo journalctl -u wdzpd-backup`. Kopie w `~/kopie` na serwerze to co innego: robi je automat przed migracjami, żeby po nieudanym wdrożeniu wrócić do poprzedniej wersji.

## Odtworzenie z kopii

Na swoim komputerze, po `az login`; `KONTO` to nazwa konta magazynu z `BACKUP_URL`:

```
az storage blob list --account-name KONTO --container-name kopie --auth-mode login --query "[].name" --output tsv
az storage blob download-batch --account-name KONTO --source kopie --destination . --auth-mode login --pattern "DATA-*"
scp DATA-baza.dump DATA-media.tar.gz wdrozenia@app.wolontariat.dev:
```

`DATA` to początek nazwy wybranej kopii, np. `20261229-013000`. Na serwerze, jako `wdrozenia`:

```
cd ~/Wdzpd
deploy/restore.sh ~/DATA-baza.dump ~/DATA-media.tar.gz
```

Skrypt najpierw wczytuje kopię do osobnej bazy, więc uszkodzony plik niczego nie psuje, i dopiero potem zatrzymuje aplikację na kilka sekund i zamienia bazy. Na koniec backend wykonuje migracje, jeśli kod jest nowszy niż kopia. Dotychczasowa baza zostaje obok jako `przed_odtworzeniem`. Gdy wszystko działa, usuwamy ją razem z pobranymi plikami:

```
docker compose exec db sh -c 'dropdb -U "$POSTGRES_USER" przed_odtworzeniem'
rm ~/DATA-*
```

Skasowaną kopię przywraca w portalu Azure opcja „Show deleted blobs” w kontenerze i „Undelete”. Wymaga to roli Storage Blob Data Contributor, którą właściciel subskrypcji nadaje sobie na ten czas.

## Magazyn w Azure

Magazyn już istnieje, więc na nowej maszynie wystarczy podpiąć do niej tożsamość, którą serwer przedstawia się w Azure:

```
az vm identity assign --resource-group wdzpd --name wdzpd \
  --identities $(az identity show --resource-group wdzpd-kopie --name wdzpd-kopie --query id --output tsv)
```

Poza Azure tożsamości nie ma. `deploy/backup.sh` trzeba wtedy przerobić na token SAS z samym prawem tworzenia plików.

### Nowy magazyn

Gdyby trzeba było założyć go od nowa, np. w innej subskrypcji. Polecenia są dla powłoki Bash, najprościej w [Azure Cloud Shell](https://shell.azure.com):

```
KONTO=wdzpdkopie$(openssl rand -hex 3)   # nazwa musi być jedyna w całym Azure

az provider register --namespace Microsoft.Storage --wait
az provider register --namespace Microsoft.ManagedIdentity --wait
az group create --name wdzpd-kopie --location germanywestcentral

# Bez dostępu publicznego i bez kluczy, najtańsza redundancja
az storage account create --name $KONTO --resource-group wdzpd-kopie --location germanywestcentral \
  --sku Standard_LRS --kind StorageV2 --https-only true --min-tls-version TLS1_2 \
  --allow-blob-public-access false --allow-shared-key-access false
az storage container-rm create --storage-account $KONTO --resource-group wdzpd-kopie --name kopie

# Skasowane kopie można przywrócić przez 14 dni, a po 30 dniach kopie znikają same
az storage account blob-service-properties update --account-name $KONTO --resource-group wdzpd-kopie \
  --enable-delete-retention true --delete-retention-days 14 \
  --enable-container-delete-retention true --container-delete-retention-days 14
az storage account management-policy create --account-name $KONTO --resource-group wdzpd-kopie --policy '{
  "rules": [{"enabled": true, "name": "stare-kopie", "type": "Lifecycle", "definition": {
    "filters": {"blobTypes": ["blockBlob"], "prefixMatch": ["kopie/"]},
    "actions": {"baseBlob": {"delete": {"daysAfterCreationGreaterThan": 30}}}}}]}'

# Rola, która pozwala tylko tworzyć nowe pliki, i tożsamość z tą rolą
MAGAZYN=$(az storage account show --name $KONTO --resource-group wdzpd-kopie --query id --output tsv)
az identity create --name wdzpd-kopie --resource-group wdzpd-kopie
az role definition create --role-definition '{
  "Name": "wdzpd-kopie-dopisywanie", "Actions": [],
  "Description": "Tworzenie nowych kopii, bez odczytu, nadpisywania i usuwania",
  "DataActions": ["Microsoft.Storage/storageAccounts/blobServices/containers/blobs/add/action"],
  "AssignableScopes": ["'$(az group show --name wdzpd-kopie --query id --output tsv)'"]}'
az role assignment create --role wdzpd-kopie-dopisywanie --assignee-principal-type ServicePrincipal \
  --assignee-object-id $(az identity show --name wdzpd-kopie --resource-group wdzpd-kopie --query principalId --output tsv) \
  --scope $MAGAZYN/blobServices/default/containers/kopie

# Pobieranie kopii dla siebie i blokada usunięcia magazynu
az role assignment create --role "Storage Blob Data Reader" --assignee-principal-type User \
  --assignee-object-id $(az ad signed-in-user show --query id --output tsv) --scope $MAGAZYN
az lock create --name nie-usuwac --resource-group wdzpd-kopie --lock-type CanNotDelete

echo "BACKUP_URL=https://$KONTO.blob.core.windows.net/kopie"
```

Ostatnią linię wyniku wpisujemy do `.env` na serwerze. Uprawnienia zaczynają działać po kilku minutach.

## Koszt

Według cennika Azure z grudnia 2026, w subskrypcji Azure for Students z kredytu:

| Co | Miesięcznie |
|---|---|
| Serwer z dyskiem i adresem IP | ok. 31 € |
| Kopie dziś: baza ok. 0,1 MB, bez plików | poniżej 0,01 € |
| Kopie, gdy plików będzie 200 MB | ok. 0,30 € |
| Domena, certyfikaty, e-maile (Resend) | 0 € |

Gdy kredyt się skończy, Azure wyłącza całą subskrypcję, więc ostatnie kopie warto wcześniej pobrać.
