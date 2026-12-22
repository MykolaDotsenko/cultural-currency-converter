/** Dictate a travel-money phrase. The visitor always reads it before sending. */
interface SpeechResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface SpeechRecognizer {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: SpeechResultEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  abort(): void;
}

type SpeechRecognizerConstructor = new () => SpeechRecognizer;

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked in this browser. You can type instead.",
  "service-not-allowed": "Speech is turned off in this browser. You can type instead.",
  "no-speech": "Nothing was heard. Try again or type it.",
  "audio-capture": "No microphone was found. You can type instead.",
  network: "Speech needs a connection. You can type instead.",
};

function recognizerConstructor(): SpeechRecognizerConstructor | null {
  const scope = window as unknown as Record<string, SpeechRecognizerConstructor | undefined>;
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null;
}

/** US English dictation groups thousands with commas, which the amount field rightly refuses. */
function readableAmount(transcript: string): string {
  return transcript.trim().replace(/(\d),(?=\d{3}(?!\d))/g, "$1");
}

function enhance(form: HTMLElement, Recognizer: SpeechRecognizerConstructor): void {
  const button = form.querySelector<HTMLButtonElement>("[data-quick-phrase-voice]");
  const input = form.querySelector<HTMLInputElement>("input[name='phrase']");
  const status = form.querySelector<HTMLElement>("[data-quick-phrase-status]");
  if (!button || !input || !status || !button.hidden) return;

  let active: SpeechRecognizer | null = null;
  const settle = () => {
    active = null;
    button.setAttribute("aria-pressed", "false");
  };

  button.hidden = false;
  button.addEventListener("click", () => {
    if (active) {
      active.abort();
      settle();
      status.textContent = "Stopped listening.";
      return;
    }

    const recognizer = new Recognizer();
    recognizer.lang = "en-US";
    recognizer.interimResults = false;
    recognizer.maxAlternatives = 1;
    recognizer.onresult = (event) => {
      const heard = readableAmount(event.results[0]?.[0]?.transcript ?? "");
      if (!heard) return;
      input.value = heard.slice(0, input.maxLength);
      status.textContent = "Check the text, then press Go.";
      input.focus();
    };
    recognizer.onerror = ({ error }) => {
      if (error !== "aborted")
        status.textContent = PROBLEMS[error] ?? "That did not work. Type it.";
    };
    recognizer.onend = () => {
      if (active !== recognizer) return;
      settle();
      if (status.textContent?.startsWith("Listening")) status.textContent = "Nothing was heard.";
    };

    active = recognizer;
    button.setAttribute("aria-pressed", "true");
    status.textContent = "Listening… Your browser may use its own online speech service.";
    try {
      recognizer.start();
    } catch {
      settle();
      status.textContent = "The microphone could not start. You can type instead.";
    }
  });
}

export function enhanceVoicePhrases(root: Document | Element): void {
  const Recognizer = recognizerConstructor();
  if (!Recognizer) return;
  for (const form of root.querySelectorAll<HTMLElement>("[data-quick-phrase]")) {
    enhance(form, Recognizer);
  }
}
