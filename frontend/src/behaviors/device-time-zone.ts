import { rememberInBrowser } from "./browser-cookie";

const deviceZone = (): string => Intl.DateTimeFormat().resolvedOptions().timeZone ?? "";

/** A new reminder starts in the time zone of this device; the field stays editable. */
export function fillDeviceTimeZone(root: Document | Element): void {
  const zone = deviceZone();
  if (!zone) return;
  for (const input of root.querySelectorAll<HTMLInputElement>("input[data-device-time-zone]")) {
    input.value = zone;
    input.removeAttribute("data-device-time-zone");
  }
}

/** The server counts days by this zone, so "today" is the day of the person and not of London. */
export function tellServerTheTimeZone(): void {
  const zone = deviceZone();
  if (!zone || document.cookie.split("; ").includes(`time-zone=${zone}`)) return;
  rememberInBrowser("time-zone", zone);

  // The first page was made before the server knew. Its calendar may end a day too early or late.
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  for (const input of document.querySelectorAll<HTMLInputElement>("input[data-latest-day]"))
    input.max = local.toISOString().slice(0, 10);
}
