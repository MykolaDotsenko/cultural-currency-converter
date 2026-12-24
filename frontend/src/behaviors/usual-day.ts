import { t } from "../messages.ts";
/** Remembers one ordinary day in this browser: a few counts and the home city, never a price. */
export const USUAL_DAY_KEY = "cultural-currency:usual-day:v1";
const COUNTS = ["coffee", "lunch", "burger", "rides", "groceries", "taxi", "museum"] as const;
const CITY = /^[A-Z]{2}:[a-z0-9]+(?:-[a-z0-9]+)*$/;

export type StoredDay = { home: string } & Record<(typeof COUNTS)[number], number>;
type DayStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export function parseStoredDay(raw: string | null): StoredDay | null {
  if (!raw || raw.length > 400) return null;
  try {
    const value = JSON.parse(raw) as Record<string, unknown>;
    if (typeof value?.home !== "string" || !CITY.test(value.home)) return null;
    const day = { home: value.home } as StoredDay;
    for (const key of COUNTS) {
      // A day kept before a new kind of purchase existed has none of it.
      const count = value[key] ?? 0;
      if (!Number.isInteger(count) || (count as number) < 0 || (count as number) > 9) return null;
      day[key] = count as number;
    }
    return COUNTS.some((key) => day[key] > 0) ? day : null;
  } catch {
    return null;
  }
}

function browserStorage(): DayStorage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function read(storage: DayStorage | null): StoredDay | null {
  try {
    return parseStoredDay(storage?.getItem(USUAL_DAY_KEY) ?? null);
  } catch {
    return null;
  }
}

function field(form: HTMLFormElement, name: string): HTMLInputElement | HTMLSelectElement | null {
  const control = form.elements.namedItem(name);
  return control instanceof HTMLInputElement || control instanceof HTMLSelectElement
    ? control
    : null;
}

function formDay(form: HTMLFormElement): StoredDay | null {
  const value: Record<string, unknown> = { home: field(form, "home")?.value };
  for (const key of COUNTS) value[key] = Number(field(form, key)?.value || 0);
  return parseStoredDay(JSON.stringify(value));
}

/** Fill the form from memory. Returns whether anything changed. */
export function applyStoredDay(form: HTMLFormElement, day: StoredDay): boolean {
  let changed = false;
  const set = (name: string, next: string): void => {
    const control = field(form, name);
    if (!control || control.value === next) return;
    const previous = control.value;
    control.value = next;
    // A city that has left the list cannot be chosen; keep what the page offered.
    if (control.value !== next) control.value = previous;
    else changed = true;
  };
  if (field(form, "there")?.value !== day.home) set("home", day.home);
  for (const key of COUNTS) set(key, String(day[key]));
  return changed;
}

/** Carry the remembered day into links that would otherwise open the starting day. */
export function linkWithDay(href: string, day: StoredDay): string {
  const url = new URL(href, window.location.origin);
  for (const key of COUNTS) url.searchParams.set(key, String(day[key]));
  const there = url.searchParams.get("there") ?? "";
  if (!url.searchParams.has("home") && there !== day.home && there !== day.home.slice(0, 2)) {
    url.searchParams.set("home", day.home);
  }
  return `${url.pathname}${url.search}`;
}

// Kept outside the page: a page restored by Back has new elements that need their handlers again.
const ready = new WeakSet<HTMLElement>();
// A day that came with somebody's link is theirs. Only a day changed on this page is remembered.
let changedHere = false;

export function enhanceUsualDay(): void {
  const storage = browserStorage();

  for (const link of document.querySelectorAll<HTMLAnchorElement>("[data-usual-day-link]")) {
    if (ready.has(link)) continue;
    ready.add(link);
    const day = read(storage);
    if (day) link.href = linkWithDay(link.href, day);
  }

  const form = document.querySelector<HTMLFormElement>("form[data-usual-day]");
  if (!form || ready.has(form)) return;
  ready.add(form);
  for (const type of ["change", "submit"]) {
    form.addEventListener(type, (event) => {
      if (event.isTrusted) changedHere = true;
    });
  }

  const stored = read(storage);
  if (form.dataset.usualDayUntouched === "true") {
    // The page opened with its starting day; someone who has counted before gets their own.
    if (stored && applyStoredDay(form, stored)) form.requestSubmit();
  } else if (changedHere) {
    const day = formDay(form);
    try {
      if (day) storage?.setItem(USUAL_DAY_KEY, JSON.stringify(day));
    } catch {
      // Private browsing may refuse storage; the address of the page still keeps the day.
    }
  }

  const memory = document.querySelector<HTMLElement>("[data-usual-day-memory]");
  if (!memory || !read(storage)) return;
  memory.hidden = false;
  memory.querySelector("[data-usual-day-forget]")?.addEventListener("click", () => {
    try {
      storage?.removeItem(USUAL_DAY_KEY);
      memory.textContent = t("Forgotten. This page still shows the day you opened.");
    } catch {
      memory.textContent = t("This browser did not let us forget the day.");
    }
  });
}

// A form with a mistake comes back as the same page with the mistake named, and has to be shown.
const FORM_PAGES = new Set(["usual-day-view", "enough-view", "price-check-view", "where-view"]);
if (typeof document !== "undefined") {
  document.addEventListener("htmx:beforeSwap", (event) => {
    const detail = (
      event as CustomEvent<{
        xhr: XMLHttpRequest;
        shouldSwap: boolean;
        isError: boolean;
        target?: Element;
      }>
    ).detail;
    if (detail.xhr.status !== 422 || !FORM_PAGES.has(detail.target?.id ?? "")) return;
    detail.shouldSwap = true;
    detail.isError = false;
  });
}
