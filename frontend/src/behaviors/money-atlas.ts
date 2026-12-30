/**
 * Repaints the money atlas while its slider moves, and names the country under a finger. The words
 * and the lists come from the server when the slider rests.
 */
import { type AtlasFigures, toneOf, wordOf } from "./atlas-tones";
import { stopAsking } from "./stop-asking";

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
  const point = (code: string): void => {
    if (code === chosen) return;
    chosen = code;
    name();
  };
  const choose = (event: Event): void =>
    point((event.target as Element).closest<SVGElement>("[data-place]")?.dataset.place ?? "");
  const plate = form.querySelector(".qa-atlas__plate");
  plate?.addEventListener("pointerover", choose);
  plate?.addEventListener("click", choose);
  // A mouse that leaves takes the word along; after a finger the word stays to be read.
  plate?.addEventListener("pointerleave", (event) => {
    if ((event as PointerEvent).pointerType === "mouse") point("");
  });
}
