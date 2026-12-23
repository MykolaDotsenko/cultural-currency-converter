/** Light, dark, or whatever the device uses. The server reads the same cookie on the next page. */
const YEAR_IN_SECONDS = 31_536_000;
const PAGE_COLOURS = { light: "#f5f2eb", dark: "#111513" } as const;

type Theme = keyof typeof PAGE_COLOURS;

/** Charts are painted once, so they listen for this to change their colours. */
const THEME_CHANGE = "qa:themechange";

function isTheme(value: string | undefined): value is Theme {
  return value === "light" || value === "dark";
}

function rememberedTheme(): string {
  return /(?:^|;\s*)theme=(light|dark)(?:;|$)/.exec(document.cookie)?.[1] ?? "";
}

function show(theme: string): void {
  const root = document.documentElement;
  if (isTheme(theme)) root.dataset.theme = theme;
  else delete root.dataset.theme;

  for (const button of document.querySelectorAll<HTMLButtonElement>("[data-appearance] button")) {
    const own = isTheme(button.value) ? button.value : "";
    button.setAttribute("aria-pressed", String(own === root.dataset.theme || (!own && !theme)));
  }
  for (const meta of document.querySelectorAll<HTMLMetaElement>("meta[name='theme-color']")) {
    const device: Theme = meta.media.includes("dark") ? "dark" : "light";
    meta.content = PAGE_COLOURS[isTheme(theme) ? theme : device];
  }
  document.dispatchEvent(new Event(THEME_CHANGE));
}

function choose(event: SubmitEvent): void {
  const form = event.target instanceof Element ? event.target.closest("[data-appearance]") : null;
  const button = event.submitter;
  if (!form || !(button instanceof HTMLButtonElement)) return;
  event.preventDefault();

  const theme = isTheme(button.value) ? button.value : "";
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  // biome-ignore lint/suspicious/noDocumentCookie: Cookie Store is missing in some supported browsers.
  document.cookie = `theme=${theme}; Path=/; SameSite=Lax; Max-Age=${theme ? YEAR_IN_SECONDS : 0}${secure}`;

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (calm || !document.startViewTransition) show(theme);
  else document.startViewTransition(() => show(theme));
}

let listening = false;

export function enhanceAppearance(): void {
  if (listening) return;
  listening = true;
  document.addEventListener("submit", choose);
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => document.dispatchEvent(new Event(THEME_CHANGE)));
  // A page restored by the Back button still wears the theme it was left with.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) show(rememberedTheme());
  });
}
