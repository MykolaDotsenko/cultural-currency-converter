import { barePath } from "../language";
import { t } from "../messages";

// Each shareable page with the parameter it cannot work without.
const SHAREABLE_PATHS = new Map([
  ["/share/conversion/", "snapshot"],
  ["/share/places/", "snapshot"],
  ["/share/travel/", "snapshot"],
  ["/riddle/", "day"],
  ["/time-machine/", "ask"],
  ["/time-machine/trip/", "year"],
  ["/time-machine/family/kept/", "t"],
  ["/time-machine/life/", "born"],
  ["/my-day/", "there"],
  ["/money-feel/", "there"],
  ["/enough/", "there"],
  ["/price-check/", "there"],
  ["/rates/", "from"],
  ["/wallet/", "there"],
  ["/atlas/", "year"],
  ["/where/further/", "home"],
  ["/where/more/", "home"],
  ["/where/working-time/", "home"],
]);

function sameOriginShareUrl(raw: string): string | null {
  try {
    const url = new URL(raw, window.location.origin);
    const required = SHAREABLE_PATHS.get(barePath(url.pathname));
    if (url.origin !== window.location.origin || !required) return null;
    return url.searchParams.get(required) ? url.toString() : null;
  } catch {
    return null;
  }
}

function setStatus(root: HTMLElement, message: string, tone: string): void {
  const status = root.querySelector<HTMLElement>("[data-share-status]");
  if (!status) return;
  status.textContent = message;
  status.dataset.storageTone = tone;
}

async function copyShareUrl(root: HTMLElement, url: string): Promise<void> {
  // A result is worth little without its words, so these pages copy both.
  const withText = root.dataset.shareCopyText !== undefined;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(withText ? `${root.dataset.shareText}\n${url}` : url);
    } else {
      const input = root.querySelector<HTMLInputElement>("[data-share-url-input]");
      if (!input) throw new Error("copy fallback unavailable");
      input.focus();
      input.select();
      if (!document.execCommand("copy")) throw new Error("copy fallback failed");
    }
    setStatus(root, withText ? t("Result copied.") : t("Link copied."), "feedback");
  } catch {
    setStatus(
      root,
      root.querySelector("[data-share-url-input]")
        ? t("Copy failed. Select the link below and copy it yourself.")
        : t("Copy failed. Open the page and copy its address instead."),
      "warning",
    );
  }
}

// Kept outside the page: a page restored by Back has new elements that need their handlers again.
const ready = new WeakSet<HTMLElement>();

export function enhanceShareCards(): void {
  for (const root of document.querySelectorAll<HTMLElement>("[data-share-card]")) {
    if (ready.has(root)) continue;
    ready.add(root);
    setStatus(root, "", "feedback");

    const url = sameOriginShareUrl(root.dataset.shareUrl ?? "");
    if (!url) {
      setStatus(root, t("This link cannot be copied here."), "warning");
      continue;
    }

    const copyButton = root.querySelector<HTMLButtonElement>("[data-copy-share-link]");
    if (copyButton) copyButton.hidden = false;
    copyButton?.addEventListener("click", () => {
      void copyShareUrl(root, url);
    });

    const nativeButton = root.querySelector<HTMLButtonElement>("[data-native-share]");
    if (nativeButton && typeof navigator.share === "function") {
      nativeButton.hidden = false;
      nativeButton.addEventListener("click", () => {
        void navigator
          .share({
            title: root.dataset.shareTitle ?? t("Cultural Currency Converter"),
            text: root.dataset.shareText ?? "",
            url,
          })
          .then(() => setStatus(root, t("Shared."), "feedback"))
          .catch((error: unknown) => {
            if (error instanceof DOMException && error.name === "AbortError") return;
            setStatus(root, t("Sharing did not work here. Copy the link instead."), "warning");
          });
      });
    }
  }
}
