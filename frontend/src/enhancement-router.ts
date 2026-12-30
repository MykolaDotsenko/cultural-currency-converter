import { enhanceAppearance } from "./behaviors/appearance";
import { enhanceConverterSurface } from "./behaviors/converter-enhancements";
import { enhanceDeferredLandmarks } from "./behaviors/deferred-landmarks";
import { fillDeviceTimeZone } from "./behaviors/device-time-zone";
import { tellMissingPart } from "./behaviors/failures";
import { enhancePasswordReveal } from "./behaviors/password-reveal";
import { enhancePlacePicks } from "./behaviors/place-picks";
import { enhanceRatesThroughTime } from "./behaviors/rates-through-time";
import { enhanceShareCards } from "./behaviors/share-card";
import { enhanceUsualDay } from "./behaviors/usual-day";
import { enhanceVoicePhrases } from "./behaviors/voice-phrase";

type EnhancementRoot = Document | Element;

/** Files that come only with the part of a page that needs them. */
const parts = {
  "Saved state": () => import("./behaviors/local-saved-state"),
  "Device trips": () => import("./behaviors/device-trips"),
  "Pocket copies": () => import("./behaviors/pocket-copies"),
  "Offline trip": () => import("./behaviors/offline-trip"),
  "Shopping barcode scanner": () => import("./behaviors/shopping-barcode-scanner"),
  "Price photo": () => import("./behaviors/price-photo"),
  Keepsake: () => import("./behaviors/keepsake"),
  "Money atlas": () => import("./behaviors/money-atlas"),
  Riddle: () => import("./behaviors/daily-riddle"),
  "Rate chart": () => import("./behaviors/rate-chart"),
} as const;

type Part = keyof typeof parts;
type PartModule<Name extends Part> = Awaited<ReturnType<(typeof parts)[Name]>>;

const arrived = new Map<Part, Promise<unknown>>();

function withPart<Name extends Part>(name: Name, use: (part: PartModule<Name>) => void): void {
  const part = (arrived.get(name) ?? parts[name]()) as Promise<PartModule<Name>>;
  arrived.set(name, part);
  const failed = (error: unknown): void =>
    console.error(`${name} enhancement failed to load.`, error);
  void part
    .then(use, (error: unknown) => {
      // Asked for again with the next part of the page: the connection may be back by then.
      arrived.delete(name);
      // Nobody asked for the copies, and Safari also gives up their file when a page is being left.
      if (name === "Pocket copies") return console.warn(`${name} did not load.`, error);
      failed(error);
      tellMissingPart();
    })
    .catch(failed);
}

function contains(root: EnhancementRoot, selector: string): boolean {
  if (root instanceof Element && root.matches(selector)) return true;
  return root.querySelector(selector) !== null;
}

function enhanceCurrentConverter(root: EnhancementRoot): void {
  // Part of the main file: the first screen needs it at once, and a request costs more than its bytes.
  if (contains(root, "[data-picker-dialog], [data-current-conversion-form]"))
    enhanceConverterSurface();
}

function loadLocalSavedState(root: EnhancementRoot): void {
  const needsLocalState =
    document.body?.dataset.accountAuthenticated === "true" ||
    contains(
      root,
      "[data-local-conversion-snapshot], [data-local-saved-place], [data-local-saved-state-page]",
    );
  if (!needsLocalState) return;

  withPart("Saved state", (part) => part.enhanceLocalSavedState());
}

function loadDeviceTrips(root: EnhancementRoot): void {
  const load = (): void => withPart("Device trips", (part) => part.enhanceDeviceTrips());
  if (contains(root, "[data-device-trips], [data-trip-draft-prefill]")) load();
  // A form that is folded away brings its file only when somebody opens it.
  for (const form of document.querySelectorAll("[data-device-trip-form]")) {
    const fold = form.closest<HTMLDetailsElement>("details:not([open])");
    if (fold) fold.addEventListener("toggle", load, { once: true });
    else load();
  }
}

function loadOfflineTrip(root: EnhancementRoot): void {
  if (!contains(root, "[data-offline-trip-control]")) return;

  withPart("Offline trip", (part) => part.enhanceOfflineTripControls());
}

function loadPocketCopies(root: EnhancementRoot): void {
  if (!contains(root, "[data-pocket-copy]:not([data-pocket-asked])")) return;
  for (const marker of document.querySelectorAll<HTMLElement>("[data-pocket-copy]"))
    marker.dataset.pocketAsked = "";

  // After the page has settled and the worker that opens the copies has been registered.
  window.setTimeout(() => {
    if (navigator.onLine) withPart("Pocket copies", (part) => part.keepPocketCopies());
  }, 3500);
}

function loadShoppingBarcodeScanner(root: EnhancementRoot): void {
  if (!contains(root, "[data-shopping-barcode-scanner]")) return;

  withPart("Shopping barcode scanner", (part) => part.enhanceShoppingBarcodeScanner());
}

function loadPricePhotos(root: EnhancementRoot): void {
  if (!contains(root, "form[data-price-photo]")) return;

  withPart("Price photo", (part) => part.enhancePricePhotos());
}

function loadKeepsake(root: EnhancementRoot): void {
  if (!contains(root, "[data-family-words], [data-print-page], [data-share-picture]")) return;

  withPart("Keepsake", (part) => part.enhanceKeepsake());
}

function loadRateCharts(root: EnhancementRoot): void {
  if (!contains(root, "[data-rate-chart]")) return;

  withPart("Rate chart", (part) => part.enhanceRateCharts(document));
}

function loadMoneyAtlas(root: EnhancementRoot): void {
  if (!contains(root, "[data-atlas]")) return;

  withPart("Money atlas", (part) => part.enhanceMoneyAtlas());
}

function loadRiddle(root: EnhancementRoot): void {
  if (!contains(root, "[data-riddle-today]")) return;

  withPart("Riddle", (part) => part.enhanceDailyRiddle());
}

export function loadEnhancements(root: EnhancementRoot = document): void {
  enhanceDeferredLandmarks(root);
  enhanceVoicePhrases(root);
  fillDeviceTimeZone(root);
  // Small and needed on many pages: a separate request each would cost more than their bytes.
  enhanceShareCards();
  enhanceUsualDay();
  enhanceAppearance();
  enhancePlacePicks();
  enhancePasswordReveal();
  enhanceRatesThroughTime();
  enhanceCurrentConverter(root);
  loadLocalSavedState(root);
  loadDeviceTrips(root);
  loadOfflineTrip(root);
  loadPocketCopies(root);
  loadPricePhotos(root);
  loadKeepsake(root);
  loadRateCharts(root);
  loadMoneyAtlas(root);
  loadRiddle(root);
  loadShoppingBarcodeScanner(root);
}

document.addEventListener("htmx:afterSwap", () => {
  // HTMX event targets may refer to the triggering/swapped element rather than
  // every newly rendered progressive fragment. A document-level marker scan is
  // cheap and keeps demand-loaded enhancement discovery deterministic.
  loadEnhancements(document);
});

document.addEventListener("htmx:historyRestore", () => loadEnhancements(document));

document.addEventListener("htmx:beforeCleanupElement", (event) => {
  if (!arrived.has("Rate chart")) return;

  const detail = (event as CustomEvent<{ elt?: Element }>).detail;
  const target = detail?.elt ?? (event.target instanceof Element ? event.target : null);
  if (!target) return;

  withPart("Rate chart", (part) => part.destroyRateCharts(target));
});
