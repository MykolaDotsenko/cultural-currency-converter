const panel = (): HTMLDialogElement | null =>
  document.querySelector<HTMLDialogElement>("[data-culture-panel]");

function opener(target: EventTarget | null): HTMLAnchorElement | null {
  return target instanceof Element
    ? target.closest<HTMLAnchorElement>("[data-culture-open]")
    : null;
}

function showFailure(event: Event): void {
  const link = opener((event as CustomEvent<{ elt?: Element }>).detail.elt ?? null);
  const message = panel()?.querySelector<HTMLElement>("[data-culture-error]");
  if (!link || !message) return;

  const page = message.querySelector("a");
  if (page) page.href = link.href;
  message.hidden = false;
  event.preventDefault();
}

/** The styles of the window come with the first person who opens it. */
function dress(dialog: HTMLElement): void {
  const { styles } = dialog.dataset;
  if (!styles) return;
  delete dialog.dataset.styles;
  const sheet = document.createElement("link");
  sheet.rel = "stylesheet";
  sheet.href = styles;
  // Words without their styles would jump, so they wait for them. A lost file hides nothing.
  const body = dialog.querySelector<HTMLElement>("#culture-panel-body");
  if (body) {
    body.hidden = true;
    sheet.onload = sheet.onerror = () => {
      body.hidden = false;
    };
  }
  document.head.append(sheet);
}

const PLACES = ["source_country", "source_currency", "destination_country", "destination_currency"];

/** The way in follows the places: a button for money without a story would open an empty window. */
function followPlaces(event: Event): void {
  const form = event.target instanceof HTMLSelectElement ? event.target.form : null;
  if (!form) return;
  const told = form.dataset.byCurrency?.split(" ");
  for (const link of form.querySelectorAll<HTMLAnchorElement>("[data-culture-open]")) {
    const side = link.dataset.cultureOpen ?? "";
    const query = new URLSearchParams({ side });
    const chosen = new FormData(form);
    for (const name of ["amount", "places", ...PLACES])
      if (chosen.get(name)) query.set(name, String(chosen.get(name)));
    link.href = `${link.dataset.cultureHome}?${query}`;
    link.hidden = told
      ? !told.includes(query.get(`${side}_currency`) ?? "")
      : !query.has(`${side}_country`);
  }
}

/** The answer appears where the person is looking: over the converter, not far below it. */
export function listenToCultureButtons(): void {
  document.addEventListener("click", (event) => {
    const dialog = panel();
    // A click on the darkened page closes the panel, like its button and the Escape key.
    if (dialog?.open && event.target === dialog) dialog.close();

    // With a modifier key the browser opens the page of the story in a new tab.
    if (!dialog || !opener(event.target) || event.ctrlKey || event.metaKey || event.shiftKey)
      return;
    dialog.querySelector("#culture-panel-body")?.replaceChildren();
    const failure = dialog.querySelector<HTMLElement>("[data-culture-error]");
    if (failure) failure.hidden = true;
    dress(dialog);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  });
  document.addEventListener("change", followPlaces);
  document.addEventListener("htmx:responseError", showFailure);
  document.addEventListener("htmx:sendError", showFailure);
}
