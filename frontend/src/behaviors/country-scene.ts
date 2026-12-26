export interface SceneImage {
  srcset: string;
  landmark: string;
  /** Who took the photograph, and its licence. */
  author_line: string;
  /** Sent when the landmark has other words in front of it. */
  credit?: string;
  source_url: string;
}

interface CountryScene {
  theme: string;
  /** The words for a place without a photograph. */
  atmosphere?: string;
  cue?: string;
  scene: SceneImage | null;
}

let scenes: Record<string, CountryScene> | null = null;

function countryScene(code: string): CountryScene | undefined {
  if (!scenes) {
    const payload = document.getElementById("country-scene-data")?.textContent;
    scenes = payload ? (JSON.parse(payload) as Record<string, CountryScene>) : {};
  }
  return scenes[code];
}

function sentenceCase(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function placePhoto(
  frame: HTMLElement,
  credit: HTMLAnchorElement | null,
  photo: SceneImage | null,
): void {
  const image = frame.querySelector<HTMLImageElement>("[data-scene-image]");
  const landmark = frame.querySelector<HTMLElement>("[data-scene-landmark]");
  if (!image || !landmark || !credit) return;

  if (!photo) {
    frame.hidden = true;
    credit.hidden = true;
    image.removeAttribute("srcset");
    image.removeAttribute("src");
    return;
  }

  // Fade the new place in only once it has loaded; the caption must never name another photo.
  frame.dataset.sceneState = "loading";
  const reveal = (): void => {
    delete frame.dataset.sceneState;
  };
  image.addEventListener("load", reveal, { once: true });
  image.addEventListener("error", reveal, { once: true });
  image.srcset = photo.srcset;
  image.src = photo.srcset.split(" ").at(-2) ?? "";
  landmark.textContent = photo.landmark;
  credit.textContent = photo.credit ?? `${photo.landmark}: ${photo.author_line}`;
  credit.href = photo.source_url;
  credit.hidden = false;
  frame.hidden = false;
}

/** Another photograph for one half; without one, the place as it looks today. */
export function showPhoto(form: HTMLFormElement, side: string, photo?: SceneImage): void {
  const half = form.querySelector<HTMLElement>(`[data-country-side="${side}"]`);
  const frame = half?.querySelector<HTMLElement>("[data-country-scene]");
  const next = photo ?? countryScene(half?.dataset.sceneCountry ?? "")?.scene;
  if (!frame || !next) return;
  const image = frame.querySelector("[data-scene-image]");
  const caption = frame.querySelector("[data-scene-landmark]");
  // The same file again would only blink.
  if (image?.getAttribute("srcset") === next.srcset) {
    if (caption) caption.textContent = next.landmark;
    return;
  }
  placePhoto(frame, form.querySelector<HTMLAnchorElement>(`[data-scene-credit="${side}"]`), next);
}

/** Restyle one half of the converter as soon as its country or currency changes. */
export function syncCountryScene(form: HTMLFormElement, side: string): void {
  const half = form.querySelector<HTMLElement>(`[data-country-side="${side}"]`);
  const country = form.querySelector<HTMLSelectElement>(`[name="${side}_country"]`);
  const currency = form.querySelector<HTMLSelectElement>(`[name="${side}_currency"]`);
  if (!half || !currency) return;

  if (side === "source") {
    const label = form.querySelector<HTMLElement>("#amount-currency");
    if (label) label.textContent = currency.value || "—";
  }

  // Money alone has no place to show.
  if (!country || half.dataset.sceneCountry === country.value) return;
  half.dataset.sceneCountry = country.value;

  const next = countryScene(country.value);
  if (next) half.dataset.countryTheme = next.theme;
  else delete half.dataset.countryTheme;

  const frame = half.querySelector<HTMLElement>("[data-country-scene]");
  const credit = form.querySelector<HTMLAnchorElement>(`[data-scene-credit="${side}"]`);
  if (frame) placePhoto(frame, credit, next?.scene ?? null);

  const atmosphere = half.querySelector<HTMLElement>("[data-country-atmosphere]");
  if (atmosphere) {
    atmosphere.hidden = !next || next.scene !== null;
    const [title, cue] = atmosphere.querySelectorAll<HTMLElement>("p, span:last-child");
    if (next?.atmosphere && title) title.textContent = sentenceCase(next.atmosphere);
    if (next?.cue && cue) cue.textContent = sentenceCase(next.cue);
  }
}
