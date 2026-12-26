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

const dayOf = (form: HTMLFormElement): HTMLInputElement | null =>
  form.querySelector<HTMLInputElement>("#id_requested_date");

/** What the sum is asked for: today, one exact day, or a whole year under the slider. */
function syncTime(form: HTMLFormElement): "today" | "day" | "year" {
  const field = form.querySelector<HTMLElement>("[data-historical-date-field]");
  const past = form.querySelector<HTMLInputElement>('[name="rate_mode"][value="historical"]');
  const time = !past?.checked ? "today" : dayOf(form)?.value ? "day" : "year";
  if (field) field.hidden = time === "today";
  form.dataset.past = time;
  return time;
}

/** The part for past years comes with the first person who asks for one. */
function askPastYear(form: HTMLFormElement, justOpened: boolean): void {
  void import("./past-year").then(({ showPastYear }) => {
    // The person may have gone back to today, or the panel may be a new one.
    if (!form.isConnected || syncTime(form) === "today") return;
    showPastYear(form, () => {
      const day = dayOf(form);
      if (day) day.value = "";
      syncTime(form);
    });
    if (justOpened)
      form.querySelector("[data-past-years]")?.scrollIntoView({
        block: "nearest",
        behavior: calm() ? "auto" : "smooth",
      });
  }, tellMissingPart);
}

/** A year on a button is today's date in that year; the usual rules then ask for its rate. */
function enhanceYearsAgo(form: HTMLFormElement): void {
  const choices = form.querySelector<HTMLElement>("[data-years-ago]");
  const day = dayOf(form);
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
  stopAsking(form.querySelector("#live-rate"));
}

/** Brings the answer for the sum, the places and the time as they are now. */
export function refreshAnswer(form: HTMLFormElement, justOpened = false): void {
  const time = syncTime(form);
  markAnswerOld(form);
  if (time === "year") askPastYear(form, justOpened);
  // A day needs the full answer, and an open full answer has to follow every change.
  else if (time === "day" || form.dataset.hasResult === "true") form.requestSubmit();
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

function enhanceAutoRefresh(form: HTMLFormElement): void {
  if (form.dataset.autoRefreshWired === "true") return;
  form.dataset.autoRefreshWired = "true";
  const time = syncTime(form);
  form
    .querySelector<HTMLDetailsElement>("[data-exact-day]")
    ?.toggleAttribute(
      "open",
      time === "day" || dayOf(form)?.getAttribute("aria-invalid") === "true",
    );
  if (time === "year") refreshAnswer(form);
  // After an exact day the slider waits in that year.
  else if (time === "day") askPastYear(form, false);
  enhanceYearsAgo(form);
  selectSumOnEntry(form);

  form.querySelector("#id_amount")?.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key !== "Enter") return;
    // A whole year has no full answer to open, and with money alone the figure is what was asked.
    const enough = { year: true, day: false, today: "byCurrency" in form.dataset };
    if (!enough[syncTime(form)] || form.dataset.hasResult === "true") return;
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
    markAnswerOld(form);
    refreshAfter(form.dataset.hasResult === "true" ? 400 : 220);
  });

  form.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement || target instanceof HTMLSelectElement)) return;
    // The slider answers for itself, and the sum has been followed while it was typed.
    if (target.type === "range" || target.type === "hidden" || target.id === "id_amount") return;

    if (target.id === "id_requested_date") {
      // A year being typed passes through 0001 and 0019 on its way to 1986.
      if (!target.value || target.value >= "1900") refreshAfter(80);
      return;
    }

    if (target.name === "destination_country") {
      const city = form.querySelector<HTMLInputElement>('input[name="destination_city_slug"]');
      if (city) city.value = "";
    }

    const side = /^(source|destination)_(?:country|currency)$/.exec(target.name)?.[1];
    if (side) {
      syncCountryScene(form, side);
      // The note names the pair it was written for. The next answer brings a new one.
      const since = form.querySelector("#requested-date-hint");
      if (since) since.textContent = "";
    }

    if (target.name === "rate_mode" && target.value !== "historical")
      void import("./past-year").then(({ leavePastYear }) => leavePastYear(form), tellMissingPart);
    refreshAnswer(form, target.name === "rate_mode");
  });
}

function announceConversionResult(target: EventTarget | null, status: number | undefined): void {
  if (status !== 200 || !(target instanceof Element)) return;
  const words = {
    "converter-panel": "[data-conversion-announcement]",
    "live-rate": "[data-live-announcement]",
    "past-year": "[data-live-announcement]",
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
  // The figures of all years are already here: a moved slider only misses its words.
  const answer = document.querySelector("#live-answer");
  if (asked.id !== "past-year" || answer?.classList.contains("qa-live-sum--old")) {
    const figure = answer?.querySelector(".qa-live-sum__figure");
    if (figure) figure.textContent = "—";
    answer?.querySelector(".qa-live-sum__sign")?.remove();
  }
  const line = asked.querySelector(".qa-live-today") ?? asked;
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
      if (event.target instanceof Element && /^(live-rate|past-year)$/.test(event.target.id)) {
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
