{% load static %}
const CACHE_PREFIX = "cultural-currency-shell-";
// Changes with every build, so a new version of the site drops the files of the old one.
const CACHE_VERSION = "{{ cache_version|escapejs }}";
const SHELL_CACHE = `${CACHE_PREFIX}${CACHE_VERSION}`;
const PRIVATE_TRIP_CACHE = "cultural-currency-private-trip-v1";
const OFFLINE_URL = "{{ offline_url|escapejs }}";
const UKRAINIAN_OFFLINE_URL = "{{ ukrainian_offline_url|escapejs }}";
const STATIC_URL = "{{ static_url|escapejs }}";
const PRECACHE_URLS = [
  OFFLINE_URL,
  UKRAINIAN_OFFLINE_URL,
  "{% static 'pwa/icon-192.png' %}",
  "{% static 'pwa/icon-512.png' %}",
  "{% static 'pwa/offline-shell.js' %}",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) =>
      // Past the browser's own copy, which may still hold the page of the version before.
      cache.addAll(PRECACHE_URLS.map((url) => new Request(url, { cache: "reload" }))),
    ).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith(CACHE_PREFIX) && key !== SHELL_CACHE)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

function isPublicStaticPath(url) {
  if (url.origin !== self.location.origin) return false;
  return (
    url.pathname.startsWith(`${STATIC_URL}build/`) ||
    url.pathname.startsWith(`${STATIC_URL}pwa/`)
  );
}

function offlineSnapshotPathsForNavigation(pathname) {
  const trip = pathname.match(/^(\/uk)?\/saved\/scenarios\/(\d+)\/(?:offline-snapshot\/)?$/);
  if (!trip) return [];
  // The copy may have been saved in another language than the one that is open now.
  const languages = trip[1] ? ["/uk", ""] : ["", "/uk"];
  return languages.map((prefix) => `${prefix}/saved/scenarios/${trip[2]}/offline-snapshot/`);
}

async function offlineNavigationResponse(url) {
  const snapshotPaths = offlineSnapshotPathsForNavigation(url.pathname);
  if (snapshotPaths.length > 0) {
    const privateCache = await caches.open(PRIVATE_TRIP_CACHE);
    for (const path of snapshotPaths) {
      const snapshotUrl = new URL(path, self.location.origin).toString();
      const privateSnapshot = await privateCache.match(snapshotUrl);
      if (privateSnapshot) return privateSnapshot;
    }
  }

  const ukrainian = url.pathname === "/uk" || url.pathname.startsWith("/uk/");
  const shell = await caches.match(ukrainian ? UKRAINIAN_OFFLINE_URL : OFFLINE_URL);
  if (shell) return shell;

  return new Response("Offline", {
    status: 503,
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}

async function publicStaticResponse(request) {
  const cached = await caches.match(request);
  if (cached) return cached;

  const response = await fetch(request);
  if (response.ok && response.type === "basic") {
    const cache = await caches.open(SHELL_CACHE);
    await cache.put(request, response.clone());
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    // Navigation HTML is always network-first. Live account, SavedScenario,
    // notification, admin and form responses are never written by the worker.
    // Offline fallback may read one explicitly user-saved private trip snapshot;
    // otherwise it returns the generic public shell.
    event.respondWith(fetch(request).catch(() => offlineNavigationResponse(url)));
    return;
  }

  if (isPublicStaticPath(url)) {
    event.respondWith(publicStaticResponse(request));
  }
});
