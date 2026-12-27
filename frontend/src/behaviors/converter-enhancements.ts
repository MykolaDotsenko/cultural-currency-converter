import { listenToCultureButtons } from "./culture-panel";
import {
  bringBackSum,
  enhanceCurrentConverterBehavior,
  listenToConverter,
} from "./current-converter";
import { enhanceCurrentConverter } from "./picker";

let listening = false;

export function enhanceConverterSurface(): void {
  enhanceCurrentConverterBehavior();
  enhanceCurrentConverter();
  if (listening) return;

  // These change how a refused request is shown, so no other page may get them.
  listening = true;
  listenToConverter();
  listenToCultureButtons();
  bringBackSum();
}
