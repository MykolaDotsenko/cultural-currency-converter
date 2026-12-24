import { localPath } from "../language";
import { dateLocale, pageLanguage, t, tn } from "../messages";
import { accountCurrencySyncAvailable, importLocalCurrenciesToAccount } from "./account-currencies";
import { accountPlaceSyncAvailable, importLocalPlacesToAccount } from "./account-places";
import {
  type LocalPreferencesV1,
  normalizeSavedCurrency,
  type PairContext,
  type RateMode,
  type ReadResult,
  type RecentConversion,
  readState,
  type SavedPlace,
  toggleCurrencyInState,
  writeState,
} from "./local-saved-state-store";

const writeFailure = () =>
  t(
    "Browser storage could not be updated. Your converter still works and no data was sent to the server.",
  );

function countryLabel(code: string, name: string): string {
  return name || code || t("No country");
}

function countrySummary(pair: PairContext): string {
  return `${countryLabel(pair.sourceCountry, pair.sourceCountryName)} → ${countryLabel(
    pair.destinationCountry,
    pair.destinationCountryName,
  )}`;
}

/** English pages follow the browser, which knows the visitor's own date order. */
const pageDates = () => (pageLanguage() === "en" ? undefined : dateLocale());

function dateLabel(value: string): string {
  return new Intl.DateTimeFormat(pageDates(), {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${value}T00:00:00Z`));
}

function savedAtLabel(value: string): string {
  return new Intl.DateTimeFormat(pageDates(), {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

function dayGroupLabel(value: string): string {
  const date = new Date(value);
  const localDay = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const dayDifference = Math.round((today.getTime() - localDay.getTime()) / 86_400_000);
  if (dayDifference === 0) return t("Today");
  if (dayDifference === 1) return t("Yesterday");
  return new Intl.DateTimeFormat(pageDates(), {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

function linkForPair(
  converterUrl: string,
  pair: PairContext,
  options: { amount?: string; rateMode?: RateMode; requestedDate?: string; swap?: boolean } = {},
): string {
  const url = new URL(converterUrl, window.location.origin);
  const sourceCurrency = options.swap ? pair.destinationCurrency : pair.sourceCurrency;
  const destinationCurrency = options.swap ? pair.sourceCurrency : pair.destinationCurrency;
  const sourceCountry = options.swap ? pair.destinationCountry : pair.sourceCountry;
  const destinationCountry = options.swap ? pair.sourceCountry : pair.destinationCountry;

  if (options.amount) {
    url.searchParams.set("convert", "1");
    url.searchParams.set("amount", options.amount);
  } else {
    url.searchParams.set("load", "1");
  }
  url.searchParams.set("source_currency", sourceCurrency);
  url.searchParams.set("destination_currency", destinationCurrency);
  if (sourceCountry) url.searchParams.set("source_country", sourceCountry);
  if (destinationCountry) url.searchParams.set("destination_country", destinationCountry);
  if (options.rateMode === "historical" && options.requestedDate) {
    url.searchParams.set("rate_mode", "historical");
    url.searchParams.set("requested_date", options.requestedDate);
  }
  return `${url.pathname}${url.search}`;
}

type SavedActionTone = "primary" | "secondary" | "tertiary";

function actionLink(
  text: string,
  href: string,
  accessibleName = text,
  tone: SavedActionTone = "secondary",
): HTMLAnchorElement {
  const element = document.createElement("a");
  element.className =
    tone === "primary"
      ? "qa-primary-button"
      : tone === "tertiary"
        ? "qa-saved-row__text-action"
        : "qa-secondary-button";
  element.textContent = text;
  element.href = href;
  if (accessibleName !== text) element.setAttribute("aria-label", accessibleName);
  return element;
}

/** Five integer digits or more are grouped the way the server groups them. */
function moneyText(value: string): string {
  const [integer = "", fraction] = value.split(".");
  if (!/^\d{5,}$/.test(integer)) return value;
  const grouped = integer.replace(/\B(?=(\d{3})+$)/g, "\u00a0");
  return fraction === undefined ? grouped : `${grouped}.${fraction}`;
}

function actionButton(text: string, action: () => void, accessibleName = text): HTMLButtonElement {
  const element = document.createElement("button");
  element.className = "qa-saved-row__text-action";
  element.type = "button";
  element.textContent = text;
  if (accessibleName !== text) element.setAttribute("aria-label", accessibleName);
  element.addEventListener("click", action);
  return element;
}

function setEmptyState(
  element: HTMLElement,
  message: string,
  actionText: string,
  href: string,
): void {
  const copy = document.createElement("span");
  copy.textContent = message;
  const action = document.createElement("a");
  action.className = "qa-saved-row__text-action qa-saved-empty__action";
  action.href = href;
  action.textContent = actionText;
  element.replaceChildren(copy, action);
}

function persistAndRender(state: LocalPreferencesV1, successMessage: string): void {
  renderSavedPage(writeState(state) ? successMessage : writeFailure());
}

function currencyConverterUrl(
  converterUrl: string,
  code: string,
  side: "source" | "destination",
): string {
  const url = new URL(converterUrl, window.location.origin);
  url.searchParams.set("load", "1");
  url.searchParams.set(side === "source" ? "source_currency" : "destination_currency", code);
  return `${url.pathname}${url.search}`;
}

/** The choices come with the page; saving them needs this script, so it unlocks the form. */
function unlockLocalCurrencyForm(page: HTMLElement): void {
  const form = page.querySelector<HTMLFormElement>("[data-local-currency-form]");
  const select = form?.querySelector<HTMLSelectElement>("[name='currency_code']");
  const submit = form?.querySelector<HTMLButtonElement>("[data-local-currency-submit]");
  if (!select || !submit || select.options.length < 2) return;
  select.disabled = false;
  submit.disabled = false;
}

function renderCurrencies(
  page: HTMLElement,
  state: LocalPreferencesV1,
  converterUrl: string,
): void {
  const list = page.querySelector<HTMLElement>("[data-currencies-list]");
  const empty = page.querySelector<HTMLElement>("[data-currencies-empty]");
  if (!list || !empty) return;

  list.replaceChildren();
  empty.removeAttribute("data-local-pending");
  empty.textContent = t("No saved currencies yet.");
  empty.hidden = state.currencies.length > 0;

  for (const currency of state.currencies) {
    const article = document.createElement("article");
    article.className = "qa-saved-row";
    article.dataset.savedCurrencyCode = currency.code;

    const copy = document.createElement("div");
    copy.className = "qa-saved-row__copy";
    const title = document.createElement("h3");
    title.textContent = `${currency.code} · ${currency.name || t("Currency")}`;
    const meta = document.createElement("p");
    meta.className = "qa-saved-row__meta";
    meta.textContent = t("Saved {date}", { date: savedAtLabel(currency.savedAt) });
    copy.append(title, meta);

    const actions = document.createElement("div");
    actions.className = "qa-saved-row__actions";
    actions.append(
      actionLink(
        t("Use as source"),
        currencyConverterUrl(converterUrl, currency.code, "source"),
        t("Use {code} as source currency", { code: currency.code }),
        "primary",
      ),
      actionLink(
        t("Use as destination"),
        currencyConverterUrl(converterUrl, currency.code, "destination"),
        t("Use {code} as destination currency", { code: currency.code }),
      ),
      actionButton(
        t("Remove"),
        () => {
          const read = readState();
          persistAndRender(
            {
              ...read.state,
              currencies: read.state.currencies.filter((item) => item.code !== currency.code),
            },
            t("{code} removed from this browser.", { code: currency.code }),
          );
        },
        t("Remove saved currency: {code}", { code: currency.code }),
      ),
    );
    article.append(copy, actions);
    list.append(article);
  }
}

function renderFavourites(
  page: HTMLElement,
  state: LocalPreferencesV1,
  converterUrl: string,
): void {
  if (page.dataset.accountMode === "true") return;
  const list = page.querySelector<HTMLElement>("[data-favourites-list]");
  const empty = page.querySelector<HTMLElement>("[data-favourites-empty]");
  if (!list || !empty) return;

  list.replaceChildren();
  empty.removeAttribute("data-local-pending");
  setEmptyState(
    empty,
    t("No saved pairs yet. Save one after a conversion."),
    t("Convert a pair"),
    converterUrl,
  );
  empty.hidden = state.favourites.length > 0;

  for (const favourite of state.favourites) {
    const article = document.createElement("article");
    article.className = "qa-saved-row";
    article.dataset.savedPairId = favourite.id;

    const copy = document.createElement("div");
    copy.className = "qa-saved-row__copy";
    const title = document.createElement("h3");
    title.textContent = `${favourite.sourceCurrency} → ${favourite.destinationCurrency}`;
    const countries = document.createElement("p");
    countries.textContent = countrySummary(favourite);
    const meta = document.createElement("p");
    meta.className = "qa-saved-row__meta";
    meta.textContent = t("Saved {date}", { date: savedAtLabel(favourite.savedAt) });
    copy.append(title, countries, meta);

    const actions = document.createElement("div");
    actions.className = "qa-saved-row__actions";
    const pairActionName = t("{source} to {destination}", {
      source: favourite.sourceCurrency,
      destination: favourite.destinationCurrency,
    });
    actions.append(
      actionLink(
        t("Use pair"),
        linkForPair(converterUrl, favourite),
        t("Use pair: {pair}", { pair: pairActionName }),
        "primary",
      ),
      ...(favourite.destinationCountry
        ? [
            actionLink(
              t("Compare"),
              destinationComparisonUrl(
                page.dataset.comparisonUrl ?? localPath("/compare/"),
                favourite.destinationCountry,
              ),
              t("Compare destination: {country}", {
                country: countryLabel(
                  favourite.destinationCountry,
                  favourite.destinationCountryName,
                ),
              }),
            ),
          ]
        : []),
      actionLink(
        t("Reverse pair"),
        linkForPair(converterUrl, favourite, { swap: true }),
        t("Reverse pair: {pair}", { pair: pairActionName }),
        "tertiary",
      ),
      actionButton(
        t("Remove"),
        () => {
          const read = readState();
          const next = {
            ...read.state,
            favourites: read.state.favourites.filter((item) => item.id !== favourite.id),
          };
          persistAndRender(next, t("Removed from saved."));
        },
        t("Remove saved pair: {pair}", { pair: pairActionName }),
      ),
    );
    article.append(copy, actions);
    list.append(article);
  }
}

function placeLabel(place: SavedPlace): string {
  return place.cityName ? `${place.cityName}, ${place.countryName}` : place.countryName;
}

function placeConverterUrl(converterUrl: string, place: SavedPlace): string {
  const url = new URL(converterUrl, window.location.origin);
  url.searchParams.set("load", "1");
  url.searchParams.set("destination_country", place.countryCode);
  url.searchParams.set("destination_currency", place.currencyCode);
  if (place.citySlug) url.searchParams.set("destination_city_slug", place.citySlug);
  return `${url.pathname}${url.search}`;
}

function destinationComparisonUrl(baseUrl: string, token: string): string {
  const url = new URL(baseUrl, window.location.origin);
  url.searchParams.set("left_destination", token);
  return `${url.pathname}${url.search}`;
}

function destinationPlanUrl(baseUrl: string, token: string, recent?: RecentConversion): string {
  const url = new URL(baseUrl, window.location.origin);
  url.searchParams.set("destination", token);
  if (recent) {
    url.searchParams.set("from_history", "1");
    url.searchParams.set("source_currency", recent.sourceCurrency);
    url.searchParams.set("amount", recent.amount);
  }
  return `${url.pathname}${url.search}`;
}

function renderPlaces(
  page: HTMLElement,
  state: LocalPreferencesV1,
  converterUrl: string,
  comparisonUrl: string,
): void {
  const list = page.querySelector<HTMLElement>("[data-places-list]");
  const empty = page.querySelector<HTMLElement>("[data-places-empty]");
  if (!list || !empty) return;

  list.replaceChildren();
  empty.removeAttribute("data-local-pending");
  setEmptyState(
    empty,
    t("No saved places yet. Save a country or city from Explore."),
    t("Explore destinations"),
    page.dataset.exploreUrl ?? localPath("/explore/"),
  );
  empty.hidden = state.places.length > 0;

  for (const place of state.places) {
    const article = document.createElement("article");
    article.className = "qa-saved-row";
    article.dataset.savedPlaceId = place.id;

    const copy = document.createElement("div");
    copy.className = "qa-saved-row__copy";
    const kicker = document.createElement("p");
    kicker.className = "qa-foundation-kicker";
    kicker.textContent = place.citySlug ? t("City") : t("Country");
    const title = document.createElement("h3");
    title.textContent = placeLabel(place);
    const meta = document.createElement("p");
    meta.className = "qa-saved-row__meta";
    meta.textContent = t("{code} · Saved {date}", {
      code: place.currencyCode,
      date: savedAtLabel(place.savedAt),
    });
    copy.append(kicker, title, meta);

    const actions = document.createElement("div");
    actions.className = "qa-saved-row__actions";
    actions.append(
      actionLink(
        t("Convert"),
        placeConverterUrl(converterUrl, place),
        t("Convert for {place}", { place: placeLabel(place) }),
        "primary",
      ),
      actionLink(
        t("Compare"),
        destinationComparisonUrl(comparisonUrl, place.token),
        t("Compare destination: {place}", { place: placeLabel(place) }),
      ),
      actionLink(
        t("Plan"),
        destinationPlanUrl(
          page.dataset.destinationModeUrl ?? localPath("/destination/"),
          place.token,
        ),
        t("Plan destination: {place}", { place: placeLabel(place) }),
      ),
    );
    if (place.citySlug) {
      actions.append(
        actionLink(
          t("City profile"),
          localPath(
            `/city/${encodeURIComponent(place.countryCode)}/${encodeURIComponent(place.citySlug)}/`,
          ),
          t("Open city profile: {place}", { place: placeLabel(place) }),
          "tertiary",
        ),
      );
    }
    actions.append(
      actionButton(
        t("Remove"),
        () => {
          const read = readState();
          const next = {
            ...read.state,
            places: read.state.places.filter((item) => item.token !== place.token),
          };
          persistAndRender(next, t("Place removed from this browser."));
        },
        t("Remove saved place: {place}", { place: placeLabel(place) }),
      ),
    );
    article.append(copy, actions);
    list.append(article);
  }
}

function recentMeta(recent: RecentConversion): string {
  if (recent.rateMode === "historical") {
    return t("Past rate of {date}", { date: dateLabel(recent.effectiveDate) });
  }
  return t("Rate of {date}", { date: dateLabel(recent.effectiveDate) });
}

function renderRecents(page: HTMLElement, state: LocalPreferencesV1, converterUrl: string): void {
  const list = page.querySelector<HTMLElement>("[data-recents-list]");
  const empty = page.querySelector<HTMLElement>("[data-recents-empty]");
  if (!list || !empty) return;

  list.replaceChildren();
  empty.removeAttribute("data-local-pending");
  setEmptyState(empty, t("No recent conversions yet."), t("Start a conversion"), converterUrl);
  empty.hidden = state.recent.length > 0;
  let activeDay = "";

  for (const recent of state.recent) {
    const day = dayGroupLabel(recent.convertedAt);
    if (day !== activeDay) {
      activeDay = day;
      const heading = document.createElement("h3");
      heading.className = "qa-saved-list__date";
      heading.textContent = day;
      list.append(heading);
    }

    const article = document.createElement("article");
    article.className = "qa-saved-row";
    article.dataset.recentConversionId = recent.id;

    const copy = document.createElement("div");
    copy.className = "qa-saved-row__copy";
    const title = document.createElement("h4");
    title.textContent = `${moneyText(recent.amount)} ${recent.sourceCurrency} → ${moneyText(recent.outputAmount)} ${recent.destinationCurrency}`;
    const countries = document.createElement("p");
    countries.textContent = countrySummary(recent);
    const meta = document.createElement("p");
    meta.className = "qa-saved-row__meta";
    meta.textContent = recentMeta(recent);
    copy.append(title, countries, meta);

    const actions = document.createElement("div");
    actions.className = "qa-saved-row__actions";
    const conversionActionName = t("{amount} {source} to {destination}", {
      amount: recent.amount,
      source: recent.sourceCurrency,
      destination: recent.destinationCurrency,
    });
    actions.append(
      actionLink(
        t("Repeat"),
        linkForPair(converterUrl, recent, {
          amount: recent.amount,
          rateMode: recent.rateMode,
          requestedDate: recent.requestedDate,
        }),
        t("Repeat conversion: {conversion}", { conversion: conversionActionName }),
        "primary",
      ),
      ...(recent.destinationCountry
        ? [
            actionLink(
              t("Compare"),
              destinationComparisonUrl(
                page.dataset.comparisonUrl ?? localPath("/compare/"),
                recent.destinationCountry,
              ),
              t("Compare destination: {country}", {
                country: countryLabel(recent.destinationCountry, recent.destinationCountryName),
              }),
            ),
            actionLink(
              t("Plan again"),
              destinationPlanUrl(
                page.dataset.destinationModeUrl ?? localPath("/destination/"),
                recent.destinationCountry,
                recent,
              ),
              t("Plan destination from {amount} {source} to {country}", {
                amount: recent.amount,
                source: recent.sourceCurrency,
                country: countryLabel(recent.destinationCountry, recent.destinationCountryName),
              }),
            ),
          ]
        : []),
      actionLink(
        t("Swap"),
        linkForPair(converterUrl, recent, {
          amount: recent.amount,
          rateMode: recent.rateMode,
          requestedDate: recent.requestedDate,
          swap: true,
        }),
        t("Swap conversion: {conversion}", { conversion: conversionActionName }),
        "tertiary",
      ),
      actionButton(
        t("Remove"),
        () => {
          const read = readState();
          const next = {
            ...read.state,
            recent: read.state.recent.filter((item) => item.id !== recent.id),
          };
          persistAndRender(next, t("Recent conversion removed."));
        },
        t("Remove recent conversion: {conversion}", { conversion: conversionActionName }),
      ),
    );
    article.append(copy, actions);
    list.append(article);
  }
}

function setStorageStatus(page: HTMLElement, read: ReadResult, overrideMessage = ""): void {
  const status = page.querySelector<HTMLElement>("[data-local-storage-status]");
  if (!status) return;

  status.removeAttribute("data-local-pending");
  const accountMode = page.dataset.accountMode === "true";
  if (overrideMessage) {
    status.dataset.storageTone = "feedback";
    status.setAttribute("aria-live", "polite");
    status.textContent = overrideMessage;
  } else if (read.status === "unavailable") {
    status.dataset.storageTone = "warning";
    status.setAttribute("aria-live", "polite");
    status.textContent = accountMode
      ? t(
          "Account data remains available. Browser storage is unavailable, so browser-only history is disabled.",
        )
      : t(
          "Browser storage is unavailable. Saved pairs and recent history are disabled; conversion still works.",
        );
  } else if (read.status === "recovered") {
    status.dataset.storageTone = "warning";
    status.setAttribute("aria-live", "polite");
    status.textContent = accountMode
      ? t(
          "Account data remains available. Some browser-only recent history was unreadable and has been ignored.",
        )
      : t(
          "Some local saved data was unreadable or outdated and has been ignored. Nothing was sent to the server.",
        );
  } else {
    status.dataset.storageTone = "neutral";
    status.setAttribute("aria-live", "off");
    status.textContent = t("Saved items are ready.");
  }
}

/** With an account, what is only in this browser is worth showing only when there is something. */
function hideEmptyDeviceBlocks(page: HTMLElement, state: LocalPreferencesV1): void {
  const blocks: [string, string, number][] = [
    ["[data-local-places-block]", "[data-places-empty]", state.places.length],
    ["[data-local-currencies-block]", "[data-currencies-empty]", state.currencies.length],
    ["[data-local-recents-block]", "[data-recents-empty]", state.recent.length],
  ];
  for (const [block, empty, count] of blocks) {
    const blockElement = page.querySelector<HTMLElement>(block);
    const emptyElement = page.querySelector<HTMLElement>(empty);
    if (blockElement) blockElement.hidden = count === 0;
    if (emptyElement) emptyElement.hidden = true;
  }
}

function renderSavedPage(overrideMessage = ""): void {
  const page = document.querySelector<HTMLElement>("[data-local-saved-state-page]");
  if (!page) return;

  const read = readState();
  const converterUrl = page.dataset.converterUrl ?? "/";
  const comparisonUrl = page.dataset.comparisonUrl ?? localPath("/compare/");
  setStorageStatus(page, read, overrideMessage);

  const clearCurrencies = page.querySelector<HTMLButtonElement>("[data-clear-currencies]");
  const importCurrencies = page.querySelector<HTMLButtonElement>("[data-import-local-currencies]");
  const importCurrencySummary = page.querySelector<HTMLElement>(
    "[data-local-currency-migration-summary]",
  );
  const clearFavourites = page.querySelector<HTMLButtonElement>("[data-clear-favourites]");
  const clearPlaces = page.querySelector<HTMLButtonElement>("[data-clear-places]");
  const clearRecents = page.querySelector<HTMLButtonElement>("[data-clear-recents]");
  const importPlaces = page.querySelector<HTMLButtonElement>("[data-import-local-places]");
  const importSummary = page.querySelector<HTMLElement>("[data-local-place-migration-summary]");
  const unavailable = read.status === "unavailable";
  if (clearCurrencies) {
    const canClearCurrencies = !unavailable && read.state.currencies.length > 0;
    clearCurrencies.hidden = !canClearCurrencies;
    clearCurrencies.disabled = !canClearCurrencies;
  }
  if (importCurrencies) {
    const canImport =
      page.dataset.accountMode === "true" &&
      accountCurrencySyncAvailable() &&
      !unavailable &&
      read.state.currencies.length > 0;
    importCurrencies.hidden = !canImport;
    importCurrencies.disabled = !canImport;
  }
  if (importCurrencySummary && read.state.currencies.length > 0) {
    const count = read.state.currencies.length;
    importCurrencySummary.textContent = tn(
      count,
      "{count} currency is kept only in this browser until you move it.",
      "{count} currencies are kept only in this browser until you move them.",
    );
  }
  if (clearFavourites) {
    const canClearFavourites = !unavailable && read.state.favourites.length > 0;
    clearFavourites.hidden = !canClearFavourites;
    clearFavourites.disabled = !canClearFavourites;
  }
  if (clearPlaces) {
    const canClearPlaces = !unavailable && read.state.places.length > 0;
    clearPlaces.hidden = !canClearPlaces;
    clearPlaces.disabled = !canClearPlaces;
  }
  if (importPlaces) {
    const canImport =
      page.dataset.accountMode === "true" &&
      accountPlaceSyncAvailable() &&
      !unavailable &&
      read.state.places.length > 0;
    importPlaces.hidden = !canImport;
    importPlaces.disabled = !canImport;
  }
  if (importSummary && read.state.places.length > 0) {
    const count = read.state.places.length;
    importSummary.textContent = tn(
      count,
      "{count} place is kept only in this browser until you move it.",
      "{count} places are kept only in this browser until you move them.",
    );
  }
  if (clearRecents) {
    const canClearRecents = !unavailable && read.state.recent.length > 0;
    clearRecents.hidden = !canClearRecents;
    clearRecents.disabled = !canClearRecents;
  }

  renderCurrencies(page, read.state, converterUrl);
  renderPlaces(page, read.state, converterUrl, comparisonUrl);
  renderFavourites(page, read.state, converterUrl);
  renderRecents(page, read.state, converterUrl);
  if (page.dataset.accountMode === "true") hideEmptyDeviceBlocks(page, read.state);
}

export function wireSavedPage(): void {
  const page = document.querySelector<HTMLElement>("[data-local-saved-state-page]");
  if (!page) return;

  if (page.dataset.localStateWired !== "true") {
    page.dataset.localStateWired = "true";
    page
      .querySelector<HTMLFormElement>("[data-local-currency-form]")
      ?.addEventListener("submit", (event) => {
        event.preventDefault();
        const form = event.currentTarget as HTMLFormElement;
        const select = form.querySelector<HTMLSelectElement>("[name='currency_code']");
        const option = select?.selectedOptions[0];
        if (!select || !option || !select.value) return;
        const read = readState();
        if (read.status === "unavailable") return renderSavedPage();
        const normalized = normalizeSavedCurrency({
          code: select.value,
          name: option.dataset.currencyName ?? "",
          savedAt: new Date().toISOString(),
        });
        if (!normalized) return;
        if (read.state.currencies.some((item) => item.code === normalized.code)) {
          renderSavedPage(t("{code} is already saved in this browser.", { code: normalized.code }));
          return;
        }
        const toggled = toggleCurrencyInState(read.state, {
          code: normalized.code,
          name: normalized.name,
        });
        persistAndRender(
          toggled.state,
          t("{code} saved in this browser.", { code: normalized.code }),
        );
      });
    page
      .querySelector<HTMLButtonElement>("[data-clear-currencies]")
      ?.addEventListener("click", () => {
        const read = readState();
        if (read.status === "unavailable") return renderSavedPage();
        persistAndRender(
          { ...read.state, currencies: [] },
          t("Saved currencies cleared from this browser."),
        );
      });
    page
      .querySelector<HTMLButtonElement>("[data-import-local-currencies]")
      ?.addEventListener("click", async (event) => {
        const button = event.currentTarget as HTMLButtonElement;
        const status = page.querySelector<HTMLElement>("[data-local-currency-migration-status]");
        button.disabled = true;
        if (status) {
          status.textContent = t("Moving currencies to your account…");
          status.setAttribute("aria-live", "polite");
        }
        try {
          const result = await importLocalCurrenciesToAccount();
          if (status) {
            status.textContent =
              result.importedCount === 0
                ? t("There was nothing to move.")
                : result.localCleanupSucceeded
                  ? tn(
                      result.importedCount,
                      "Moved {count} currency to your account.",
                      "Moved {count} currencies to your account.",
                    )
                  : t(
                      "Currencies were saved to your account, but the browser copies could not be cleared.",
                    );
          }
          if (result.importedCount > 0 && result.localCleanupSucceeded) {
            window.location.reload();
            return;
          }
        } catch {
          if (status) {
            status.textContent = t(
              "That did not work. Your currencies are still in this browser; try again.",
            );
          }
        }
        renderSavedPage();
      });
    page
      .querySelector<HTMLButtonElement>("[data-clear-favourites]")
      ?.addEventListener("click", () => {
        const read = readState();
        if (read.status === "unavailable") return renderSavedPage();
        persistAndRender(
          { ...read.state, favourites: [] },
          t("Saved pairs cleared from this browser."),
        );
      });
    page.querySelector<HTMLButtonElement>("[data-clear-places]")?.addEventListener("click", () => {
      const read = readState();
      if (read.status === "unavailable") return renderSavedPage();
      persistAndRender({ ...read.state, places: [] }, t("Saved places cleared from this browser."));
    });
    page.querySelector<HTMLButtonElement>("[data-clear-recents]")?.addEventListener("click", () => {
      const read = readState();
      if (read.status === "unavailable") return renderSavedPage();
      const message =
        page.dataset.accountMode === "true"
          ? t("Recent conversions cleared from this browser.")
          : t("Recent history cleared from this browser.");
      persistAndRender({ ...read.state, recent: [] }, message);
    });
    page
      .querySelector<HTMLButtonElement>("[data-import-local-places]")
      ?.addEventListener("click", async (event) => {
        const button = event.currentTarget as HTMLButtonElement;
        const status = page.querySelector<HTMLElement>("[data-local-place-migration-status]");
        button.disabled = true;
        if (status) {
          status.textContent = t("Moving places to your account…");
          status.setAttribute("aria-live", "polite");
        }

        try {
          const result = await importLocalPlacesToAccount();
          if (status) {
            status.textContent =
              result.importedCount === 0
                ? t("There was nothing to move.")
                : result.localCleanupSucceeded
                  ? tn(
                      result.importedCount,
                      "Moved {count} place to your account.",
                      "Moved {count} places to your account.",
                    )
                  : t(
                      "Places were saved to your account, but the browser copies could not be cleared.",
                    );
          }
          if (result.importedCount > 0 && result.localCleanupSucceeded) {
            window.location.reload();
            return;
          }
        } catch {
          if (status) {
            status.textContent = t(
              "That did not work. Your places are still in this browser; try again.",
            );
          }
        }
        renderSavedPage();
      });
  }

  renderSavedPage();
  unlockLocalCurrencyForm(page);
}
