import { enhanceAppearance } from "./behaviors/appearance";
import { enhanceDeferredLandmarks } from "./behaviors/deferred-landmarks";
import { fillDeviceTimeZone } from "./behaviors/device-time-zone";
import { enhancePasswordReveal } from "./behaviors/password-reveal";
import { enhancePlacePicks } from "./behaviors/place-picks";
import { enhanceShareCards } from "./behaviors/share-card";
import { enhanceUsualDay } from "./behaviors/usual-day";
import { enhanceVoicePhrases } from "./behaviors/voice-phrase";

type EnhancementRoot = Document | Element;

let converterEnhancementsModule: Promise<
  typeof import("./behaviors/converter-enhancements")
> | null = null;
let localSavedStateModule: Promise<typeof import("./behaviors/local-saved-state")> | null = null;
let offlineTripModule: Promise<typeof import("./behaviors/offline-trip")> | null = null;
let deviceTripsModule: Promise<typeof import("./behaviors/device-trips")> | null = null;
let rateChartModule: Promise<typeof import("./behaviors/rate-chart")> | null = null;
let barcodeScannerModule: Promise<typeof import("./behaviors/shopping-barcode-scanner")> | null =
  null;
let pricePhotoModule: Promise<typeof import("./behaviors/price-photo")> | null = null;
let keepsakeModule: Promise<typeof import("./behaviors/keepsake")> | null = null;

function contains(root: EnhancementRoot, selector: string): boolean {
  if (root instanceof Element && root.matches(selector)) return true;
  return root.querySelector(selector) !== null;
}

function reportEnhancementFailure(label: string, error: unknown): void {
  console.error(`${label} enhancement failed to load.`, error);
}

function loadCurrentConverter(root: EnhancementRoot): void {
  if (!contains(root, "[data-picker-dialog], [data-current-conversion-form]")) return;

  converterEnhancementsModule ??= import("./behaviors/converter-enhancements");
  void converterEnhancementsModule
    .then((module) => module.enhanceConverterSurface())
    .catch((error: unknown) => reportEnhancementFailure("Converter", error));
}

function loadLocalSavedState(root: EnhancementRoot): void {
  const needsLocalState =
    document.body?.dataset.accountAuthenticated === "true" ||
    contains(
      root,
      "[data-local-conversion-snapshot], [data-local-saved-place], [data-local-saved-state-page]",
    );
  if (!needsLocalState) return;

  localSavedStateModule ??= import("./behaviors/local-saved-state");
  void localSavedStateModule
    .then((module) => module.enhanceLocalSavedState())
    .catch((error: unknown) => reportEnhancementFailure("Saved state", error));
}

function loadDeviceTrips(root: EnhancementRoot): void {
  if (!contains(root, "[data-device-trip-form], [data-device-trips], [data-trip-draft-prefill]"))
    return;
  deviceTripsModule ??= import("./behaviors/device-trips");
  void deviceTripsModule
    .then((module) => module.enhanceDeviceTrips())
    .catch((error: unknown) => reportEnhancementFailure("Device trips", error));
}

function loadOfflineTrip(root: EnhancementRoot): void {
  if (!contains(root, "[data-offline-trip-control]")) return;

  offlineTripModule ??= import("./behaviors/offline-trip");
  void offlineTripModule
    .then((module) => module.enhanceOfflineTripControls())
    .catch((error: unknown) => reportEnhancementFailure("Offline trip", error));
}

function loadShoppingBarcodeScanner(root: EnhancementRoot): void {
  if (!contains(root, "[data-shopping-barcode-scanner]")) return;

  barcodeScannerModule ??= import("./behaviors/shopping-barcode-scanner");
  void barcodeScannerModule
    .then((module) => module.enhanceShoppingBarcodeScanner())
    .catch((error: unknown) => reportEnhancementFailure("Shopping barcode scanner", error));
}

function loadPricePhotos(root: EnhancementRoot): void {
  if (!contains(root, "form[data-price-photo]")) return;

  pricePhotoModule ??= import("./behaviors/price-photo");
  void pricePhotoModule
    .then((module) => module.enhancePricePhotos())
    .catch((error: unknown) => reportEnhancementFailure("Price photo", error));
}

function loadKeepsake(root: EnhancementRoot): void {
  if (!contains(root, "[data-family-words], [data-print-page], [data-share-picture]")) return;

  keepsakeModule ??= import("./behaviors/keepsake");
  void keepsakeModule
    .then((module) => module.enhanceKeepsake())
    .catch((error: unknown) => reportEnhancementFailure("Keepsake", error));
}

function loadRateCharts(root: EnhancementRoot): void {
  if (!contains(root, "[data-rate-chart]")) return;

  rateChartModule ??= import("./behaviors/rate-chart");
  void rateChartModule
    .then((module) => module.enhanceRateCharts(document))
    .catch((error: unknown) => reportEnhancementFailure("Rate chart", error));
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
  loadCurrentConverter(root);
  loadLocalSavedState(root);
  loadDeviceTrips(root);
  loadOfflineTrip(root);
  loadPricePhotos(root);
  loadKeepsake(root);
  loadRateCharts(root);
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
  if (!rateChartModule) return;

  const detail = (event as CustomEvent<{ elt?: Element }>).detail;
  const target = detail?.elt ?? (event.target instanceof Element ? event.target : null);
  if (!target) return;

  void rateChartModule.then((module) => module.destroyRateCharts(target));
});
