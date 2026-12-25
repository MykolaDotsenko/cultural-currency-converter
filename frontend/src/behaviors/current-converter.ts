import { t } from "../messages";
import { syncCountryScene } from "./country-scene";
import { isOurs } from "./failures";

let restoreFocusId: string | null = null;
let focusValidationSummaryAfterSwap = false;
let revealResultAfterSwap = false;
let tradePlacesAfterSwap = false;

export function requestFocusRestore(id: string): void {
  restoreFocusId = id;
}

function syncHistoricalDateField(form: HTMLFormElement): void {
  const field = form.querySelector<HTMLElement>("[data-historical-date-field]");
  const historical = form.querySelector<HTMLInputElement>(
    'input[name="rate_mode"][value="historical"]',
  );
  if (!field || !historical) return;

  field.hidden = !historical.checked;
}

/** "25 years ago" fills the day in; the usual rules then decide whether to ask at once. */
function enhanceYearsAgo(form: HTMLFormElement): void {
  const choices = form.querySelector<HTMLElement>("[data-years-ago]");
  const day = form.querySelector<HTMLInputElement>("#id_requested_date");
  if (!choices || !day) return;
  choices.hidden = false;
  choices.addEventListener("click", (event) => {
    if (!(event.target instanceof HTMLButtonElement)) return;
    day.value = event.target.value;
    day.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

/** The answer on the page belongs to the sum before this one, so it steps back until it is right. */
function markAnswerOld(form: HTMLFormElement): void {
  form.querySelector("#live-answer")?.classList.add("qa-live-sum--old");
  // An answer still on its way is for the old sum as well.
  form.querySelector("#live-rate")?.dispatchEvent(new CustomEvent("htmx:abort", { bubbles: true }));
}

/** Until the full answer is open, a change asks only for the figure that stands next to the sum. */
export function askLiveRate(form: HTMLFormElement): void {
  if (form.querySelector<HTMLInputElement>('input[name="rate_mode"][value="historical"]')?.checked)
    return;
  markAnswerOld(form);
  form.querySelector("#live-rate")?.dispatchEvent(new CustomEvent("live-rate"));
}

/** A tap on the sum selects it, so the next digit replaces it instead of joining it. */
function selectSumOnEntry(form: HTMLFormElement): void {
  const sum = form.querySelector<HTMLInputElement>("#id_amount");
  let arriving = false;
  sum?.addEventListener("pointerdown", () => {
    // A second tap puts the caret where the finger is, as in any other field.
    arriving = document.activeElement !== sum;
  });
  sum?.addEventListener("focus", () => sum.select());
  sum?.addEventListener("mouseup", (event) => {
    // Safari drops the selection when the button is let go, after every listener has run.
    if (arriving) event.preventDefault();
  });
  sum?.addEventListener("click", () => {
    if (arriving && sum.selectionStart === sum.selectionEnd) sum.select();
    arriving = false;
  });
}

function enhanceAutoRefresh(form: HTMLFormElement): void {
  syncHistoricalDateField(form);
  if (form.dataset.autoRefreshWired === "true") return;
  form.dataset.autoRefreshWired = "true";
  enhanceYearsAgo(form);
  selectSumOnEntry(form);

  form.addEventListener("submit", (event) => {
    const submitter = (event as SubmitEvent).submitter;
    focusValidationSummaryAfterSwap = submitter !== null;
    // Swap keeps the person at the controls; Convert is a request to see the answer.
    revealResultAfterSwap = submitter !== null && submitter.id !== "swap-contexts";
    tradePlacesAfterSwap = submitter?.id === "swap-contexts";
  });

  let amountTimer: number | undefined;
  let dateTimer: number | undefined;

  form.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    const answered = form.dataset.hasResult === "true";

    if (target.id === "id_amount") {
      const { length } = target.value;
      target.dataset.sum = length > 8 ? "very-long" : length > 6 ? "long" : "";
      markAnswerOld(form);
      window.clearTimeout(amountTimer);
      amountTimer = window.setTimeout(
        () => (answered ? form.requestSubmit() : askLiveRate(form)),
        answered ? 400 : 220,
      );
      return;
    }
    if (!answered) return;

    if (target.id === "id_requested_date") {
      const historical = form.querySelector<HTMLInputElement>(
        'input[name="rate_mode"][value="historical"]',
      );
      if (!historical?.checked || !target.value) return;

      window.clearTimeout(dateTimer);
      dateTimer = window.setTimeout(() => form.requestSubmit(), 80);
    }
  });

  form.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement || target instanceof HTMLSelectElement)) return;

    if (target.name === "destination_country") {
      const city = form.querySelector<HTMLInputElement>('input[name="destination_city_slug"]');
      if (city) city.value = "";
    }

    const side = /^(source|destination)_(?:country|currency)$/.exec(target.name)?.[1];
    if (side) {
      syncCountryScene(form, side);
      // The note names the pair it was written for. The next answer brings a new one.
      form.querySelector("[data-rates-since]")?.remove();
    }

    if (target.name === "rate_mode") {
      syncHistoricalDateField(form);
      if (form.dataset.hasResult !== "true") {
        askLiveRate(form);
        return;
      }

      if (target.value === "historical") {
        const requestedDate = form.querySelector<HTMLInputElement>("#id_requested_date");
        if (!requestedDate?.value) {
          requestedDate?.focus();
          return;
        }
      }

      form.requestSubmit();
      return;
    }

    if (form.dataset.hasResult !== "true") {
      if (side) askLiveRate(form);
      return;
    }
    if (target.type === "hidden" || target.id === "id_amount") return;

    if (target.id === "id_requested_date") {
      const historical = form.querySelector<HTMLInputElement>(
        'input[name="rate_mode"][value="historical"]',
      );
      if (!historical?.checked || !target.value) return;

      window.clearTimeout(dateTimer);
    }

    form.requestSubmit();
  });
}

function announceConversionResult(target: EventTarget | null, status: number | undefined): void {
  if (status !== 200 || !(target instanceof Element)) return;
  const words = {
    "converter-panel": "[data-conversion-announcement]",
    "live-rate": "[data-live-announcement]",
  }[target.id];
  if (!words) return;

  const announcer = document.getElementById("conversion-announcer");
  const payload = target.querySelector<HTMLElement>(words);
  const message = payload?.textContent?.trim();
  if (!announcer || !message) return;

  announcer.textContent = "";
  window.setTimeout(() => {
    announcer.textContent = message;
  }, 0);
}

/** A figure for another sum must not stay when the right one did not come. */
function loseLiveRate(): void {
  const figure = document.querySelector("#live-answer .qa-live-sum__figure");
  if (figure) figure.textContent = "—";
  document.querySelector("#live-answer .qa-live-sum__sign")?.remove();
  const line = document.querySelector("#live-rate > .qa-live-today");
  if (line) line.textContent = t("The rate could not be loaded. Check the connection.");
}

/** The first invalid control a person can actually see; enhanced native selects are collapsed. */
function visibleInvalidField(): HTMLElement | undefined {
  const fields = document.querySelectorAll<HTMLElement>("#converter-panel [aria-invalid='true']");
  return [...fields].find((field) => field.getClientRects().length > 0);
}

function revealConversionOutcome(succeeded: boolean): void {
  // Wait one frame: other afterSwap enhancements still collapse the no-script controls above.
  window.requestAnimationFrame(() => {
    const panel = document.getElementById("converter-panel");
    const outcome = succeeded
      ? document.querySelector("#converter-panel .qa-note-plate")
      : (panel?.querySelector(":scope > [role='alert']") ??
        visibleInvalidField()?.closest(".qa-workspace__context, .qa-field"));
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    outcome?.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" });
  });
}

/** After a swap each country arrives from the side it has just left. */
function tradePlaces(): void {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const sides = ["source", "destination"].map((side) =>
    document.querySelector<HTMLElement>(`.qa-workspace__context--${side}`),
  );
  const [source, destination] = sides;
  if (!source || !destination) return;

  const from = source.getBoundingClientRect();
  const to = destination.getBoundingClientRect();
  // A short way reads as an exchange without two photographs crossing the whole screen.
  const x = (to.left - from.left) * 0.08;
  const y = (to.top - from.top) * 0.08;
  const timing = { duration: 420, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" };
  source.animate([{ opacity: 0.35, translate: `${x}px ${y}px` }, {}], timing);
  destination.animate([{ opacity: 0.35, translate: `${-x}px ${-y}px` }, {}], timing);
  document
    .querySelector("#swap-contexts svg")
    ?.animate([{ rotate: "-180deg" }, { rotate: "0deg" }], timing);
}

export function enhanceCurrentConverterBehavior(): void {
  const form = document.querySelector<HTMLFormElement>("[data-current-conversion-form]");
  if (form) enhanceAutoRefresh(form);
}

/** Requests and answers of the converter. Called once, and only on a page that has one. */
export function listenToConverter(): void {
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const swap = target.closest<HTMLButtonElement>("#swap-contexts");
    if (swap) restoreFocusId = swap.id;
  });

  document.addEventListener("htmx:beforeRequest", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLFormElement) || !target.matches("[data-current-conversion-form]")) {
      return;
    }

    const note = document.querySelector<HTMLElement>("[data-previous-result-note]");
    if (note) {
      note.hidden = false;
      note.textContent = t("Updating — this result still belongs to the previous inputs.");
    }
  });

  document.addEventListener("htmx:beforeSwap", (event) => {
    const detail = (
      event as CustomEvent<{
        xhr: XMLHttpRequest;
        shouldSwap: boolean;
        isError: boolean;
        target?: Element;
      }>
    ).detail;

    if (![422, 429, 502, 503].includes(detail.xhr.status) || !isOurs(detail.xhr)) return;

    // Validation/degraded fragments are intentionally renderable. Only converter
    // failures should mark the previous conversion as preserved; other progressive
    // surfaces (for example payment estimates) have their own error UI.
    detail.shouldSwap = true;
    detail.isError = false;
    if (detail.target?.id !== "converter-panel") return;

    const note = document
      .getElementById("conversion-result-region")
      ?.querySelector<HTMLElement>("[data-previous-result-note]");
    if (note) {
      note.hidden = false;
      note.textContent =
        detail.xhr.status === 422
          ? t("Previous result — fix the changed inputs to update it.")
          : t("Previous result — the new rate could not be loaded.");
    }
  });

  document.addEventListener("htmx:afterSwap", (event) => {
    enhanceCurrentConverterBehavior();
    const detail = (event as CustomEvent<{ xhr?: XMLHttpRequest }>).detail;
    const status = detail.xhr?.status;
    announceConversionResult(event.target, status);

    const target = event.target;
    const convertedPanel = target instanceof Element && target.id === "converter-panel";
    if (convertedPanel && revealResultAfterSwap) revealConversionOutcome(status === 200);
    if (convertedPanel) revealResultAfterSwap = false;
    if (convertedPanel && tradePlacesAfterSwap) tradePlaces();
    if (convertedPanel) tradePlacesAfterSwap = false;

    // One mistake has no summary, so the person is taken straight to the field that needs fixing.
    const problem = convertedPanel
      ? (target.querySelector<HTMLElement>("#conversion-error-summary") ?? visibleInvalidField())
      : null;
    if (status === 422 && focusValidationSummaryAfterSwap && problem) {
      problem.focus();
      focusValidationSummaryAfterSwap = false;
      restoreFocusId = null;
      return;
    }

    focusValidationSummaryAfterSwap = false;
    if (!restoreFocusId) return;
    document.getElementById(restoreFocusId)?.focus();
    restoreFocusId = null;
  });

  for (const lost of ["htmx:responseError", "htmx:sendError"])
    document.addEventListener(lost, (event) => {
      if (event.target instanceof Element && event.target.id === "live-rate") {
        loseLiveRate();
        return;
      }
      revealResultAfterSwap = false;
      tradePlacesAfterSwap = false;
      focusValidationSummaryAfterSwap = false;
      restoreFocusId = null;
      // "Updating" must not stay on a result that will not be updated.
      const note = document.querySelector<HTMLElement>("[data-previous-result-note]");
      if (note && !note.hidden)
        note.textContent = t("Previous result — the new rate could not be loaded.");
    });
}
