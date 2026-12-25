(() => {
	const POCKET_CACHE = "cultural-currency-pocket-v1";

	function placeLink(href, name, note) {
		const link = document.createElement("a");
		link.className = "offline-trip-link";
		link.href = href;
		const label = document.createElement("strong");
		label.textContent = name;
		const meta = document.createElement("span");
		meta.textContent = note;
		link.append(label, meta);
		return link;
	}

	async function renderPlaces() {
		const section = document.querySelector("[data-offline-place-list]");
		const items = document.querySelector("[data-offline-place-items]");
		const clear = document.querySelector("[data-offline-place-clear]");
		if (!(section instanceof HTMLElement) || !(items instanceof HTMLElement))
			return;
		if (!("caches" in window) || !(await window.caches.has(POCKET_CACHE)))
			return;

		const cache = await window.caches.open(POCKET_CACHE);
		const places = new Map();
		for (const request of await cache.keys()) {
			const { pathname } = new URL(request.url);
			const place = pathname.replace(/^\/uk(?=\/)/, "");
			if (!/^\/pocket\/[A-Z]{2}\/[\w-]+\/$/.test(place)) continue;
			const headers = (await cache.match(request)).headers;
			const read = (name) => decodeURIComponent(headers.get(name) || "");
			const inThisLanguage =
				pathname.startsWith("/uk/") ===
				(document.documentElement.lang === "uk");
			// The same place may be kept in both languages; the one of this page wins.
			if (places.has(place) && !inThisLanguage) continue;
			const note = (section.dataset.storedNote || "").replace(
				"{day}",
				read("X-Pocket-Day"),
			);
			places.delete(place);
			places.set(place, placeLink(pathname, read("X-Pocket-Title"), note));
		}
		if (places.size === 0) return;
		items.append(...[...places.values()].reverse());
		section.hidden = false;
		clear?.addEventListener("click", () => {
			void window.caches.delete(POCKET_CACHE).then(() => {
				section.hidden = true;
				document.querySelector("h1")?.focus();
			});
		});
	}

	void renderPlaces().catch(() => {
		// Without storage the page still says what it can.
	});

	const STORAGE_KEY = "cultural-currency.offline-trips.v1";
	const PRIVATE_TRIP_CACHE = "cultural-currency-private-trip-v1";
	const section = document.querySelector("[data-offline-trip-list]");
	const items = document.querySelector("[data-offline-trip-items]");
	if (!(section instanceof HTMLElement) || !(items instanceof HTMLElement))
		return;

	async function renderStoredTrips() {
		let parsed;
		try {
			parsed = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "[]");
		} catch {
			return;
		}
		if (!Array.isArray(parsed) || !("caches" in window)) return;

		const candidates = parsed
			.filter((item) => item && typeof item === "object")
			.map((item) => ({
				scenarioId: String(item.scenarioId || ""),
				snapshotUrl: String(item.snapshotUrl || ""),
				detailUrl: String(item.detailUrl || ""),
				destination: String(
					item.destination || section.dataset.unnamedTrip || "",
				).slice(0, 120),
				generatedAt: String(item.generatedAt || ""),
			}))
			.filter(
				(item) =>
					/^\d+$/.test(item.scenarioId) &&
					item.snapshotUrl.replace(/^\/uk(?=\/)/, "") ===
						`/saved/scenarios/${item.scenarioId}/offline-snapshot/` &&
					item.detailUrl.replace(/^\/uk(?=\/)/, "") ===
						`/saved/scenarios/${item.scenarioId}/` &&
					Number.isFinite(Date.parse(item.generatedAt)),
			)
			.slice(0, 8);

		const cache = await caches.open(PRIVATE_TRIP_CACHE);
		const available = [];
		for (const item of candidates) {
			const absoluteSnapshotUrl = new URL(
				item.snapshotUrl,
				window.location.origin,
			).toString();
			if (await cache.match(absoluteSnapshotUrl)) available.push(item);
		}
		if (available.length === 0) return;

		for (const item of available) {
			items.append(
				placeLink(
					item.detailUrl,
					item.destination,
					section.dataset.storedNote || "",
				),
			);
		}
		section.hidden = false;
	}

	void renderStoredTrips();
})();
