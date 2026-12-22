import {
  DEVICE_TRIPS_KEY,
  MAX_DEVICE_TRIPS,
  readTrips,
  removeTrips,
  type StoredTrip,
  writeTrips,
} from "./device-trip-store";

const OFFLINE = "We could not reach the server. Your trips are still on this device.";

class TripError extends Error {}

async function post(url: string, body: BodyInit, headers: HeadersInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "application/json", ...headers },
      body,
    });
  } catch {
    throw new TripError(OFFLINE);
  }
  const data: unknown = await response.json().catch(() => null);
  if (response.ok && data !== null) return data;
  const message = (data as { error?: { message?: unknown } } | null)?.error?.message;
  throw new TripError(typeof message === "string" ? message : OFFLINE);
}

function reason(error: unknown): string {
  return error instanceof TripError ? error.message : OFFLINE;
}

function wireForm(form: HTMLFormElement): void {
  const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
  const status = form.querySelector<HTMLElement>("[data-device-trip-status]");
  if (!button || !status || form.dataset.deviceTripWired === "true") return;
  form.dataset.deviceTripWired = "true";
  const stored = readTrips().status;
  if (stored !== "ok") {
    status.prepend(
      stored === "invalid"
        ? "The trips saved in this browser are damaged, so a new one cannot be added. "
        : "This browser does not allow saving on the device. ",
    );
    return;
  }
  button.disabled = false;

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const before = readTrips();
    if (before.status === "ok" && before.trips.length >= MAX_DEVICE_TRIPS) {
      status.textContent = `This browser already keeps ${MAX_DEVICE_TRIPS} trips. Remove one in Saved first.`;
      return;
    }
    button.disabled = true;
    void post(form.action, new FormData(form), {})
      .then((data) => {
        const { id, token } = data as StoredTrip;
        const latest = readTrips();
        if (latest.status !== "ok" || !writeTrips([{ id, token }, ...latest.trips])) {
          throw new TripError("This browser has no room left to save the trip.");
        }
        const link = document.createElement("a");
        link.href = form.dataset.savedUrl ?? "/saved/";
        link.textContent = "Open it in Saved";
        status.replaceChildren("Trip saved on this device. ", link, ".");
        button.textContent = "Saved";
        link.focus();
      })
      .catch((error: unknown) => {
        status.textContent = reason(error);
        button.disabled = false;
      });
  });
}

function wireSection(section: HTMLElement): void {
  const { cardsUrl, checkUrl, importUrl, csrfToken } = section.dataset;
  const list = section.querySelector<HTMLElement>("[data-device-trips-list]");
  const empty = section.querySelector<HTMLElement>("[data-device-trips-empty]");
  const status = section.querySelector<HTMLElement>("[data-device-trips-status]");
  if (section.dataset.deviceTripsWired === "true") return;
  if (!list || !empty || !status || !cardsUrl || !checkUrl || !csrfToken) return;
  section.dataset.deviceTripsWired = "true";

  const send = (url: string, trips: StoredTrip[]) =>
    post(url, JSON.stringify({ tokens: trips.map((trip) => trip.token) }), {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    });
  const say = (message: string) => {
    status.textContent = message;
    status.hidden = message === "";
  };

  const card = (html: string, trip: StoredTrip): HTMLElement | null => {
    const template = document.createElement("template");
    template.innerHTML = html.trim();
    const element = template.content.firstElementChild;
    if (!(element instanceof HTMLElement)) return null;

    element.querySelector("[data-device-trip-check]")?.addEventListener("click", (event) => {
      const button = event.currentTarget as HTMLButtonElement;
      button.disabled = true;
      void send(checkUrl, [trip])
        .then((data) => {
          const checked = card((data as { cards: string[] }).cards[0] ?? "", trip);
          const latest = checked?.querySelector("[data-device-trip-latest]");
          // Only the answer changes, so focus and the photo stay where they are.
          element
            .querySelector("[data-device-trip-latest]")
            ?.replaceChildren(...(latest?.childNodes ?? []));
          say("");
        })
        .catch((error: unknown) => say(reason(error)))
        .finally(() => {
          button.disabled = false;
          button.focus();
        });
    });
    element.querySelector("[data-device-trip-remove]")?.addEventListener("click", () => {
      if (!window.confirm("Remove this trip from this browser?")) return;
      if (!removeTrips(new Set([trip.id]))) {
        say("The trip could not be removed.");
        return;
      }
      element.remove();
      settle();
      say("Trip removed from this device.");
      const next = list.querySelector<HTMLElement>("button, a");
      (next ?? empty.querySelector<HTMLElement>("a"))?.focus();
    });
    return element;
  };

  const settle = () => {
    const none = list.childElementCount === 0;
    empty.hidden = !none;
    if (importUrl) section.hidden = none;
  };

  const draw = async () => {
    const { status: state, trips } = readTrips();
    if (state !== "ok") {
      say(
        state === "invalid"
          ? "The trips saved in this browser could not be read."
          : "This browser does not allow saving. Sign in to keep trips in an account.",
      );
      return;
    }
    if (trips.length === 0) {
      list.replaceChildren();
      settle();
      return;
    }
    empty.hidden = true;
    section.hidden = false;
    try {
      const { cards } = (await send(cardsUrl, trips)) as { cards: string[] };
      const drawn = trips.map((trip, index) => card(cards[index] ?? "", trip));
      list.replaceChildren(...drawn.filter((item) => item !== null));
      say("");
    } catch (error) {
      say(reason(error));
    }
  };

  const move = section.querySelector<HTMLButtonElement>("[data-device-trips-import]");
  if (importUrl && move) {
    move.addEventListener("click", () => {
      const { trips } = readTrips();
      move.disabled = true;
      void send(importUrl, trips)
        .then((data) => {
          const { results } = data as { results: { imported: boolean; message?: string }[] };
          const moved = trips.filter((_, index) => results[index]?.imported);
          removeTrips(new Set(moved.map((trip) => trip.id)));
          const problem = results.find((result) => !result.imported)?.message;
          if (!problem) {
            window.location.reload();
            return;
          }
          move.disabled = false;
          return draw().then(() =>
            say(`${moved.length} of ${trips.length} trips moved. The rest stay here: ${problem}`),
          );
        })
        .catch((error: unknown) => {
          say(reason(error));
          move.disabled = false;
        });
    });
  }

  window.addEventListener("storage", (event) => {
    if (event.key === DEVICE_TRIPS_KEY) void draw();
  });
  void draw();
}

export function enhanceDeviceTrips(): void {
  for (const form of document.querySelectorAll<HTMLFormElement>("[data-device-trip-form]")) {
    wireForm(form);
  }
  for (const section of document.querySelectorAll<HTMLElement>("[data-device-trips]")) {
    wireSection(section);
  }
}
