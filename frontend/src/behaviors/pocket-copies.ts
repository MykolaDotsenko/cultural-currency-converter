import { barePath } from "../language";

const POCKET_CACHE = "cultural-currency-pocket-v1";
const MAX_PLACES = 12;

const seen = new WeakSet<Element>();

const isPocket = (path: string): boolean => /^\/pocket\/[A-Z]{2}\/[\w-]+\/$/.test(barePath(path));

async function places(cache: Cache): Promise<{ request: Request; made: string; home: string }[]> {
  const found = [];
  for (const request of await cache.keys()) {
    if (!isPocket(new URL(request.url).pathname)) continue;
    const headers = (await cache.match(request))?.headers;
    found.push({
      request,
      made: headers?.get("X-Pocket-Made") ?? "",
      home: headers?.get("X-Pocket-Home") ?? "",
    });
  }
  return found;
}

async function keep(marker: HTMLElement): Promise<void> {
  const path = marker.dataset.pocketCopy ?? "";
  if (!isPocket(path)) return;
  const cache = await caches.open(POCKET_CACHE);
  const key = new URL(path, window.location.origin).toString();
  const before = (await cache.match(key))?.headers;
  // A guide does not know the visitor's money. The place itself or the last one kept does.
  const home =
    marker.dataset.homeCode ||
    before?.get("X-Pocket-Home") ||
    (await places(cache)).at(-1)?.home ||
    "";

  // Without the account: the copy has to be the same for everybody.
  const response = await fetch(home ? `${key}?home=${encodeURIComponent(home)}` : key, {
    credentials: "omit",
  });
  if (!response.ok || !response.headers.has("X-Pocket-Made")) return;
  // A copy with a rate is worth more than a newer one without.
  const loses = before?.has("X-Pocket-Rate") && !response.headers.has("X-Pocket-Rate");
  if (!loses) {
    const script = /<script src="([^"]+)"/.exec(await response.clone().text())?.[1];
    if (script && !(await cache.match(script))) await cache.add(script);
    await cache.delete(key);
    await cache.put(key, response);
    const kept = await places(cache);
    for (const { request } of kept.slice(0, Math.max(0, kept.length - MAX_PLACES)))
      await cache.delete(request);
  }
  marker.hidden = false;
}

export function keepPocketCopies(): void {
  if (!("caches" in window) || !("serviceWorker" in navigator)) return;
  for (const marker of document.querySelectorAll<HTMLElement>("[data-pocket-copy]")) {
    if (seen.has(marker)) continue;
    seen.add(marker);
    keep(marker).catch(() => {
      // A full or closed storage only means that this place needs a connection.
    });
  }
}
