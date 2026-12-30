/**
 * Repaints the money atlas while its slider moves, and names the country under a finger. The words
 * and the lists come from the server when the slider rests.
 */
import { stopAsking } from "./stop-asking";

export interface AtlasFigures {
  first: number;
  home: string;
  names: Record<string, string>;
  /** Hundredths for every year from the first one; 0 stands for "no record". */
  times: Record<string, number[]>;
}

const STEPS = [112, 140, 200];

/** The same seven tones as on the server: from -3 over 0 to 3. */
export function toneOf(hundredths: number | undefined): string {
  if (!hundredths) return "none";
  const size = hundredths >= 100 ? hundredths : 10000 / hundredths;
  const step = STEPS.filter((edge) => size >= edge).length;
  return String(hundredths >= 100 || step === 0 ? step : -step);
}

export function wordOf(figures: AtlasFigures, code: string, year: number, locale: string): string {
  const name = figures.names[code];
  if (!name || code === figures.home) return name ?? "";
  const hundredths = figures.times[code]?.[year - figures.first];
  if (!hundredths) return `${name}, ${year}: —`;
  const digits = hundredths >= 100 ? 1 : 2;
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: digits });
  return `${name}, ${year}: × ${number.format(hundredths / 100)}`;
}

function read(form: HTMLElement): AtlasFigures | null {
  try {
    return JSON.parse(form.querySelector("#atlas-figures")?.textContent ?? "") as AtlasFigures;
  } catch {
    return null;
  }
}

export function enhanceMoneyAtlas(): void {
  const form = document.querySelector<HTMLFormElement>("[data-atlas]");
  const slider = form?.querySelector<HTMLInputElement>('input[type="range"]');
  if (!form || !slider || form.dataset.atlasReady !== undefined) return;
  const figures = read(form);
  if (!figures) return;
  form.dataset.atlasReady = "";
  const places = [...form.querySelectorAll<SVGElement>("[data-place]")];
  const word = form.querySelector<HTMLElement>("[data-atlas-word]");
  const label = form.querySelector("[data-atlas-year]");
  let chosen = "";

  const name = (): void => {
    if (!word) return;
    word.textContent = chosen
      ? wordOf(figures, chosen, Number(slider.value), document.documentElement.lang)
      : "";
    word.hidden = !word.textContent;
    for (const place of places)
      place.classList.toggle("qa-atlas__place--chosen", place.dataset.place === chosen);
  };
  const paint = (): void => {
    const year = Number(slider.value);
    if (label) label.textContent = slider.value;
    slider.setAttribute("aria-valuetext", slider.value);
    for (const place of places) {
      const code = place.dataset.place ?? "";
      const tone =
        code === figures.home ? "home" : toneOf(figures.times[code]?.[year - figures.first]);
      place.setAttribute("fill", `url(#atlas-tone-${tone})`);
    }
    name();
  };

  slider.addEventListener("input", () => {
    // An answer on its way would speak of a year that has passed.
    stopAsking(form);
    paint();
  });
  const choose = (event: Event): void => {
    const code = (event.target as Element).closest<SVGElement>("[data-place]")?.dataset.place ?? "";
    if (code === chosen) return;
    chosen = code;
    name();
  };
  const plate = form.querySelector(".qa-atlas__plate");
  plate?.addEventListener("pointerover", choose);
  plate?.addEventListener("click", choose);
}
