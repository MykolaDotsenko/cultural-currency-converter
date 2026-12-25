import "htmx.org";
import "./behaviors/ai-explanation";
import { tellServerTheTimeZone } from "./behaviors/device-time-zone";
import "./behaviors/disclosure";
import { listenForFailures } from "./behaviors/failures";
import { loadEnhancements } from "./enhancement-router";
import { followAddressInLanguageLinks } from "./language";
import "./pwa-registration";
import "./styles/app.css";

followAddressInLanguageLinks();
tellServerTheTimeZone();
listenForFailures();

loadEnhancements();
