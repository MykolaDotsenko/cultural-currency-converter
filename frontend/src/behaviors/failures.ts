import { localPath } from "../language";
import { t } from "../messages";

type Answer = {
  xhr: XMLHttpRequest;
  elt?: Element;
  target?: Element;
  shouldSwap: boolean;
  isError: boolean;
};

const answer = (event: Event): Answer => (event as CustomEvent<Answer>).detail;

/** Pages whose refused request comes back as the same part of the page with the mistake named. */
const NAMED_MISTAKE = new Set([
  "usual-day-view",
  "enough-view",
  "price-check-view",
  "where-view",
  "bill-view",
  "riddle-view",
  "rates-view",
  "historical-trend",
]);

/**
 * A server that wakes up or restarts is answered for by the hosting, with a whole page of its own.
 * Every answer of this site carries a request number, so the other kind never lands in a page.
 */
export const isOurs = (xhr: XMLHttpRequest): boolean =>
  xhr.getResponseHeader("X-Request-ID") !== null;

function notice(): HTMLElement {
  const existing = document.getElementById("page-notice");
  const box = existing ?? document.createElement("div");
  if (!existing) {
    box.id = "page-notice";
    box.className = "qa-inline-alert qa-inline-alert--error qa-page-notice";
    box.setAttribute("role", "alert");
  }
  // Behind an open window the message could be neither seen nor pressed.
  (document.querySelector("dialog[open]") ?? document.body).append(box);
  return box;
}

function button(label: string, press: () => void): HTMLButtonElement {
  const element = document.createElement("button");
  element.type = "button";
  element.className = "qa-secondary-button";
  element.textContent = label;
  element.addEventListener("click", press);
  return element;
}

function tell(message: string, reload = false): void {
  const box = notice();
  const text = document.createElement("p");
  text.textContent = message;
  box.replaceChildren(
    text,
    reload
      ? button(t("Reload the page"), () => window.location.reload())
      : button(t("Close"), () => box.remove()),
  );
}

/** Without a connection the places kept on this device still answer, with a dated rate. */
async function offerKeptPlaces(): Promise<void> {
  if (!("caches" in window) || !(await caches.has("cultural-currency-pocket-v1"))) return;
  const link = document.createElement("a");
  link.className = "qa-secondary-button";
  link.href = localPath("/offline/");
  link.textContent = t("Open what is kept on this device");
  document.querySelector("#page-notice p")?.after(link);
}

function tellOffline(): void {
  tell(t("No connection. Nothing has changed. Try again when you are back online."));
  void offerKeptPlaces().catch(() => {
    // The message stands without the link.
  });
}

/** A part of the page did not arrive: no connection, or a newer version replaced its file. */
export function tellMissingPart(): void {
  if (navigator.onLine) tell(t("The site has a new version. Reload the page to go on."), true);
  else tellOffline();
}

export function listenForFailures(): void {
  document.addEventListener("htmx:beforeSwap", (event) => {
    const detail = answer(event);
    if (![422, 429, 502, 503].includes(detail.xhr.status)) return;
    if (!isOurs(detail.xhr) || !NAMED_MISTAKE.has(detail.target?.id ?? "")) return;
    detail.shouldSwap = true;
    detail.isError = false;
  });
  // On the window, so that a part of the page with a message of its own speaks first.
  window.addEventListener("htmx:responseError", (event) => {
    if (event.defaultPrevented) return;
    const { status } = answer(event).xhr;
    if (status === 429) tell(t("That was a lot of requests. Wait a minute and try again."));
    else if (status >= 502) tell(t("The site is starting up. Try again in a moment."));
    else tell(t("This did not work. Reload the page and try again."), true);
  });
  for (const lost of ["htmx:sendError", "htmx:timeout"])
    window.addEventListener(lost, (event) => {
      if (!event.defaultPrevented) tellOffline();
    });
  document.addEventListener("htmx:afterRequest", (event) => {
    const { successful } = (event as CustomEvent<{ successful?: boolean }>).detail;
    if (successful) document.getElementById("page-notice")?.remove();
  });
}
