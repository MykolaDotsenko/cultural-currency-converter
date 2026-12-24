import "htmx.org";
import "./behaviors/ai-explanation";
import "./behaviors/disclosure";
import { loadEnhancements } from "./enhancement-router";
import { followAddressInLanguageLinks } from "./language";
import { loadMessages, pageLanguage } from "./messages";
import "./pwa-registration";
import "./styles/app.css";

followAddressInLanguageLinks();

if (pageLanguage() === "uk") {
  void loadMessages()
    .catch((error: unknown) => console.error("Messages failed to load.", error))
    .then(() => loadEnhancements());
} else {
  loadEnhancements();
}
