/** Choose a suggested place inside the form, so an amount already typed is not lost. */
function choosePlace(event: MouseEvent): void {
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey) return;
  const target = event.target instanceof Element ? event.target : null;
  const token = target?.closest<HTMLElement>("[data-pick-place]")?.dataset.pickPlace;
  const select = document.querySelector<HTMLSelectElement>(
    "select[name='destination'], select[name='purchase_country']",
  );
  if (!token || !select) return;
  if (![...select.options].some((option) => option.value === token)) return;

  event.preventDefault();
  select.value = token;
  select.dispatchEvent(new Event("change", { bubbles: true }));
  select.focus();
}

/** A shop's country names its currency, so nobody has to know that Thailand uses baht. */
function followCurrency(event: Event): void {
  const country = event.target;
  if (!(country instanceof Element) || country.id !== "destination-preview") return;
  const code = country.querySelector<HTMLElement>("[data-place-currency]")?.dataset.placeCurrency;
  const select = document.querySelector<HTMLSelectElement>("select[name='purchase_currency']");
  if (!code || !select || ![...select.options].some((option) => option.value === code)) return;
  select.value = code;
}

let listening = false;

export function enhancePlacePicks(): void {
  if (listening) return;
  listening = true;
  document.addEventListener("click", choosePlace);
  document.addEventListener("htmx:afterSettle", followCurrency);
}
