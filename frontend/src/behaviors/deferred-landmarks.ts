/**
 * Request a landmark photo only when its card is on screen.
 *
 * Browsers disagree about how early `loading="lazy"` starts, so a long catalogue cost Firefox twice
 * the requests of Chromium. The real image stays in `<noscript>` for visitors without scripts.
 */
const DEFERRED = "[data-landmark-deferred]";

// A thin edge at the bottom of the first screen is not a photo anyone sees yet.
const ON_SCREEN = "0px 0px -5% 0px";

let observer: IntersectionObserver | null = null;

function reveal(cover: Element): void {
  const fallback = cover.querySelector("noscript");
  if (!fallback) return;
  // The browser keeps the content of `<noscript>` as text; HTMX parses it into real elements.
  const image =
    fallback.querySelector("img") ??
    new DOMParser().parseFromString(fallback.textContent ?? "", "text/html").querySelector("img");
  if (image) fallback.replaceWith(document.adoptNode(image));
}

export function enhanceDeferredLandmarks(root: Document | Element): void {
  for (const cover of root.querySelectorAll(DEFERRED)) {
    cover.removeAttribute("data-landmark-deferred");
    if (!("IntersectionObserver" in window)) {
      reveal(cover);
      continue;
    }
    observer ??= new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          observer?.unobserve(entry.target);
          reveal(entry.target);
        }
      },
      { rootMargin: ON_SCREEN },
    );
    observer.observe(cover);
  }
}
