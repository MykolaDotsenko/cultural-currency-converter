(() => {
  "use strict";

  const OLD_AFTER_DAYS = 14;
  const page = document.querySelector("[data-pocket-guide]");
  if (!(page instanceof HTMLElement)) return;

  const made = Date.parse(page.dataset.made || "");
  const old = page.querySelector("[data-old-copy]");
  if (old instanceof HTMLElement && Date.now() - made > OLD_AFTER_DAYS * 86_400_000)
    old.hidden = false;

  const rate = Number(page.dataset.rate);
  const box = page.querySelector("[data-converter]");
  const local = page.querySelector("[data-local]");
  const home = page.querySelector("[data-home]");
  if (
    !(rate > 0) ||
    !(box instanceof HTMLElement) ||
    !(local instanceof HTMLInputElement) ||
    !(home instanceof HTMLInputElement)
  )
    return;

  /** "1 250,50" and "1,250.50" are both one number. */
  function read(text) {
    let clean = text.replace(/[\s\u00a0\u202f]/g, "");
    const last = Math.max(clean.lastIndexOf(","), clean.lastIndexOf("."));
    if (last >= 0) {
      const mark = clean[last];
      const digitsAfter = clean.length - last - 1;
      // Several equal marks only group: 1,250,000.
      const groups = clean.split(mark).length > 2 && digitsAfter === 3;
      clean = groups
        ? clean.replace(/[.,]/g, "")
        : `${clean.slice(0, last).replace(/[.,]/g, "")}.${clean.slice(last + 1)}`;
    }
    return /^\d*\.?\d*$/.test(clean) && /\d/.test(clean) ? Number(clean) : Number.NaN;
  }

  const write = (value) =>
    value
      .toLocaleString("en-US", {
        maximumFractionDigits: value >= 100 ? 0 : 2,
        useGrouping: value >= 10_000,
      })
      .replace(/,/g, "\u00a0")
      .replace(".", document.documentElement.lang === "uk" ? "," : ".");

  function follow(from, to, factor) {
    const value = read(from.value);
    to.value = Number.isFinite(value) ? write(value * factor) : "";
  }

  local.addEventListener("input", () => follow(local, home, 1 / rate));
  home.addEventListener("input", () => follow(home, local, rate));

  // The address may be of a conversion that this copy stands in for.
  const asked = new URLSearchParams(window.location.search);
  const sum = asked.get("amount") || "";
  const known = asked.get("source_currency") === page.dataset.homeCode && read(sum) > 0;
  if (known) {
    home.value = sum;
    follow(home, local, rate);
  } else {
    // A round local sum, as on a price tag there: 1000 yen, 10 zloty.
    local.value = write(10 ** Math.max(1, Math.round(Math.log10(rate)) + 1));
    follow(local, home, 1 / rate);
  }
  box.hidden = false;
})();
