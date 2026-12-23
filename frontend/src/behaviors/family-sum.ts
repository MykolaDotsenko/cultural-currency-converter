/**
 * Shows the family's words on the keepsake while they are typed. The draft lives in this tab only
 * (sessionStorage) and leaves the browser when the person presses "See what others will see".
 */
const DRAFT_KEY = "cultural-currency:family-words:v1";
const FIELDS = ["whose", "story"] as const;

function readDraft(): Record<string, string> {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(DRAFT_KEY) ?? "{}") as unknown;
    return value && typeof value === "object" ? (value as Record<string, string>) : {};
  } catch {
    return {};
  }
}

function writeDraft(draft: Record<string, string>): void {
  try {
    window.sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  } catch {
    // The words are still on the page; only a reload would lose them.
  }
}

/** Put one line of words on the keepsake, or give the place back to its quiet default. */
export function showWords(target: HTMLElement, text: string): void {
  const words = text.replace(/\s+/g, " ").trim();
  target.textContent = words || (target.dataset.familyDefault ?? "");
  target.hidden = !target.textContent;
}

// Kept outside the page: a page restored by Back has new elements that need their handlers again.
const ready = new WeakSet<HTMLElement>();

export function enhanceFamilySum(): void {
  for (const button of document.querySelectorAll<HTMLButtonElement>("[data-print-page]")) {
    if (ready.has(button)) continue;
    ready.add(button);
    button.hidden = false;
    button.addEventListener("click", () => window.print());
  }

  const form = document.querySelector<HTMLFormElement>("form[data-family-words]");
  if (!form || ready.has(form)) return;
  ready.add(form);

  const draft = readDraft();
  for (const name of FIELDS) {
    const input = form.elements.namedItem(name);
    const target = document.querySelector<HTMLElement>(`[data-family-target="${name}"]`);
    if (!(input instanceof HTMLInputElement) || !target) continue;
    const saved = draft[name];
    if (!input.value && typeof saved === "string") input.value = saved.slice(0, input.maxLength);
    showWords(target, input.value);
    input.addEventListener("input", () => {
      showWords(target, input.value);
      writeDraft({ ...readDraft(), [name]: input.value });
    });
  }
}
