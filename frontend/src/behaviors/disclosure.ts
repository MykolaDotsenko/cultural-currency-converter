/** Open the collapsed section around an element, so a link or an update never lands out of sight. */
function reveal(element: Element | null): void {
  for (
    let details = element?.closest("details");
    details;
    details = details.parentElement?.closest("details")
  ) {
    details.open = true;
  }
}

function revealFragment(hash: string): void {
  if (hash.length > 1) reveal(document.getElementById(decodeURIComponent(hash.slice(1))));
}

// Some browsers do this by themselves for a link into a closed <details>; older ones do nothing.
document.addEventListener("click", (event) => {
  const link = event.target instanceof Element ? event.target.closest("a[href^='#']") : null;
  if (link) revealFragment(link.getAttribute("href") ?? "");
});

// "Plan with this estimate" fills the budget tool, which may still be collapsed.
document.addEventListener("htmx:afterSwap", (event) => {
  if (event.target instanceof Element && event.target.matches(".qa-planning-tool > *")) {
    reveal(event.target);
  }
});
