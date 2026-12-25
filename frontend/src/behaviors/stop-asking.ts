/** Gives up the answer that is still on its way to this part of the page. */
export function stopAsking(part: Element | null): void {
  // htmx listens on the body and reads the details, so the event needs both.
  part?.dispatchEvent(new CustomEvent("htmx:abort", { bubbles: true, detail: {} }));
}
