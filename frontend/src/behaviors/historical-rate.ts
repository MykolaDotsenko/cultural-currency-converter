import htmx from "htmx.org";
import { type SceneImage, showPhoto } from "./country-scene";
import { refreshAnswer, syncTime } from "./current-converter";

/**
 * The historical rate: three lists for the date, a line to touch and a table to press. The server
 * counts everything; this file only passes on what a person chose and shows it at the same moment.
 */
const SIDES = ["source", "destination"] as const;
type Side = (typeof SIDES)[number];
type Part = "day" | "month" | "year";
type Point = [x: number, y: number, name: string, rate: string, moment: string];

interface Scene {
  moment?: Record<Part, number>;
  codes?: Partial<Record<Side, string>>;
  names?: Partial<Record<Side, string>>;
  photos?: Partial<Record<Side, SceneImage | null>>;
}

const listOf = (form: HTMLFormElement, part: Part): HTMLSelectElement | null =>
  form.querySelector<HTMLSelectElement>(`#id_${part}`);

const formOnPage = (): HTMLFormElement | null =>
  document.querySelector<HTMLFormElement>("[data-current-conversion-form]");

function put(place: Element | null, text: string): void {
  if (place) place.textContent = text;
}

function readJson<Kind>(id: string): Kind | null {
  const text = document.getElementById(id)?.textContent;
  return text ? (JSON.parse(text) as Kind) : null;
}

/** The styles of the chart and the table come with the first person who asks for the past. */
function dress(form: HTMLFormElement): void {
  const { pastStyles } = form.dataset;
  if (!pastStyles || document.querySelector(`link[href="${pastStyles}"]`)) return;
  const sheet = document.createElement("link");
  sheet.rel = "stylesheet";
  sheet.href = pastStyles;
  document.head.append(sheet);
}

/* ---------- The date ---------- */

/** Writes a time into the lists: "1986", "1986-03" or "1986-03-14". */
function choose(form: HTMLFormElement, iso: string): void {
  const [year = "", month = "0", day = "0"] = iso.split("-");
  const wanted = { year, month: String(Number(month)), day: String(Number(day)) };
  for (const part of ["year", "month", "day"] as const) {
    const list = listOf(form, part);
    if (!list) continue;
    if (![...list.options].some((option) => option.value === wanted[part]))
      list.append(new Option(wanted[part]));
    list.value = wanted[part];
  }
  fitDays(form);
  syncTime(form);
}

/** A month has only its own days, and a whole year has no day to choose. */
function fitDays(form: HTMLFormElement): void {
  const [day, month, year] = [listOf(form, "day"), listOf(form, "month"), listOf(form, "year")];
  if (!day || !month || !year) return;
  const whole = month.value === "0";
  day.disabled = whole;
  if (whole) day.value = "0";
  const last = whole ? 31 : new Date(Date.UTC(+year.value, +month.value, 0)).getUTCDate();
  for (const option of day.options) option.hidden = Number(option.value) > last;
  if (Number(day.value) > last) day.value = String(last);
}

/** One step earlier or later: by days, by months or by years, as the date was chosen. */
function step(form: HTMLFormElement, by: number): void {
  const [year, month, day] = (["year", "month", "day"] as const).map((part) =>
    Number(listOf(form, part)?.value ?? 0),
  ) as [number, number, number];
  const next = new Date(
    Date.UTC(
      year + (month ? 0 : by),
      (month || 1) - 1 + (month && !day ? by : 0),
      (day || 1) + (day ? by : 0),
    ),
  );
  const iso = next.toISOString().slice(0, day ? 10 : month ? 7 : 4);
  const today = form.querySelector<HTMLElement>("[data-when]")?.dataset.today ?? iso;
  if (iso <= today && iso >= "1900") choose(form, iso);
}

/* ---------- The answer ---------- */

/** The money of that time stands under the country; the present one waits until it is needed. */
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

function takeAnswer(form: HTMLFormElement, words: HTMLElement): void {
  form.querySelector("#live-answer")?.classList.remove("qa-live-sum--old");
  const scene = readJson<Scene>("past-scene");
  if (scene?.moment) {
    const { year, month, day } = scene.moment;
    choose(form, [year, month, day].filter(Boolean).join("-"));
    form.style.setProperty("--turn", String((year - new Date().getFullYear()) * 5));
  }
  put(form.querySelector("#amount-currency"), scene?.codes?.source ?? currencyOf(form));
  for (const side of SIDES) {
    nameMoney(form, side, scene?.names?.[side] ?? null);
    if (scene?.photos && side in scene.photos)
      showPhoto(form, side, scene.photos[side] ?? undefined);
  }
  // The address always names the question, so it can be kept, sent and opened again.
  if (words.dataset.address)
    window.history.replaceState(window.history.state, "", words.dataset.address);
  drawTouch();
  const next =
    left === null || document.activeElement !== document.body
      ? null
      : (left && document.getElementById(left)) ||
        document.querySelector<HTMLElement>("#rate-history [aria-current='date'] a") ||
        document.querySelector<HTMLElement>("#rate-history [aria-current='true']");
  next?.focus({ preventScroll: true });
  left = null;
}

const currencyOf = (form: HTMLFormElement): string =>
  form.querySelector<HTMLSelectElement>('[name="source_currency"]')?.value || "—";

/** Where the keyboard stood in the table before a new one took its place. */
let left: string | null = null;

function ask(form: HTMLFormElement): void {
  const words = form.querySelector("#past-rate");
  if (!words) return;
  // A panel that has just arrived is not yet known to htmx.
  htmx.process(words);
  words.dispatchEvent(new CustomEvent("past-rate"));
}

/** After a press: an open full answer follows the new time as well. */
function follow(form: HTMLFormElement): void {
  const here = document.activeElement;
  left = here?.closest("#rate-history") ? here.id : null;
  refreshAnswer(form);
}

function setHidden(form: HTMLFormElement, name: string, value: string): void {
  const field = form.querySelector<HTMLInputElement>(`#past-rate input[name="${name}"]`);
  if (field) field.value = value;
}

/* ---------- The line ---------- */

/** The nearest point follows the finger or the pointer; a press opens its day, month or year. */
function drawTouch(): void {
  // The chosen day may stand far down in its table. The page itself stays where it is.
  const row = document.querySelector<HTMLElement>("#rate-history [aria-current='date']");
  const table = row?.closest<HTMLElement>(".qa-history__table");
  if (row && table) table.scrollTop = row.offsetTop - table.clientHeight / 2;
  const chart = document.querySelector<HTMLElement>("[data-history-chart]");
  const points = readJson<Point[]>("history-points");
  for (const one of document.querySelectorAll<HTMLElement>(
    "[data-copy-address], [data-needs-script]",
  ))
    one.hidden = false;
  if (!chart || !points?.length || chart.dataset.touch) return;
  chart.dataset.touch = "true";
  const read = chart.querySelector("[data-history-read]");

  const nearest = (event: MouseEvent, svg: SVGSVGElement): Point => {
    const box = svg.getBoundingClientRect();
    const { left = "0", right = "1" } = svg.dataset;
    const inPlot =
      (((event.clientX - box.left) / box.width) * svg.viewBox.baseVal.width - Number(left)) /
      (Number(right) - Number(left));
    let best = points[0] as Point;
    for (const point of points)
      if (Math.abs(point[0] - inPlot) < Math.abs(best[0] - inPlot)) best = point;
    return best;
  };

  for (const svg of chart.querySelectorAll<SVGSVGElement>("svg")) {
    const cross = svg.querySelector("[data-history-cross]");
    const { left = "0", right = "1", top = "0", baseline = "1" } = svg.dataset;
    svg.addEventListener("pointermove", (event) => {
      const [x, y, name, rate] = nearest(event, svg);
      const at = String(Number(left) + x * (Number(right) - Number(left)));
      const line = cross?.querySelector("line");
      line?.setAttribute("x1", at);
      line?.setAttribute("x2", at);
      const spot = cross?.querySelector("circle");
      spot?.setAttribute("cx", at);
      spot?.setAttribute("cy", String(Number(baseline) - y * (Number(baseline) - Number(top))));
      cross?.setAttribute("visibility", "visible");
      put(read, `${name}: ${rate}`);
    });
    svg.addEventListener("pointerleave", () => {
      cross?.setAttribute("visibility", "hidden");
      put(read, "");
    });
    svg.addEventListener("click", (event) => {
      const form = formOnPage();
      if (!form) return;
      choose(form, nearest(event, svg)[4]);
      follow(form);
    });
  }
}

/* ---------- What a person presses ---------- */

async function copyAddress(button: HTMLElement): Promise<void> {
  const words = button.textContent ?? "";
  await navigator.clipboard.writeText(
    new URL(button.dataset.copyAddress ?? "", location.href).href,
  );
  put(button, button.dataset.copied ?? words);
  window.setTimeout(() => put(button, words), 2000);
}

function press(event: MouseEvent): void {
  const target = event.target;
  const form = formOnPage();
  if (!(target instanceof Element) || !form) return;

  const copy = target.closest<HTMLElement>("[data-copy-address]");
  if (copy) void copyAddress(copy);

  const steps = target.closest<HTMLElement>("[data-when-step]");
  if (steps) {
    step(form, Number(steps.dataset.whenStep));
    follow(form);
  }

  // With a modifier key a row or a period opens as a page of its own.
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  const row = target.closest<HTMLElement>("[data-moment]");
  const span = target.closest<HTMLElement>("[data-span]");
  if (!row && !span) return;
  event.preventDefault();
  if (row) {
    choose(form, row.dataset.moment ?? "");
    // A year pressed in a long table is a wish to see that year, and not the long table again.
    setHidden(form, "span", "");
  }
  if (span) setHidden(form, "span", span.dataset.span ?? "");
  follow(form);
}

function sendOwnRange(event: SubmitEvent): void {
  const range = event.target;
  const form = formOnPage();
  if (!(range instanceof HTMLFormElement) || !range.matches("[data-own-range]") || !form) return;
  event.preventDefault();
  const values = new FormData(range);
  for (const name of ["span", "from", "to", "step"])
    setHidden(form, name, String(values.get(name) ?? ""));
  follow(form);
}

let listening = false;

function listen(): void {
  if (listening) return;
  listening = true;
  document.addEventListener("click", press);
  document.addEventListener("submit", sendOwnRange);
  document.addEventListener("htmx:afterSettle", (event) => {
    const words = event.target;
    const form = formOnPage();
    if (words instanceof HTMLElement && words.id === "past-rate" && form?.contains(words))
      takeAnswer(form, words);
  });
}

/** Opens the past for this form, or asks again after the sum, a place or the date has changed. */
export function showPast(form: HTMLFormElement, justArrived: boolean): void {
  listen();
  dress(form);
  for (const hidden of form.querySelectorAll<HTMLElement>("[data-when-step]"))
    hidden.hidden = false;
  fitDays(form);
  const words = form.querySelector<HTMLElement>("#past-rate");
  // The page may have brought the answer with it.
  if (justArrived && words?.dataset.address && !("waiting" in words.dataset))
    takeAnswer(form, words);
  else ask(form);
}

/** Back to today: the present money and the place as it looks now. */
export function leavePast(form: HTMLFormElement): void {
  for (const side of SIDES) {
    if (form.querySelector(`[data-country-side="${side}"] [data-past-money]`))
      nameMoney(form, side, null);
    showPhoto(form, side);
  }
  put(form.querySelector("#amount-currency"), currencyOf(form));
  window.history.replaceState(window.history.state, "", form.getAttribute("action") ?? "/");
}
