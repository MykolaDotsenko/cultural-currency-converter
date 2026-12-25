/**
 * Moves the year of `/rates/` while a slider is dragged. Every text comes ready from the server:
 * the script looks one up and moves the mark to the point the server has drawn.
 */
type Side = "year" | "later";
type Figures = Partial<Record<Side, Record<string, [string, string]>>>;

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

function show(form: HTMLFormElement, slider: HTMLInputElement, figures: Figures): void {
  const side = slider.name as Side;
  const year = slider.value;
  for (const place of form.querySelectorAll(`[data-rates-year="${side}"]`)) put(place, year);
  slider.setAttribute("aria-valuetext", year);
  moveMarks(form, side, Number(year) - Number(slider.min));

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
      form.dispatchEvent(new CustomEvent("htmx:abort"));
      show(form, slider, figures);
    });
}
