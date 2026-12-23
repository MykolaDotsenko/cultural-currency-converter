/** Choose a suggested place inside the form, so an amount already typed is not lost. */
function choosePlace(event: MouseEvent): void {
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey) return;
  const target = event.target instanceof Element ? event.target : null;
  const token = target?.closest<HTMLElement>("[data-pick-place]")?.dataset.pickPlace;
  const select = document.querySelector<HTMLSelectElement>("select[name='destination']");
  if (!token || !select) return;
  if (![...select.options].some((option) => option.value === token)) return;

  event.preventDefault();
  select.value = token;
  select.dispatchEvent(new Event("change", { bubbles: true }));
  select.focus();
}

let listening = false;

export function enhancePlacePicks(): void {
  if (listening) return;
  listening = true;
  document.addEventListener("click", choosePlace);
}
