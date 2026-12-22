/** Trips kept in this browser. Each entry is an opaque server-signed text, never edited here. */
export const DEVICE_TRIPS_KEY = "cultural-currency:device-trips:v1";
export const MAX_DEVICE_TRIPS = 10;
const VERSION = 1;
const MAX_TOKEN_LENGTH = 6000;

export interface StoredTrip {
  id: string;
  token: string;
}
export type TripRead =
  | { status: "ok"; trips: StoredTrip[] }
  | { status: "unavailable" | "invalid"; trips: [] };

function storedTrip(raw: unknown): StoredTrip | null {
  if (raw === null || typeof raw !== "object") return null;
  const { id, token } = raw as Record<string, unknown>;
  if (typeof id !== "string" || !/^[0-9a-f-]{36}$/.test(id)) return null;
  if (typeof token !== "string" || !token || token.length > MAX_TOKEN_LENGTH) return null;
  return { id, token };
}

export function readTrips(): TripRead {
  let source: string | null;
  try {
    source = window.localStorage.getItem(DEVICE_TRIPS_KEY);
  } catch {
    return { status: "unavailable", trips: [] };
  }
  if (source === null) return { status: "ok", trips: [] };
  try {
    const value = JSON.parse(source) as { version?: unknown; trips?: unknown } | null;
    if (value?.version !== VERSION || !Array.isArray(value.trips)) {
      return { status: "invalid", trips: [] };
    }
    // One damaged entry must not hide the others.
    const trips = value.trips.map(storedTrip).filter((trip) => trip !== null);
    return { status: "ok", trips: trips.slice(0, MAX_DEVICE_TRIPS) };
  } catch {
    return { status: "invalid", trips: [] };
  }
}

export function writeTrips(trips: StoredTrip[]): boolean {
  try {
    window.localStorage.setItem(DEVICE_TRIPS_KEY, JSON.stringify({ version: VERSION, trips }));
    return true;
  } catch {
    return false;
  }
}

/** Reads again first, so a trip saved in another tab is kept. */
export function removeTrips(ids: ReadonlySet<string>): boolean {
  const latest = readTrips();
  return latest.status === "ok" && writeTrips(latest.trips.filter((trip) => !ids.has(trip.id)));
}
