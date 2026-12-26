import Combobox from "@github/combobox-nav";
import { t } from "../messages";

import { syncCountryScene } from "./country-scene";
import { refreshAnswer, requestFocusRestore } from "./current-converter";

const activeComboboxes = new WeakMap<HTMLInputElement, Combobox>();

function currentConversionForm(): HTMLFormElement | null {
  return document.querySelector<HTMLFormElement>("[data-current-conversion-form]");
}

function refreshAfterSelection(form: HTMLFormElement, focusId: string): void {
  if (form.dataset.hasResult === "true") requestFocusRestore(focusId);
  refreshAnswer(form);
}

function commitOption(dialog: HTMLDialogElement, option: HTMLElement): void {
  const side = dialog.dataset.pickerDialog;
  const form = currentConversionForm();
  if (!side || !form) return;

  const countrySelect = form.querySelector<HTMLSelectElement>(`[name="${side}_country"]`);
  const currencySelect = form.querySelector<HTMLSelectElement>(`[name="${side}_currency"]`);
  const trigger = document.querySelector<HTMLButtonElement>(`[data-picker-trigger="${side}"]`);
  if (!currencySelect || !trigger) return;

  const countryCode = option.dataset.countryCode ?? "";
  const currencyCode = option.dataset.currencyCode ?? "";
  if (!currencyCode) return;

  // There is no list of countries when currencies are chosen alone.
  if (countrySelect) {
    if (side === "destination" && countrySelect.value !== countryCode) {
      const city = form.querySelector<HTMLInputElement>('input[name="destination_city_slug"]');
      if (city) city.value = "";
    }
    countrySelect.value = countryCode;
  }
  currencySelect.value = currencyCode;
  syncCountryScene(form, side);
  const { theme } = option.dataset;
  const half = trigger.closest<HTMLElement>("[data-country-side]");
  if (theme && half) half.dataset.countryTheme = theme;
  if (side === "destination") {
    const code = form.querySelector("#live-answer .qa-live-sum__code");
    if (code) code.textContent = currencyCode;
  }

  const country = trigger.querySelector<HTMLElement>(".qa-selector-trigger__country");
  const currency = trigger.querySelector<HTMLElement>(".qa-selector-trigger__currency");

  const countryName = option.dataset.countryName;
  const currencyName = option.dataset.currencyName || currencyCode;

  // Money without a country is the headline itself.
  if (country)
    country.textContent =
      countryName || currencyName.charAt(0).toUpperCase() + currencyName.slice(1);
  if (currency)
    currency.textContent = countryName ? currencyName : countrySelect ? t("Currency only") : "";

  const source = side === "source";
  const chosen = { country: countryName ?? "", currency: currencyName, code: currencyCode };
  const words = countryName
    ? t(
        source
          ? "Change source country or currency. Current source: {country}, {currency} {code}."
          : "Change destination country or currency. Current destination: {country}, {currency} {code}.",
        chosen,
      )
    : t(
        source
          ? "Change source currency. Current source: {currency} {code}."
          : "Change destination currency. Current destination: {currency} {code}.",
        chosen,
      );
  trigger.setAttribute("aria-label", words);

  const input = dialog.querySelector<HTMLInputElement>('input[type="search"]');
  if (input) input.value = "";

  dialog.close();
  // Two currencies and no country left: that is the other way to choose, so the page says so.
  const other = form.querySelector<HTMLSelectElement>(
    `[name="${source ? "destination" : "source"}_country"]`,
  );
  if (countrySelect && !countryCode && other?.value === "") {
    form.querySelector<HTMLButtonElement>("#choose-currency")?.click();
    return;
  }
  refreshAfterSelection(form, trigger.id);
}

function wireCombobox(dialog: HTMLDialogElement): void {
  if (!dialog.open) return;

  const input = dialog.querySelector<HTMLInputElement>('input[role="combobox"]');
  const list = dialog.querySelector<HTMLElement>('[role="listbox"]');
  if (!input || !list) return;

  activeComboboxes.get(input)?.destroy();

  const combobox = new Combobox(input, list, {
    tabInsertsSuggestions: false,
    // After a search, Enter takes the first answer. An untouched list has nothing to take yet.
    firstOptionSelectionMode: input.value.trim() ? "active" : "none",
    scrollIntoViewOptions: { block: "nearest" },
  });
  combobox.start();
  activeComboboxes.set(input, combobox);

  if (list.dataset.commitWired !== "true") {
    list.dataset.commitWired = "true";
    list.addEventListener("combobox-commit", (event) => {
      const target = event.target;
      const option =
        target instanceof Element ? target.closest<HTMLElement>("[data-picker-option]") : null;
      if (option) commitOption(dialog, option);
    });
  }
}

function enhanceDialog(dialog: HTMLDialogElement): void {
  const side = dialog.dataset.pickerDialog;
  if (!side) return;

  if (dialog.dataset.enhanced !== "true") {
    dialog.dataset.enhanced = "true";
    const trigger = document.querySelector<HTMLButtonElement>(`[data-picker-trigger="${side}"]`);
    const fallback = document.querySelector<HTMLElement>(`[data-native-selection="${side}"]`);
    const close = dialog.querySelector<HTMLButtonElement>(`[data-picker-close="${side}"]`);
    const input = dialog.querySelector<HTMLInputElement>('input[type="search"]');

    const hasFallbackErrors = fallback?.dataset.hasErrors === "true";
    if (trigger && !hasFallbackErrors) {
      trigger.setAttribute("aria-expanded", "false");
      trigger.addEventListener("click", () => {
        if (!dialog.open) dialog.showModal();
        trigger.setAttribute("aria-expanded", "true");
        input?.focus();
      });

      dialog.addEventListener("close", () => {
        const comboboxInput = dialog.querySelector<HTMLInputElement>('input[role="combobox"]');
        if (comboboxInput) activeComboboxes.get(comboboxInput)?.stop();
        trigger.setAttribute("aria-expanded", "false");
        trigger.focus();
      });
    }

    // The button takes the place of the lists: country-scene.css shows it once they are hidden.
    if (fallback && !hasFallbackErrors) fallback.hidden = true;
    close?.addEventListener("click", () => dialog.close());
  }

  wireCombobox(dialog);
}

export function enhanceCurrentConverter(): void {
  for (const dialog of document.querySelectorAll<HTMLDialogElement>("[data-picker-dialog]")) {
    enhanceDialog(dialog);
  }
}
