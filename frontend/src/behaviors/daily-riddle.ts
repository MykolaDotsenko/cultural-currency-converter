/** Remembers the guesses of one day in this browser. The next riddle replaces them; nothing is counted. */
export const RIDDLE_KEY = "cultural-currency:riddle:v1";
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SUM = String.raw`\d{1,10}(?:\.\d{1,2})?`;
const TRIED = new RegExp(`^${SUM}(?:_${SUM}){0,4}$`);

export type RiddleMemory = { day: string; tried: string };

export function parseRiddleMemory(raw: string | null): RiddleMemory | null {
  if (!raw || raw.length > 200) return null;
  try {
    const { day, tried } = JSON.parse(raw) as Partial<RiddleMemory>;
    if (typeof day !== "string" || !DAY.test(day)) return null;
    if (typeof tried !== "string" || !TRIED.test(tried)) return null;
    return { day, tried };
  } catch {
    return null;
  }
}

function stored(): RiddleMemory | null {
  try {
    return parseRiddleMemory(window.localStorage.getItem(RIDDLE_KEY));
  } catch {
    return null;
  }
}

let shown: HTMLElement | null = null;

export function enhanceDailyRiddle(): void {
  const root = document.querySelector<HTMLElement>("[data-riddle-today]");
  if (!root || root === shown) return;
  const swapped = shown !== null;
  shown = root;
  const { riddleDay: day = "", riddleTried: tried = "", riddleDone: done } = root.dataset;

  if (!tried) {
    // Back on the same day: go on where the game stopped. An address that names guesses is obeyed.
    const memory = stored();
    const asked = new URLSearchParams(window.location.search);
    if (memory?.day !== day || asked.has("tried") || asked.has("guess")) return;
    const url = new URL(window.location.href);
    url.search = new URLSearchParams({ day, tried: memory.tried }).toString();
    window.location.replace(url);
    return;
  }

  try {
    window.localStorage.setItem(RIDDLE_KEY, JSON.stringify({ day, tried }));
  } catch {
    // The game goes on without memory.
  }
  // The field that had the focus is gone with the last guess.
  if (done !== undefined && swapped)
    root.querySelector<HTMLElement>("[data-riddle-answer]")?.focus();
}
