import { dateLocale, pageLanguage, t, tn } from "../messages";
import {
  clearTripDrafts,
  type DraftStorage,
  readTripDrafts,
  saveTripDrafts,
  TRIP_HANDOFF_KEY,
  type TripDraft,
} from "./trip-draft-store";

function browserStorage(kind: "local" | "session"): DraftStorage | null {
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    return null;
  }
}

function place(destination: string): string {
  const [code = "", city] = destination.split(":");
  let country = code;
  try {
    country = new Intl.DisplayNames([pageLanguage()], { type: "region" }).of(code) ?? code;
  } catch {
    // The code itself is still correct.
  }
  if (!city) return country;
  const name = city.replace(/(^|-)([a-z])/g, (_, dash: string, letter: string) => {
    return (dash ? " " : "") + letter.toUpperCase();
  });
  return `${name}, ${country}`;
}

function details(draft: TripDraft): string {
  const parts = [
    tn(draft.travelers, "{count} traveller", "{count} travellers"),
    tn(draft.durationDays, "{count} day", "{count} days"),
  ];
  if (draft.startDate) {
    const start = new Date(`${draft.startDate}T00:00:00Z`);
    const format = { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" } as const;
    parts.push(t("from {date}", { date: start.toLocaleDateString(dateLocale(), format) }));
  }
  return parts.join(", ");
}

function planFrom(draft: TripDraft, plannerUrl: string): boolean {
  try {
    const { destination, sourceCurrency, amount } = draft;
    const storage = browserStorage("session");
    if (!storage) return false;
    storage.setItem(TRIP_HANDOFF_KEY, JSON.stringify({ destination, sourceCurrency, amount }));
  } catch {
    return false;
  }
  window.location.assign(`${plannerUrl}#local-trip-draft`);
  return true;
}

function removeDraft(id: string): boolean {
  const storage = browserStorage("local");
  const latest = readTripDrafts(storage);
  return (
    latest.status === "ok" &&
    saveTripDrafts(
      storage,
      latest.drafts.filter((draft) => draft.id !== id),
    )
  );
}

interface DraftCardOptions {
  template: HTMLTemplateElement;
  plannerUrl: string;
  say: (message: string) => void;
  onRemoved: (card: HTMLElement) => void;
}

/** One card for every draft, or a single removable card when the stored drafts are damaged. */
export function draftCards(options: DraftCardOptions): HTMLElement[] {
  const build = (
    id: string,
    fields: Record<string, string>,
    remove: () => boolean,
  ): HTMLElement | null => {
    const card = options.template.content.firstElementChild?.cloneNode(true);
    if (!(card instanceof HTMLElement)) return null;
    for (const name of ["title", "place", "sum", "details"]) {
      const field = card.querySelector<HTMLElement>(`[data-draft-${name}]`);
      if (field) field.textContent = fields[name] ?? "";
      if (field) field.hidden = !fields[name];
    }
    // Every card has the same buttons, so each is described by its own draft's name.
    const titleId = `trip-draft-${id}`;
    card.querySelector("[data-draft-title]")?.setAttribute("id", titleId);
    for (const button of card.querySelectorAll("button")) {
      button.setAttribute("aria-describedby", titleId);
    }
    card.querySelector("[data-trip-draft-remove]")?.addEventListener("click", () => {
      if (!window.confirm(t("Remove this draft from this browser?"))) return;
      if (remove()) options.onRemoved(card);
      else options.say(t("The draft could not be removed."));
    });
    return card;
  };

  const { status, drafts } = readTripDrafts(browserStorage("local"));
  if (status === "invalid") {
    const card = build("damaged", { title: t("Your old drafts could not be read") }, () =>
      clearTripDrafts(browserStorage("local")),
    );
    card?.querySelector("[data-trip-draft-continue]")?.remove();
    return card ? [card] : [];
  }
  return drafts.flatMap((draft) => {
    const fields = {
      title: draft.title,
      place: place(draft.destination),
      sum: `${draft.amount} ${draft.sourceCurrency}`,
      details: details(draft),
    };
    const card = build(draft.id, fields, () => removeDraft(draft.id));
    card?.querySelector("[data-trip-draft-continue]")?.addEventListener("click", () => {
      if (!planFrom(draft, options.plannerUrl)) {
        options.say(
          t("This browser does not allow passing the draft on. Open Plan and enter it there."),
        );
      }
    });
    return card ? [card] : [];
  });
}

/** Fills Plan from a draft once, inside this tab, so the inputs never appear in the address. */
export function prefillFromDraft(): void {
  if (window.location.hash !== "#local-trip-draft") return;
  const form = document.querySelector<HTMLFormElement>("[data-trip-draft-prefill]");
  if (!form || form.dataset.draftPrefillAttempted === "true") return;
  form.dataset.draftPrefillAttempted = "true";
  const status = document.querySelector<HTMLElement>("[data-trip-draft-prefill-status]");
  const storage = browserStorage("session");
  let value: unknown = null;
  try {
    if (storage) {
      const raw = storage.getItem(TRIP_HANDOFF_KEY);
      if (raw && raw.length < 1024) value = JSON.parse(raw);
      storage.removeItem(TRIP_HANDOFF_KEY);
    }
  } catch {
    value = null;
  }
  window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
  const amount = form.querySelector<HTMLInputElement>('input[name="amount"]');
  const currency = form.querySelector<HTMLSelectElement>('select[name="source_currency"]');
  const destination = form.querySelector<HTMLSelectElement>('select[name="destination"]');
  const data = value as Record<string, unknown> | null;
  if (
    !data ||
    typeof data !== "object" ||
    !amount ||
    !currency ||
    !destination ||
    typeof data.amount !== "string" ||
    !/^\d{1,12}(?:\.\d{1,4})?$/.test(data.amount) ||
    !/[1-9]/.test(data.amount) ||
    typeof data.sourceCurrency !== "string" ||
    typeof data.destination !== "string" ||
    !Array.from(currency.options).some((opt) => opt.value === data.sourceCurrency) ||
    !Array.from(destination.options).some((opt) => opt.value === data.destination)
  ) {
    if (status) {
      status.hidden = false;
      status.textContent = t(
        "This draft could not be filled in. Choose the currency and destination here; the draft is unchanged.",
      );
    }
    return;
  }
  amount.value = data.amount;
  currency.value = data.sourceCurrency;
  destination.value = data.destination;
  if (status) {
    status.hidden = false;
    status.textContent = t("Filled in from your draft. Check the details, then continue.");
  }
}
