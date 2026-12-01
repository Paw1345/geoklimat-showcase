// Main paths a reader walks every day. Public pages run against any instance and only read.
// Login and seeded-content checks need E2E_USER, E2E_PASSWORD and E2E_SEEDED=1 (see e2e/README.md).
const { test, expect } = require("playwright/test");

const USER = process.env.E2E_USER;
const PASSWORD = process.env.E2E_PASSWORD;
const SEEDED = process.env.E2E_SEEDED === "1";

async function login(page) {
  await page.goto("/accounts/login/");
  await page.getByLabel("Nazwa użytkownika").fill(USER);
  await page.getByLabel("Hasło").fill(PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
}

test.describe("strony publiczne", () => {
  test("aplikacja odpowiada, że jest gotowa", async ({ request }) => {
    const response = await request.get("/health/ready/");
    expect(response.status()).toBe(200);
  });

  test("strona startowa ma skróty do głównych działów", async ({ page }) => {
    const response = await page.goto("/");
    expect(response.status()).toBe(200);
    const shortcuts = page.locator("nav.shortcuts");
    for (const name of ["Aktualności", "Prawo", "Konsultacje", "Terminy", "Szukaj"]) {
      await expect(shortcuts.getByRole("link", { name, exact: true })).toBeVisible();
    }
  });

  test("skrót Prawo otwiera katalog aktów", async ({ page }) => {
    await page.goto("/");
    await page.locator("nav.shortcuts").getByRole("link", { name: "Prawo", exact: true }).click();
    await expect(page).toHaveURL(/\/legislation\/$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Procesy i akty prawne");
  });

  test("skrót Konsultacje filtruje aktualności", async ({ page }) => {
    await page.goto("/");
    await page
      .locator("nav.shortcuts")
      .getByRole("link", { name: "Konsultacje", exact: true })
      .click();
    await expect(page).toHaveURL(/kind=Konsultacje/);
    if (SEEDED) {
      await expect(page.getByText("E2E konsultacje projektu rozporządzenia")).toBeVisible();
      await expect(page.getByText("E2E komunikat o jakości powietrza")).toHaveCount(0);
    }
  });

  test("skrót Terminy otwiera terminy ze źródeł", async ({ page }) => {
    await page.goto("/");
    await page.locator("nav.shortcuts").getByRole("link", { name: "Terminy", exact: true }).click();
    await expect(page).toHaveURL(/\/deadlines\/$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Terminy ze źródeł");
  });

  test("historia konsultacji pokazuje poprzedni i zmieniony opis", async ({ page }) => {
    test.skip(!SEEDED, "Wymaga dwóch zapisanych wersji konsultacji na bazie testowej.");
    await page.goto("/?kind=Konsultacje");
    const title = "E2E konsultacje projektu rozporządzenia";
    const result = page.getByRole("article").filter({
      has: page.getByRole("heading", { name: title, exact: true }),
    });
    await result.getByRole("link", { name: "Źródła i historia zmian" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);

    const versions = page.getByRole("article");
    const current = versions.filter({ has: page.getByRole("heading", { name: /^Wersja 2 ·/ }) });
    const previous = versions.filter({ has: page.getByRole("heading", { name: /^Wersja 1 ·/ }) });
    await expect(current.getByText("Zmieniono opis.", { exact: true })).toBeVisible();
    await expect(previous.getByText("Pierwszy zapis rekordu.", { exact: true })).toBeVisible();
    await current.getByText("Stan zapisany w tej wersji", { exact: true }).click();
    await previous.getByText("Stan zapisany w tej wersji", { exact: true }).click();
    await expect(current.getByText("Uwagi można przesłać przez formularz.", { exact: true })).toBeVisible();
    await expect(previous.getByText("Uwagi można przesłać listownie.", { exact: true })).toBeVisible();
  });

  test("wyszukiwarka przyjmuje zapytanie i zwraca stronę wyników", async ({ page }) => {
    await page.goto("/");
    await page.locator("nav.shortcuts").getByRole("link", { name: "Szukaj", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Wyszukiwarka informacji");
    await page.locator("input[name=q]").fill(SEEDED ? "powietrza" : "woda");
    await page.getByRole("button", { name: "Szukaj" }).click();
    await expect(page).toHaveURL(/q=/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Wyszukiwarka informacji");
    if (SEEDED) {
      const title = "E2E komunikat o jakości powietrza";
      const sourceUrl = "https://www.gov.pl/e2e/e2e-news";
      const result = page.getByRole("article").filter({
        has: page.getByRole("heading", { name: title, exact: true }),
      });
      await expect(result.getByRole("link", { name: title })).toHaveAttribute("href", sourceUrl);
      await result.getByRole("link", { name: "Źródła i historia zmian" }).click();
      await expect(page).toHaveURL(/\/items\/\d+\/$/);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      await expect(page.getByText("Bieżący kanał źródłowy: Źródło testowe (E2E).")).toBeVisible();
      await expect(page.getByText("Wydawca: niepodany.", { exact: true })).toBeVisible();
      await expect(page.getByRole("link", { name: "Otwórz publikację źródłową" }))
        .toHaveAttribute("href", sourceUrl);
      await expect(page.getByRole("heading", { name: "Historia tego rekordu" })).toBeVisible();
    }
  });

  test("katalog prawa przyjmuje zapytanie", async ({ page }) => {
    await page.goto("/legislation/");
    await page.getByLabel("Tytuł lub identyfikator").fill("ustawa");
    await page.getByRole("button", { name: "Szukaj" }).click();
    await expect(page).toHaveURL(/q=ustawa/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Procesy i akty prawne");
  });

  test("rejestr zachowuje priorytet i obszar przy zmianie strony", async ({ page }) => {
    test.skip(!SEEDED, "Wymaga importu rejestru na bazie testowej.");
    await page.goto("/registry/");
    const priority = page.getByRole("combobox", { name: "Priorytet", exact: true });
    const area = page.getByRole("combobox", { name: "Obszar", exact: true });
    await priority.selectOption("P1");
    await area.selectOption("Polska");
    await page.getByRole("button", { name: "Filtruj" }).click();

    const ids = page.getByRole("table").locator("tr > td:first-child");
    const matchingCells = page.getByRole("cell", { name: /^P1 · Polska\b/ });
    await expect(ids).toHaveCount(30);
    await expect(matchingCells).toHaveCount(30);
    const firstPage = await ids.allTextContents();

    await page.getByRole("link", { name: "Następna", exact: true }).click();
    await expect(priority).toHaveValue("P1");
    await expect(area).toHaveValue("Polska");
    await expect(page.getByText("Liczba wyników: 39 z 219.", { exact: true })).toBeVisible();
    const secondPage = await ids.allTextContents();
    expect(secondPage).toHaveLength(9);
    await expect(matchingCells).toHaveCount(secondPage.length);
    expect(secondPage.filter((id) => firstPage.includes(id))).toEqual([]);

    await page.getByRole("link", { name: "Poprzednia", exact: true }).click();
    await expect(priority).toHaveValue("P1");
    await expect(area).toHaveValue("Polska");
    await expect(ids).toHaveText(firstPage);
  });

  test("strona informacji o serwisie się otwiera", async ({ page }) => {
    const response = await page.goto("/information/");
    expect(response.status()).toBe(200);
  });

  test("widok luk i alerty wymagają logowania", async ({ page }) => {
    for (const path of ["/quality/gaps/", "/alerts/"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/(accounts|admin)\/login\//);
    }
  });

  test("błędne hasło nie loguje", async ({ page }) => {
    // A failed login writes a rate-limit row, so it runs only on the throwaway database.
    test.skip(!SEEDED, "Tylko na bazie testowej.");
    await page.goto("/accounts/login/");
    await page.getByLabel("Nazwa użytkownika").fill("e2e-nie-ma-takiego-konta");
    await page.getByLabel("Hasło").fill("e2e-zle-haslo");
    await page.getByRole("button", { name: "Zaloguj się" }).click();
    await expect(page).toHaveURL(/\/accounts\/login\//);
    await expect(page.getByRole("button", { name: "Zaloguj się" })).toBeVisible();
  });
});

test.describe("przegląd odnośników", () => {
  test("odnośniki z głównych stron nie kończą się błędem serwera", async ({ page, baseURL }) => {
    test.setTimeout(180000);
    const origin = new URL(baseURL).origin;
    const seen = new Set();
    const broken = [];
    for (const start of ["/", "/legislation/", "/deadlines/", "/search/", "/information/", "/data/"]) {
      await page.goto(start);
      const hrefs = await page.locator("a[href]").evaluateAll((links) => links.map((a) => a.href));
      for (const href of hrefs) {
        const url = new URL(href);
        url.hash = "";
        // Only this site, only reads: no downloads, no logout, no admin.
        if (url.origin !== origin || /download|logout|\/admin\//.test(url.pathname)) continue;
        if (seen.has(url.href) || seen.size >= 80) continue;
        seen.add(url.href);
        const response = await page.request.get(url.href, { maxRedirects: 5 });
        if (response.status() >= 500 || response.status() === 404) {
          broken.push(`${response.status()} ${url.pathname}${url.search}`);
        }
      }
    }
    expect(seen.size).toBeGreaterThan(5);
    expect(broken, `Zepsute odnośniki:\n${broken.join("\n")}`).toEqual([]);
  });

  test("strona startowa nie zgłasza błędów w konsoli przeglądarki", async ({ page }) => {
    const errors = [];
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(String(error)));
    for (const path of ["/", "/search/", "/legislation/", "/deadlines/"]) {
      await page.goto(path);
    }
    expect(errors, errors.join("\n")).toEqual([]);
  });

  test("strona startowa mieści się na ekranie telefonu", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  });
});

test.describe("po zalogowaniu", () => {
  test.skip(!SEEDED, "Logowanie tylko na przygotowanej bazie testowej.");

  test("logowanie pokazuje skrót Moje alerty", async ({ page }) => {
    await login(page);
    await page.goto("/");
    await expect(
      page.locator("nav.shortcuts").getByRole("link", { name: "Moje alerty", exact: true }),
    ).toBeVisible();
  });

  test("przeczytany alert znika z filtra i zostaje w pełnej skrzynce", async ({ page }) => {
    await login(page);
    await page.goto("/alerts/");
    const title = "E2E zmiana w obserwowanych konsultacjach";
    const alertLink = page.getByRole("link", { name: title, exact: true });
    const unread = page.getByRole("link", { name: "Nieprzeczytane", exact: true });
    const inbox = page.getByRole("link", { name: "← Skrzynka alertów" });
    await unread.click();
    await alertLink.click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await inbox.click();
    await unread.click();
    await alertLink.click();
    await page.getByRole("button", { name: "Oznacz jako przeczytane" }).click();
    await expect(page.getByText("Przeczytane", { exact: true })).toBeVisible();
    await inbox.click();
    await unread.click();
    await expect(page.getByText("Brak nieprzeczytanych alertów.", { exact: true })).toBeVisible();
    await expect(alertLink).toHaveCount(0);
    await page.getByRole("link", { name: "Wszystkie", exact: true }).click();
    const card = page.getByRole("article").filter({ has: alertLink });
    await expect(card).toContainText("Przeczytane");
  });

  test("ustawienia zachowują tygodniową częstotliwość podsumowań po ponownym logowaniu", async ({
    page,
    browser,
    baseURL,
  }) => {
    await login(page);
    await page.goto("/alerts/");
    await page.getByRole("link", { name: "Ustawienia", exact: true }).click();
    const cadence = page.getByRole("combobox", { name: "Podsumowania:", exact: true });
    await expect(cadence).toHaveValue("daily");
    await cadence.selectOption({ label: "Co tydzień" });
    await page.getByRole("button", { name: "Zapisz", exact: true }).click();
    await expect(page).toHaveURL(/\/alerts\/$/);

    const reopened = await browser.newPage({ baseURL });
    try {
      await login(reopened);
      await reopened.goto("/alerts/");
      await reopened.getByRole("link", { name: "Ustawienia", exact: true }).click();
      await expect(reopened.getByRole("combobox", { name: "Podsumowania:", exact: true }))
        .toHaveValue("weekly");
    } finally {
      await reopened.close();
    }
  });

  test("wątek znika z obserwowanych po rezygnacji i wraca po ponownym włączeniu", async ({ page }) => {
    await login(page);
    await page.goto("/changes/");
    const title = "E2E zmiana w obserwowanych konsultacjach";
    const thread = page.getByRole("link", { name: title, exact: true });
    const mine = page.getByRole("link", { name: "Moje obserwowane", exact: true });
    const back = page.getByRole("link", { name: "← Wątki zmian", exact: true });
    const follow = page.getByRole("button", { name: "Obserwuj wątek", exact: true });
    const unfollow = page.getByRole("button", { name: "Przestań obserwować", exact: true });

    await mine.click();
    await expect(page).toHaveURL(/\?watching=1$/);
    await thread.click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await unfollow.click();
    await expect(follow).toBeVisible();
    await back.click();
    await mine.click();
    await expect(thread).toHaveCount(0);

    await page.getByRole("link", { name: "Wszystkie wątki", exact: true }).click();
    await thread.click();
    await follow.click();
    await expect(unfollow).toBeVisible();
    await back.click();
    await mine.click();
    await expect(thread).toBeVisible();
  });

  test("widok luk pobierania pokazuje źródła i kanały", async ({ page }) => {
    await login(page);
    const response = await page.goto("/quality/gaps/");
    expect(response.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Luki pobierania");
    await expect(page.getByRole("heading", { name: "Źródła informacji" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Kanały danych" })).toBeVisible();
    if (SEEDED) {
      await expect(page.getByText("E2E — Źródło testowe")).toBeVisible();
    }
  });

  test("widok luk ma wersję JSON", async ({ page }) => {
    await login(page);
    const response = await page.request.get("/quality/gaps/?format=json");
    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(Array.isArray(body.sources)).toBe(true);
    expect(Array.isArray(body.channels)).toBe(true);
  });
});
