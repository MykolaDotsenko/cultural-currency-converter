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
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  });
  document.addEventListener("htmx:responseError", showFailure);
  document.addEventListener("htmx:sendError", showFailure);
}
