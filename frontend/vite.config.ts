import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

const repositoryRoot = fileURLToPath(new URL("../", import.meta.url));
const buildDirectory = fileURLToPath(new URL("../static/build/", import.meta.url));
const cacheDirectory = fileURLToPath(new URL("./node_modules/.vite/", import.meta.url));
const applicationEntry = fileURLToPath(new URL("./src/app.ts", import.meta.url));
const timeMachineStyles = fileURLToPath(
  new URL("./src/styles/pages/time-machine.css", import.meta.url),
);
const tripStyles = fileURLToPath(new URL("./src/styles/pages/trip.css", import.meta.url));
const guideStyles = fileURLToPath(new URL("./src/styles/pages/guide.css", import.meta.url));
const compareStyles = fileURLToPath(new URL("./src/styles/pages/compare.css", import.meta.url));
const planStyles = fileURLToPath(new URL("./src/styles/pages/plan.css", import.meta.url));
const sameAmountStyles = fileURLToPath(
  new URL("./src/styles/pages/same-amount.css", import.meta.url),
);
const sharePlacesStyles = fileURLToPath(
  new URL("./src/styles/pages/share-places.css", import.meta.url),
);
const shoppingStyles = fileURLToPath(new URL("./src/styles/pages/shopping.css", import.meta.url));
const designPreviewStyles = fileURLToPath(
  new URL("./src/styles/pages/design-preview.css", import.meta.url),
);
const privacyStyles = fileURLToPath(new URL("./src/styles/pages/privacy.css", import.meta.url));
const measurementStyles = fileURLToPath(
  new URL("./src/styles/pages/measurement.css", import.meta.url),
);
const enoughStyles = fileURLToPath(new URL("./src/styles/pages/enough.css", import.meta.url));
const usualDayStyles = fileURLToPath(new URL("./src/styles/pages/usual-day.css", import.meta.url));
const walletStyles = fileURLToPath(new URL("./src/styles/pages/wallet.css", import.meta.url));
const billStyles = fileURLToPath(new URL("./src/styles/pages/bill.css", import.meta.url));
const fiveDaysStyles = fileURLToPath(new URL("./src/styles/pages/five-days.css", import.meta.url));
const lifeSheetStyles = fileURLToPath(
  new URL("./src/styles/pages/life-sheet.css", import.meta.url),
);
const moneyAtlasStyles = fileURLToPath(
  new URL("./src/styles/pages/money-atlas.css", import.meta.url),
);
const moneyFeelStyles = fileURLToPath(
  new URL("./src/styles/pages/money-feel.css", import.meta.url),
);
const timeStoryStyles = fileURLToPath(
  new URL("./src/styles/pages/time-stories.css", import.meta.url),
);
const currencyPairStyles = fileURLToPath(
  new URL("./src/styles/pages/currency-pair.css", import.meta.url),
);
const currencyStoryStyles = fileURLToPath(
  new URL("./src/styles/pages/currency-story.css", import.meta.url),
);
const howItWorksStyles = fileURLToPath(
  new URL("./src/styles/pages/how-it-works.css", import.meta.url),
);
const tripCoverStyles = fileURLToPath(
  new URL("./src/styles/pages/trip-cover.css", import.meta.url),
);
const priceCheckStyles = fileURLToPath(
  new URL("./src/styles/pages/price-check.css", import.meta.url),
);
const accountEntryStyles = fileURLToPath(
  new URL("./src/styles/pages/account-entry.css", import.meta.url),
);
const notificationStyles = fileURLToPath(
  new URL("./src/styles/pages/notifications.css", import.meta.url),
);
const cultureStyles = fileURLToPath(new URL("./src/styles/pages/culture.css", import.meta.url));
const historicalRateStyles = fileURLToPath(
  new URL("./src/styles/pages/historical-rate.css", import.meta.url),
);
const picturesStyles = fileURLToPath(new URL("./src/styles/pages/pictures.css", import.meta.url));
const askStyles = fileURLToPath(new URL("./src/styles/pages/ask.css", import.meta.url));
const exploreStyles = fileURLToPath(new URL("./src/styles/pages/explore.css", import.meta.url));
const whereStyles = fileURLToPath(new URL("./src/styles/pages/where.css", import.meta.url));
const tripCheckStyles = fileURLToPath(
  new URL("./src/styles/pages/trip-check.css", import.meta.url),
);
const ratesStyles = fileURLToPath(new URL("./src/styles/pages/rates.css", import.meta.url));
const pricesStyles = fileURLToPath(new URL("./src/styles/pages/prices.css", import.meta.url));
const developmentOrigin = "http://127.0.0.1:5173";
const productionAssetBase = "/static/build/";

export default defineConfig(({ command }) => ({
  root: repositoryRoot,
  base: command === "build" ? productionAssetBase : "/",
  cacheDir: cacheDirectory,
  plugins: [tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    origin: developmentOrigin,
  },
  build: {
    manifest: true,
    outDir: buildDirectory,
    emptyOutDir: true,
    rolldownOptions: {
      input: {
        app: applicationEntry,
        "page-compare": compareStyles,
        "page-culture": cultureStyles,
        "page-pictures": picturesStyles,
        "page-currency-pair": currencyPairStyles,
        "page-currency-story": currencyStoryStyles,
        "page-design-preview": designPreviewStyles,
        "page-enough": enoughStyles,
        "page-guide": guideStyles,
        "page-historical-rate": historicalRateStyles,
        "page-how-it-works": howItWorksStyles,
        "page-measurement": measurementStyles,
        "page-privacy": privacyStyles,
        "page-bill": billStyles,
        "page-five-days": fiveDaysStyles,
        "page-life-sheet": lifeSheetStyles,
        "page-money-atlas": moneyAtlasStyles,
        "page-wallet": walletStyles,
        "page-money-feel": moneyFeelStyles,
        "page-plan": planStyles,
        "page-price-check": priceCheckStyles,
        "page-prices": pricesStyles,
        "page-account-entry": accountEntryStyles,
        "page-ask": askStyles,
        "page-notifications": notificationStyles,
        "page-where": whereStyles,
        "page-explore": exploreStyles,
        "page-rates": ratesStyles,
        "page-same-amount": sameAmountStyles,
        "page-share-places": sharePlacesStyles,
        "page-shopping": shoppingStyles,
        "page-time-machine": timeMachineStyles,
        "page-time-stories": timeStoryStyles,
        "page-trip": tripStyles,
        "page-trip-check": tripCheckStyles,
        "page-trip-cover": tripCoverStyles,
        "page-usual-day": usualDayStyles,
      },
    },
  },
}));
