/**
 * Moves the year of `/rates/` while a slider is dragged. Every text comes ready from the server:
 * the script looks one up and moves the mark to the point the server has drawn.
 */
import { stopAsking } from "./stop-asking";

type Side = "year" | "later";
interface Photo {
  src: string;
  srcset: string;
  landmark: string;
  first?: number;
  last?: number;
}
type Figures = Partial<Record<Side, Record<string, [string, string]>>> & {
  photos?: Record<string, Photo[]>;
};

function figuresOf(form: HTMLFormElement): Figures {
  const source = form.querySelector("#rates-figures");
  try {
    return JSON.parse(source?.textContent ?? "{}") as Figures;
  } catch {
    return {};
  }
}

function moveMarks(form: HTMLFormElement, side: Side, index: number): void {
  for (const chart of form.querySelectorAll<SVGSVGElement>("[data-rates-chart]")) {
    const point = chart.querySelector("polyline")?.points[index];
    const mark = chart.querySelector(`[data-rates-mark="${side}"]`);
    if (!point || !mark) continue;
    for (const line of mark.querySelectorAll("line")) {
      line.setAttribute("x1", String(point.x));
      line.setAttribute("x2", String(point.x));
    }
    for (const dot of mark.querySelectorAll("circle")) {
      dot.setAttribute("cx", String(point.x));
      dot.setAttribute("cy", String(point.y));
    }
  }
}

function put(place: Element | null | undefined, text: string): void {
  if (place) place.textContent = text;
}

/** Each plate shows a street of its year, or the place today when we have no street of that time. */
function showStreets(form: HTMLFormElement, side: Side, year: number, figures: Figures): void {
  for (const plate of form.querySelectorAll<HTMLElement>(`[data-rates-plate="${side}"]`)) {
    const photos = figures.photos?.[plate.dataset.ratesCountry ?? ""] ?? [];
    const image = plate.querySelector("img");
    const now = image?.getAttribute("src");
    const street = photos.find(({ first = 0, last = 0 }) => first <= year && year <= last);
    // A view of today stays: the two plates of one country show two different ones.
    const leaving = photos.some((one) => one.first !== undefined && one.src === now);
    const photo = street ?? (leaving ? photos.find((one) => one.first === undefined) : undefined);
    if (!photo || !image || photo.src === now) continue;
    image.srcset = photo.srcset;
    image.src = photo.src;
    put(plate.querySelector(".qa-landmark-cover__name"), photo.landmark);
  }
}

/** Runs through the years by itself, from the chosen one, until the last year or a touch. */
export function wirePlay(form: HTMLFormElement): void {
  const button = form.querySelector<HTMLButtonElement>("[data-rates-play]");
  const slider = [...form.querySelectorAll<HTMLInputElement>('input[type="range"]')].at(-1);
  if (!button || !slider) return;
  button.hidden = false;
  const play = button.textContent;
  let run: number | undefined;

  const stop = (): void => {
    if (run === undefined) return;
    window.clearInterval(run);
    run = undefined;
    button.textContent = play;
    delete button.dataset.playing;
    // Now the words and the address follow, as after any other move.
    if (slider.isConnected) slider.dispatchEvent(new Event("change", { bubbles: true }));
  };
  button.addEventListener("click", () => {
    if (run !== undefined) {
      stop();
      return;
    }
    if (slider.value === slider.max) slider.value = slider.min;
    button.textContent = button.dataset.ratesPlay ?? play;
    button.dataset.playing = "";
    run = window.setInterval(() => {
      if (!slider.isConnected || slider.value === slider.max) {
        stop();
        return;
      }
      slider.value = String(Number(slider.value) + 1);
      slider.dispatchEvent(new Event("input"));
    }, 130);
  });
  form.addEventListener("pointerdown", (event) => {
    if (event.target !== button) stop();
  });
  slider.addEventListener("keydown", stop);
}

function show(form: HTMLFormElement, slider: HTMLInputElement, figures: Figures): void {
  const side = slider.name as Side;
  const year = slider.value;
  for (const place of form.querySelectorAll(`[data-rates-year="${side}"]`)) put(place, year);
  slider.setAttribute("aria-valuetext", year);
  moveMarks(form, side, Number(year) - Number(slider.min));
  showStreets(form, side, Number(year), figures);

  const texts = figures[side];
  if (!texts) return;
  const [figure, also] = texts[year] ?? ["…", ""];
  // With one shared year the second plate holds the result; the first keeps the sum.
  const plate = [...form.querySelectorAll(`[data-rates-plate="${side}"]`)].at(-1);
  put(plate?.querySelector("[data-rates-figure]"), figure);
  put(plate?.querySelector("[data-rates-also]"), also);
  if (figure !== "…") slider.setAttribute("aria-valuetext", `${year}: ${figure}`);
}

export function enhanceRatesThroughTime(): void {
  const form = document.querySelector<HTMLFormElement>("[data-rates-form]");
  if (!form || form.dataset.ratesReady !== undefined) return;
  form.dataset.ratesReady = "";
  const figures = figuresOf(form);
  for (const slider of form.querySelectorAll<HTMLInputElement>('input[type="range"]'))
    slider.addEventListener("input", () => {
      // An answer on its way would replace the slider under the finger.
      stopAsking(form);
      show(form, slider, figures);
    });
  wirePlay(form);
}
