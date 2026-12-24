import "htmx.org";
import "./behaviors/ai-explanation";
import "./behaviors/disclosure";
import { loadEnhancements } from "./enhancement-router";
import { followAddressInLanguageLinks } from "./language";
import "./pwa-registration";
import "./styles/app.css";

followAddressInLanguageLinks();

loadEnhancements();
