import htmx from "htmx.org";

import { type SceneImage, showPhoto } from "./country-scene";
import { stopAsking } from "./stop-asking";

/**
 * The year under the sum. The server sends the ready figures of every year at once, so a moving
 * slider only looks them up; the words under it follow when it rests.
 */
type Side = "source" | "destination";
type Photo = SceneImage & { first?: number; last?: number };

interface Figures {
  first: number;
  last: number;
  line: string;
  since: string;
  years: Record<string, [string, string, string]>;
  names: Record<Side, Record<string, string>>;
  photos: Record<Side, Photo[]>;
}

const SIDES: Side[] = ["source", "destination"];
let figures: Figures | null = null;

const sliderOf = (form: HTMLFormElement): HTMLInputElement | null =>
  form.querySelector<HTMLInputElement>("#past-year-slider");

function put(place: Element | null, text: string): void {
  if (place) place.textContent = text;
}

/** The money of that year stands under the country; the present one waits until it is needed. */
function nameMoney(form: HTMLFormElement, side: Side, then: string | null): void {
  const place = form.querySelector<HTMLElement>(
    `[data-country-side="${side}"] .qa-selector-trigger__currency`,
  );
  if (!place) return;
  // Somebody may have chosen another money in between.
  if (place.textContent !== place.dataset.pastMoney) place.dataset.now = place.textContent ?? "";
  place.textContent = then ?? place.dataset.now ?? "";
  if (then) place.dataset.pastMoney = then;
  else delete place.dataset.pastMoney;
}

function show(form: HTMLFormElement): void {
  const slider = sliderOf(form);
  if (!slider) return;
  const year = Number(slider.value);
  put(form.querySelector("[data-past-year]"), slider.value);
  slider.setAttribute("aria-valuetext", slider.value);
  const row = figures?.years[slider.value];
  if (!figures || !row) return;

  // The ruler under the slider and the engraved marks follow the year.
  form.style.setProperty("--span", String(figures.last - figures.first));
  form.style.setProperty("--lead", String((10 - (figures.first % 10)) % 10));
  form.style.setProperty("--turn", String((year - figures.last) * 5));

  const mark = form.querySelector(".qa-past__line line");
  const x = String(((year - figures.first) / (figures.last - figures.first)) * 300);
  mark?.setAttribute("x1", x);
  mark?.setAttribute("x2", x);
  // The answer for an exact day stays until the slider is moved.
  if (form.dataset.past !== "year") return;

  const [paid, figure, got] = row;
  put(form.querySelector("#amount-currency"), paid.split(" ")[0] ?? "");
  const answer = form.querySelector("#live-answer");
  const text = answer?.querySelector<HTMLElement>(".qa-live-sum__figure") ?? null;
  put(text, figure || "—");
  if (text) text.dataset.sum = figure.length > 8 ? "very-long" : figure.length > 6 ? "long" : "";
  put(answer?.querySelector(".qa-live-sum__code") ?? null, got.split(" ")[0] ?? "");
  if (figure) slider.setAttribute("aria-valuetext", `${slider.value}: ${figure} ${got}`);

  nameMoney(form, "source", figures.names.source[paid] ?? null);
  nameMoney(form, "destination", figures.names.destination[got] ?? null);
  for (const side of SIDES) {
    const photos = figures.photos[side];
    const then = photos.find(({ first = 0, last = 0 }) => first <= year && year <= last);
    const photo = then ?? photos.find((one) => one.first === undefined);
    if (photo) showPhoto(form, side, photo);
  }
}

/** The figures of all years have come, for the sum and the places as they are now. */
function take(form: HTMLFormElement, words: Element): void {
  const source = words.querySelector("#past-figures")?.textContent;
  figures = source ? (JSON.parse(source) as Figures) : null;
  const slider = sliderOf(form);
  const years = form.querySelector<HTMLElement>("[data-past-years]");
  if (!slider || !years) return;
  if (form.dataset.past === "year")
    form.querySelector("#live-answer")?.classList.remove("qa-live-sum--old");
  years.hidden = !figures;
  if (!figures) {
    if (form.dataset.past !== "year") return;
    put(form.querySelector("#live-answer .qa-live-sum__figure"), "—");
    form.querySelector("#live-answer .qa-live-sum__sign")?.remove();
    // Without yearly rates the exact day is the way on.
    form.querySelector("[data-exact-day]")?.setAttribute("open", "");
    return;
  }
  slider.min = String(figures.first);
  slider.max = String(figures.last);
  form.querySelector(".qa-past__line polyline")?.setAttribute("points", figures.line);
  if (figures.since) put(form.querySelector("#requested-date-hint"), figures.since);
  show(form);
}

function ask(form: HTMLFormElement): void {
  const words = form.querySelector("#past-year");
  if (!words) return;
  // A panel that has just arrived is not yet known to htmx.
  htmx.process(words);
  words.dispatchEvent(new CustomEvent("past-year"));
}

function wire(form: HTMLFormElement, onYear: () => void): void {
  const slider = sliderOf(form);
  const years = form.querySelector<HTMLElement>("[data-past-years]");
  if (!slider || !years || !slider.disabled) return;
  slider.disabled = false;
  years.hidden = false;

  let rest: number | undefined;
  slider.addEventListener("input", () => {
    // An answer on its way is for the year before this one.
    stopAsking(form.querySelector("#past-year"));
    window.clearTimeout(rest);
    onYear();
    show(form);
  });
  slider.addEventListener("change", () => {
    window.clearTimeout(rest);
    rest = window.setTimeout(() => ask(form), 200);
  });
  for (const step of years.querySelectorAll<HTMLButtonElement>("[data-past-step]"))
    step.addEventListener("click", () => {
      slider.value = String(Number(slider.value) + Number(step.dataset.pastStep));
      slider.dispatchEvent(new Event("input"));
      slider.dispatchEvent(new Event("change"));
    });
}

let listening = false;

/** Opens the years for this form, or asks again after the sum or a place has changed. */
export function showPastYear(form: HTMLFormElement, onYear: () => void): void {
  if (!listening) {
    listening = true;
    document.addEventListener("htmx:afterSwap", (event) => {
      const words = event.target;
      if (!(words instanceof Element) || words.id !== "past-year") return;
      const around = words.closest("form");
      if (around) take(around, words);
    });
  }
  // The figures belong to the sum and the places before this change.
  figures = null;
  wire(form, onYear);
  ask(form);
}

/** Back to today: the present money and the place as it looks now. */
export function leavePastYear(form: HTMLFormElement): void {
  for (const side of SIDES) {
    if (!form.querySelector(`[data-country-side="${side}"] [data-past-money]`)) continue;
    nameMoney(form, side, null);
    showPhoto(form, side);
  }
  const money = form.querySelector<HTMLSelectElement>('[name="source_currency"]');
  put(form.querySelector("#amount-currency"), money?.value || "—");
}
