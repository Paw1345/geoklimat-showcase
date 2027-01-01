# GeoKlimat w chmurze

Instrukcja uruchomienia GeoKlimat na jednym serwerze w chmurze, tak żeby działał
bez włączonego PC właściciela. Stan: przygotowane 2026-12-08; 2026-12-10 [USER] właściciel wybrał
Oracle Cloud Always Free. Jeszcze nie uruchomione na prawdziwym serwerze. Bezpieczeństwo opisuje
[SECURITY.md](../SECURITY.md).

## Jak to wygląda

Jeden serwer z Ubuntu 24.04 i Dockerem, plik [compose.cloud.yaml](../compose.cloud.yaml):

| Usługa | Gdzie słucha | Dla kogo |
|---|---|---|
| `db` (PostgreSQL 17) | tylko sieć Dockera | aplikacja |
| `worker` (kolektory) | nigdzie | pobiera źródła jak na PC |
| `web-public` | `127.0.0.1:18080` serwera | internet, przez Tailscale Funnel (`*.ts.net`) |
| `web` (pełna aplikacja z adminem) | `127.0.0.1:8001` serwera | tylko właściciel, przez tunel SSH |

Zapora serwera wpuszcza tylko SSH (klucz, bez haseł). Kontenery aplikacji działają
bez roota, z systemem plików tylko do odczytu i bez uprawnień jądra. Zamrożone
obszary (Marine MP4–MP5, sceny STAC, duże pliki, lokalne AI) nie jadą do chmury.

Wybrany dostawca: Oracle Cloud Always Free (2026-12-10 [USER]). Dostawcy porównani 2026-12-08 [TOOL]: Hetzner CX23 (2 vCPU, 4 GB RAM, 40 GB,
5,49 € netto miesięcznie plus adres IPv4) albo Oracle Always Free (ARM 2 OCPU,
12 GB, 200 GB, za darmo, ale z ryzykiem odebrania bezczynnej maszyny). Obraz
buduje się na x86 i ARM. Darmowe bazy zarządzane (Neon, Render) są za małe na
dane z kopiami plików (limit 15 GB).

## 1. Serwer w Oracle Cloud (właściciel)

1. Klucz SSH na PC (PowerShell), jeśli jeszcze go nie masz: `ssh-keygen -t ed25519`.
   Do Oracle wklejasz tylko część publiczną, `C:\Users\<Ty>\.ssh\id_ed25519.pub`.
2. Konto na cloud.oracle.com/free. Karta służy do weryfikacji; Always Free nic nie
   kosztuje. Region macierzysty wybierasz raz na zawsze: najlepiej Frankfurt.
3. Zalecane: w Billing przejdź na Pay As You Go i ustaw budżet z alertem 1 zł.
   Oracle odbiera bezczynne maszyny tylko na kontach czysto darmowych (procesor,
   sieć i pamięć poniżej 20% przez 7 dni, a GeoKlimat zwykle tyle zużywa). Na Pay As You
   Go zasoby Always Free nadal są darmowe, a płatne byłoby tylko to, co wykracza poza limit.
4. Compute, Instances, Create instance: obraz Canonical Ubuntu 24.04, kształt
   `VM.Standard.A1.Flex` z 2 OCPU i 12 GB, publiczny adres IPv4, wklej klucz publiczny,
   dysk rozruchowy 100 GB (limit darmowy to 200 GB łącznie). Przy błędzie
   „Out of capacity” spróbuj innej domeny dostępności albo później.
5. Nie otwieraj portów w Security List; domyślnie jest tylko SSH (22) i tak zostaje.
6. Klucz tylko do odczytu do prywatnego repozytorium: na serwerze
   `ssh-keygen -t ed25519 -f ~/.ssh/geoklimat_deploy -N ""`, a zawartość
   `~/.ssh/geoklimat_deploy.pub` dodaj w GitHub, Paw1345/geoklimat, Settings,
   Deploy keys, bez zaznaczania „Allow write access”.

Logowanie i przygotowanie (użytkownik `ubuntu`, polecenia przez `sudo`):

```sh
ssh ubuntu@ADRES
GIT_SSH_COMMAND="ssh -i ~/.ssh/geoklimat_deploy" \
  git clone git@github.com:Paw1345/geoklimat.git ~/geoklimat
sudo sh ~/geoklimat/scripts/cloud/bootstrap-server.sh
exit                          # zaloguj się ponownie, żeby działała grupa docker
```

Skrypt wyłącza logowanie hasłem i na roota, włącza automatyczne poprawki
bezpieczeństwa, dodaje 2 GB swap, instaluje Docker i Tailscale oraz dodaje
użytkownika `ubuntu` do grupy `docker`. Na Oracle zostawia firewall z obrazu (iptables, tylko SSH),
bo Oracle odradza tam `ufw`; na innych serwerach włącza `ufw` z samym SSH.
Obraz aplikacji buduje się na ARM: wszystkie zależności mają gotowe paczki aarch64
(sprawdzone 2026-12-10).

## 2. Sekrety na serwerze

```sh
cd ~/geoklimat && mkdir -p backups && cp .env.cloud.example .env.cloud && chmod 600 .env.cloud
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # po jednym na każde REPLACE
```

Wpisz cztery różne losowe wartości i nazwę `PUBLIC_HOST` (krok 5). Sekrety powstają
na serwerze i nigdy nie trafiają do czatu, Gita ani obrazu.

## 3. Kopia bazy z PC bez kont

Na PC, w checkoutcie (PowerShell albo bash, ta sama kolejność). Działająca baza jest
tylko czytana; powstaje osobna baza `cloud_copy_<czas>`:

```sh
docker compose cp scripts/cloud/make-copy-db.sh db:/tmp/
docker compose cp scripts/cloud/dump-copy-db.sh db:/tmp/
docker compose exec -T db sh /tmp/make-copy-db.sh            # wypisuje NAZWA
docker compose run --rm -e POSTGRES_DB=NAZWA web python manage.py sanitize_cloud_copy --apply
docker compose exec -T db sh /tmp/dump-copy-db.sh NAZWA      # wypisuje /tmp/NAZWA.dump
docker compose cp db:/tmp/NAZWA.dump .\backups\
docker compose exec -T db rm /tmp/NAZWA.dump
scp .\backups\NAZWA.dump ubuntu@ADRES:geoklimat/backups/
```

Co zostaje w kopii: wszystkie zebrane wpisy, rejestr, wątki zmian, oceny, kanały i
kursory. Czego nie ma: haseł, e-maili i imion (autorzy stają się nieaktywnymi
`autor-<id>`), sesji, logu admina, limitów logowania, alertów, powiadomień,
obserwowanych wątków, treści szkiców AI i zapisanych kopii plików danych (worker
pobierze je od nowa). `sanitize_cloud_copy` odmawia pracy na bazie, której nazwa
nie zaczyna się od `cloud_copy_`, a `dump-copy-db.sh` sprawdza wynik jeszcze raz
przed zrzutem. Plik `.dump` na PC usuń po udanym starcie w chmurze.

## 4. Start w chmurze

Na serwerze, w `~/geoklimat`:

```sh
cd ~/geoklimat
D="docker compose -f compose.cloud.yaml --env-file .env.cloud"
$D up -d db
$D cp backups/NAZWA.dump db:/tmp/copy.dump
$D exec -T db sh /scripts/cloud/restore-copy.sh /tmp/copy.dump
$D run --rm web python manage.py migrate
$D run --rm web python manage.py public_db_role --apply
$D run --rm web python manage.py createsuperuser     # Twoje nowe konto admina
$D up -d --build
$D exec -T db rm /tmp/copy.dump
```

`restore-copy.sh` odmawia, jeśli baza nie jest pusta. Po każdej kolejnej migracji
uruchom znowu `public_db_role --apply`.

## 5. Adres publiczny (Tailscale Funnel)

```sh
sudo tailscale up            # otwórz podany link i zaloguj się swoim kontem Tailscale
sudo tailscale funnel --bg 18080
tailscale funnel status      # nazwa *.ts.net -> PUBLIC_HOST w .env.cloud
$D up -d web-public          # po wpisaniu PUBLIC_HOST
```

Do Funnel trafia wyłącznie port 18080. Nigdy nie wystawiaj 8001.

## 6. Panel admina (tylko właściciel)

Na swoim komputerze: `ssh -L 8001:127.0.0.1:8001 ubuntu@ADRES`, potem
`http://localhost:8001/admin/`. Połączenie szyfruje SSH; port 8001 serwera nie jest
widoczny z internetu.

## 7. Kopie i aktualizacje

- Codzienna kopia (cron użytkownika `ubuntu`, `crontab -e`):
  `17 3 * * * $HOME/geoklimat/scripts/cloud/backup.sh`. Trzyma 7 ostatnich zrzutów
  na tym samym serwerze; nie chroni przed utratą serwera. Kopia poza serwerem
  (np. płatne kopie dostawcy) to osobna decyzja.
- Aktualizacja: `GIT_SSH_COMMAND="ssh -i ~/.ssh/geoklimat_deploy" git pull` w `~/geoklimat`, potem `$D up -d --build`, a po
  migracjach `$D exec web python manage.py migrate` i `public_db_role --apply`.
- Po starcie powtórz skan bezpieczeństwa z [SECURITY.md](../SECURITY.md) przez adres `ts.net`.

## Co dalej z PC

Po starcie w chmurze to serwer jest instancją, która zbiera dane. PC może zostać
środowiskiem do pracy i testów. Dwa workery na dwóch bazach zbierają osobno i nie
łączą się; nie przenosimy danych z powrotem bez decyzji właściciela.
