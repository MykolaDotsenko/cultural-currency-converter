import { t } from "../messages";
import { syncCountryScene } from "./country-scene";
import { isOurs, tellMissingPart } from "./failures";
import { drawPlateMarks } from "./plate-marks";
import { stopAsking } from "./stop-asking";

/** Buttons that change the question and leave the person where they are. */
const STAYING = "#swap-contexts, .qa-choose button";

let restoreFocusId: string | null = null;
let focusValidationSummaryAfterSwap = false;
let revealResultAfterSwap = false;
let tradePlacesAfterSwap = false;

export function requestFocusRestore(id: string): void {
  restoreFocusId = id;
}

const calm = (): boolean => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** What the sum is asked for: today, one day in the past, or the average of a month or a year. */
export function syncTime(form: HTMLFormElement): "today" | "day" | "period" {
  const past = form.querySelector<HTMLInputElement>('[name="rate_mode"][value="historical"]');
  const day = form.querySelector<HTMLSelectElement>("#id_day");
  const time = !past?.checked ? "today" : day?.value !== "0" ? "day" : "period";
  form.dataset.past = time;
  return time;
}

/** The part for the past comes with the first person who asks for it. */
function askPast(form: HTMLFormElement, justArrived: boolean): void {
  void import("./historical-rate").then(({ showPast }) => {
    // The person may have gone back to today, or the panel may be a new one.
    if (form.isConnected && syncTime(form) !== "today") showPast(form, justArrived);
  }, tellMissingPart);
}

/** The answer on the page belongs to the sum before this one, so it steps back until it is right. */
function markAnswerOld(form: HTMLFormElement): void {
  form.querySelector("#live-answer")?.classList.add("qa-live-sum--old");
  // An answer still on its way is for the old sum as well.
  for (const part of ["#live-rate", "#past-rate"]) stopAsking(form.querySelector(part));
}

/** Brings the answer for the sum, the places and the time as they are now. */
export function refreshAnswer(form: HTMLFormElement): void {
  const time = syncTime(form);
  markAnswerOld(form);
  // An open full answer has to follow every change. The average of a period has none.
  if (time !== "period" && form.dataset.hasResult === "true") form.requestSubmit();
  else if (time !== "today") askPast(form, false);
  else form.querySelector("#live-rate")?.dispatchEvent(new CustomEvent("live-rate"));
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

/**
 * Back and reload bring the sum that was typed, not the one the page starts with. A press on the
 * logo also keeps the history entry, but there the person starts anew.
 */
export function bringBackSum(): void {
  const form = document.querySelector<HTMLFormElement>("[data-current-conversion-form]");
  const sum = form?.querySelector<HTMLInputElement>("#id_amount");
  const typed: unknown = (window.history.state as { sum?: unknown } | null)?.sum;
  const [visit] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
  if (visit?.type === "navigate") return;
  if (!form || !sum || typeof typed !== "string" || typed === sum.value) return;
  sum.value = typed;
  markAnswerOld(form);
  // This runs before the page is parsed to its end, and HTMX starts to listen only then.
  document.addEventListener("DOMContentLoaded", () => refreshAnswer(form), { once: true });
}

function enhanceAutoRefresh(form: HTMLFormElement): void {
  if (form.dataset.autoRefreshWired === "true") return;
  form.dataset.autoRefreshWired = "true";
  if (syncTime(form) !== "today") askPast(form, true);
  selectSumOnEntry(form);

  form.querySelector("#id_amount")?.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key !== "Enter") return;
    // In the past, and with money alone, the figure beside the sum is what was asked.
    const enough = syncTime(form) !== "today" || "byCurrency" in form.dataset;
    if (!enough || form.dataset.hasResult === "true") return;
    event.preventDefault();
    refreshAnswer(form);
  });

  form.addEventListener("submit", (event) => {
    const submitter = (event as SubmitEvent).submitter;
    focusValidationSummaryAfterSwap = submitter !== null;
    // Swap keeps the person at the controls; Convert is a request to see the answer.
    revealResultAfterSwap = submitter !== null && !submitter.matches(STAYING);
    tradePlacesAfterSwap = submitter?.id === "swap-contexts";
  });

  let typing: number | undefined;
  const refreshAfter = (pause: number): void => {
    window.clearTimeout(typing);
    typing = window.setTimeout(() => refreshAnswer(form), pause);
  };

  form.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement) || target.id !== "id_amount") return;
    const { length } = target.value;
    target.dataset.sum = length > 8 ? "very-long" : length > 6 ? "long" : "";
    const state = window.history.state as Record<string, unknown> | null;
    window.history.replaceState({ ...state, sum: target.value }, "");
    markAnswerOld(form);
    refreshAfter(form.dataset.hasResult === "true" ? 400 : 220);
  });

  form.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement || target instanceof HTMLSelectElement)) return;
    // The sum has been followed while it was typed.
    if (target.type === "hidden" || target.id === "id_amount") return;

    if (target.name === "destination_country") {
      const city = form.querySelector<HTMLInputElement>('input[name="destination_city_slug"]');
      if (city) city.value = "";
    }

    const side = /^(source|destination)_(?:country|currency)$/.exec(target.name)?.[1];
    if (side) syncCountryScene(form, side);

    if (target.name === "rate_mode" && target.value !== "historical")
      void import("./historical-rate").then(({ leavePast }) => leavePast(form), tellMissingPart);
    refreshAnswer(form);
  });
}

function announceConversionResult(target: EventTarget | null, status: number | undefined): void {
  if (status !== 200 || !(target instanceof Element)) return;
  const words = {
    "converter-panel": "[data-conversion-announcement]",
    "live-rate": "[data-live-announcement]",
    "past-rate": "[data-live-announcement]",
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
function loseLiveRate(asked: Element): void {
  const answer = document.querySelector("#live-answer");
  const figure = answer?.querySelector(".qa-live-sum__figure");
  if (figure) figure.textContent = "—";
  answer?.querySelector(".qa-live-sum__sign")?.remove();
  const line =
    asked.querySelector(".qa-live-today") ?? asked.querySelector(".qa-live-line__date") ?? asked;
  line.textContent = t("The rate could not be loaded. Check the connection.");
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
      ? document.querySelector("#converter-panel [data-old-money], #converter-panel .qa-note-plate")
      : (panel?.querySelector(":scope > [role='alert']") ??
        visibleInvalidField()?.closest(".qa-workspace__context, .qa-field"));
    outcome?.scrollIntoView({ block: "start", behavior: calm() ? "auto" : "smooth" });
  });
}

/** After a swap each country arrives from the side it has just left. */
function tradePlaces(): void {
  if (calm()) return;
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
  // The sums and the rate do not wait for an ornament: it is drawn after the first picture.
  new PerformanceObserver(drawPlateMarks).observe({ type: "paint", buffered: true });
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const pressed = target.closest<HTMLButtonElement>(STAYING);
    if (pressed) restoreFocusId = pressed.id;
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
    drawPlateMarks();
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

    // The rate under the sums may answer first. Only the answer to Convert ends what it asked for.
    if (convertedPanel) focusValidationSummaryAfterSwap = false;
    if (!restoreFocusId) return;
    document.getElementById(restoreFocusId)?.focus();
    restoreFocusId = null;
  });

  for (const lost of ["htmx:responseError", "htmx:sendError"])
    document.addEventListener(lost, (event) => {
      if (event.target instanceof Element && /^(live-rate|past-rate)$/.test(event.target.id)) {
        loseLiveRate(event.target);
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
