# Testy Playwright

Playwright jest testerem produktu (krok U4 planu uproszczenia). Przechodzi główne
ścieżki czytelnika: stronę startową i jej skróty, prawo, konsultacje, terminy,
wyszukiwarkę, logowanie, alerty i widok luk. Po imporcie dostarczonego arkusza tryb
pełny sprawdza przejście między stronami rejestru dla filtrów „P1” i „Polska”.
Na przykładowej publikacji sprawdza również kanał i adres źródłowy po przejściu
z wyników wyszukiwania do historii wpisu. Dla konsultacji rozwija dwa zapisy
i sprawdza treść opisu przed aktualizacją i po niej. W skrzynce otwiera alert z obserwowanego
wątku, oznacza go jako przeczytany i sprawdza oba filtry. Zapisuje też częstotliwość
„Co tydzień” i potwierdza ją po ponownym zalogowaniu. Sprawdza też, czy wątek
znika z listy obserwowanych i wraca po ponownym włączeniu obserwacji. Pełny
przebieg zaczyna się na świeżej bazie według instrukcji poniżej.
Sprawdza też, czy odnośniki z głównych
stron nie kończą się błędem, czy przeglądarka nie zgłasza błędów i czy strona
startowa mieści się na telefonie.

## Dwa tryby

Tryb odczytu działa na każdej instancji, także na prawdziwej bazie. Wykonuje tylko
żądania GET, nie loguje się i niczego nie zapisuje:

```
cd e2e
npm install
npx playwright install chromium
E2E_BASE_URL=http://127.0.0.1:8001 npx playwright test
```

W trybie pełnym Playwright loguje się na testowe konto staff. Uruchom poniższy
przykład w PowerShell 7.3+ z katalogu głównego repozytorium. Nakładka korzysta
z `!override` (sprawdzone w Docker Compose 2.40.2). Projekt
`geoklimat-e2e` udostępnia serwer na porcie 18001 i trzyma PostgreSQL w pamięci.
Po zatrzymaniu bazy próbka i konto znikają. Kolejny przebieg zaczyna się od zera.

```powershell
$e2e = @('compose', '-p', 'geoklimat-e2e', '-f', 'compose.yaml', '-f', 'e2e/compose.yaml')
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    $env:E2E_PASSWORD = [guid]::NewGuid().ToString('N')
    try {
        docker @e2e stop -t 120 worker
        docker @e2e up -d --build db web
        docker @e2e exec -T web python manage.py migrate --noinput
        docker @e2e exec -T web python manage.py import_registry --apply
        docker @e2e exec -T -e E2E_ALLOW_SEED=1 -e E2E_USER=e2e-tester -e E2E_PASSWORD web sh -c 'python manage.py shell < e2e/seed.py'
        $web = docker @e2e ps -q web
        docker run --rm --network "container:$web" -v "${PWD}/e2e:/e2e" -w /e2e -e E2E_BASE_URL=http://127.0.0.1:8000 -e E2E_USER=e2e-tester -e E2E_PASSWORD -e E2E_SEEDED=1 mcr.microsoft.com/playwright:v1.63.0-noble sh -c 'npm install --no-package-lock --no-audit --no-fund && npm test'
    } finally {
        Remove-Item Env:E2E_PASSWORD
        docker @e2e stop -t 120
    }
}
```

`seed.py` wymaga bazy `geoklimat_e2e_tests` i flagi `E2E_ALLOW_SEED=1`.
Przerywa pracę, gdy istnieje konto, pobrany wpis lub źródło `e2e-source`.
Zapisuje całe dane przykładowe w jednej transakcji.

Tryb odczytu można też uruchomić z katalogu głównego przez Dockera.
Przeglądarka używa adresu lokalnego w sieci kontenera WWW:

```
docker run --rm --network "container:$(docker compose -p geoklimat ps -q web)" -v "${PWD}/e2e:/e2e" -w /e2e \
  -e E2E_BASE_URL=http://127.0.0.1:8000 mcr.microsoft.com/playwright:v1.63.0-noble \
  sh -c "npm install --no-audit --no-fund && npx playwright test"
```

Wynik jest na ekranie i w `e2e/results/report.json`; zrzuty ekranu nieudanych
testów w `e2e/results/artifacts/`. Katalog `results` nie trafia do Git.
