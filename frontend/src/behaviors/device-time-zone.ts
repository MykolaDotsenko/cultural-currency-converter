/** A new reminder starts in the time zone of this device; the field stays editable. */
export function fillDeviceTimeZone(root: Document | Element): void {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (!zone) return;
  for (const input of root.querySelectorAll<HTMLInputElement>("input[data-device-time-zone]")) {
    input.value = zone;
    input.removeAttribute("data-device-time-zone");
  }
}
