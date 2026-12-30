import { mkdir, readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { chromium, firefox, webkit } from "playwright";

import {
  assertBuildPerformanceBudgets,
  measureBuildAssets,
  PERFORMANCE_BUDGET_SOURCE,
  PERFORMANCE_BUDGETS,
} from "./performance-budgets.mjs";

const BASE_URL = process.env.BROWSER_QUALITY_BASE_URL ?? "http://127.0.0.1:8000";
const BROWSER_ENGINE = process.env.BROWSER_QUALITY_ENGINE ?? "chromium";
const BROWSER_SCOPE = process.env.BROWSER_QUALITY_SCOPE ?? "full";
const BROWSER_TYPES = { chromium, firefox, webkit };
const browserType = BROWSER_TYPES[BROWSER_ENGINE];
assertBrowserConfiguration();
const OUTPUT_DIR = resolve(process.cwd(), "../artifacts/browser-quality");
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const LOCAL_STATE_KEY = "cultural-currency:local-preferences:v1";

const SURFACES = [
  { name: "shell", path: "/_design/shell/" },
  { name: "converter", path: "/_design/converter/" },
  { name: "current-converter", path: "/" },
  { name: "destination-mode", path: "/destination/" },
  { name: "destination-comparison", path: "/compare/" },
  { name: "explore", path: "/explore/" },
  { name: "same-amount", path: "/explore/same-amount/" },
  { name: "city-money-profile", path: "/city/JP/tokyo/" },
  { name: "country-money-guide", path: "/country/JP/" },
  { name: "country-at-war", path: "/country/UA/" },
  {
    name: "money-culture-story",
    path: "/story/?source_country=FI&source_currency=EUR&destination_country=JP&destination_currency=JPY&selected_date=2026-09-21&historical=0",
  },
  { name: "currency-story", path: "/currency/CAD/" },
  { name: "currency-pair", path: "/convert/eur/jpy/" },
  { name: "pictures", path: "/pictures/" },
  { name: "picture", path: "/pictures/stockholm-credit-note/" },
  { name: "time-machine", path: "/time-machine/?country=FI&year=1972&amount=100" },
  { name: "rates-through-time", path: "/rates/?view=places&from=US&to=JP&year=1970&amount=100" },
  { name: "usual-day", path: "/my-day/?home=GB:london&there=JP:tokyo&coffee=2&lunch=1&rides=2" },
  {
    name: "enough",
    path: "/enough/?amount=600&currency=EUR&there=JP:tokyo&days=4&people=2",
  },
  { name: "price-check", path: "/price-check/?there=JP:tokyo&home=EUR" },
  { name: "where-further", path: "/where/further/?home=FI:helsinki&amount=100&item=burger" },
  { name: "where-dearer", path: "/where/more/?home=IT:rome&item=burger" },
  { name: "where-working-time", path: "/where/working-time/?home=FI:helsinki&item=burger" },
  { name: "where-cash", path: "/where/cash/" },
  { name: "ask", path: "/ask/?about=holidays&place=GB:london" },
  { name: "money-feel", path: "/money-feel/?home=FI:helsinki&there=JP:tokyo" },
  { name: "daily-riddle", path: "/riddle/" },
  { name: "trip-in-year", path: "/time-machine/trip/?from=FI&to=JP&amount=600&year=1971" },
  { name: "family-sum", path: "/time-machine/family/?country=IT&year=1965&amount=80000" },
  {
    name: "life-in-money",
    path: "/time-machine/life/?country=FI&born=1968&other=UA&other_born=1990",
  },
  { name: "money-atlas", path: "/atlas/?home=FI&year=1990" },
  { name: "prices", path: "/prices/" },
  { name: "thing-prices", path: "/prices/museum/" },
  { name: "country-history", path: "/time-machine/PL/" },
  { name: "wallet", path: "/wallet/?there=JPY&sum=4300" },
  { name: "bill", path: "/bill/?country=US" },
  { name: "five-days", path: "/five-days/" },
  { name: "life-sheet", path: "/time-machine/life/sheet/?country=FI&born=1968" },
  { name: "how-it-works", path: "/how-it-works/" },
  { name: "privacy", path: "/privacy/" },
  { name: "ukrainian-converter", path: "/uk/" },
  { name: "ukrainian-guide", path: "/uk/country/UA/" },
  { name: "ukrainian-rates", path: "/uk/rates/?view=both&from=IT&to=US&year=1970&later=2020" },
  { name: "ukrainian-time-machine", path: "/uk/time-machine/?country=FI&year=1980&amount=100" },
  { name: "ukrainian-atlas", path: "/uk/atlas/?home=UA&year=2005" },
  { name: "ukrainian-days", path: "/uk/five-days/" },
  { name: "shopping", path: "/shopping/" },
  { name: "saved-state", path: "/saved/" },
  { name: "account-login", path: "/accounts/login/" },
  { name: "account-signup", path: "/accounts/signup/" },
  { name: "rate-series", path: "/_design/rate-series/" },
];

// A small picture for the test-only camera reader, which always finds 4800 in the local money.
const QA_PRICE_PHOTO = {
  name: "qa-price.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAIAAAD8GO2jAAAAKUlEQVR4nO3NMQEAAAjDMMC/52ECvlRA00nqs3m9AwAAAAAAAAAAgMMWx/EDPS4YA2MAAAAASUVORK5CYII=",
    "base64",
  ),
};

function assertBrowserConfiguration() {
  if (!browserType) {
    throw new Error(`Unsupported browser engine: ${BROWSER_ENGINE}`);
  }
  if (!["full", "smoke"].includes(BROWSER_SCOPE)) {
    throw new Error(`Unsupported browser quality scope: ${BROWSER_SCOPE}`);
  }
}

async function assertShoppingBarcodeScanner(browser) {
  const context = await browser.newContext();
  await context.addInitScript(() => {
    const state = { requests: 0, stops: 0 };
    window.__shoppingScannerEvidence = state;

    Object.defineProperty(window, "BarcodeDetector", {
      configurable: true,
      value: class {
        async detect() {
          return [{ rawValue: "3017624010701" }];
        }
      },
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        async getUserMedia() {
          state.requests += 1;
          const media = new MediaStream();
          Object.defineProperty(media, "getTracks", {
            value: () => [
              {
                stop: () => {
                  state.stops += 1;
                },
              },
            ],
          });
          return media;
        },
      },
    });
    HTMLMediaElement.prototype.play = async () => {};
  });

  const page = await context.newPage();
  await page.goto(`${BASE_URL}/shopping/`, { waitUntil: "networkidle" });
  const input = page.locator("#shopping-barcode");
  const start = page.locator("[data-shopping-scan-start]");
  await page.locator(".qa-shopping-product > summary").click();
  await start.waitFor({ state: "visible" });
  assert(await input.isEditable(), "shopping scanner: manual input was not editable");

  const before = await page.evaluate(() => window.__shoppingScannerEvidence.requests);
  assert(before === 0, "shopping scanner: requested camera permission before user interaction");

  await start.click();
  await page.waitForFunction(() => {
    return document.querySelector("#shopping-barcode")?.value === "3017624010701";
  });

  const state = await page.evaluate(() => window.__shoppingScannerEvidence);
  assert(
    state.requests === 1,
    "shopping scanner: expected one explicitly requested camera session",
  );
  assert(state.stops === 1, "shopping scanner: camera was not stopped on capture");
  assert(
    await page.locator("[data-shopping-scan-panel]").isHidden(),
    "shopping scanner: preview remained visible after capture",
  );
  assert(
    (await page.locator("[data-shopping-scan-status]").textContent())?.includes(
      "Review the digits",
    ),
    "shopping scanner: requires explicit user confirmation",
  );
  assert(
    new URL(page.url()).pathname === "/shopping/",
    "shopping scanner: barcode capture submitted a lookup without confirmation",
  );
  await assertAxe(page, "shopping-scanner/captured");
  await context.close();
}

async function assertContentSecurityPolicyHeader(response, label) {
  const headers = await response.headers();
  const policy = headers["content-security-policy"] ?? "";

  assert(policy.includes("default-src 'self'"), `${label}: CSP default-src is missing`);
  assert(policy.includes("script-src 'self'"), `${label}: CSP script-src is missing`);
  assert(
    policy.includes("script-src-attr 'none'"),
    `${label}: inline script attributes are not blocked`,
  );
  assert(!policy.includes("'unsafe-eval'"), `${label}: CSP unexpectedly allows unsafe-eval`);
  assert(policy.includes("object-src 'none'"), `${label}: object-src is not locked down`);
  assert(policy.includes("frame-ancestors 'none'"), `${label}: frame-ancestors is not locked down`);
  assert(
    policy.includes("report-uri /security/csp-report/"),
    `${label}: CSP reporting endpoint is missing`,
  );
}

const VIEWPORTS = [
  { name: "wide-1440", width: 1440, height: 1000 },
  { name: "transition-1023", width: 1023, height: 900 },
  { name: "transition-1025", width: 1025, height: 900 },
  { name: "mobile-430", width: 430, height: 932 },
  { name: "mobile-390", width: 390, height: 844 },
  { name: "mobile-360", width: 360, height: 800 },
  { name: "reflow-640", width: 640, height: 900 },
  { name: "reflow-320", width: 320, height: 700 },
];

function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

function consumeExpectedConsoleErrors(
  consoleErrors,
  startIndex,
  { label, expected, requireEvidence = false },
) {
  const newErrors = consoleErrors.slice(startIndex);
  if (requireEvidence) {
    assert(newErrors.length > 0, `${label}: expected browser error evidence was not emitted`);
  }
  const unexpected = newErrors.filter(
    (message) => !expected.some((fragment) => message.includes(fragment)),
  );
  assert(unexpected.length === 0, `${label}: unexpected console errors: ${unexpected.join(" | ")}`);
  consoleErrors.splice(startIndex, newErrors.length);
}

/**
 * A newer question gives up the older one, and htmx writes each of those down as an error. It always
 * writes this pair; a request that was really lost is written down as `htmx:sendError` and stays.
 */
function dropCancelledRequests(consoleErrors) {
  for (let index = consoleErrors.length - 2; index >= 0; index -= 1) {
    if (
      consoleErrors[index].startsWith("htmx:afterRequest") &&
      consoleErrors[index + 1]?.startsWith("htmx:sendAbort")
    )
      consoleErrors.splice(index, 2);
  }
}

async function waitForStableLayout(page) {
  await page.evaluate(async () => {
    // Without a limit a font that never settles would hold the whole run until the job times out.
    await Promise.race([
      document.fonts.ready,
      new Promise((_, reject) => {
        setTimeout(() => {
          const faces = [...document.fonts].map((face) => `${face.family} ${face.status}`);
          reject(new Error(`fonts did not settle on ${location.pathname}: ${faces.join(", ")}`));
        }, 15000);
      }),
    ]);
    await new Promise((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(resolve));
    });
  });
}

// Colours still in transition after a navigation read as contrast failures, most often in WebKit.
async function waitForSettledPage(page) {
  await page.waitForLoadState("load");
  await waitForStableLayout(page);
  await page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter((animation) => animation instanceof CSSTransition)
        .map((animation) => animation.finished),
    ),
  );
}

/** A page that offers its link can copy it, and the words on the atlas door stay inside the door. */
async function assertPageBlocks(page, label) {
  const share = page.locator("[data-share-card] [data-copy-share-link]");
  for (let index = 0; index < (await share.count()); index += 1) {
    await share.nth(index).waitFor({ state: "visible", timeout: 10_000 });
  }
  const cut = await page.evaluate(() => {
    const door = document.querySelector(".qa-onward__atlas")?.getBoundingClientRect();
    const words = document.querySelector(".qa-onward__copy strong")?.getBoundingClientRect();
    return Boolean(door && words && (words.top < door.top || words.right > door.right));
  });
  assert(!cut, `${label}: the title of the atlas door is cut off`);
}

async function assertNoHorizontalOverflow(page, label) {
  const dimensions = await page.evaluate(() => {
    const clientWidth = document.documentElement.clientWidth;
    const offenders = [...document.querySelectorAll("body *")]
      .map((element) => {
        const rect = element.getBoundingClientRect();
        return {
          tag: element.tagName.toLowerCase(),
          id: element.id,
          className: typeof element.className === "string" ? element.className.trim() : "",
          left: Math.round(rect.left),
          right: Math.round(rect.right),
          width: Math.round(rect.width),
          scrollWidth: element.scrollWidth,
          clientWidth: element.clientWidth,
          ignoreInternalOverflow: element.matches("input, textarea, .qa-visually-hidden"),
        };
      })
      .filter((element) => {
        const outsideViewport = element.right > clientWidth + 1 || element.left < -1;
        const internalOverflowIsRelevant =
          !element.ignoreInternalOverflow && element.scrollWidth > element.clientWidth + 1;
        return outsideViewport || internalOverflowIsRelevant;
      })
      .sort(
        (a, b) =>
          Math.max(b.right - clientWidth, b.scrollWidth - b.clientWidth) -
          Math.max(a.right - clientWidth, a.scrollWidth - a.clientWidth),
      )
      .slice(0, 5);

    const outsideViewport = [...document.querySelectorAll("body *")]
      .map((element) => {
        const rect = element.getBoundingClientRect();
        return {
          tag: element.tagName.toLowerCase(),
          className: typeof element.className === "string" ? element.className.trim() : "",
          left: Math.round(rect.left),
          right: Math.round(rect.right),
        };
      })
      .filter((element) => element.right > clientWidth + 1 || element.left < -1)
      .slice(0, 8);

    return {
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth,
      offenders,
      outsideViewport,
    };
  });
  assert(
    dimensions.scrollWidth <= dimensions.clientWidth + 1,
    `${label}: horizontal overflow ${dimensions.scrollWidth} > ${dimensions.clientWidth}; outside viewport: ${JSON.stringify(dimensions.outsideViewport)}; internal overflow: ${JSON.stringify(dimensions.offenders)}`,
  );
}

/** Some page questions have no time limit of their own, and one silent page would hold the run. */
async function answerWithin(seconds, label, question) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(
      () => reject(new Error(`${label}: no answer in ${seconds} seconds`)),
      seconds * 1000,
    );
  });
  try {
    return await Promise.race([question, limit]);
  } finally {
    clearTimeout(timer);
  }
}

/** Contrast can only be judged once a card has finished fading in. */
async function waitForFinishedMotion(page, label) {
  const stuck = await answerWithin(
    20,
    `${label}: waiting for motion to finish`,
    page.evaluate(async () => {
      const running = document
        .getAnimations()
        // Motion that follows the scroll never finishes by itself.
        .filter((motion) => motion.timeline === document.timeline)
        .filter((motion) => motion.effect?.getComputedTiming().endTime !== Infinity);
      const limit = new Promise((resolve) => setTimeout(resolve, 6000));
      await Promise.race([Promise.allSettled(running.map((motion) => motion.finished)), limit]);

      return running
        .filter((motion) => motion.pending || motion.playState === "running")
        .map((motion) => {
          const element = motion.effect?.target;
          const visible = element?.checkVisibility() ?? false;
          // Nobody can see motion inside a closed part of the page, so an engine may hold it back.
          if (!visible) motion.finish();
          const name = motion.animationName ?? motion.transitionProperty ?? "motion";
          return { visible, text: `${name} on ${element?.outerHTML.slice(0, 90)}` };
        });
    }),
  );
  const visible = stuck.filter((motion) => motion.visible).map((motion) => motion.text);
  assert(visible.length === 0, `${label}: motion never finishes: ${visible.join(" | ")}`);
}

async function assertAxe(page, label) {
  await runAxe(page, label, (axe) => axe.withTags(WCAG_TAGS));
  if (BROWSER_ENGINE !== "chromium") return;

  // The other theme changes only colours, and those are the same in every engine.
  await page.emulateMedia({ colorScheme: "dark" });
  await runAxe(page, `${label}/dark`, (axe) => axe.withRules(["color-contrast"]));
  await page.emulateMedia({ colorScheme: "light" });
}

async function runAxe(page, label, choose) {
  await waitForFinishedMotion(page, label);
  // axe normally merges results of several frames in a spare blank page. In Firefox and WebKit that
  // page sometimes never answers and holds the run. No page here has frames, so the same rules can
  // run in the page itself.
  const results = await answerWithin(
    90,
    `${label}: axe`,
    choose(new AxeBuilder({ page }))
      .setLegacyMode(BROWSER_ENGINE !== "chromium")
      .analyze(),
  );
  if (results.violations.length > 0) {
    const details = results.violations
      .map((violation) => {
        const targets = violation.nodes
          .slice(0, 3)
          .flatMap((node) => node.target)
          .join(", ");
        return `${violation.id} [${violation.impact ?? "unknown"}]: ${targets}`;
      })
      .join("\n");
    throw new Error(`${label}: axe found ${results.violations.length} violation(s)\n${details}`);
  }
}

async function assertKeyboardFocus(page, surfaceName) {
  const focusBaseline = await page.evaluate(() => {
    const autofocus = document.querySelector("[autofocus]");
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    return {
      autofocusTag: autofocus?.tagName ?? "",
      autofocusId: autofocus?.id ?? "",
    };
  });
  assert(
    focusBaseline.autofocusTag === "",
    `${surfaceName}: unexpected autofocus target: ${JSON.stringify(focusBaseline)}`,
  );

  await page.keyboard.press("Tab");
  const first = await page.evaluate(() => ({
    className: document.activeElement?.className ?? "",
    tagName: document.activeElement?.tagName ?? "",
  }));
  assert(
    String(first.className).includes("qa-skip-link"),
    `${surfaceName}: skip link is not the first keyboard target: ${JSON.stringify(first)}`,
  );

  if (surfaceName === "converter" || surfaceName === "current-converter") {
    // One native keyboard order for every Quiet Atlas shell, independent of
    // the visual mobile reflow. The wordmark is an accessible home link.
    for (const expectedText of [
      "Cultural Currency Converter",
      "Convert",
      "Plan",
      "Compare",
      "Check",
      "Explore",
      "Saved",
      "Українська",
      "Sign in",
    ]) {
      await page.keyboard.press("Tab");
      const focused = await page.evaluate(() => ({
        tagName: document.activeElement?.tagName ?? "",
        text: document.activeElement?.textContent?.trim() ?? "",
      }));
      assert(
        focused.tagName === "A" && focused.text === expectedText,
        `${surfaceName}: expected ${expectedText} header focus, got ${JSON.stringify(focused)}`,
      );
    }

    if (surfaceName === "current-converter") {
      // The phrase shortcut sits above the amount, so it comes first.
      // Its microphone exists only where the browser offers speech recognition.
      const shortcut = page.locator("[data-quick-phrase]");
      const stops = [
        shortcut.locator("#quick-phrase-input"),
        shortcut.locator("[data-quick-phrase-voice]"),
        shortcut.locator("[type='submit']"),
        // Today or then: one stop, and the arrows move between the two.
        page.locator("[name='rate_mode']:checked"),
        page.locator("#choose-country"),
        page.locator("#choose-currency"),
        page.locator("#source-picker-trigger"),
      ];
      for (const stop of stops) {
        if (!(await stop.isVisible())) continue;
        await page.keyboard.press("Tab");
        assert(
          await stop.evaluate((element) => element === document.activeElement),
          "current-converter: the controls above the amount were not focused in visual order",
        );
      }
    }

    await page.keyboard.press("Tab");
    const amountId = await page.evaluate(() => document.activeElement?.id ?? "");
    const expectedAmountId = surfaceName === "converter" ? "workspace-amount" : "id_amount";
    assert(
      amountId === expectedAmountId,
      `${surfaceName}: expected amount focus ${expectedAmountId}, got ${amountId}`,
    );
  }

  if (surfaceName === "current-converter") {
    for (const expectedId of [
      "culture-source",
      "swap-contexts",
      "destination-picker-trigger",
      "culture-destination",
    ]) {
      await page.keyboard.press("Tab");
      const nextId = await page.evaluate(() => document.activeElement?.id ?? "");
      assert(
        nextId === expectedId,
        `current-converter: expected focus on ${expectedId}, got ${nextId}`,
      );
    }
    // The date choice is above the two places now, so the button follows them.
    await page.keyboard.press("Tab");
    assert(
      await page.evaluate(() => document.activeElement?.matches(".qa-workspace__action button")),
      "current-converter: the button did not follow the two places",
    );
  }
}

async function assertAiExplanationReliability(page, consoleErrors) {
  const region = page.locator("#conversion-explanation-region");
  const announcer = page.locator("#explanation-announcer");
  const clientStatus = page.locator("#explanation-client-status");
  const ratePrompt = page.getByRole("button", { name: "What does this rate mean?" });
  const paymentPrompt = page.getByRole("button", { name: "Why might my bank or card differ?" });
  const loading = page.locator("#explanation-loading");
  const resultAmountBefore = await page
    .locator("#current-conversion-result .qa-result__output")
    .innerText();

  await openLine(page, "Useful next questions");
  await ratePrompt.waitFor();
  await paymentPrompt.waitFor();
  assert(
    (await ratePrompt.getAttribute("aria-controls")) === "conversion-explanation-region" &&
      (await ratePrompt.getAttribute("hx-disabled-elt")) === "this",
    "current-converter/ai: quick prompt is missing scoped request controls",
  );
  assert(
    (await region.getAttribute("aria-busy")) === "false" &&
      (await region.getAttribute("data-ai-pending-requests")) === "0",
    "current-converter/ai: explanation region is missing idle busy-state semantics",
  );
  assert(
    (await announcer.getAttribute("role")) === "status" &&
      (await announcer.getAttribute("aria-live")) === "polite" &&
      (await announcer.getAttribute("aria-atomic")) === "true",
    "current-converter/ai: persistent screen-reader announcer is missing",
  );
  assert(
    (await loading.getAttribute("aria-hidden")) === "true",
    "current-converter/ai: visual loading indicator must not duplicate the live announcement",
  );

  const waitForExplanation = (promptId) =>
    page.waitForResponse((response) => {
      if (
        response.request().method() !== "POST" ||
        new URL(response.url()).pathname !== "/conversion/explain/"
      ) {
        return false;
      }
      const body = response.request().postData() ?? "";
      return new URLSearchParams(body).get("prompt_id") === promptId;
    });

  const viewport = page.viewportSize();
  const exerciseCancellation = BROWSER_SCOPE === "full" && viewport?.width === 1440;
  let cancellationConsoleStart = null;

  if (exerciseCancellation) {
    cancellationConsoleStart = consoleErrors.length;
    // The test answer can arrive within one frame. Hold it, so the waiting state is there to see.
    await page.route(
      "**/conversion/explain/",
      async (route) => {
        await new Promise((done) => setTimeout(done, 1500));
        // The second question has cancelled this request by then.
        await route.continue().catch(() => {});
      },
      { times: 1 },
    );
    await ratePrompt.click();
    await page.waitForFunction(
      () =>
        document.getElementById("conversion-explanation-region")?.getAttribute("aria-busy") ===
        "true",
    );
    await page.waitForFunction(() =>
      document
        .getElementById("explanation-announcer")
        ?.textContent?.includes("Generating explanation: What does this rate mean?"),
    );
    assert(await ratePrompt.isDisabled(), "current-converter/ai: active prompt was not disabled");
    assert(
      !(await paymentPrompt.isDisabled()),
      "current-converter/ai: replacement prompt was incorrectly disabled",
    );
    assert(
      await loading.isVisible(),
      "current-converter/ai: loading indicator did not become visible",
    );

    const paymentResponsePromise = waitForExplanation("payment_difference");
    await paymentPrompt.click();
    const paymentResponse = await paymentResponsePromise;
    assert(
      paymentResponse.status() === 200,
      `current-converter/ai: timeout fallback returned ${paymentResponse.status()}`,
    );
  } else {
    await paymentPrompt.focus();
    assert(
      (await page.evaluate(() => document.activeElement?.getAttribute("value"))) ===
        "payment_difference",
      "current-converter/ai: payment quick prompt could not receive keyboard focus",
    );
    const paymentResponsePromise = waitForExplanation("payment_difference");
    await page.keyboard.press("Enter");
    const paymentResponse = await paymentResponsePromise;
    assert(
      paymentResponse.status() === 200,
      `current-converter/ai: timeout fallback returned ${paymentResponse.status()}`,
    );
  }

  await region.getByText("Built-in explanation", { exact: true }).waitFor();
  const fallbackText = await region.innerText();
  assert(
    fallbackText.includes("Why might my bank or card differ?") &&
      fallbackText.includes("Choose the same question again to retry"),
    `current-converter/ai: timeout fallback/retry copy mismatch: ${JSON.stringify(fallbackText)}`,
  );
  assert(
    (await region.getAttribute("aria-busy")) === "false" &&
      (await region.getAttribute("data-ai-pending-requests")) === "0",
    "current-converter/ai: explanation region stayed busy after fallback",
  );
  await page.waitForFunction(() =>
    document
      .getElementById("explanation-announcer")
      ?.textContent?.includes("Built-in explanation ready. Live AI is unavailable."),
  );
  assert(
    await page.evaluate(() =>
      document.activeElement?.matches("#conversion-explanation-region [data-ai-explanation-focus]"),
    ),
    "current-converter/ai: fallback result did not receive focus",
  );
  assert(
    (await page.locator("#current-conversion-result .qa-result__output").innerText()) ===
      resultAmountBefore,
    "current-converter/ai: fallback changed the deterministic conversion result",
  );

  if (exerciseCancellation) {
    await page.waitForTimeout(300);
    assert(
      (await region.innerText()).includes("Why might my bank or card differ?"),
      "current-converter/ai: superseded request overwrote the replacement fallback",
    );
    consumeExpectedConsoleErrors(consoleErrors, cancellationConsoleStart ?? consoleErrors.length, {
      label: "current-converter/ai cancellation",
      expected: ["htmx:afterRequest", "htmx:sendAbort"],
    });
  }

  await ratePrompt.focus();
  assert(
    (await page.evaluate(() => document.activeElement?.getAttribute("value"))) === "rate_meaning",
    "current-converter/ai: rate quick prompt could not receive keyboard focus",
  );
  const rateResponsePromise = waitForExplanation("rate_meaning");
  await page.keyboard.press("Enter");
  const rateResponse = await rateResponsePromise;
  assert(
    rateResponse.status() === 200,
    `current-converter/ai: generated explanation returned ${rateResponse.status()}`,
  );
  await region.getByText("AI explanation", { exact: true }).waitFor();
  const generatedText = (await region.textContent()) ?? "";
  assert(
    generatedText.includes("What does this rate mean?") &&
      generatedText.includes("What matters most") &&
      generatedText.includes("Watch out for") &&
      generatedText.includes("Next step"),
    `current-converter/ai: structured generated answer mismatch: ${JSON.stringify(generatedText)}`,
  );
  await page.waitForFunction(() =>
    document
      .getElementById("explanation-announcer")
      ?.textContent?.includes("AI explanation ready."),
  );
  assert(
    await page.evaluate(() =>
      document.activeElement?.matches("#conversion-explanation-region [data-ai-explanation-focus]"),
    ),
    "current-converter/ai: generated result did not receive focus",
  );
  assert(
    (await region.getAttribute("aria-busy")) === "false" &&
      (await region.getAttribute("data-ai-pending-requests")) === "0",
    "current-converter/ai: generated explanation left the region busy",
  );
  assert(
    (await page.locator("#current-conversion-result .qa-result__output").innerText()) ===
      resultAmountBefore,
    "current-converter/ai: generated explanation changed the deterministic conversion result",
  );

  if (exerciseCancellation) {
    const consoleErrorStart = consoleErrors.length;
    await page.route("**/conversion/explain/", (route) => route.abort("failed"), { times: 1 });
    await ratePrompt.click();
    await page
      .getByText(
        "The explanation request could not be completed. Choose the question again to retry.",
        { exact: true },
      )
      .waitFor();
    assert(
      (await region.getAttribute("aria-busy")) === "false",
      "current-converter/ai: transport failure left the region busy",
    );
    await page.waitForFunction(() =>
      document
        .getElementById("explanation-announcer")
        ?.textContent?.includes("Explanation request failed."),
    );
    assert(
      (await clientStatus.getAttribute("tabindex")) === "-1" &&
        (await page.evaluate(() => document.activeElement?.id)) === "explanation-client-status",
      "current-converter/ai: transport failure status did not receive focus",
    );

    const recoveryResponsePromise = waitForExplanation("rate_meaning");
    await ratePrompt.click();
    const recoveryResponse = await recoveryResponsePromise;
    assert(
      recoveryResponse.status() === 200,
      `current-converter/ai: retry after transport failure returned ${recoveryResponse.status()}`,
    );
    await region.getByText("AI explanation", { exact: true }).waitFor();
    assert(
      (await clientStatus.textContent())?.trim() === "",
      "current-converter/ai: retry did not clear the transport failure message",
    );
    await page.waitForTimeout(50);
    consumeExpectedConsoleErrors(consoleErrors, consoleErrorStart, {
      label: "current-converter/ai intentional transport failure",
      expected: [
        "htmx:afterRequest",
        "htmx:sendAbort",
        "htmx:sendError",
        "Failed to load resource: net::ERR_FAILED",
      ],
      requireEvidence: true,
    });
  }

  await assertAxe(page, "current-converter/ai-explanation");
}
/** Follow a next-step link: the collapsed tool behind it must open by itself. */
/** The lines below a result start closed; a person opens the one they want by its name. */
async function openLine(page, name) {
  const line = page.locator("details.qa-planning-tool", {
    has: page.locator("summary").getByText(name, { exact: true }),
  });
  await line.first().waitFor();
  if ((await line.first().getAttribute("open")) === null)
    await line.first().locator("summary").first().click();
  return line.first();
}

async function openPlanningTool(page, kind) {
  const [name, id] =
    kind === "payment"
      ? ["Card and ATM fees", "#payment-estimate-region"]
      : ["Daily budget", "#budget-interpretation-region"];
  const region = page.locator(id);
  assert(!(await region.isVisible()), `current-converter: ${kind} tool did not start collapsed`);
  await openLine(page, name);
  await region.waitFor({ state: "visible" });
}

/** Every tool is built the same way: the question, the fields, and the answer right below them. */
const TOOL_ANSWERS = {
  enough: "#enough-answer",
  "usual-day": "#usual-day-sum-title",
  "money-feel": "#money-feel-rule-title",
  "where-further": "#where-answer",
  "where-dearer": "#where-answer",
  "where-working-time": "#where-answer",
  "time-machine": "#time-machine-title",
  "trip-in-year": "#trip-in-year-title",
  "life-in-money": "#life-title",
  "family-sum": "#keepsake-title",
};

async function assertToolBuild(page, name, viewport) {
  const build = await page.evaluate((selector) => {
    const box = (element) => element?.getBoundingClientRect();
    const form = box(document.querySelector(".qa-tool-form"));
    const answer = box(document.querySelector(selector));
    return {
      forms: document.querySelectorAll(".qa-tool-form").length,
      heading: Boolean(box(document.querySelector("main h1"))?.top < (form?.top ?? 0)),
      formTop: form ? form.top + window.scrollY : Number.NaN,
      gap: form && answer ? answer.top - form.bottom : Number.NaN,
    };
  }, TOOL_ANSWERS[name]);
  // A picture may stand over the answer, but nothing else to read comes between it and the fields.
  assert(
    build.forms === 1 && build.heading && build.formTop < 420 && build.gap > 0 && build.gap < 420,
    `${name}/${viewport}: the fields must stand on top and the answer right below: ${JSON.stringify(build)}`,
  );
}

/** The Culture button of a country opens its own story where the person is looking. */
async function assertCultureButtons(page) {
  const buttons = page.locator("[data-culture-open]");
  assert((await buttons.count()) === 2, "current-converter: a country has no Culture button");
  for (const button of await buttons.all()) {
    const box = await button.boundingBox();
    assert(box && box.height >= 44, "current-converter: a Culture button is hidden or too small");
  }

  const panel = page.locator("[data-culture-panel]");
  const told = [];
  for (const button of await buttons.all()) {
    await button.click();
    await panel.locator(".qa-culture__stories").waitFor();
    if (told.length === 0) {
      const guess = panel.locator(".qa-culture__guess");
      assert(
        !(await guess.locator(".qa-culture__answer").isVisible()),
        "current-converter: the price is told before the guess",
      );
      await guess.locator("label").first().click();
      await guess.locator(".qa-culture__answer").waitFor();
    }
    const box = await panel.boundingBox();
    const height = await page.evaluate(() => innerHeight);
    assert(box && box.y >= 0 && box.y < height / 2, "current-converter: Culture opened off screen");
    assert(
      !(await page.locator("#conversion-loading").isVisible()),
      "current-converter: opening a story claims that the rate is updating",
    );
    told.push(await panel.locator("h3").first().innerText());
    if (told.length === 1) await assertAxe(page, "current-converter/culture-panel");
    await page.keyboard.press("Escape");
    assert(!(await panel.isVisible()), "current-converter: Escape did not close Culture");
    assert(
      await button.evaluate((element) => element === document.activeElement),
      "current-converter: focus did not return to the Culture button",
    );
  }
  assert(told[0] !== told[1], `current-converter: both countries tell the same: ${told[0]}`);
}

/** A new answer works from its first instant: a choice made then neither reloads nor gets lost. */
async function assertChoiceAtTheInstantOfAnswer(page) {
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  await page.evaluate(() => {
    window.sameVisit = true;
    const choose = (event) => {
      if (event.target.id !== "converter-panel") return;
      document.removeEventListener("htmx:afterSwap", choose);
      queueMicrotask(() => document.getElementById("id_rate_mode_1").click());
    };
    document.addEventListener("htmx:afterSwap", choose);
  });
  await page.locator(".qa-primary-button").click();
  await page.waitForURL(/\/historical-rates\/\?/);
  await page.locator("#current-conversion-result .qa-rate-meta__date").waitFor();
  assert(
    await page.evaluate(() => window.sameVisit === true),
    "current-converter: a choice made as the answer arrived loaded the whole page again",
  );
}

async function assertCurrentConverterFlow(page, consoleErrors) {
  const waitForPost = () =>
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" && new URL(response.url()).pathname === "/",
    );

  await page.locator("#id_amount").fill("-1");
  const invalidSubmit = waitForPost();
  await page.locator(".qa-primary-button").click();
  const invalidSubmitResponse = await invalidSubmit;
  assert(
    invalidSubmitResponse.status() === 422,
    `current-converter: invalid submit returned ${invalidSubmitResponse.status()} instead of 422`,
  );
  await page.getByText("Enter zero or a positive amount.").waitFor();
  // A single mistake must be on screen and focused, or Convert looks like it did nothing.
  await page
    .waitForFunction(() => {
      const box = document.getElementById("amount-error")?.getBoundingClientRect();
      return (
        document.activeElement?.id === "id_amount" &&
        box !== undefined &&
        box.top >= 0 &&
        box.bottom <= window.innerHeight
      );
    })
    .catch(async () => {
      const seen = await page.evaluate(() => {
        const box = document.getElementById("amount-error")?.getBoundingClientRect();
        const focused = document.activeElement;
        return `focus on ${focused?.id || focused?.tagName}, message from ${box?.top} to ${box?.bottom} of ${window.innerHeight}`;
      });
      throw new Error(`current-converter: a wrong sum is not focused and on screen: ${seen}`);
    });

  // The rate under the sums may answer before a slow Convert. The mistake is still focused.
  await page.locator("#id_amount").fill("-2");
  await page.route("**/", async (route) => {
    if (route.request().method() === "POST") await new Promise((done) => setTimeout(done, 900));
    await route.continue();
  });
  const slowSubmit = waitForPost();
  await page.locator(".qa-primary-button").click();
  await slowSubmit;
  await page.unroute("**/");
  await page
    .waitForFunction(() => document.activeElement?.id === "id_amount")
    .catch(() => {
      throw new Error(
        "current-converter: a rate that answered first took the focus from the mistake",
      );
    });

  await page.locator("#id_source_currency").evaluate((element) => {
    if (!(element instanceof HTMLSelectElement)) {
      throw new Error("Expected source currency control to be a select");
    }
    element.value = "";
  });
  await page.locator("#id_destination_currency").evaluate((element) => {
    if (!(element instanceof HTMLSelectElement)) {
      throw new Error("Expected destination currency control to be a select");
    }
    element.value = "";
  });
  const multipleInvalidSubmit = waitForPost();
  await page.locator(".qa-primary-button").click();
  const multipleInvalidSubmitResponse = await multipleInvalidSubmit;
  assert(
    multipleInvalidSubmitResponse.status() === 422,
    `current-converter: multiple-error submit returned ${multipleInvalidSubmitResponse.status()} instead of 422`,
  );
  await page.locator("#conversion-error-summary").waitFor();
  const validationFocusId = await page.evaluate(() => document.activeElement?.id ?? "");
  assert(
    validationFocusId === "conversion-error-summary",
    `current-converter: expected focus on validation summary, got ${validationFocusId}`,
  );

  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });

  // Real Payment Estimate is a separate progressive surface: it must use the
  // trusted conversion snapshot, render validation errors, and never mark the
  // successful conversion itself as failed.
  await page.locator("#id_amount").fill("100");
  await Promise.all([waitForPost(), page.locator(".qa-primary-button").click()]);
  await page.getByRole("heading", { name: "What does this money mean there?" }).waitFor();

  // A long result is inserted above the footer. Convert must land on the answer, not past it.
  await page.waitForFunction(() => {
    const result = document.getElementById("current-conversion-result");
    const top = result?.getBoundingClientRect().top ?? Number.NaN;
    return top >= 0 && top < window.innerHeight / 2;
  });

  // The sum is said once, and "Is it enough?" answers on the same plate.
  const plate = page.locator("#conversion-result-region .qa-note-plate");
  assert(
    (await plate.count()) === 1 &&
      (await plate.locator(".qa-result__amounts").count()) === 1 &&
      (await plate.locator(".qa-enough-short").count()) === 1,
    "current-converter: the result must be one plate with the sum and the answer on it",
  );
  const lines = page.locator("[data-result-more] > details");
  assert(
    (await lines.count()) >= 5 && (await page.locator("[data-result-more] > [open]").count()) === 0,
    "current-converter: the lines below the answers must start closed",
  );
  for (const line of await lines.locator("> summary").all()) {
    assert(
      (await line.locator("h3").innerText()).trim() &&
        (await line.locator("span").innerText()).trim(),
      "current-converter: a closed line has to say something already",
    );
  }
  await assertCultureButtons(page);
  await assertAiExplanationReliability(page, consoleErrors);

  const shareHref = await page
    .getByRole("link", { name: "Share conversion", exact: true })
    .getAttribute("href");
  assert(shareHref, "conversion-share/e2e: Share conversion link is missing");
  const shareUrl = new URL(shareHref, BASE_URL);
  assert(
    shareUrl.pathname === "/share/conversion/" && shareUrl.searchParams.has("snapshot"),
    `conversion-share/e2e: malformed share URL ${shareHref}`,
  );
  // Provider attribution lives one tap away from the rate, and must really open.
  await page.getByText("Source details", { exact: true }).click();
  const converterProvider = (
    await page
      .locator(".qa-rate-meta__facts > div")
      .filter({ hasText: "Provider" })
      .first()
      .locator("dd")
      .innerText()
  ).trim();
  const sharePage = await page.context().newPage();
  const shareConsoleErrors = [];
  sharePage.on("console", (message) => {
    if (message.type() === "error") shareConsoleErrors.push(message.text());
  });
  try {
    const shareResponse = await sharePage.goto(shareUrl.toString(), { waitUntil: "networkidle" });
    assert(
      shareResponse?.ok(),
      `conversion-share/e2e: share page failed with ${shareResponse?.status() ?? "no response"}`,
    );
    await sharePage.getByRole("heading", { name: /100 EUR → 17\s450 JPY/, level: 1 }).waitFor();
    await sharePage
      .getByText("keeps the rate of that day and does not change", { exact: false })
      .waitFor();
    await sharePage.getByText("Rate of", { exact: true }).waitFor();
    const shareProvider = (
      await sharePage
        .locator(".qa-context-facts > div")
        .filter({ hasText: "Source" })
        .first()
        .locator("dd")
        .innerText()
    )
      .split(", read ")[0]
      .trim();
    assert(
      shareProvider && converterProvider.includes(shareProvider),
      `conversion-share/e2e: provider attribution drifted: converter=${converterProvider}, share=${shareProvider}`,
    );
    const image = sharePage.locator(".qa-share-preview__image");
    await image.waitFor();
    await sharePage.waitForFunction(() => {
      const element = document.querySelector(".qa-share-preview__image");
      return element instanceof HTMLImageElement && element.complete && element.naturalWidth > 0;
    });
    await assertNoHorizontalOverflow(sharePage, "conversion-share/e2e");
    await assertAxe(sharePage, "conversion-share/e2e");
    assert(
      shareConsoleErrors.length === 0,
      `conversion-share/e2e: console errors: ${shareConsoleErrors.join(" | ")}`,
    );
  } finally {
    await sharePage.close();
  }

  const waitForPaymentEstimate = () =>
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/payment/estimate/",
    );

  // The answer comes first: one row per kind of purchase, each place with its own price.
  const everydayRows = page.locator(".qa-place-value__rows > li");
  assert(
    (await everydayRows.count()) >= 1 &&
      (await everydayRows.first().locator("[data-value-side='source']").count()) === 1 &&
      (await everydayRows.first().locator("[data-value-side='destination']").count()) === 1,
    "current-converter: everyday value does not pair the two places",
  );
  await assertLookNext(page);
  await openPlanningTool(page, "payment");

  const paymentEstimateForm = page.locator(".qa-payment-estimate__form");
  const paymentEstimateToken = await paymentEstimateForm
    .locator('input[name="payment_estimate_token"]')
    .inputValue();
  assert(
    paymentEstimateToken.length > 40 && paymentEstimateToken.split(":").length >= 3,
    `current-converter: payment estimate token is missing or malformed in DOM; length=${paymentEstimateToken.length}`,
  );
  const postedPaymentToken = await paymentEstimateForm.evaluate((form) => {
    if (!(form instanceof HTMLFormElement)) return "";
    return String(new FormData(form).get("payment_estimate_token") ?? "");
  });
  assert(
    postedPaymentToken === paymentEstimateToken,
    "current-converter: payment estimate token is not included in form data",
  );

  // Exercise both parser branches explicitly. A three-digit fractional form
  // such as 1.001 is intentionally treated as ambiguous before precision
  // validation, while 1.0001 is unambiguously a too-precise EUR amount.
  await page.locator("#id_fx_markup_percent").fill("2");
  await page.locator("#id_source_fixed_fee").fill("1.001");
  await page.locator("#id_destination_fixed_fee").fill("0");
  const ambiguousEstimate = waitForPaymentEstimate();
  await page.getByRole("button", { name: "Calculate estimate" }).click();
  const ambiguousEstimateResponse = await ambiguousEstimate;
  assert(
    ambiguousEstimateResponse.status() === 422,
    `current-converter: ambiguous payment estimate returned ${ambiguousEstimateResponse.status()} instead of 422`,
  );
  const ambiguousEstimateBody = await ambiguousEstimateResponse.text();
  assert(
    ambiguousEstimateBody.includes(
      "This amount is ambiguous. Enter it without thousands separators.",
    ),
    `current-converter: ambiguous payment-estimate response omitted parser error; body=${ambiguousEstimateBody.slice(0, 800)}`,
  );
  const ambiguousFeeError = page.locator("#source_fixed_fee-error");
  await ambiguousFeeError.waitFor();
  assert(
    (await ambiguousFeeError.textContent())?.includes(
      "This amount is ambiguous. Enter it without thousands separators.",
    ),
    "current-converter: ambiguous payment-estimate error did not render into the target region",
  );
  assert(
    await page.locator("[data-previous-result-note]").isHidden(),
    "current-converter: payment-estimate validation incorrectly marked the conversion as failed",
  );

  await page.locator("#id_source_fixed_fee").fill("1.0001");
  const precisionEstimate = waitForPaymentEstimate();
  await page.getByRole("button", { name: "Calculate estimate" }).click();
  const precisionEstimateResponse = await precisionEstimate;
  assert(
    precisionEstimateResponse.status() === 422,
    `current-converter: over-precise payment estimate returned ${precisionEstimateResponse.status()} instead of 422`,
  );
  await page.getByText("This currency supports at most 2 decimal places.").waitFor();
  assert(
    await page.locator("[data-previous-result-note]").isHidden(),
    "current-converter: payment-estimate precision error incorrectly marked the conversion as failed",
  );

  await page.locator("#id_fx_markup_percent").fill("2");
  await page.locator("#id_source_fixed_fee").fill("1");
  await page.locator("#id_destination_fixed_fee").fill("220");
  const validEstimate = waitForPaymentEstimate();
  await page.getByRole("button", { name: "Calculate estimate" }).click();
  const validEstimateResponse = await validEstimate;
  assert(
    validEstimateResponse.status() === 200,
    `current-converter: payment estimate returned ${validEstimateResponse.status()} instead of 200`,
  );
  await page
    .locator(".qa-payment-estimate__result > div > .qa-foundation-kicker")
    .filter({ hasText: /^Estimated destination value$/ })
    .waitFor();
  await page
    .getByText("This is a scenario estimate, not a bank/card/ATM quote.", {
      exact: false,
    })
    .waitFor();
  await assertAxe(page, "current-converter/payment-estimate");

  // Carry the exact signed payment assumptions into Budget Interpretation.
  // The browser never recalculates financial state: it forwards the server-built
  // capability token and the budget endpoint rebuilds the trusted context.
  const paymentBudgetHandoff = page.getByRole("button", {
    name: "Plan with this estimate",
    exact: true,
  });
  await paymentBudgetHandoff.waitFor();
  const paymentBudgetResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/budget/interpret/",
  );
  await paymentBudgetHandoff.click();
  const paymentBudgetResponse = await paymentBudgetResponsePromise;
  assert(
    paymentBudgetResponse.status() === 200,
    `current-converter: payment→budget handoff returned ${paymentBudgetResponse.status()} instead of 200`,
  );
  await page.getByText("Payment-adjusted estimate", { exact: false }).first().waitFor();
  await page.getByText("Without fees:", { exact: false }).waitFor();

  // Budget interpretation is a separate deterministic progressive surface. It
  // must carry a signed Money Context scope, keep its assumptions explicit,
  // and leave the successful conversion untouched.
  const budgetForm = page.locator(".qa-budget-interpretation__form");
  await budgetForm.waitFor();
  const budgetContextToken = await budgetForm
    .locator('input[name="budget_context_token"]')
    .inputValue();
  const paymentBudgetToken = await budgetForm
    .locator('input[name="payment_budget_token"]')
    .inputValue();
  assert(
    budgetContextToken.length > 40 && budgetContextToken.split(":").length >= 3,
    `current-converter: budget context token is missing or malformed; length=${budgetContextToken.length}`,
  );
  assert(
    paymentBudgetToken.length > 40,
    `current-converter: payment-adjusted budget handoff token is missing; length=${paymentBudgetToken.length}`,
  );

  const waitForBudgetInterpretation = () =>
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/budget/interpret/",
    );

  await budgetForm.locator("#id_duration_days").fill("5");
  await budgetForm.locator("#id_travelers").fill("1");
  const budgetFormValidity = await budgetForm.evaluate((form) => {
    if (!(form instanceof HTMLFormElement)) {
      throw new Error("Expected budget interpretation surface to be a form");
    }
    const invalidControls = Array.from(form.elements)
      .filter((control) => control instanceof HTMLElement && "checkValidity" in control)
      .filter((control) => !control.checkValidity())
      .map((control) => ({
        id: control.id,
        name: control.getAttribute("name"),
        value: "value" in control ? String(control.value) : "",
        validationMessage: "validationMessage" in control ? String(control.validationMessage) : "",
      }));
    return { valid: form.checkValidity(), invalidControls };
  });
  assert(
    budgetFormValidity.valid,
    `current-converter: budget form is blocked by native validation before submit: ${JSON.stringify(budgetFormValidity.invalidControls)}`,
  );
  const budgetResponsePromise = waitForBudgetInterpretation();
  await budgetForm.getByRole("button", { name: "Add up my day" }).click();
  const budgetResponse = await budgetResponsePromise;
  assert(
    budgetResponse.status() === 200,
    `current-converter: budget interpretation returned ${budgetResponse.status()} instead of 200`,
  );
  await page.getByText("your basket", { exact: false }).waitFor();
  await page.getByText("not a full trip-cost forecast", { exact: false }).waitFor();
  await page.getByRole("link", { name: "Sign in to save", exact: true }).waitFor();
  assert(
    (await page.locator('form[action="/saved/scenarios/budget/create/"]').count()) === 0,
    "current-converter: anonymous budget interpretation exposed an account-save form",
  );
  assert(
    await page.locator("[data-previous-result-note]").isHidden(),
    "current-converter: budget interpretation incorrectly marked the conversion as failed",
  );
  await assertAxe(page, "current-converter/budget-interpretation");

  const budgetAiRegion = page.locator("#budget-explanation-region");
  const budgetAiPrompt = page.getByRole("button", { name: "Explain this budget", exact: true });
  await budgetAiPrompt.waitFor();
  const budgetResultBeforeAi = await page.locator(".qa-budget-interpretation__result").innerText();
  const budgetAiResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/budget/explain/",
  );
  await budgetAiPrompt.click();
  const budgetAiResponse = await budgetAiResponsePromise;
  assert(
    budgetAiResponse.status() === 200,
    `current-converter/budget-ai: explanation returned ${budgetAiResponse.status()}`,
  );
  await budgetAiRegion.locator('[data-ai-generated="true"]').waitFor();
  assert(
    (await budgetAiRegion.getAttribute("aria-busy")) === "false" &&
      (await budgetAiRegion.getAttribute("data-ai-pending-requests")) === "0",
    "current-converter/budget-ai: explanation region did not return to idle state",
  );
  assert(
    await page.evaluate(() =>
      document.activeElement?.matches("#budget-explanation-region [data-ai-explanation-focus]"),
    ),
    "current-converter/budget-ai: swapped explanation did not receive focus",
  );
  assert(
    (await page.locator(".qa-budget-interpretation__result").innerText()) === budgetResultBeforeAi,
    "current-converter/budget-ai: explanation changed the deterministic budget result",
  );
  assert(
    !/cheapest|winner|best value|more affordable|less affordable/i.test(
      (await budgetAiRegion.innerText()) ?? "",
    ),
    "current-converter/budget-ai: explanation introduced ranking or affordability language",
  );
  await budgetAiRegion.getByText("Facts used", { exact: false }).waitFor();
  await assertAxe(page, "current-converter/budget-ai");

  await page.evaluate((key) => localStorage.removeItem(key), LOCAL_STATE_KEY);
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });

  await page.locator("#source-picker-trigger").click();
  const sourceDialog = page.locator('[data-picker-dialog="source"]');
  const viewport = page.viewportSize();
  if (viewport && viewport.width <= 480) {
    await waitForFinishedMotion(page, "current-converter/country-window");
    const dialogBox = await sourceDialog.boundingBox();
    assert(
      dialogBox &&
        dialogBox.x <= 1 &&
        dialogBox.y <= 1 &&
        Math.abs(dialogBox.width - viewport.width) <= 2 &&
        Math.abs(dialogBox.height - viewport.height) <= 2,
      "current-converter/mobile: picker must use the full viewport",
    );
  }

  const search = page.locator("#source-picker-search");
  await page.locator("#source-picker-listbox").waitFor();
  await page.waitForFunction(() => {
    const first = document.querySelector("#source-picker-listbox [data-picker-option]");
    return (
      first?.getAttribute("data-country-code") === "FI" &&
      first?.getAttribute("data-currency-code") === "EUR" &&
      first.getAttribute("aria-current") === "true"
    );
  });
  await search.fill("JPY");
  await page.locator("#source-picker-listbox").waitFor();
  await page.waitForFunction(() => {
    const list = document.querySelector("#source-picker-listbox");
    if (!(list instanceof HTMLElement) || list.dataset.commitWired !== "true") return false;
    const options = Array.from(list.querySelectorAll("[data-picker-option]"));
    return (
      options.length === 2 &&
      options[0]?.getAttribute("data-country-code") === "" &&
      options[0]?.getAttribute("data-currency-code") === "JPY" &&
      options[1]?.getAttribute("data-country-code") === "JP" &&
      options[1]?.getAttribute("data-currency-code") === "JPY"
    );
  });
  await search.press("ArrowDown");
  await search.press("ArrowDown");
  await search.press("Enter");
  await page.locator('[data-picker-dialog="source"]').waitFor({ state: "hidden" });
  assert(
    (await page.locator("#id_source_country").inputValue()) === "JP" &&
      (await page.locator("#id_source_currency").inputValue()) === "JPY",
    "current-converter: Japan/JPY picker selection did not commit",
  );

  await page.locator("#id_amount").fill("12");
  await Promise.all([waitForPost(), page.locator(".qa-primary-button").click()]);
  await page.locator("#current-conversion-result").waitFor();

  await page.getByText("Source details", { exact: true }).click();
  const resultText = await page.locator("#current-conversion-result").innerText();
  assert(resultText.includes("12 JPY"), "current-converter: same-currency input is missing");
  assert(
    resultText.includes("Exact same-currency rate"),
    "current-converter: same-currency provenance is missing",
  );
  const identitySummary = page.locator("#current-conversion-result .qa-result-summary");
  await identitySummary.waitFor();
  const identitySummaryText = await identitySummary.innerText();
  const identitySummaryKind = await identitySummary.getAttribute("data-summary-kind");
  const identitySummaryKicker = await identitySummary
    .locator(".qa-foundation-kicker")
    .textContent();
  assert(
    identitySummaryKind === "identity" &&
      identitySummaryKicker?.trim() === "At a glance" &&
      identitySummaryText.includes("No exchange-rate lookup is needed") &&
      identitySummaryText.includes("exact 1:1"),
    `current-converter: deterministic smart summary mismatch: kind=${identitySummaryKind}, kicker=${JSON.stringify(identitySummaryKicker)}, text=${JSON.stringify(identitySummaryText)}`,
  );
  assert(
    new URL(page.url()).searchParams.get("convert") === "1",
    "current-converter: successful HTMX conversion did not push a bookmarkable URL",
  );
  await page.waitForFunction(() =>
    document.getElementById("conversion-announcer")?.textContent?.includes("12 JPY"),
  );
  assert(
    (await page.locator("#conversion-announcer").count()) === 1,
    "current-converter: expected exactly one persistent conversion announcer",
  );
  assert(
    (await page.locator('#conversion-announcer[role="status"][aria-live="polite"]').count()) === 1,
    "current-converter: expected one persistent conversion result live region",
  );
  assert(
    (await page.locator('#conversion-result-region .qa-visually-hidden[role="status"]').count()) ===
      0,
    "current-converter: swapped result markup contains a duplicate hidden result announcer",
  );

  const localContextDisclosure = page.locator("#local-context-details");
  await localContextDisclosure.waitFor();
  await localContextDisclosure.getByText("More about money in Japan", { exact: true }).click();
  await page.getByRole("link", { name: "Everyday value" }).waitFor();
  await page.getByRole("link", { name: "Payment context" }).waitFor();
  await page.getByRole("heading", { name: /What does this amount mean in/ }).waitFor();
  await page.getByText("How fresh this is", { exact: true }).waitFor();

  const exploreLabels = (await page.locator(".qa-explore-nav a").allTextContents()).map((label) =>
    label.trim(),
  );
  assert(
    JSON.stringify(exploreLabels) ===
      JSON.stringify(["Everyday value", "Payment context", "Money & culture"]),
    `current-converter: Explore must expose exactly the three contextual paths, got ${JSON.stringify(exploreLabels)}`,
  );

  const postResultHierarchy = await page.evaluate(() => {
    const result = document.querySelector("#current-conversion-result");
    const destinationContext = document.querySelector(".qa-destination-context");
    const story = document.querySelector("[data-money-story]");
    const historical = document.querySelector("#historical-trend-entry-title");
    const save = document.querySelector(".qa-local-save-control");
    const precedes = (first, second) =>
      Boolean(
        first &&
          second &&
          (first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0,
      );

    return {
      complete: Boolean(result && destinationContext && save),
      resultBeforeContext: precedes(result, destinationContext),
      contextBeforeSave: precedes(destinationContext, save),
      storyBeforeSave: story ? precedes(story, save) : true,
      historicalBeforeSave: historical ? precedes(historical, save) : true,
    };
  });
  assert(
    postResultHierarchy.complete &&
      postResultHierarchy.resultBeforeContext &&
      postResultHierarchy.contextBeforeSave &&
      postResultHierarchy.storyBeforeSave &&
      postResultHierarchy.historicalBeforeSave,
    `current-converter: post-result hierarchy drifted: ${JSON.stringify(postResultHierarchy)}`,
  );

  // On a phone the plates keep clear of the swap control, so both photographs stay in sight.
  const covered = await page.evaluate(() => {
    const pair = document.querySelector(".qa-workspace__pair");
    const swap = document.querySelector("#swap-contexts")?.getBoundingClientRect();
    if (!pair || !swap || innerWidth >= 600) return false;
    const plates = [...pair.querySelectorAll(".qa-country-plate")];
    const tops = plates.map((plate) => plate.getBoundingClientRect().top);
    const sideBySide =
      Math.abs(plates[0].getBoundingClientRect().left - plates[1].getBoundingClientRect().left) >
      40;
    return sideBySide && Math.min(...tops) < swap.bottom;
  });
  assert(!covered, "current-converter: a country plate covers the swap control on a phone");

  assert(
    (await page.locator("#money-culture-story-slot[aria-live]").count()) === 0 &&
      (await page.locator("#historical-trend-slot[aria-live]").count()) === 0,
    "current-converter: large progressive fragments must not be live regions",
  );
  await localContextDisclosure.getByText("Cup of coffee", { exact: true }).waitFor();
  await localContextDisclosure.getByText("Tokyo Metro regular ticket", { exact: true }).waitFor();
  await localContextDisclosure.getByRole("heading", { name: "Paying in Japan" }).waitFor();

  const destinationMedia = page.locator(".qa-destination-context [data-media-role]");
  if ((await destinationMedia.count()) > 0) {
    for (const mediaRole of await destinationMedia.all()) {
      const image = mediaRole.locator(".qa-media__image");
      await image.waitFor();
      assert(
        Number(await image.getAttribute("width")) > 0 &&
          Number(await image.getAttribute("height")) > 0,
        "current-converter/media: managed photography lost intrinsic dimensions",
      );
      const frame = mediaRole.locator(".qa-media__frame");
      assert(
        (await frame.count()) === 1,
        "current-converter/media: reviewed photography lost its reserved aspect-ratio frame",
      );
      const caption = mediaRole.locator(".qa-media__caption");
      if ((await caption.count()) === 1) {
        assert(
          (await caption.locator("a[href^='https://']").count()) > 0,
          "current-converter/media: visible media provenance lost its HTTPS source/licence link",
        );
      }
    }
  }

  await page.waitForFunction((key) => {
    const raw = localStorage.getItem(key);
    if (!raw) return false;
    const parsed = JSON.parse(raw);
    return parsed.version === 1 && parsed.recent?.length === 1;
  }, LOCAL_STATE_KEY);
  await page.getByRole("button", { name: "Save pair" }).click();
  await page.getByRole("button", { name: "Remove saved pair" }).waitFor();
  const savedState = await page.evaluate(
    (key) => JSON.parse(localStorage.getItem(key) ?? "{}"),
    LOCAL_STATE_KEY,
  );
  assert(
    savedState.favourites?.length === 1,
    "current-converter: favourite was not stored locally",
  );
  assert(
    savedState.recent?.length === 1,
    "current-converter: successful conversion was not recorded once",
  );
  assert(savedState.recent[0]?.amount === "12", "current-converter: recent amount is incorrect");
  assert(
    savedState.recent[0]?.sourceCountry === "JP",
    "current-converter: recent source context is incorrect",
  );
  await assertAxe(page, "current-converter/result");

  const waitForStory = page.waitForResponse(
    (response) =>
      response.request().method() === "GET" && new URL(response.url()).pathname === "/story/",
  );
  const told = await page.locator("#money-culture-entry-title").innerText();
  await openLine(page, "The yen");
  await page.getByRole("link", { name: "More about this money" }).click();
  await waitForStory;
  await page.locator(".qa-story-surface").waitFor();
  const storyText = await page.locator(".qa-story-surface").innerText();
  assert(
    storyText.includes("The yen") && storyText.includes("The beginning"),
    `current-converter: the story of the money did not open under the result: ${storyText.slice(0, 400)}`,
  );
  assert(!storyText.includes(told), "current-converter: the same story is told twice");
  assert(
    (await page.locator(".qa-story-surface a[href^='https://']").count()) > 0,
    "current-converter: story source links are missing",
  );
  await assertAxe(page, "current-converter/story");

  await page.locator("#id_rate_mode_1").check();
  // The full answer is open, so it follows every change of the date.
  for (const [list, value] of [
    ["#id_year", "1998"],
    ["#id_month", "6"],
    ["#id_day", "15"],
  ]) {
    const historicalPost = waitForPost();
    await page.locator(list).selectOption(value);
    await historicalPost;
  }
  const historicalResult = page.locator("#current-conversion-result");
  await historicalResult.waitFor();
  await historicalResult.locator(".qa-rate-meta__date", { hasText: "15 Jun 1998" }).waitFor();

  const historicalText = await historicalResult.innerText();
  assert(
    historicalText.includes("Historical exact 1:1"),
    "current-converter: historical identity status is missing",
  );
  assert(
    historicalText.includes("15 Jun 1998"),
    "current-converter: requested historical date is missing",
  );
  assert(
    historicalText.includes("Date of the rate"),
    "current-converter: historical observation date is missing",
  );
  const historicalSummary = historicalResult.locator(".qa-result-summary");
  await historicalSummary.waitFor();
  assert(
    (await historicalSummary.innerText()).includes("What it could buy then is another question"),
    "current-converter: historical smart summary lost its purchasing-power boundary",
  );
  await page.waitForURL(/\/historical-rates\/\?.*year=1998&month=6&day=15/);

  assert(
    (await page.locator(".qa-destination-context").count()) === 0,
    "current-converter: historical result exposed current destination context before opt-in",
  );
  await openLine(page, "Prices and paying in Japan today");
  await page.getByRole("link", { name: "See today’s prices" }).waitFor();

  const waitForCurrentContext = page.waitForResponse(
    (response) =>
      response.request().method() === "GET" &&
      new URL(response.url()).pathname === "/destination/current-context/",
  );
  await page.getByRole("link", { name: "See today’s prices" }).click();
  await waitForCurrentContext;
  await page
    .getByText("These are today's prices and payment habits, not those of the date you picked.", {
      exact: false,
    })
    .waitFor();
  await page.getByText("Cup of coffee", { exact: true }).waitFor();
  assert(
    (await page.locator("#current-destination-context-slot .qa-explore-nav").count()) === 0,
    "current-converter: opt-in current context duplicated the primary Explore navigation",
  );

  await assertAxe(page, "current-converter/historical-current-context");

  await assertChoiceAtTheInstantOfAnswer(page);
  await assertLiveRate();
  await assertMenuRemembers();
  await assertSumComesBack();
  await assertMoneyAlone();
  await assertQuietRateCard();
  await assertQuestionFieldKeepsItsName();
  await assertPlatesWaitForScripts();
  await assertPlaceNamesStayWhole();
  await assertOldMoney();
  await assertLostConnection();
  await assertOldVersionOfThePage();
  await assertTodayOfTheReader();

  const latestPost = waitForPost();
  await page.locator("#id_rate_mode_0").check();
  await latestPost;
  await page.locator("#current-conversion-result").waitFor();
  await page.locator(".qa-when").waitFor({ state: "hidden" });

  const previousAmount = await page
    .locator("#current-conversion-result .qa-result__input")
    .innerText();
  await page.evaluate(() => {
    const announcer = document.getElementById("conversion-announcer");
    if (!announcer) throw new Error("Missing conversion announcer");
    window.__qaAnnouncerMutationCount = 0;
    window.__qaAnnouncerObserver = new MutationObserver(() => {
      window.__qaAnnouncerMutationCount += 1;
    });
    window.__qaAnnouncerObserver.observe(announcer, {
      childList: true,
      characterData: true,
      subtree: true,
    });
  });
  const invalidRefresh = waitForPost();
  await page.locator("#id_amount").fill("-1");
  const invalidRefreshResponse = await invalidRefresh;
  assert(
    invalidRefreshResponse.status() === 422,
    `current-converter: invalid progressive refresh returned ${invalidRefreshResponse.status()} instead of 422`,
  );
  await page.getByText("Enter zero or a positive amount.").waitFor();

  const preservedAmount = await page
    .locator("#current-conversion-result .qa-result__input")
    .innerText();
  assert(
    preservedAmount === previousAmount,
    "current-converter: failed refresh replaced the previous successful result",
  );
  await page.getByText("Previous result — fix the changed inputs to update it.").waitFor();
  const failedRefreshAnnouncements = await page.evaluate(() => {
    window.__qaAnnouncerObserver?.disconnect();
    return window.__qaAnnouncerMutationCount ?? 0;
  });
  assert(
    failedRefreshAnnouncements === 0,
    `current-converter: failed refresh mutated the success announcer ${failedRefreshAnnouncements} time(s)`,
  );

  const correctedRefresh = waitForPost();
  await page.locator("#id_amount").fill("12");
  await correctedRefresh;
  await page.locator("#current-conversion-result").waitFor();
  await page.waitForFunction(
    () => document.querySelector("[data-previous-result-note]")?.hidden === true,
  );

  await Promise.all([waitForPost(), page.locator("#swap-contexts").click()]);
  await page.waitForFunction(() => document.querySelector(".htmx-request") === null);
  const focused = await page.evaluate(() => document.activeElement?.id ?? "");
  assert(focused === "swap-contexts", `current-converter: swap focus moved to ${focused}`);

  const loadingState = await page.locator("#conversion-loading").evaluate((element) => {
    const style = getComputedStyle(element);
    return {
      requestActive: element.classList.contains("htmx-request"),
      opacity: style.opacity,
      visibility: style.visibility,
      display: style.display,
    };
  });
  assert(
    !loadingState.requestActive &&
      (loadingState.opacity === "0" ||
        loadingState.visibility === "hidden" ||
        loadingState.display === "none"),
    `current-converter: loading indicator remained visually active after swap: ${JSON.stringify(loadingState)}`,
  );

  for (const message of consoleErrors.filter(
    (entry) =>
      entry.includes("422") &&
      (entry.includes("Unprocessable Content") || entry.includes("Unprocessable Entity")),
  )) {
    consoleErrors.splice(consoleErrors.indexOf(message), 1);
  }
}

async function assertAnonymousTripDraftFlow(page) {
  // Drafts can no longer be created, but the ones people already have must keep working.
  await page.evaluate(() => {
    const draft = {
      id: "a7000000-a928-4618-bbe7-dc684ab102d4",
      title: "Tokyo QA draft",
      destination: "JP:tokyo",
      sourceCurrency: "EUR",
      amount: "550.75",
      travelers: 2,
      durationDays: 10,
      startDate: "2026-12-01",
      updatedAt: "2026-11-01T10:00:00.000Z",
    };
    localStorage.setItem(
      "cultural-currency:trip-drafts:v1",
      JSON.stringify({ version: 1, drafts: [draft] }),
    );
  });
  await page.reload({ waitUntil: "networkidle" });
  const card = page.locator("[data-trip-draft]");
  await card.getByRole("heading", { name: "Tokyo QA draft" }).waitFor();
  await card.getByText("Tokyo, Japan", { exact: true }).waitFor();
  await card.getByText("2 travellers, 10 days, from 1 Dec 2026", { exact: true }).waitFor();
  await assertAxe(page, "saved-state/trip-draft");
  await assertNoHorizontalOverflow(page, "saved-state/trip-draft");

  await card.getByRole("button", { name: "Continue planning" }).click();
  await page.waitForURL((url) => url.pathname === "/destination/");
  const url = new URL(page.url());
  assert(
    !url.searchParams.has("amount") &&
      !url.searchParams.has("destination") &&
      !url.searchParams.has("sourceCurrency"),
    "local-trip: browser-only inputs leaked into destination URL query",
  );
  await page
    .locator("[data-trip-draft-prefill-status]")
    .getByText("Filled in from your draft.", { exact: false })
    .waitFor();
  assert(
    (await page.locator('input[name="amount"]').inputValue()) === "550.75",
    "local-trip: session handoff lost the draft amount",
  );
  assert(
    (await page.locator('select[name="destination"]').inputValue()) === "JP:tokyo",
    "local-trip: destination was not revalidated against canonical options",
  );
  assert(
    (await page.evaluate(() =>
      sessionStorage.getItem("cultural-currency:trip-draft-handoff:v1"),
    )) === null,
    "local-trip: one-time handoff was not consumed",
  );

  await page.goto(`${BASE_URL}/saved/`, { waitUntil: "networkidle" });
  await card.waitFor();
  page.once("dialog", (dialog) => dialog.accept());
  await card.getByRole("button", { name: "Remove" }).click();
  await page.locator("[data-device-trips-empty]").waitFor();
  const cleared = await page.evaluate(() =>
    JSON.parse(localStorage.getItem("cultural-currency:trip-drafts:v1") ?? "{}"),
  );
  assert(cleared.drafts?.length === 0, "local-trip: explicit remove did not clear draft");
}

async function assertDeviceTripFlow(page) {
  const kept = () =>
    page.evaluate(
      () =>
        JSON.parse(localStorage.getItem("cultural-currency:device-trips:v1") ?? '{"trips":[]}')
          .trips.length,
    );
  const form = page.locator("[data-device-trip-form]");
  await page.goto(
    `${BASE_URL}/?convert=1&amount=600&source_country=FI&source_currency=EUR&destination_country=JP&destination_currency=JPY&rate_mode=latest`,
    { waitUntil: "networkidle" },
  );
  await openLine(page, "Save this trip");
  await form.locator('input[name="title"]').fill("Device QA trip");
  await form.getByRole("button", { name: "Save trip on this device" }).click();
  const open = form.getByRole("link", { name: "Open it in Saved" });
  await open.waitFor();
  assert((await kept()) === 1, "device-trip: saving did not keep the trip in this browser");
  assert(
    await open.evaluate((link) => link === document.activeElement),
    "device-trip: saving lost keyboard focus",
  );
  await open.click();

  const card = page.locator("[data-device-trip]");
  await card.getByRole("heading", { name: "Device QA trip" }).waitFor();
  const check = card.getByRole("button", { name: "Check the rate now" });
  await check.click();
  await card.getByText("when you saved it", { exact: false }).nth(1).waitFor();
  await page.waitForFunction(
    () => document.activeElement?.hasAttribute("data-device-trip-check") === true,
  );
  await waitForSettledPage(page);
  await assertAxe(page, "saved-state/device-trip");
  await assertNoHorizontalOverflow(page, "saved-state/device-trip");

  page.once("dialog", (dialog) => dialog.accept());
  await card.getByRole("button", { name: "Remove" }).click();
  await page.locator("[data-device-trips-empty]").waitFor();
  assert((await kept()) === 0, "device-trip: remove kept the trip in this browser");
}

async function assertSavedStateFlow(page) {
  const neutralStatus = page.locator("[data-local-storage-status]");
  await page.waitForFunction(() => {
    const status = document.querySelector("[data-local-storage-status]");
    return status?.getAttribute("data-storage-tone") === "neutral";
  });
  assert(
    await page.getByRole("button", { name: "Clear saved pairs" }).isHidden(),
    "saved-state/empty: clear-saved action should not compete with the empty state",
  );
  assert(
    await page.getByRole("button", { name: "Clear recent history" }).isHidden(),
    "saved-state/empty: clear-recents action should not compete with the empty state",
  );
  assert(
    (await neutralStatus.getAttribute("data-storage-tone")) === "neutral",
    "saved-state/empty: ordinary local-storage metadata should remain visually neutral",
  );
  const welcome = page.locator(".qa-saved-welcome");
  await welcome.waitFor();
  for (const label of ["Plan a trip", "Convert money", "Look at places"]) {
    assert(
      (await welcome.getByRole("link", { name: label, exact: true }).count()) === 1,
      `saved-state/empty: missing next action ${label}`,
    );
  }
  assert(
    (await page.locator(".qa-saved-empty:visible").count()) <= 1,
    "saved-state/empty: empty shelves should stay hidden behind one welcome",
  );

  const sampleState = {
    version: 1,
    places: [
      {
        id: "JP:tokyo",
        token: "JP:tokyo",
        countryCode: "JP",
        countryName: "Japan",
        citySlug: "tokyo",
        cityName: "Tokyo",
        currencyCode: "JPY",
        savedAt: "2026-09-21T12:00:00.000Z",
      },
    ],
    favourites: [
      {
        id: "FI:EUR:>:JP:JPY",
        sourceCurrency: "EUR",
        destinationCurrency: "JPY",
        sourceCountry: "FI",
        destinationCountry: "JP",
        sourceCountryName: "Finland",
        destinationCountryName: "Japan",
        savedAt: "2026-09-21T12:00:00.000Z",
      },
    ],
    recent: [
      {
        id: "FI:EUR:>:JP:JPY|latest|latest|100",
        sourceCurrency: "EUR",
        destinationCurrency: "JPY",
        sourceCountry: "FI",
        destinationCountry: "JP",
        sourceCountryName: "Finland",
        destinationCountryName: "Japan",
        amount: "100",
        outputAmount: "17450",
        rateMode: "latest",
        requestedDate: "",
        effectiveDate: "2026-09-18",
        convertedAt: "2026-09-21T12:00:00.000Z",
      },
      {
        id: "FI:FIM:>:US:USD|historical|1998-06-15|100",
        sourceCurrency: "FIM",
        destinationCurrency: "USD",
        sourceCountry: "FI",
        destinationCountry: "US",
        sourceCountryName: "Finland",
        destinationCountryName: "United States",
        amount: "100",
        outputAmount: "21.35",
        rateMode: "historical",
        requestedDate: "1998-06-15",
        effectiveDate: "1998-06-15",
        convertedAt: "2026-09-20T12:00:00.000Z",
      },
    ],
  };

  await page.evaluate(({ key, state }) => localStorage.setItem(key, JSON.stringify(state)), {
    key: LOCAL_STATE_KEY,
    state: sampleState,
  });
  await page.reload({ waitUntil: "networkidle" });

  await page.getByRole("heading", { name: "Tokyo, Japan" }).waitFor();
  await page.getByRole("heading", { name: "EUR → JPY" }).waitFor();
  await page.getByText("100 EUR → 17\u00a0450 JPY", { exact: true }).waitFor();
  await page.getByText("100 FIM → 21.35 USD", { exact: true }).waitFor();

  const savedPlaceRow = page.locator('[data-saved-place-id="JP:tokyo"]');
  const placeConvertHref = await savedPlaceRow
    .getByRole("link", { name: "Convert for Tokyo, Japan", exact: true })
    .getAttribute("href");
  assert(placeConvertHref, "saved-state: saved Tokyo is missing its converter handoff");
  const placeConvert = new URL(placeConvertHref, BASE_URL);
  assert(
    placeConvert.searchParams.get("destination_country") === "JP" &&
      placeConvert.searchParams.get("destination_currency") === "JPY" &&
      placeConvert.searchParams.get("destination_city_slug") === "tokyo",
    `saved-state: saved Tokyo lost canonical destination scope: ${placeConvertHref}`,
  );
  assert(
    (await savedPlaceRow
      .getByRole("link", { name: "Open city profile: Tokyo, Japan", exact: true })
      .getAttribute("href")) === "/city/JP/tokyo/",
    "saved-state: saved Tokyo city-profile handoff drifted",
  );
  const placeCompareHref = await savedPlaceRow
    .getByRole("link", { name: "Compare destination: Tokyo, Japan", exact: true })
    .getAttribute("href");
  assert(placeCompareHref, "saved-state: saved Tokyo is missing Compare");
  const placeCompare = new URL(placeCompareHref, BASE_URL);
  assert(
    placeCompare.pathname === "/compare/" &&
      placeCompare.searchParams.get("left_destination") === "JP:tokyo" &&
      !placeCompare.searchParams.has("right_destination"),
    `saved-state: saved Tokyo Compare handoff drifted: ${placeCompareHref}`,
  );
  const savedPlacePlanHref = await savedPlaceRow
    .getByRole("link", { name: "Plan destination: Tokyo, Japan", exact: true })
    .getAttribute("href");
  assert(savedPlacePlanHref, "saved-state: browser-only city is missing its Plan handoff");
  const savedPlacePlan = new URL(savedPlacePlanHref, BASE_URL);
  assert(
    savedPlacePlan.pathname === "/destination/" &&
      savedPlacePlan.searchParams.get("destination") === "JP:tokyo" &&
      !savedPlacePlan.searchParams.has("amount") &&
      !savedPlacePlan.searchParams.has("rate_mode"),
    `saved-state: city planning must reuse identity only: ${savedPlacePlanHref}`,
  );

  assert(
    await savedPlaceRow
      .getByRole("link", { name: "Convert for Tokyo, Japan", exact: true })
      .evaluate((element) => element.classList.contains("qa-primary-button")),
    "saved-state: saved place primary action hierarchy regressed",
  );

  const savedRow = page.locator("[data-saved-pair-id]").first();
  const usePairHref = await savedRow
    .getByRole("link", { name: "Use pair: EUR to JPY", exact: true })
    .getAttribute("href");
  assert(usePairHref, "saved-state: favourite is missing its Use pair URL");
  const usePair = new URL(usePairHref, BASE_URL);
  assert(
    usePair.searchParams.get("load") === "1",
    "saved-state: favourite does not use pair-load mode",
  );
  assert(
    usePair.searchParams.get("amount") === null,
    "saved-state: favourite unexpectedly stores amount",
  );
  assert(
    usePair.searchParams.get("source_country") === "FI",
    "saved-state: favourite source country missing",
  );
  const pairCompareHref = await savedRow
    .getByRole("link", { name: "Compare destination: Japan", exact: true })
    .getAttribute("href");
  assert(pairCompareHref, "saved-state: favourite is missing Compare");
  const pairCompare = new URL(pairCompareHref, BASE_URL);
  assert(
    pairCompare.pathname === "/compare/" &&
      pairCompare.searchParams.get("left_destination") === "JP" &&
      !pairCompare.searchParams.has("right_destination"),
    `saved-state: favourite Compare handoff drifted: ${pairCompareHref}`,
  );
  assert(
    await savedRow
      .getByRole("link", { name: "Use pair: EUR to JPY", exact: true })
      .evaluate((element) => element.classList.contains("qa-primary-button")),
    "saved-state: favourite primary action hierarchy regressed",
  );
  assert(
    await savedRow
      .getByRole("link", { name: "Reverse pair: EUR to JPY", exact: true })
      .evaluate((element) => element.classList.contains("qa-saved-row__text-action")),
    "saved-state: favourite tertiary action hierarchy regressed",
  );

  const latestRecent = page.locator("[data-recent-conversion-id]").first();
  const repeatHref = await latestRecent
    .getByRole("link", { name: "Repeat conversion: 100 EUR to JPY", exact: true })
    .getAttribute("href");
  assert(repeatHref, "saved-state: recent conversion is missing Repeat URL");
  const repeat = new URL(repeatHref, BASE_URL);
  assert(
    repeat.searchParams.get("convert") === "1",
    "saved-state: repeat does not request conversion",
  );
  assert(repeat.searchParams.get("amount") === "100", "saved-state: repeat amount missing");

  const recentCompareHref = await latestRecent
    .getByRole("link", { name: "Compare destination: Japan", exact: true })
    .getAttribute("href");
  assert(recentCompareHref, "saved-state: recent conversion is missing Compare");
  const recentCompare = new URL(recentCompareHref, BASE_URL);
  assert(
    recentCompare.pathname === "/compare/" &&
      recentCompare.searchParams.get("left_destination") === "JP" &&
      !recentCompare.searchParams.has("right_destination"),
    `saved-state: recent Compare handoff drifted: ${recentCompareHref}`,
  );
  const recentPlanHref = await latestRecent
    .getByRole("link", { name: "Plan destination from 100 EUR to Japan", exact: true })
    .getAttribute("href");
  assert(recentPlanHref, "saved-state: browser-only recent is missing Plan again");
  const recentPlan = new URL(recentPlanHref, BASE_URL);
  assert(
    recentPlan.pathname === "/destination/" &&
      recentPlan.searchParams.get("destination") === "JP" &&
      recentPlan.searchParams.get("source_currency") === "EUR" &&
      recentPlan.searchParams.get("amount") === "100" &&
      recentPlan.searchParams.get("from_history") === "1" &&
      !recentPlan.searchParams.has("convert") &&
      !recentPlan.searchParams.has("rate_mode") &&
      !recentPlan.searchParams.has("requested_date") &&
      !recentPlan.searchParams.has("output_amount"),
    `saved-state: planning leaked stored FX/history instead of safe inputs: ${recentPlanHref}`,
  );

  assert(
    await latestRecent
      .getByRole("link", { name: "Repeat conversion: 100 EUR to JPY", exact: true })
      .evaluate((element) => element.classList.contains("qa-primary-button")),
    "saved-state: recent primary action hierarchy regressed",
  );

  const swapHref = await latestRecent
    .getByRole("link", { name: "Swap conversion: 100 EUR to JPY", exact: true })
    .getAttribute("href");
  assert(swapHref, "saved-state: recent conversion is missing Swap URL");
  const swap = new URL(swapHref, BASE_URL);
  assert(
    swap.searchParams.get("source_currency") === "JPY" &&
      swap.searchParams.get("destination_currency") === "EUR",
    "saved-state: swap URL did not reverse the pair",
  );
  assert(
    await latestRecent
      .getByRole("link", { name: "Swap conversion: 100 EUR to JPY", exact: true })
      .evaluate((element) => element.classList.contains("qa-saved-row__text-action")),
    "saved-state: recent tertiary action hierarchy regressed",
  );

  assert(
    (await savedRow
      .getByRole("button", { name: "Remove saved pair: EUR to JPY", exact: true })
      .count()) === 1,
    "saved-state: favourite remove action is missing row-specific accessible context",
  );
  await latestRecent
    .getByRole("button", { name: "Remove recent conversion: 100 EUR to JPY", exact: true })
    .click();
  await page.waitForFunction(
    (key) => JSON.parse(localStorage.getItem(key) ?? "{}").recent?.length === 1,
    LOCAL_STATE_KEY,
  );
  assert(
    await page
      .getByRole("button", { name: "Clear saved places" })
      .evaluate((element) => element.classList.contains("qa-destructive-button")),
    "saved-state: Clear saved places is missing destructive-action styling",
  );
  await savedPlaceRow
    .getByRole("button", { name: "Remove saved place: Tokyo, Japan", exact: true })
    .click();
  await page.getByText("Place removed from this browser.", { exact: true }).waitFor();
  // An emptied shelf leaves the page; the message above it stays.
  await page.getByRole("heading", { name: "My places", exact: true }).waitFor({ state: "hidden" });
  assert(
    await page.getByRole("button", { name: "Clear saved places" }).isHidden(),
    "saved-state: clear-places action remained visible after the list became empty",
  );

  for (const label of ["Clear saved pairs", "Clear recent history"]) {
    assert(
      await page
        .getByRole("button", { name: label })
        .evaluate((element) => element.classList.contains("qa-destructive-button")),
      `saved-state: ${label} is missing destructive-action styling`,
    );
  }

  await page.getByRole("button", { name: "Clear recent history" }).click();
  await page.getByText("Recent history cleared from this browser.", { exact: true }).waitFor();
  await page.getByText("No recent conversions yet.", { exact: true }).waitFor({ state: "hidden" });
  assert(
    await page.getByRole("button", { name: "Clear recent history" }).isHidden(),
    "saved-state: clear-recents action remained visible after the list became empty",
  );

  await page.getByRole("button", { name: "Clear saved pairs" }).click();
  await page.getByText("Saved pairs cleared from this browser.", { exact: true }).waitFor();
  await page.getByText("No saved pairs yet.", { exact: false }).waitFor({ state: "hidden" });
  await page.getByRole("heading", { name: "Nothing saved yet", exact: true }).waitFor();
  assert(
    await page.getByRole("button", { name: "Clear saved pairs" }).isHidden(),
    "saved-state: clear-saved action remained visible after the list became empty",
  );

  await page.evaluate((key) => localStorage.setItem(key, "{broken"), LOCAL_STATE_KEY);
  await page.reload({ waitUntil: "networkidle" });
  await page
    .getByText("Some local saved data was unreadable or outdated and has been ignored.", {
      exact: false,
    })
    .waitFor();
  assert(
    (await page.locator("[data-local-storage-status]").getAttribute("data-storage-tone")) ===
      "warning",
    "saved-state: corrupt local data did not elevate recovery status",
  );

  await page.evaluate(({ key, state }) => localStorage.setItem(key, JSON.stringify(state)), {
    key: LOCAL_STATE_KEY,
    state: sampleState,
  });
  await page.reload({ waitUntil: "networkidle" });
  await page.getByRole("heading", { name: "EUR → JPY" }).waitFor();
  await assertAxe(page, "saved-state/populated");
  await assertAnonymousTripDraftFlow(page);
  await assertDeviceTripFlow(page);
}

async function assertAuthenticatedRecentHistoryFlow(page, consoleErrors) {
  const localOnlyRecent = {
    version: 1,
    favourites: [],
    places: [
      {
        id: "JP:tokyo",
        token: "JP:tokyo",
        countryCode: "JP",
        countryName: "Japan",
        citySlug: "tokyo",
        cityName: "Tokyo",
        currencyCode: "JPY",
        savedAt: "2026-09-21T12:00:00.000Z",
      },
    ],
    recent: [
      {
        id: "FI:EUR:>:JP:JPY|latest|latest|100",
        sourceCurrency: "EUR",
        destinationCurrency: "JPY",
        sourceCountry: "FI",
        destinationCountry: "JP",
        sourceCountryName: "Finland",
        destinationCountryName: "Japan",
        amount: "100",
        outputAmount: "17450",
        rateMode: "latest",
        requestedDate: "",
        effectiveDate: "2026-09-18",
        convertedAt: "2026-09-21T12:00:00.000Z",
      },
    ],
  };
  await page.evaluate(({ key, state }) => localStorage.setItem(key, JSON.stringify(state)), {
    key: LOCAL_STATE_KEY,
    state: localOnlyRecent,
  });

  const username = `qa-history-${crypto.randomUUID().slice(0, 12)}`;
  const testCredential = `QA-${crypto.randomUUID()}`;
  await page.locator("#id_username").fill(username);
  await page.locator("#id_password1").fill(testCredential);
  await page.locator("#id_password2").fill(testCredential);

  // A typed password can be checked, and it is hidden again on request.
  const password = page.locator("#id_password1");
  await page.getByRole("button", { name: "Show password", exact: true }).first().click();
  assert((await password.getAttribute("type")) === "text", "account-signup: password not shown");
  await page.getByRole("button", { name: "Hide password", exact: true }).click();
  assert((await password.getAttribute("type")) === "password", "account-signup: password stays");
  await Promise.all([
    page.waitForURL((url) => url.pathname === "/saved/"),
    page.getByRole("button", { name: "Create account" }).click(),
  ]);

  // History starts switched off, and the page says so even though nothing is in it.
  await page.getByRole("heading", { name: "Recent conversions" }).waitFor();
  await page.getByText("100 EUR → 17\u00a0450 JPY", { exact: true }).waitFor();
  assert(
    (await page.locator("[data-account-recent-id]").count()) === 0,
    "account-history: sign-up silently imported browser-local recent history",
  );
  assert(
    (await page.locator("[data-account-place-id]").count()) === 0,
    "account-places: sign-up silently imported browser-local My Places",
  );
  await page.getByRole("heading", { name: "Tokyo, Japan" }).waitFor();
  const importPlaces = page.getByRole("button", {
    name: "Move places to my account",
    exact: true,
  });
  await importPlaces.waitFor();
  await importPlaces.click();
  await page.waitForLoadState("networkidle");
  assert(
    (await page.locator("[data-account-place-id]").count()) === 1,
    "account-places: explicit import did not create exactly one owner-scoped place",
  );
  const importedLocalPlaceCount = await page.evaluate((key) => {
    const state = JSON.parse(localStorage.getItem(key) ?? "{}");
    return Array.isArray(state.places) ? state.places.length : -1;
  }, LOCAL_STATE_KEY);
  assert(
    importedLocalPlaceCount === 0,
    `account-places: confirmed local copies were not removed after import; count=${importedLocalPlaceCount}`,
  );
  assert(
    (await page.locator('[data-saved-place-id="JP:tokyo"]').count()) === 0,
    "account-places: browser-local row remained after successful explicit import",
  );
  await assertAxe(page, "account-history/post-signup");

  await page.getByRole("link", { name: "Account" }).click();
  await page.getByText("Off by default.", { exact: false }).waitFor();
  await page.locator("#id_home_currency").selectOption("JPY");
  await Promise.all([
    page.waitForURL((url) => url.pathname === "/accounts/profile/"),
    page.getByRole("button", { name: "Save home currency" }).click(),
  ]);
  await page.getByText("JPY is now your default home currency.", { exact: false }).waitFor();
  assert(
    (await page.locator("#id_home_currency").inputValue()) === "JPY",
    "account-preferences: saved home currency was not restored on profile",
  );
  await page.locator("#id_home_currency").selectOption("");
  await Promise.all([
    page.waitForURL((url) => url.pathname === "/accounts/profile/"),
    page.getByRole("button", { name: "Save home currency" }).click(),
  ]);
  await page.getByText("Saved home currency default was cleared.", { exact: false }).waitFor();
  assert(
    (await page.locator("#id_home_currency").inputValue()) === "",
    "account-preferences: cleared home currency was unexpectedly restored",
  );

  // Reusable Payment Estimate assumptions are account-owned and exact-pair scoped.
  // Exercise save -> apply -> account delete without allowing this test-only
  // conversion to change the browser-local recent-history fixture used below.
  const feeProfileRecentSnapshot = await page.evaluate((key) => {
    const state = JSON.parse(localStorage.getItem(key) ?? "{}");
    return Array.isArray(state.recent) ? state.recent : [];
  }, LOCAL_STATE_KEY);
  const feeProfileUrl = new URL("/", BASE_URL);
  feeProfileUrl.searchParams.set("convert", "1");
  feeProfileUrl.searchParams.set("amount", "100.00");
  feeProfileUrl.searchParams.set("source_country", "FI");
  feeProfileUrl.searchParams.set("source_currency", "EUR");
  feeProfileUrl.searchParams.set("destination_country", "JP");
  feeProfileUrl.searchParams.set("destination_currency", "JPY");
  feeProfileUrl.searchParams.set("rate_mode", "latest");
  await page.goto(feeProfileUrl.toString(), { waitUntil: "networkidle" });

  await openPlanningTool(page, "payment");
  const accountPaymentForm = page.locator(".qa-payment-estimate__form");
  await accountPaymentForm.waitFor();
  await accountPaymentForm.locator("#id_fx_markup_percent").fill("2");
  await accountPaymentForm.locator("#id_source_fixed_fee").fill("1");
  await accountPaymentForm.locator("#id_destination_fixed_fee").fill("220");
  const calculatedFeeProfile = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/payment/estimate/",
  );
  await accountPaymentForm.getByRole("button", { name: "Calculate estimate" }).click();
  const calculatedFeeProfileResponse = await calculatedFeeProfile;
  assert(
    calculatedFeeProfileResponse.status() === 200,
    `payment-fee-profile: initial estimate returned ${calculatedFeeProfileResponse.status()}`,
  );

  await page.locator("#payment-profile-name").fill("Browser travel card");
  const savedFeeProfile = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/payment/estimate/",
  );
  await page.getByRole("button", { name: "Save fee profile" }).click();
  const savedFeeProfileResponse = await savedFeeProfile;
  assert(
    savedFeeProfileResponse.status() === 200,
    `payment-fee-profile: save returned ${savedFeeProfileResponse.status()}`,
  );
  await page.getByText('Saved fee profile "Browser travel card".', { exact: false }).waitFor();

  await page.locator("#id_fx_markup_percent").fill("0");
  await page.locator("#id_source_fixed_fee").fill("0");
  await page.locator("#id_destination_fixed_fee").fill("0");
  const applyFeeProfile = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/payment/estimate/",
  );
  await page
    .locator(".qa-payment-estimate__profiles")
    .getByRole("button", { name: "Browser travel card", exact: true })
    .click();
  const applyFeeProfileResponse = await applyFeeProfile;
  assert(
    applyFeeProfileResponse.status() === 200,
    `payment-fee-profile: apply returned ${applyFeeProfileResponse.status()}`,
  );
  await page.getByText("Using saved profile", { exact: false }).waitFor();
  assert(
    (await page.locator("#id_fx_markup_percent").inputValue()) === "2.00",
    "payment-fee-profile: saved markup was not restored",
  );
  await assertAxe(page, "payment-fee-profile/applied");

  await page.getByRole("link", { name: "Account" }).click();
  await page.getByRole("heading", { name: "Payment fee profiles" }).waitFor();
  const feeProfileSection = page.locator('[aria-labelledby="payment-fee-profiles-title"]');
  await feeProfileSection.getByText("Browser travel card", { exact: true }).waitFor();
  await Promise.all([
    page.waitForURL((url) => url.pathname === "/accounts/profile/"),
    feeProfileSection.getByRole("button", { name: "Delete", exact: true }).click(),
  ]);
  await page.getByText("Payment fee profile deleted.", { exact: false }).waitFor();
  await page
    .getByText("None yet. Convert an amount, estimate a payment", { exact: false })
    .waitFor();
  await page.evaluate(
    ({ key, recent }) => {
      const state = JSON.parse(localStorage.getItem(key) ?? "{}");
      state.recent = recent;
      localStorage.setItem(key, JSON.stringify(state));
    },
    { key: LOCAL_STATE_KEY, recent: feeProfileRecentSnapshot },
  );

  await Promise.all([
    page.waitForURL((url) => url.pathname === "/accounts/profile/"),
    page.getByRole("button", { name: "Turn on account history" }).click(),
  ]);
  await page.getByText("Cross-device recent history is on.", { exact: false }).waitFor();

  const conversionUrl = new URL("/", BASE_URL);
  conversionUrl.searchParams.set("convert", "1");
  conversionUrl.searchParams.set("amount", "10.00");
  conversionUrl.searchParams.set("source_country", "FI");
  conversionUrl.searchParams.set("source_currency", "EUR");
  conversionUrl.searchParams.set("destination_country", "FI");
  conversionUrl.searchParams.set("destination_currency", "EUR");
  conversionUrl.searchParams.set("rate_mode", "latest");
  await page.goto(conversionUrl.toString(), { waitUntil: "networkidle" });
  await page.locator('[data-account-recent-recorded="true"]').waitFor();

  const localRecentCount = await page.evaluate((key) => {
    const state = JSON.parse(localStorage.getItem(key) ?? "{}");
    return Array.isArray(state.recent) ? state.recent.length : 0;
  }, LOCAL_STATE_KEY);
  assert(
    localRecentCount === 1,
    `account-history: account-backed conversion duplicated local history; count=${localRecentCount}`,
  );

  await page
    .locator("#conversion-result-region")
    .getByRole("link", { name: "Saved & recent" })
    .click();
  await page.locator("[data-account-recent-id]").first().waitFor();
  assert(
    (await page.locator("[data-account-recent-id]").count()) === 1,
    "account-history: opted-in conversion did not create exactly one account recent row",
  );
  const accountRecentRow = page.locator("[data-account-recent-id]").first();
  assert(
    (await accountRecentRow.getByRole("link", { name: /^Repeat conversion:/ }).count()) === 1,
    "account-history: repeat action is missing row-specific accessible context",
  );
  const accountCompareHref = await accountRecentRow
    .getByRole("link", { name: /^Compare destination:/ })
    .getAttribute("href");
  assert(accountCompareHref, "account-history: compare action is missing");
  const accountCompare = new URL(accountCompareHref, BASE_URL);
  assert(
    accountCompare.pathname === "/compare/" &&
      accountCompare.searchParams.get("left_destination") === "FI" &&
      !accountCompare.searchParams.has("right_destination"),
    `account-history: compare handoff drifted: ${accountCompareHref}`,
  );
  const accountPlanHref = await accountRecentRow
    .getByRole("link", { name: /^Plan a new destination conversion from/ })
    .getAttribute("href");
  assert(accountPlanHref, "account-history: account recent is missing Plan again");
  const accountPlan = new URL(accountPlanHref, BASE_URL);
  assert(
    accountPlan.pathname === "/destination/" &&
      accountPlan.searchParams.get("destination") === "FI" &&
      accountPlan.searchParams.get("from_history") === "1" &&
      !accountPlan.searchParams.has("rate_mode") &&
      !accountPlan.searchParams.has("requested_date") &&
      !accountPlan.searchParams.has("output_amount"),
    `account-history: Plan again re-entry does not preserve input-only semantics: ${accountPlanHref}`,
  );

  assert(
    (await accountRecentRow.getByRole("button", { name: /^Remove recent conversion:/ }).count()) ===
      1,
    "account-history: remove action is missing row-specific accessible context",
  );
  await page.getByText("100 EUR → 17\u00a0450 JPY", { exact: true }).waitFor();
  assert(
    await page
      .getByRole("button", { name: "Clear account history" })
      .evaluate((element) => element.classList.contains("qa-destructive-button")),
    "account-history: clear action is missing destructive-action styling",
  );
  await assertAxe(page, "account-history/populated");

  await Promise.all([
    page.waitForURL((url) => url.pathname === "/saved/"),
    page.getByRole("button", { name: "Clear account history" }).click(),
  ]);
  assert(
    (await page.locator("[data-account-recent-id]").count()) === 0,
    "account-history: clear action left account recent rows behind",
  );
  await page.getByText("100 EUR → 17\u00a0450 JPY", { exact: true }).waitFor();
  await page
    .getByText("Nothing here yet.", {
      exact: true,
    })
    .waitFor({ state: "hidden" });

  // Exercise the account-owned trip-continuity loop end to end. The saved
  // scenario must use the same converter/budget contracts and confirmed spend
  // must remain an explicit destination-currency action.
  // The converter would open with the pair and the sum used above. This trip goes from Finland to Japan.
  await page.context().clearCookies({ name: /^(last-pair|this-visit)$/ });
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  await page.locator("#id_amount").fill("600");

  const conversionResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" && new URL(response.url()).pathname === "/",
  );
  await page.locator(".qa-primary-button").click();
  const conversionResponse = await conversionResponsePromise;
  assert(
    conversionResponse.status() === 200,
    `trip-budget/e2e: conversion returned ${conversionResponse.status()}`,
  );

  await openPlanningTool(page, "budget");
  const budgetForm = page.locator(".qa-budget-interpretation__form");
  await budgetForm.waitFor();
  await budgetForm.locator("#id_duration_days").fill("5");
  await budgetForm.locator("#id_travelers").fill("1");

  const budgetResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/budget/interpret/",
  );
  await budgetForm.getByRole("button", { name: "Add up my day" }).click();
  const budgetResponse = await budgetResponsePromise;
  assert(
    budgetResponse.status() === 200,
    `trip-budget/e2e: budget interpretation returned ${budgetResponse.status()}`,
  );

  const interpretedBudgetForm = page.locator(".qa-budget-interpretation__form");
  await interpretedBudgetForm.locator("#budget-preset-name").fill("QA weekend preset");
  const savePresetResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/budget/interpret/",
  );
  await interpretedBudgetForm.getByRole("button", { name: "Save budget preset" }).click();
  const savePresetResponse = await savePresetResponsePromise;
  assert(
    savePresetResponse.status() === 200,
    `budget-preset/e2e: save returned ${savePresetResponse.status()}`,
  );
  await page.getByText('Saved budget preset "QA weekend preset".', { exact: false }).waitFor();

  const presetReadyForm = page.locator(".qa-budget-interpretation__form");
  await presetReadyForm.locator("#id_duration_days").fill("9");
  await presetReadyForm.locator("#id_travelers").fill("3");
  const applyPresetResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/budget/interpret/",
  );
  await presetReadyForm
    .locator(".qa-budget-interpretation__presets")
    .getByRole("button", { name: "QA weekend preset", exact: true })
    .click();
  const applyPresetResponse = await applyPresetResponsePromise;
  assert(
    applyPresetResponse.status() === 200,
    `budget-preset/e2e: apply returned ${applyPresetResponse.status()}`,
  );
  await page.getByText("Using saved budget preset", { exact: false }).waitFor();
  assert(
    (await page.locator("#id_duration_days").inputValue()) === "5",
    "budget-preset/e2e: saved duration was not restored",
  );
  assert(
    (await page.locator("#id_travelers").inputValue()) === "1",
    "budget-preset/e2e: saved traveler count was not restored",
  );
  await assertAxe(page, "budget-preset/e2e");

  const saveForm = page.locator(".qa-budget-interpretation__save-form");
  await saveForm.waitFor();
  await saveForm.locator('input[name="title"]').fill("QA Tokyo budget");
  await saveForm.locator('input[name="travel_start_date"]').fill("2099-04-12");
  await saveForm.locator('input[name="travel_end_date"]').fill("2099-04-18");
  const saveScenarioResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/saved/scenarios/budget/create/",
  );
  await saveForm.getByRole("button", { name: "Save budget" }).click();
  const saveScenarioResponse = await saveScenarioResponsePromise;
  assert(
    saveScenarioResponse.status() === 302,
    `trip-budget/e2e: save scenario returned ${saveScenarioResponse.status()} instead of 302`,
  );
  const saveLocation = saveScenarioResponse.headers().location ?? "";
  if (!/^\/saved\/scenarios\/\d+\/$/.test(saveLocation)) {
    if (saveLocation) {
      await page.waitForURL((url) => url.pathname === new URL(saveLocation, BASE_URL).pathname);
    } else {
      await page.waitForLoadState("domcontentloaded");
    }
    const flashMessages = await page.locator('.qa-flash-message, [role="alert"]').allTextContents();
    assert(
      false,
      `trip-budget/e2e: save scenario redirected to ${saveLocation || "(missing location)"}; messages=${flashMessages.join(" | ")}`,
    );
  }
  await page.waitForURL((url) => /^\/saved\/scenarios\/\d+\/$/.test(url.pathname));

  await page.getByRole("heading", { name: "QA Tokyo budget", level: 1 }).waitFor();
  await page.getByRole("heading", { name: "Left to spend", level: 2 }).waitFor();
  await page.getByRole("link", { name: "Scan amount", exact: true }).waitFor();
  const offlinePackSummary = page.getByText("Download a file instead", {
    exact: true,
  });
  await offlinePackSummary.waitFor();
  assert(
    (await page.getByRole("link", { name: "Offline", exact: true }).count()) === 1,
    "trip-budget/e2e: the page must offer one way to its offline section",
  );
  await offlinePackSummary.click();
  assert(
    (await page.getByRole("link", { name: "Download file", exact: true }).count()) === 1,
    "trip-budget/e2e: portable offline pack download must have one canonical CTA",
  );

  const savedScenarioPath = new URL(page.url()).pathname;
  await assertTripCoverFlow(page, savedScenarioPath);
  await assertTripCheckFlow(page, savedScenarioPath);
  await assertTripShareFlow(page, savedScenarioPath);
  if (BROWSER_ENGINE === "chromium") {
    await page.evaluate(async () => {
      const registration = await navigator.serviceWorker.register("/service-worker.js", {
        scope: "/",
      });
      // The reload below hands the page to the active worker. Waiting for "controllerchange" here
      // hung forever whenever the worker had claimed its clients before this page existed.
      await navigator.serviceWorker.ready;
      return registration.scope;
    });
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "QA Tokyo budget", level: 1 }).waitFor();

    const offlineControl = page.locator("[data-offline-trip-control]");
    const saveOfflineButton = offlineControl.getByRole("button", {
      name: "Save trip for offline",
      exact: true,
    });
    await saveOfflineButton.waitFor();
    const snapshotResponsePromise = page.waitForResponse(
      (response) =>
        response.request().method() === "GET" &&
        /\/saved\/scenarios\/\d+\/offline-snapshot\/$/.test(new URL(response.url()).pathname),
    );
    await saveOfflineButton.click();
    const snapshotResponse = await snapshotResponsePromise;
    assert(
      snapshotResponse.status() === 200,
      `offline-trip/e2e: snapshot returned ${snapshotResponse.status()}`,
    );
    const snapshotCacheControl = snapshotResponse.headers()["cache-control"] ?? "";
    assert(
      snapshotCacheControl.includes("private") && snapshotCacheControl.includes("no-store"),
      `offline-trip/e2e: private snapshot lost no-store server semantics: ${snapshotCacheControl}`,
    );
    await offlineControl
      .getByText("Saved on this device. It is a copy and does not update itself.", {
        exact: true,
      })
      .waitFor();

    const privateCacheState = await page.evaluate(async () => {
      const cache = await caches.open("cultural-currency-private-trip-v1");
      return (await cache.keys()).map((request) => new URL(request.url).pathname).sort();
    });
    assert(
      privateCacheState.length === 1 &&
        /\/saved\/scenarios\/\d+\/offline-snapshot\/$/.test(privateCacheState[0]),
      `offline-trip/e2e: unexpected private cache contents ${JSON.stringify(privateCacheState)}`,
    );
    assert(
      !privateCacheState.includes(savedScenarioPath),
      "offline-trip/e2e: private live scenario HTML entered Cache Storage",
    );

    const offlineConsoleStart = consoleErrors.length;
    await page.context().setOffline(true);
    const offlineNavigation = await page.goto(`${BASE_URL}${savedScenarioPath}`, {
      waitUntil: "domcontentloaded",
    });
    assert(
      offlineNavigation?.ok(),
      `offline-trip/e2e: explicit snapshot did not open offline: ${offlineNavigation?.status() ?? "no response"}`,
    );
    await page.getByText("Offline means stored, not live.", { exact: false }).waitFor();
    await page.getByText("that works without a connection.", { exact: false }).waitFor();
    await assertNoHorizontalOverflow(page, "offline-trip/e2e/stored-snapshot");
    await assertAxe(page, "offline-trip/e2e/stored-snapshot");

    await page.context().setOffline(false);
    await page.goto(`${BASE_URL}${savedScenarioPath}`, { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "QA Tokyo budget", level: 1 }).waitFor();
    consumeExpectedConsoleErrors(consoleErrors, offlineConsoleStart, {
      label: "offline-trip/e2e/network-transition",
      expected: ["ERR_INTERNET_DISCONNECTED"],
    });
  }

  await page.getByRole("heading", { name: "Reminders", level: 2 }).waitFor();

  const notificationScenarioUrl = page.url();
  const rateAlertRow = page.locator('[data-trip-reminder="rate_alert"]');
  await rateAlertRow.locator("summary").click();
  assert(
    (await rateAlertRow.getByLabel("Your time zone", { exact: true }).inputValue()) ===
      (await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)),
    "notifications/e2e: a new reminder did not start in the time zone of the device",
  );
  await rateAlertRow.getByRole("checkbox", { name: "Remind me", exact: true }).check();
  await rateAlertRow.getByLabel("When it moves by, %", { exact: true }).fill("2.5");
  const saveNotificationResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      /\/saved\/scenarios\/\d+\/notifications\/configure\/$/.test(new URL(response.url()).pathname),
  );
  await rateAlertRow.getByRole("button", { name: "Save reminder", exact: true }).click();
  const saveNotificationResponse = await saveNotificationResponsePromise;
  assert(
    saveNotificationResponse.status() === 302,
    `notifications/e2e: preference save returned ${saveNotificationResponse.status()}`,
  );
  await page.getByText("Reminder saved.", { exact: true }).waitFor();
  const savedRateAlertRow = page.locator('[data-trip-reminder="rate_alert"]');
  await savedRateAlertRow.locator("summary").click();
  assert(
    await savedRateAlertRow.getByRole("checkbox", { name: "Remind me", exact: true }).isChecked(),
    "notifications/e2e: enabled state was not persisted",
  );
  assert(
    (await savedRateAlertRow.getByLabel("When it moves by, %", { exact: true }).inputValue()) ===
      "2.50",
    "notifications/e2e: explicit rate threshold was not persisted",
  );
  await assertAxe(page, "notifications/e2e/configuration");

  await page.getByRole("link", { name: "Open notifications", exact: true }).click();
  await page.getByRole("heading", { name: "Notifications", level: 1 }).waitFor();
  await page.getByText("No notifications yet.", { exact: true }).waitFor();
  await assertAxe(page, "notifications/e2e/inbox-empty");
  await page.goto(notificationScenarioUrl);
  await page.getByRole("heading", { name: "QA Tokyo budget", level: 1 }).waitFor();

  await page.getByText("Every rate we kept", { exact: false }).waitFor();
  const rateHistory = page.locator(".qa-reference-history");
  await rateHistory.locator("summary").click();
  assert(
    (await rateHistory.getByText(/fetched/i).count()) > 0,
    "trip-budget/e2e: provider fetch timestamp is missing from saved FX history",
  );
  const baselineSummary = await page
    .locator('[aria-labelledby="trip-money-pass-title"]')
    .innerText();
  assert(
    baselineSummary.includes("Spent 0 of"),
    `trip-budget/e2e: new saved budget did not start at zero confirmed spend: ${baselineSummary}`,
  );
  const baselineHistory = await rateHistory.innerText();
  const baselineHistoryCount = await rateHistory.locator(".qa-reference-history__item").count();
  const localContextSection = page.locator('[aria-labelledby="scenario-local-context-title"]');
  assert(
    (await localContextSection.getAttribute("data-saved-local-context-state")) === "idle",
    "trip-budget/e2e: saved detail refreshed current local context without explicit user action",
  );
  await Promise.all([
    page.waitForURL(
      (url) =>
        /^\/saved\/scenarios\/\d+\/$/.test(url.pathname) &&
        url.searchParams.get("local_context") === "1",
    ),
    localContextSection.getByRole("link", { name: "Show local prices", exact: true }).click(),
  ]);
  const refreshedLocalContext = page.locator('[aria-labelledby="scenario-local-context-title"]');
  assert(
    (await refreshedLocalContext.getAttribute("data-saved-local-context-state")) === "available",
    "trip-budget/e2e: explicit local-context refresh did not produce reviewed context",
  );
  await refreshedLocalContext.locator(".qa-destination-context").waitFor();
  await refreshedLocalContext.getByText("Examples use your", { exact: false }).waitFor();
  const summaryAfterContextRefresh = await page
    .locator('[aria-labelledby="trip-money-pass-title"]')
    .innerText();
  assert(
    summaryAfterContextRefresh === baselineSummary,
    "trip-budget/e2e: current local-context refresh changed the saved remaining-budget state",
  );
  const refreshedRateHistory = page.locator(".qa-reference-history");
  if (!(await refreshedRateHistory.evaluate((details) => details.open))) {
    await refreshedRateHistory.locator("summary").click();
  }
  assert(
    (await refreshedRateHistory.locator(".qa-reference-history__item").count()) ===
      baselineHistoryCount,
    "trip-budget/e2e: current local-context refresh changed stored FX observation count",
  );
  assert(
    (await refreshedRateHistory.innerText()) === baselineHistory,
    "trip-budget/e2e: current local-context refresh changed stored FX observation history",
  );
  await assertAxe(page, "trip-budget/local-context");

  // Exercise the real Camera confirmation boundary with the test-only
  // deterministic extractor. The image still goes through decode/re-encode,
  // candidate signing, explicit user confirmation and a separate spend POST.
  await page.getByRole("link", { name: "Scan a price", exact: true }).click();
  await page.getByRole("heading", { name: "Scan a price", exact: true, level: 1 }).waitFor();
  await page.locator("form[data-price-photo][data-ready]").waitFor();
  // Choosing the photo is enough: the page sends it by itself.
  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        /\/saved\/scenarios\/\d+\/camera\/$/.test(new URL(response.url()).pathname),
    ),
    page.locator('input[type="file"]').setInputFiles(QA_PRICE_PHOTO),
  ]);
  await page.getByRole("heading", { name: "Is this the amount?", level: 2 }).waitFor();
  assert(
    (await page.getByLabel("Amount in JPY").inputValue()) === "4800",
    "camera/e2e: the amount read from the photo is not offered for correction",
  );
  assert(
    (await page.getByText("We do not keep the photo.", { exact: false }).count()) === 1,
    "camera/e2e: ephemeral-processing privacy boundary is missing",
  );
  await assertAxe(page, "camera/e2e/candidate");

  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        /\/saved\/scenarios\/\d+\/camera\/$/.test(new URL(response.url()).pathname),
    ),
    page.getByRole("button", { name: "This is right", exact: true }).click(),
  ]);
  await page.getByRole("heading", { name: "4800 JPY", level: 1 }).waitFor();
  // The confirmed amount can be put beside checked prices without leaving the page.
  await page.getByRole("link", { name: "Meal", exact: true }).click();
  await page.locator("#price-check-short [data-price-standing]").waitFor();
  assert(
    (await page.getByText("We did not keep your photo.", { exact: false }).count()) >= 1,
    "camera/e2e: confirmation page lost the no-raw-media persistence boundary",
  );
  await assertAxe(page, "camera/e2e/confirmed");

  await Promise.all([
    page.waitForURL((url) => /^\/saved\/scenarios\/\d+\/$/.test(url.pathname)),
    page.getByRole("button", { name: "Add to my spending", exact: true }).click(),
  ]);
  await page.getByText("4800 JPY added to your spending.", { exact: true }).waitFor();

  const updatedSummary = await page
    .locator('[aria-labelledby="trip-money-pass-title"]')
    .innerText();
  assert(
    updatedSummary.includes("Spent 4800 of"),
    `trip-budget/e2e: Camera-confirmed spend did not update the saved budget: ${updatedSummary}`,
  );
  assert(
    !updatedSummary.includes("Spent 0 of"),
    "trip-budget/e2e: stale zero-spend state remained after Camera confirmation",
  );
  const remainingMatch = updatedSummary.match(/Left to spend\s+([0-9\s.]+) JPY/);
  assert(
    remainingMatch,
    `trip-budget/e2e: updated saved budget omitted remaining amount: ${updatedSummary}`,
  );
  const expectedRemainingText = `${remainingMatch[1].trim()} JPY left`;

  if (BROWSER_ENGINE === "chromium") {
    const offlineControlAfterSpend = page.locator("[data-offline-trip-control]");
    await offlineControlAfterSpend
      .getByText("Your trip changed after you saved this copy. Refresh it before you go.", {
        exact: true,
      })
      .waitFor();
    const refreshOfflineButton = offlineControlAfterSpend.getByRole("button", {
      name: "Refresh offline copy",
      exact: true,
    });
    const refreshedSnapshotResponsePromise = page.waitForResponse(
      (response) =>
        response.request().method() === "GET" &&
        /\/saved\/scenarios\/\d+\/offline-snapshot\/$/.test(new URL(response.url()).pathname),
    );
    await refreshOfflineButton.click();
    const refreshedSnapshotResponse = await refreshedSnapshotResponsePromise;
    assert(
      refreshedSnapshotResponse.status() === 200,
      `offline-trip/e2e: refresh returned ${refreshedSnapshotResponse.status()}`,
    );
    await offlineControlAfterSpend
      .getByText("Saved on this device. It is a copy and does not update itself.", {
        exact: true,
      })
      .waitFor();

    const cachedSnapshotText = await page.evaluate(async () => {
      const control = document.querySelector("[data-offline-trip-control]");
      const snapshotPath = control?.getAttribute("data-offline-trip-snapshot-url");
      if (!snapshotPath) return "";
      const cache = await caches.open("cultural-currency-private-trip-v1");
      const response = await cache.match(new URL(snapshotPath, window.location.origin).toString());
      return response ? await response.text() : "";
    });
    assert(
      cachedSnapshotText.includes("spent") && cachedSnapshotText.includes("4800"),
      "offline-trip/e2e: refreshed private snapshot did not capture confirmed spend",
    );
  }

  // Browser-level Offline Pack evidence: the scenario was reloaded during the
  // service-worker lifecycle above, so reopen the disclosure before using its canonical CTA.
  const offlinePackDetails = page.locator("#offline-trip-tools details");
  if ((await offlinePackDetails.getAttribute("open")) === null) {
    await offlinePackDetails.locator("summary").click();
  }

  // Download the actual attachment, inspect its self-contained HTML, then render that HTML
  // without network.
  const [offlineDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download file", exact: true }).click(),
  ]);
  assert(
    /^cultural-currency-.*-offline-\d{4}-\d{2}-\d{2}\.html$/.test(
      offlineDownload.suggestedFilename(),
    ),
    `offline-pack/e2e: unexpected filename ${offlineDownload.suggestedFilename()}`,
  );
  const offlinePath = await offlineDownload.path();
  assert(offlinePath, "offline-pack/e2e: browser did not materialize the downloaded pack");
  const offlineHtml = await readFile(offlinePath, "utf8");
  assert(
    offlineHtml.includes("Offline means stored, not live."),
    "offline-pack/e2e: stored-not-live freshness semantics are missing",
  );
  assert(
    /spent\s+4800 JPY/i.test(offlineHtml),
    "offline-pack/e2e: Camera-confirmed spend is missing from the downloaded pack",
  );
  assert(
    offlineHtml.includes('data-offline-pack-version="1"') &&
      !offlineHtml.toLowerCase().includes("<script") &&
      !offlineHtml.toLowerCase().includes('rel="stylesheet"'),
    "offline-pack/e2e: downloaded pack is not a self-contained script-free artifact",
  );
  const offlinePage = await page.context().newPage();
  await offlinePage.setContent(offlineHtml, { waitUntil: "load" });
  await offlinePage.getByText("Offline means stored, not live.", { exact: true }).waitFor();
  await assertNoHorizontalOverflow(offlinePage, "offline-pack/e2e");
  await assertAxe(offlinePage, "offline-pack/e2e");
  await offlinePage.close();

  if (BROWSER_ENGINE === "chromium") {
    const offlineControlForRemoval = page.locator("[data-offline-trip-control]");
    await offlineControlForRemoval
      .getByRole("button", { name: "Remove offline copy", exact: true })
      .click();
    await offlineControlForRemoval
      .getByText("Offline copy removed from this device.", { exact: true })
      .waitFor();

    const removedOfflineState = await page.evaluate(async () => {
      const cache = await caches.open("cultural-currency-private-trip-v1");
      const cacheEntries = (await cache.keys()).map((request) => new URL(request.url).pathname);
      const metadata = JSON.parse(
        localStorage.getItem("cultural-currency.offline-trips.v1") ?? "[]",
      );
      return { cacheEntries, metadata };
    });
    assert(
      removedOfflineState.cacheEntries.length === 0 &&
        Array.isArray(removedOfflineState.metadata) &&
        removedOfflineState.metadata.length === 0,
      `offline-trip/e2e: remove left private device state behind: ${JSON.stringify(removedOfflineState)}`,
    );
  }

  await page.getByRole("button", { name: "Remove entry" }).waitFor();
  await assertNoHorizontalOverflow(page, "trip-budget/e2e");
  await assertAxe(page, "trip-budget/e2e");

  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  const returningTrip = page.locator(".qa-returning-trip-home");
  await returningTrip.waitFor();
  await returningTrip.getByRole("heading", { name: "QA Tokyo budget", level: 2 }).waitFor();
  const returningTripText = await returningTrip.innerText();
  assert(
    returningTripText.toLowerCase().includes("upcoming trip"),
    `returning-trip/e2e: saved future trip was not promoted on clean home: ${returningTripText}`,
  );
  assert(
    returningTripText.includes(expectedRemainingText),
    `returning-trip/e2e: saved confirmed spend was not reflected on home; expected ${expectedRemainingText}: ${returningTripText}`,
  );
  assert(
    returningTripText.includes("The rate changes only when you check it"),
    "returning-trip/e2e: home continuity omitted the no-auto-refresh trust boundary",
  );
  assert(
    (await returningTrip.getByRole("link", { name: "Convert", exact: true }).count()) === 1,
    "returning-trip/e2e: canonical money-context re-entry disappeared when Camera is available",
  );
  assert(
    (await returningTrip.getByRole("link", { name: "Scan a price", exact: true }).count()) === 1,
    "returning-trip/e2e: Camera action is missing from the active continuity surface",
  );
  await assertNoHorizontalOverflow(page, "returning-trip/e2e");
  await assertAxe(page, "returning-trip/e2e");
}

async function assertCountryScene(page) {
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });

  const half = page.locator('[data-country-side="source"]');
  // On a phone the photograph of today needs no caption: the button to the story names the place.
  const caption = (text) =>
    half.locator("[data-scene-landmark]", { hasText: text }).waitFor({ state: "attached" });
  await caption("Helsinki Cathedral");

  await page.locator("#source-picker-trigger").click();
  await page.keyboard.type("Sweden");
  await page
    .locator("[data-picker-dialog='source'] [data-picker-option]", { hasText: "Sweden" })
    .first()
    .click();

  await caption("Stockholm");
  const scene = await half.evaluate((element) => ({
    theme: element.dataset.countryTheme,
    image: element.querySelector("[data-scene-image]")?.getAttribute("src") ?? "",
    credit: document.querySelector("[data-scene-credit='source']")?.textContent ?? "",
    amountCurrency: document.getElementById("amount-currency")?.textContent?.trim(),
  }));
  assert(
    scene.theme === "se" &&
      /\/se-/.test(scene.image) &&
      scene.credit.includes("CC BY-SA") &&
      scene.amountCurrency === "SEK",
    `country-scene: half did not become the chosen country: ${JSON.stringify(scene)}`,
  );
  await assertNoHorizontalOverflow(page, "country-scene");
  await assertAxe(page, "country-scene");
  // The next visit would open with Sweden. The flow after this one starts as a first visit.
  // The page is opened anew as well: one still showing Sweden would remember it again.
  await page.waitForLoadState("networkidle");
  await page.context().clearCookies({ name: /^(last-pair|this-visit)$/ });
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  assert(
    (await page.locator("#id_source_currency").inputValue()) === "EUR",
    "country-scene: the next flow does not start as a first visit",
  );
}

async function assertReducedMotion(page, surface) {
  // What began before the switch may still end. Only what moves after it counts.
  await waitForFinishedMotion(page, `${surface}/reduced-motion`);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const state = await page.evaluate(async () => {
    const frame = () => new Promise((resolve) => requestAnimationFrame(resolve));
    await frame();
    await frame();
    return {
      matches: matchMedia("(prefers-reduced-motion: reduce)").matches,
      // By length and not by the clock, so a slow computer gives the same answer as a fast one.
      moving: document
        .getAnimations()
        .filter((motion) => motion.playState === "running" || motion.pending)
        .filter((motion) => motion.effect?.getComputedTiming().endTime > 100)
        .map((motion) => motion.animationName ?? motion.transitionProperty ?? "motion"),
    };
  });
  assert(state.matches, `${surface}: reduced-motion media emulation did not apply`);
  assert(
    state.moving.length === 0,
    `${surface}: still moving in reduced-motion mode: ${state.moving.join(", ")}`,
  );
  await assertNoHorizontalOverflow(page, `${surface}/reduced-motion`);
}

async function assertForcedColors(page, surface) {
  await page.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
  assert(
    await page.evaluate(() => matchMedia("(forced-colors: active)").matches),
    `${surface}: forced-colors media emulation did not apply`,
  );

  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  // Establish keyboard modality first. Headless Chromium can otherwise treat a direct
  // programmatic focus after pointer-driven flows as not :focus-visible.
  await page.keyboard.press("Tab");
  const focusTarget =
    surface === "converter"
      ? page.locator("#workspace-amount")
      : surface === "current-converter"
        ? page.locator("#id_amount")
        : page.locator(".qa-skip-link");
  await focusTarget.focus();

  const focusState = await focusTarget.evaluate((element) => {
    const candidates = [
      element,
      element.closest(".qa-live-sum"),
      element.closest(".qa-selector-trigger"),
      element.closest(".qa-primary-button"),
      element.closest(".qa-swap-button"),
    ].filter(Boolean);

    return candidates.map((candidate) => {
      const style = getComputedStyle(candidate);
      return {
        outlineStyle: style.outlineStyle,
        outlineWidth: style.outlineWidth,
        boxShadow: style.boxShadow,
      };
    });
  });
  const hasVisibleFocus = focusState.some(
    (style) =>
      (style.outlineStyle !== "none" && style.outlineWidth !== "0px") || style.boxShadow !== "none",
  );
  assert(hasVisibleFocus, `${surface}: focus indicator disappears in forced-colors mode`);
  await assertNoHorizontalOverflow(page, `${surface}/forced-colors`);
}

async function prepareScreenshotState(page) {
  await page.emulateMedia({ forcedColors: "none", reducedMotion: "no-preference" });
  await page.evaluate(() => {
    document.documentElement.style.removeProperty("font-size");
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
  });
  await waitForStableLayout(page);
}

async function assertTextExpansion(page, surface) {
  await page.emulateMedia({ forcedColors: "none", reducedMotion: "reduce" });
  await page.evaluate(() => {
    document.documentElement.style.fontSize = "200%";
  });
  await waitForStableLayout(page);
  await assertNoHorizontalOverflow(page, `${surface}/text-200`);

  const clippedInteractive = await page
    .locator("button, input, summary, a")
    .evaluateAll((elements) =>
      elements
        .filter((element) => {
          const style = getComputedStyle(element);
          return (
            element.clientWidth > 0 &&
            element.scrollWidth > element.clientWidth + 1 &&
            style.overflowX === "hidden"
          );
        })
        .map(
          (element) =>
            element.id || element.getAttribute("aria-label") || element.textContent?.trim(),
        )
        .filter(Boolean),
    );
  assert(
    clippedInteractive.length === 0,
    `${surface}: clipped interactive text after expansion: ${clippedInteractive.join(", ")}`,
  );

  const clippedText = await page.evaluate(() => {
    const found = new Set();
    const words = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (words.nextNode()) {
      const node = words.currentNode;
      const parent = node.parentElement;
      if (!node.textContent.trim() || !parent) continue;
      if (parent.closest("svg, script, style, template, option, [aria-hidden='true']")) continue;
      if (!parent.checkVisibility({ visibilityProperty: true })) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const box of range.getClientRects()) {
        if (box.width < 2) continue;
        // The nearest box that hides or scrolls its overflow decides whether the words are cut.
        for (let holder = parent; holder; holder = holder.parentElement) {
          const overflow = getComputedStyle(holder).overflowX;
          const frame = holder.getBoundingClientRect();
          const onlyForScreenReaders = frame.width <= 2 || frame.height <= 2;
          if (onlyForScreenReaders || /auto|scroll/.test(overflow)) break;
          if (!/hidden|clip/.test(overflow)) continue;
          if (box.right > frame.right + 1 || box.left < frame.left - 1) {
            found.add(node.textContent.trim().slice(0, 60));
          }
          break;
        }
      }
    }
    return [...found];
  });
  assert(
    clippedText.length === 0,
    `${surface}: text cut off after expansion: ${clippedText.join(" | ")}`,
  );
}

async function assertConverterTransitionLayout(page) {
  const workspace = page.locator(".qa-workspace");
  const source = page.locator(".qa-workspace__context--source");
  const destination = page.locator(".qa-workspace__context--destination");

  for (const state of [
    // Two countries stand side by side, on phones too, until two halves no longer fit (ADR-023).
    { width: 279, mode: "compact" },
    { width: 281, mode: "wide" },
    { width: 767, mode: "wide" },
    { width: 768, mode: "wide" },
  ]) {
    await workspace.evaluate((element, width) => {
      element.style.width = `${width}px`;
      element.style.maxWidth = "none";
    }, state.width);

    const sourceBox = await source.boundingBox();
    const destinationBox = await destination.boundingBox();
    assert(
      sourceBox && destinationBox,
      `converter/container-${state.width}: bilateral contexts are not measurable`,
    );

    if (state.mode === "compact") {
      assert(
        destinationBox.y > sourceBox.y + 2,
        `converter/container-${state.width}: expected compact stacked bilateral layout`,
      );
    } else {
      assert(
        Math.abs(destinationBox.y - sourceBox.y) <= 2,
        `converter/container-${state.width}: expected wide simultaneous bilateral layout`,
      );
    }
  }

  await workspace.evaluate((element) => {
    element.style.removeProperty("width");
    element.style.removeProperty("max-width");
  });
}

async function installLayoutShiftObserver(page) {
  await page.addInitScript(() => {
    window.__qaLayoutShiftScore = null;
    window.__qaLayoutShiftEntries = [];
    if (
      typeof PerformanceObserver === "undefined" ||
      !PerformanceObserver.supportedEntryTypes?.includes("layout-shift")
    ) {
      return;
    }

    const describeNode = (node) => {
      if (!(node instanceof Element)) return "unknown";
      if (node.id) return `#${node.id}`;
      const classes = [...node.classList].slice(0, 3);
      return `${node.tagName.toLowerCase()}${classes.map((name) => `.${name}`).join("")}`;
    };

    window.__qaLayoutShiftScore = 0;
    const observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        window.__qaLayoutShiftScore += entry.value;
        window.__qaLayoutShiftEntries.push({
          value: Math.round(entry.value * 10000) / 10000,
          sources: (entry.sources ?? []).map((source) => ({
            node: describeNode(source.node),
            previousRect: source.previousRect,
            currentRect: source.currentRect,
          })),
        });
      }
    });
    observer.observe({ type: "layout-shift", buffered: true });
    window.__qaLayoutShiftObserver = observer;
  });
}

async function collectPerformance(page) {
  return page.evaluate(() => {
    const resources = performance.getEntriesByType("resource");
    // The service worker registers after load on purpose, so whether it is already listed here
    // depends on timing. assertPwaFoundation checks it on its own.
    const notInitial = ["/favicon.ico", "/service-worker.js"];
    const applicationResources = resources.filter(
      (entry) => !notInitial.includes(new URL(entry.name).pathname),
    );
    const sum = (entries, key) => entries.reduce((total, entry) => total + (entry[key] || 0), 0);
    const byExtension = (extension) =>
      applicationResources.filter((entry) => new URL(entry.name).pathname.endsWith(extension));
    const navigation = performance.getEntriesByType("navigation")[0];

    return {
      requestCount: applicationResources.length + (navigation ? 1 : 0),
      browserRequestCount: resources.length + (navigation ? 1 : 0),
      requestPaths: applicationResources.map(
        (entry) => `${entry.initiatorType} ${new URL(entry.name).pathname}`,
      ),
      transferBytes: sum(applicationResources, "transferSize"),
      encodedBodyBytes: sum(applicationResources, "encodedBodySize"),
      jsEncodedBodyBytes: sum(byExtension(".js"), "encodedBodySize"),
      jsPaths: byExtension(".js").map((entry) => new URL(entry.name).pathname),
      cssEncodedBodyBytes: sum(byExtension(".css"), "encodedBodySize"),
      imageEncodedBodyBytes: applicationResources
        .filter((entry) => ["img", "image"].includes(entry.initiatorType))
        .reduce((total, entry) => total + (entry.encodedBodySize || 0), 0),
      layoutShiftScore:
        typeof window.__qaLayoutShiftScore === "number"
          ? Math.round(window.__qaLayoutShiftScore * 10000) / 10000
          : null,
      layoutShiftEntries: Array.isArray(window.__qaLayoutShiftEntries)
        ? window.__qaLayoutShiftEntries
        : [],
      domContentLoadedMs: navigation
        ? Math.round(navigation.domContentLoadedEventEnd - navigation.startTime)
        : null,
      loadMs: navigation ? Math.round(navigation.loadEventEnd - navigation.startTime) : null,
    };
  });
}

async function assertCspEnforcement(browser) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  try {
    const response = await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    assert(response?.ok(), "csp/enforcement: converter request failed");
    await assertContentSecurityPolicyHeader(response, "csp/enforcement");

    const result = await page.evaluate(async () => {
      window.__qaInlineScriptExecuted = false;
      const violations = [];
      const listener = (event) => {
        violations.push({
          effectiveDirective: event.effectiveDirective,
          blockedURI: event.blockedURI,
        });
      };
      document.addEventListener("securitypolicyviolation", listener);

      const script = document.createElement("script");
      script.textContent = "window.__qaInlineScriptExecuted = true;";
      document.body.appendChild(script);

      await new Promise((resolve) => setTimeout(resolve, 100));
      document.removeEventListener("securitypolicyviolation", listener);

      return {
        inlineScriptExecuted: window.__qaInlineScriptExecuted,
        violations,
      };
    });

    assert(
      result.inlineScriptExecuted === false,
      "csp/enforcement: an injected inline script executed under enforced CSP",
    );
    assert(
      result.violations.some((violation) =>
        String(violation.effectiveDirective).startsWith("script-src"),
      ),
      `csp/enforcement: browser emitted no script CSP violation: ${JSON.stringify(result.violations)}`,
    );

    return {
      enforcedHeader: true,
      inlineScriptBlocked: true,
      violationEventObserved: true,
    };
  } finally {
    await context.close();
  }
}

async function assertNoJavaScriptSavedStateFallback(browser) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    javaScriptEnabled: false,
  });
  const page = await context.newPage();

  try {
    const converterUrl = new URL("/", BASE_URL);
    converterUrl.search = new URLSearchParams({
      convert: "1",
      amount: "12",
      source_country: "JP",
      source_currency: "JPY",
      destination_country: "JP",
      destination_currency: "JPY",
      rate_mode: "latest",
    }).toString();

    const converterResponse = await page.goto(converterUrl.toString(), {
      waitUntil: "networkidle",
    });
    assert(converterResponse?.ok(), "no-js converter deep link failed");
    await page.locator("#current-conversion-result").waitFor();

    const saveButton = page.locator("[data-save-pair]");
    assert(
      (await saveButton.count()) === 1,
      "no-js converter is missing the save enhancement marker",
    );
    assert(await saveButton.isHidden(), "no-js converter exposed an inert Save pair button");
    assert(
      await page
        .locator("#conversion-result-region")
        .getByRole("link", { name: "Saved & recent" })
        .isVisible(),
      "no-js converter should retain a path to the Saved & recent explanation",
    );

    assert(
      await page.locator("[data-device-trip-form] button").isDisabled(),
      "no-js converter exposed a device-trip form that cannot save",
    );

    const savedResponse = await page.goto(`${BASE_URL}/saved/`, { waitUntil: "networkidle" });
    assert(savedResponse?.ok(), "no-js Saved & recent page failed");
    const savedPageText = await page.locator("body").innerText();
    assert(
      savedPageText.includes("JavaScript is needed to show what you saved in this browser."),
      "no-js Saved page did not expose the browser-local storage explanation",
    );
    assert(
      await page.locator("[data-favourites-empty]").isHidden(),
      "no-js Saved page falsely claimed that favourites were empty",
    );
    assert(
      await page.locator("[data-recents-empty]").isHidden(),
      "no-js Saved page falsely claimed that recent history was empty",
    );
    await assertNoHorizontalOverflow(page, "saved-state/no-js");

    return {
      converterResultRendered: true,
      inertSaveHidden: true,
      savedPageUnknownStateHonest: true,
    };
  } finally {
    await context.close();
  }
}

async function assertQuickPhrase(browser) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    await context.addInitScript(() => {
      window.__speechStarts = 0;
      window.SpeechRecognition = class {
        start() {
          window.__speechStarts += 1;
          setTimeout(() => {
            this.onresult({ results: [[{ transcript: "1,500 dollars in Tokyo" }]] });
            this.onend();
          }, 0);
        }
        abort() {}
      };
    });
    const page = await context.newPage();
    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    const input = page.locator("#quick-phrase-input");
    const voice = page.locator("[data-quick-phrase-voice]");
    await voice.waitFor({ state: "visible" });
    assert(
      (await page.evaluate(() => window.__speechStarts)) === 0,
      "quick phrase: listened before the visitor asked",
    );

    await voice.click();
    await page.waitForFunction(() => document.querySelector("#quick-phrase-input")?.value);
    assert(
      (await input.inputValue()) === "1500 dollars in Tokyo",
      `quick phrase: unexpected dictated text ${await input.inputValue()}`,
    );
    assert(
      new URL(page.url()).pathname === "/" && !new URL(page.url()).search,
      "quick phrase: dictated text was sent without review",
    );

    await input.press("Enter");
    await page.locator("#quick-phrase-message").waitFor();
    await assertAxe(page, "quick-phrase/question");
    await page.getByRole("button", { name: "US dollar" }).click();
    await page.waitForURL((url) => url.searchParams.get("convert") === "1");
    const { searchParams } = new URL(page.url());
    assert(
      searchParams.get("amount") === "1500" &&
        searchParams.get("source_currency") === "USD" &&
        searchParams.get("destination_city_slug") === "tokyo",
      `quick phrase: unexpected conversion ${searchParams}`,
    );
  } finally {
    await context.close();
  }
}

// Every screen shows one region at a time. The tabs are plain links, so they need no JavaScript.
async function assertExploreRegionTabs(page) {
  const visibleRegions = () =>
    page
      .locator(".qa-explore-region:visible")
      .evaluateAll((regions) => regions.map((region) => region.id));
  const tabs = page.locator(".qa-explore-region-nav");
  const regionCount = await page.locator(".qa-explore-region").count();

  const first = await visibleRegions();
  assert(first.length === 1, `explore/tabs: expected one open region, got ${first}`);
  // The directory itself, without the header and the footer that every page shares.
  const height = await page.locator("main").evaluate((main) => main.offsetHeight);
  assert(height < 6700, `explore/tabs: the phone page grew back to ${height}px`);

  await tabs.getByRole("link", { name: "Europe", exact: true }).click();
  const europe = await visibleRegions();
  assert(
    europe.length === 1 && europe[0] === "region-europe",
    `explore/tabs: Europe opened ${europe}`,
  );
  assert(
    await tabs.evaluate((element) => element.getBoundingClientRect().top >= 0),
    "explore/tabs: the tabs left the screen after a tap",
  );

  await tabs.getByRole("link", { name: "All", exact: true }).click();
  assert(
    (await visibleRegions()).length === regionCount,
    "explore/tabs: All did not open every region",
  );

  await page.goBack();
  assert((await visibleRegions())[0] === "region-europe", "explore/tabs: Back lost the region");
}

async function assertNoJavaScriptExplore(browser) {
  const context = await browser.newContext({
    javaScriptEnabled: false,
    viewport: { width: 390, height: 844 },
  });
  try {
    const page = await context.newPage();
    const response = await page.goto(`${BASE_URL}/explore/`, { waitUntil: "load" });
    assert(
      response?.ok(),
      `explore/no-js: request failed with ${response?.status() ?? "no response"}`,
    );

    await page
      .getByRole("heading", { name: "Know the money before you know the place." })
      .waitFor();
    await page.getByRole("heading", { name: "Where are you going?" }).waitFor();
    assert(
      (await page.locator(".qa-explore-collection").count()) >= 4,
      "explore/no-js: curated collections disappeared without JavaScript",
    );
    assert(
      (await page.locator(".qa-explore-region-nav a").count()) >= 4,
      "explore/no-js: regional navigation disappeared without JavaScript",
    );
    assert(
      (await page.locator(".qa-explore-city-row").filter({ hasText: "Tokyo" }).count()) === 1,
      "explore/no-js: reviewed Tokyo city row disappeared without JavaScript",
    );
    assert(
      (await page.locator("[data-save-place]:visible").count()) === 0,
      "explore/no-js: browser-only save controls became visible without JavaScript",
    );
    const aiForm = page.locator(".qa-explore-ai__form");
    if ((await aiForm.count()) === 1) {
      assert(
        (await aiForm.getAttribute("action")) === "/explore/explain/",
        "explore/no-js: contextual AI form lost its standard POST fallback",
      );
      assert(
        (await aiForm.getByRole("button", { name: "What should I notice here?" }).count()) === 1,
        "explore/no-js: approved AI prompt disappeared without JavaScript",
      );
    }
    await assertNoHorizontalOverflow(page, "explore/no-js");
    await assertExploreRegionTabs(page);
    return {
      collectionsVisible: true,
      regionalNavigationVisible: true,
      canonicalCityHandoffVisible: true,
    };
  } finally {
    await context.close();
  }
}

async function assertServerRenderedExploreAccessibility(browser) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const baseOrigin = new URL(BASE_URL).origin;
  await context.route("**/*", async (route) => {
    const request = route.request();
    const requestUrl = new URL(request.url());
    if (request.resourceType() === "script" && requestUrl.origin === baseOrigin) {
      await route.abort();
      return;
    }
    await route.continue();
  });

  try {
    const page = await context.newPage();
    const response = await page.goto(`${BASE_URL}/explore/`, { waitUntil: "load" });
    assert(
      response?.ok(),
      `explore/server-rendered-a11y: request failed with ${response?.status() ?? "no response"}`,
    );
    await page
      .getByRole("heading", { name: "Know the money before you know the place." })
      .waitFor();
    assert(
      (await page.locator(".qa-explore-collection").count()) >= 4,
      "explore/server-rendered-a11y: curated collections require application JavaScript",
    );
    await assertAxe(page, "explore/server-rendered-a11y");
    return {
      applicationScriptsBlocked: true,
      axePassed: true,
    };
  } finally {
    await context.close();
  }
}

async function assertPremiumResponsiveTargets(page, label, selector) {
  const originalViewport = page.viewportSize();
  for (const width of [430, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await waitForStableLayout(page);
    await assertNoHorizontalOverflow(page, `${label}/${width}`);

    const undersized = await page.locator(selector).evaluateAll((elements) =>
      elements
        .filter((element) => {
          const style = window.getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return (
            style.display !== "none" &&
            style.visibility !== "hidden" &&
            rect.width > 0 &&
            rect.height > 0 &&
            rect.height < 44
          );
        })
        .map((element) => {
          const rect = element.getBoundingClientRect();
          return {
            text: element.textContent?.trim().replace(/\s+/g, " ").slice(0, 80) ?? "",
            height: Math.round(rect.height * 10) / 10,
          };
        }),
    );
    assert(
      undersized.length === 0,
      `${label}/${width}: interactive targets below 44px: ${JSON.stringify(undersized)}`,
    );
  }

  if (originalViewport) {
    await page.setViewportSize(originalViewport);
    await waitForStableLayout(page);
  }
}

/** Every story names an open source, and none is longer than one phone screen. */
async function assertCurrencyStories(page, label, expected) {
  const stories = page.locator(".qa-money-story");
  assert(
    (await stories.count()) === expected,
    `${label}: expected ${expected} stories, found ${await stories.count()}`,
  );
  for (const story of await stories.all()) {
    const part = await story.getAttribute("data-story-part");
    assert(
      (await story.locator(".qa-money-story__source a[href^='https://']").count()) > 0,
      `${label}: the ${part} story lost its source`,
    );
    const height = (await story.boundingBox())?.height ?? 0;
    assert(height > 0 && height <= 640, `${label}: the ${part} story takes ${height}px`);
  }
}

async function assertMoneyCultureStoryQuality(page) {
  await page.getByRole("heading", { name: "The yen and the euro", exact: true }).waitFor();
  await assertCurrencyStories(page, "money-culture-story", 6);
  const timeline = page.locator(".qa-story-timeline__item");
  assert((await timeline.count()) > 0, "money-culture-story: the dates are missing");
  assert(
    !/france/i.test((await timeline.allInnerTexts()).join(" ")),
    "money-culture-story: dates of a country outside the pair are shown",
  );
}

async function assertCurrencyStoryPage(page) {
  await page
    .getByRole("heading", { name: "The story of the Canadian dollar", exact: true })
    .waitFor();
  await assertCurrencyStories(page, "currency-story", 3);
  await page.getByRole("link", { name: "Yen", exact: true }).click();
  await page.getByRole("heading", { name: "The story of the yen", exact: true }).waitFor();
  await assertCurrencyStories(page, "currency-story/yen", 3);
  await assertAxe(page, "currency-story/yen");
}

async function assertPicturesPage(page) {
  await page.getByRole("heading", { name: "Money and the world in pictures" }).waitFor();
  await page.getByRole("link", { name: /^Banknotes/ }).click();
  await page.waitForURL(/show=note/);
  await page.getByRole("heading", { name: "Banknotes", exact: true, level: 1 }).waitFor();
  const cards = page.locator(".qa-picture-card");
  const count = await cards.count();
  assert(count >= 8, `pictures: only ${count} banknotes`);
  // A picture that was promised is really drawn, and the whole card opens it.
  const first = cards.first();
  await first.scrollIntoViewIfNeeded();
  await page.waitForFunction(
    () => document.querySelector(".qa-picture-card img")?.naturalWidth > 0,
  );
  await first.click({ position: { x: 40, y: 40 } });
  await page.waitForURL(/\/pictures\/[a-z0-9-]+\/$/);
  await page.getByText("Source of the fact", { exact: true }).waitFor();
  await assertAxe(page, "pictures/one");
  await page.goBack();
  await page.getByLabel("Country", { exact: true }).selectOption("SE");
  await page.getByRole("button", { name: "Show", exact: true }).click();
  await page.waitForURL(/country=SE/);
  await page.getByRole("heading", { name: "Sweden", exact: true, level: 1 }).waitFor();
  await assertAxe(page, "pictures/country");
}

async function assertCurrencyPairPage(page) {
  const address = page.url();
  const canonical = await page.locator('link[rel="canonical"]').getAttribute("href");
  assert(canonical?.endsWith("/convert/eur/jpy/"), `currency-pair: canonical is ${canonical}`);
  const picture = await page.locator('meta[property="og:image"]').getAttribute("content");
  const drawn = await page.request.get(new URL(picture ?? "", address).href);
  assert(
    drawn.ok() && drawn.headers()["content-type"] === "image/jpeg",
    "currency-pair: the link picture is not a JPEG",
  );

  await page.getByLabel("Your sum in EUR").fill("250");
  await page.getByRole("button", { name: "Convert at today\u2019s rate" }).click();
  await page.waitForURL(/convert=1/);
  await page.locator("[data-conversion-place-value]").first().waitFor();

  // The conversion kept its rate, so the public page now names a day instead of a year.
  await page.goto(address);
  await page.getByText("100 EUR is about").waitFor();
  await page.getByRole("heading", { name: "What 100 EUR buys in Tokyo" }).waitFor();
  assert((await page.locator(".qa-pair__sums tbody tr").count()) === 16, "currency-pair: sums");
  await page.getByRole("link", { name: "JPY to EUR", exact: true }).click();
  await page.waitForURL(/\/convert\/jpy\/eur\/$/);
  await waitForStableLayout(page);
  await assertAxe(page, "currency-pair/swapped");
}

async function assertHistoricalSeriesQuality(page) {
  await page.getByRole("heading", { name: "Historical trend surface", exact: true }).waitFor();

  const timeline = page.locator(".qa-rate-timeline");
  await timeline
    .getByRole("heading", { name: "Where it started, turned and ended", exact: true })
    .waitFor();
  const landmarks = timeline.locator(".qa-rate-timeline__item");
  assert(
    (await landmarks.count()) >= 2,
    "rate-series: expected at least range-start and range-end timeline landmarks",
  );

  const dates = await timeline
    .locator("time")
    .evaluateAll((elements) => elements.map((element) => element.getAttribute("datetime") ?? ""));
  assert(
    dates.every((value, index) => index === 0 || value >= dates[index - 1]),
    `rate-series: timeline landmarks are not chronological: ${JSON.stringify(dates)}`,
  );
  assert(
    new Set(dates).size === dates.length,
    `rate-series: timeline duplicated an observation date: ${JSON.stringify(dates)}`,
  );
  assert(
    (await timeline.locator(".qa-rate-timeline__item.is-selected").count()) === 1,
    "rate-series: selected historical observation is not uniquely marked",
  );
  assert(
    (await timeline.getByText(/exchange rates only, not prices/i).count()) === 1,
    "rate-series: historical FX boundary is missing from the timeline",
  );

  const periods = page.locator(".qa-chart-period-control");
  assert(
    (await periods.getByRole("link", { name: "1 year", exact: true }).count()) === 1 &&
      (await periods.getByRole("link", { name: "5 years", exact: true }).count()) === 1 &&
      (await periods.getByRole("link", { name: "10 years", exact: true }).count()) === 1,
    "rate-series: bounded period controls are incomplete",
  );
  assert(
    (await periods
      .getByRole("link", { name: "1 year", exact: true })
      .getAttribute("aria-current")) === "page",
    "rate-series: active period is not exposed semantically",
  );

  const chart = page.locator("[data-rate-chart]");
  await chart.waitFor();
  await page.waitForFunction(
    () =>
      document.querySelector("[data-rate-chart]")?.getAttribute("data-rate-chart-enhanced") ===
      "true",
  );

  const historicalEvidence = page.locator(".qa-historical-evidence");
  if ((await historicalEvidence.count()) === 1) {
    assert(
      (await historicalEvidence.locator(".qa-media").count()) === 1,
      "rate-series: historical evidence surface rendered without managed media",
    );
    const provenance = historicalEvidence.locator(".qa-media__provenance");
    if ((await provenance.count()) === 1) {
      assert(
        !(await provenance.evaluate((element) => element.hasAttribute("open"))),
        "rate-series: image provenance should be collapsed by default",
      );
      await provenance.locator("summary").click();
      assert(
        /Evidence|Temporal match|Creator|Rights|Retrieved/i.test(await provenance.innerText()),
        "rate-series: opened image provenance has no reviewed provenance facts",
      );
    }
  }

  const thenNow = page.locator(".qa-then-now");
  if ((await thenNow.count()) === 1) {
    assert(
      (await thenNow.locator(".qa-then-now__grid > article").count()) === 2,
      "rate-series: Then & Now lost its two-sided comparison structure",
    );
    for (const media of await thenNow.locator(".qa-then-now__media .qa-media").all()) {
      assert(
        Number(await media.locator("img").getAttribute("width")) > 0 &&
          Number(await media.locator("img").getAttribute("height")) > 0,
        "rate-series: Then & Now managed media lost intrinsic dimensions",
      );
    }
  }

  const table = page.locator(".qa-rate-series__table");
  assert(
    !(await table.evaluate((element) => element.hasAttribute("open"))),
    "rate-series: raw data table should be collapsed by default",
  );
  await table.locator("summary").click();
  assert(
    await table.evaluate((element) => element.hasAttribute("open")),
    "rate-series: raw data table did not open",
  );
  assert(
    (await table.locator("tbody tr").count()) > 0,
    "rate-series: opened raw data table has no published observations",
  );

  await assertPremiumResponsiveTargets(
    page,
    "rate-series/responsive",
    ".qa-chart-period-control__item, .qa-rate-series__custom > summary, .qa-rate-series__table > summary",
  );
  await assertAxe(page, "rate-series/interactive");
}
/** A comparison opens as a picture page of its own and starts again from there in one tap. */
// The places suggested under a result: the photograph arrives after the swap, and the link opens a
// comparison that already holds the sum and both places.
async function assertLookNext(page) {
  const places = page.locator("[data-look-next] [data-look-next-reason]");
  const count = await places.count();
  assert(count === 1 || count === 2, `look-next: ${count} suggestions instead of one or two`);
  await openLine(page, "Where to look next");
  await places.first().scrollIntoViewIfNeeded();
  await page.waitForFunction(() => {
    const image = document.querySelector("[data-look-next] img");
    return image instanceof HTMLImageElement && image.complete && image.naturalWidth > 0;
  });
  const compare = places.first().getByRole("link", { name: /^Compare / });
  const names = (await compare.innerText()).replace(/^Compare /, "").split(" and ");
  const next = await page.context().newPage();
  try {
    await next.goto(new URL(await compare.getAttribute("href"), page.url()).href);
    const chosen = await next
      .locator(".qa-destination-comparison__form select[name$='_destination'] option:checked")
      .allInnerTexts();
    assert(
      chosen.length === 2 && names.every((name, index) => chosen[index].startsWith(name)),
      `look-next: the comparison opened with ${chosen.join(" and ")}`,
    );
    assert(
      Number(await next.locator('input[name="amount"]').inputValue()) > 0,
      "look-next: the comparison opened without the sum",
    );
  } finally {
    await next.close();
  }
}

async function assertSharedPlaces(page, question) {
  const label = `places-share (${question})`;
  const href = await page
    .getByRole("link", { name: "Share as a picture", exact: true })
    .getAttribute("href");
  assert(href?.startsWith("/share/places/?snapshot="), `${label}: malformed share URL ${href}`);
  const shared = await page.context().newPage();
  const problems = [];
  shared.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  try {
    const response = await shared.goto(new URL(href, BASE_URL).toString(), {
      waitUntil: "networkidle",
    });
    assert(response?.ok(), `${label}: page failed with ${response?.status() ?? "no response"}`);
    await shared.getByRole("heading", { name: question, level: 1 }).waitFor();
    await shared.waitForFunction(() => {
      const image = document.querySelector(".qa-share-preview__image");
      return image instanceof HTMLImageElement && image.complete && image.naturalWidth === 1200;
    });
    await shared.getByRole("button", { name: "Copy the link", exact: true }).waitFor();
    await assertNoHorizontalOverflow(shared, label);
    await assertAxe(shared, label);
    await shared.getByRole("button", { name: "Compare with today’s rates", exact: true }).click();
    await shared.locator(".qa-destination-comparison__results, .qa-same-amount__results").waitFor();
    assert(problems.length === 0, `${label}: console errors: ${problems.join(" | ")}`);
  } finally {
    await shared.close();
  }
}

async function assertSameAmountQuality(page) {
  await page.getByRole("heading", { name: "One amount. Several places." }).waitFor();

  const form = page.locator(".qa-same-amount__form");
  await form.locator('input[name="amount"]').fill("100");
  await form.locator('select[name="source_currency"]').selectOption("EUR");
  // Every chosen place is on the screen, and the rest waits in its region.
  assert(
    (await form.locator("details:not([open]) input:checked").count()) === 0,
    "same-amount: a chosen place is hidden in a closed region",
  );
  for (const summary of await form.locator(".qa-same-amount__region > summary").all()) {
    await summary.click();
  }
  for (const destination of await form.locator('input[name="destinations"]').all()) {
    if (await destination.isChecked()) {
      await destination.uncheck();
    }
  }
  await form.locator('input[name="destinations"][value="FI:helsinki"]').check();
  await form.locator('input[name="destinations"][value="JP:tokyo"]').check();
  const selectedOrder = await form
    .locator('input[name="destinations"]:checked')
    .evaluateAll((elements) => elements.map((element) => element.value));

  const requestPromise = page.waitForRequest(
    (request) => request.url().endsWith("/explore/same-amount/") && request.method() === "POST",
  );
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/explore/same-amount/") && response.request().method() === "POST",
  );
  await form.getByRole("button", { name: "See it in each place", exact: true }).click();
  const [request, response] = await Promise.all([requestPromise, responsePromise]);
  assert(response.ok(), `same-amount: form submission returned ${response.status()}`);
  const submittedOrder = new URLSearchParams(request.postData() ?? "").getAll("destinations");
  assert(
    submittedOrder.length === 2,
    `same-amount: expected two submitted destinations, got ${JSON.stringify(submittedOrder)}`,
  );

  await page.getByRole("heading", { name: "What 100 EUR becomes" }).waitFor();
  const cards = page.locator(".qa-same-amount-card");
  assert(
    (await cards.count()) === 2,
    `same-amount: expected 2 result cards, found ${await cards.count()}`,
  );

  // Tokyo was chosen when the page opened, so it leads the list; Helsinki waits in its region.
  assert(
    JSON.stringify(selectedOrder) === JSON.stringify(["JP:tokyo", "FI:helsinki"]),
    `same-amount: deterministic checkbox selection drifted: ${JSON.stringify(selectedOrder)}`,
  );
  const renderedOrder = await cards.evaluateAll((elements) =>
    elements.map((element) => element.dataset.destinationToken ?? ""),
  );
  assert(
    JSON.stringify(renderedOrder) === JSON.stringify(submittedOrder),
    `same-amount: submitted destination order drifted: submitted=${JSON.stringify(submittedOrder)} rendered=${JSON.stringify(renderedOrder)}`,
  );
  assert(
    (await page.getByText("No winner is calculated.", { exact: true }).count()) === 1,
    "same-amount: neutral no-ranking boundary disappeared",
  );

  const availableCards = page.locator(
    ".qa-same-amount-card:not(.qa-same-amount-card--unavailable)",
  );
  const unavailableCards = page.locator(".qa-same-amount-card--unavailable");
  assert(
    (await availableCards.count()) > 0,
    "same-amount: expected at least one successful destination observation",
  );

  for (const card of await availableCards.all()) {
    assert(
      (await card.getByRole("link", { name: "Open conversion", exact: true }).count()) === 1,
      "same-amount: canonical conversion action is missing",
    );
    assert(
      (await card.locator(".qa-context-freshness-note").count()) === 1,
      "same-amount: reviewed local-context availability/freshness is not explicit",
    );
    assert(
      (await card.getByRole("link", { name: "Build budget", exact: true }).count()) === 1,
      "same-amount: canonical budget action is missing",
    );
    assert(
      (await card.getByRole("link", { name: "City money guide", exact: true }).count()) === 1,
      "same-amount: city profile action is missing or duplicated",
    );
  }

  if ((await unavailableCards.count()) > 0) {
    assert(
      (await page.getByText("Part of the view is unavailable.", { exact: true }).count()) === 1,
      "same-amount: partial-result status disappeared",
    );
    for (const card of await unavailableCards.all()) {
      assert(
        (await card.locator(".qa-same-amount-card__amount").count()) === 0,
        "same-amount: unavailable destination must not display an inferred amount",
      );
      assert(
        (await card.getByText("Reference rate unavailable", { exact: true }).count()) === 1,
        "same-amount: unavailable destination lost its fail-closed explanation",
      );
    }
  }

  const body = availableCards.first().locator(".qa-place-card__body");
  assert(
    /(About|At least|Up to|Less than) [\d]/.test(await body.innerText()),
    "same-amount: a place does not say what the sum buys there",
  );
  assert(
    (await body.locator("dd a[href^='https://']").count()) > 0,
    "same-amount: a price lost its source",
  );
  const paying = availableCards.first().locator(".qa-same-amount-card__payment");
  await paying.locator("summary").click();
  assert(
    await paying.evaluate((element) => element.hasAttribute("open")),
    "same-amount: the payment advice did not open",
  );
  await assertSharedPlaces(page, "100 EUR in Tokyo or Helsinki?");

  await assertPremiumResponsiveTargets(
    page,
    "same-amount/responsive",
    ".qa-same-amount-card__actions a, .qa-same-amount-card__payment summary",
  );
  await assertAxe(page, "same-amount/interactive");
}
async function assertLandmarkCover(page, expectedLandmark) {
  const cover = page.locator("[data-landmark-cover]").first();
  await cover.scrollIntoViewIfNeeded();
  await cover.locator("img").evaluate((image) => image.decode());
  const state = await cover.evaluate((element) => ({
    text: element.textContent ?? "",
    photoWidth: element.querySelector("img")?.naturalWidth ?? 0,
    credit: element.querySelector("a")?.getAttribute("href") ?? "",
  }));
  assert(
    state.text.includes(expectedLandmark) &&
      state.photoWidth > 0 &&
      state.credit.startsWith("https://commons.wikimedia.org/"),
    `landmark-cover: photo, name or credit is missing: ${JSON.stringify(state)}`,
  );
}

async function assertCountryMoneyGuideQuality(page) {
  await page.getByRole("heading", { name: "Money in Japan", level: 1 }).waitFor();
  await assertLandmarkCover(page, "Mount Fuji");

  assert(
    (await page.getByText("This guide does not show a live rate", { exact: false }).count()) === 1,
    "country-guide: must clearly disclose its provider-free scope",
  );

  await assertPriceLists(page, "country-guide");

  // A labelled div does not imply a group role: inspect via its owned DOM anchor instead.
  const actions = page.locator('[aria-label="Country money next steps"]');
  assert((await actions.locator("a").count()) === 3, "country-guide: canonical actions missing");
  const converterHref = await actions
    .getByRole("link", { name: "Convert money" })
    .getAttribute("href");
  const budgetHref = await actions
    .getByRole("link", { name: "Plan a budget" })
    .getAttribute("href");
  const compareHref = await actions
    .getByRole("link", { name: "Compare destinations" })
    .getAttribute("href");
  assert(converterHref && budgetHref && compareHref, "country-guide: a canonical URL is missing");
  const converterUrl = new URL(converterHref, BASE_URL);
  const budgetUrl = new URL(budgetHref, BASE_URL);
  const compareUrl = new URL(compareHref, BASE_URL);
  assert(
    converterUrl.searchParams.get("destination_country") === "JP" &&
      converterUrl.searchParams.get("destination_currency") === "JPY",
    "country-guide: converter lost canonical country/currency",
  );
  assert(
    budgetUrl.searchParams.get("destination") === "JP",
    "country-guide: budget handoff lost selected country",
  );
  assert(
    compareUrl.searchParams.get("left_destination") === "JP",
    "country-guide: comparison handoff lost country scope",
  );

  assert(
    (await page.locator("a[href^='https://']").count()) > 0,
    "country-guide: evidence source links disappeared",
  );
  // Inline provenance links have the WCAG inline-link target-size exception;
  // primary action controls remain subject to the 44px mobile target guard.
  await assertPremiumResponsiveTargets(
    page,
    "country-guide/responsive",
    '[aria-label="Country money next steps"] a, .qa-saved-row__actions a',
  );
  await assertAxe(page, "country-guide/interactive");
}

async function assertDailyRiddle(page, consoleErrors) {
  const field = page.locator("#riddle-guess");
  const guess = async (sum, tries) => {
    await field.fill(sum);
    await page.getByRole("button", { name: "Guess", exact: true }).click();
    await page.locator(`.qa-riddle-tries li:nth-child(${tries})`).waitFor();
  };
  await page.goto(`${BASE_URL}/riddle/`, { waitUntil: "networkidle" });
  await guess("999999999", 1);
  assert(
    /far\. It was less\. 4 guesses left/.test(
      (await page.locator("#riddle-status").textContent()).replace(/\s+/g, " "),
    ),
    "riddle: a guess is not announced",
  );
  await field.fill("soon");
  await page.getByRole("button", { name: "Guess", exact: true }).click();
  await page.locator("#riddle-error").waitFor();
  assert((await field.inputValue()) === "soon", "riddle: a mistake lost what was typed");
  await assertAxe(page, "riddle/error");
  // The browser reports the refused sum, which is what this step asked for.
  const refused = consoleErrors.findIndex((entry) => entry.includes("422"));
  if (refused >= 0) consoleErrors.splice(refused, 1);

  // Leaving and coming back on the same day goes on with the same game.
  await page.goto(`${BASE_URL}/riddle/`, { waitUntil: "load" });
  await page.waitForURL(/tried=999999999/);
  await page.waitForLoadState("networkidle");
  for (const [tries, sum] of ["0.01", "0.02", "0.03", "0.04"].entries())
    await guess(sum, tries + 2);
  await page.getByText("Not this time", { exact: false }).last().waitFor();
  assert(
    await page.evaluate(() => document.activeElement?.hasAttribute("data-riddle-answer")),
    "riddle: the answer did not take the focus of the field that went away",
  );
  await page.evaluate(() => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText: async (text) => {
          window.__copiedResult = text;
        },
      },
    });
  });
  await page.getByRole("button", { name: "Copy the result" }).click();
  await page.getByText("Result copied.").waitFor();
  const copied = await page.evaluate(() => window.__copiedResult ?? "");
  const country = await page
    .locator("#riddle-title")
    .evaluate((title) => title.firstChild?.textContent?.trim() || "no country");
  assert(
    copied.includes("X/5") &&
      copied.includes("/riddle/?day=") &&
      !copied.includes("tried") &&
      !copied.includes(country),
    `riddle: the shared result gives the answer away: ${copied}`,
  );
  await assertAxe(page, "riddle/answer");
  await assertNoHorizontalOverflow(page, "riddle/answer");
}

async function assertTimeMachineFlow(page, consoleErrors) {
  // Leaving while a module still loads makes Firefox report the cancelled import as an error.
  await page.goto(`${BASE_URL}/time-machine/`, { waitUntil: "networkidle" });
  await page.getByRole("link", { name: "Guess the sum" }).waitFor();
  await assertAxe(page, "time-machine/start");
  await page.goto(`${BASE_URL}/time-machine/?country=FI&year=1972&amount=100&ask=1`, {
    waitUntil: "networkidle",
  });
  const guesses = page.locator('a[href*="guess="]');
  assert((await guesses.count()) === 3, "time-machine: a friend's question needs three answers");
  await guesses.nth(1).click();
  await page.getByText("You guessed", { exact: false }).waitFor();
  await page.waitForLoadState("networkidle");

  await page.goto(`${BASE_URL}/time-machine/?country=FI&year=1972&amount=100`, {
    waitUntil: "load",
  });
  await assertLandmarkCover(page, "Aleksanterinkatu, Helsinki, November 1968");
  const share = page.locator("[data-share-card]");
  await share.getByRole("button", { name: "Copy the link" }).waitFor();
  await page.evaluate(() => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText: async (text) => {
          window.__copiedQuestion = text;
        },
      },
    });
  });
  await share.getByRole("button", { name: "Copy the link" }).click();
  await share.getByText("Link copied.").waitFor();
  const copied = await page.evaluate(() => window.__copiedQuestion ?? "");
  assert(
    copied.startsWith(BASE_URL) && copied.includes("ask=1") && !copied.includes("guess"),
    `time-machine: the friend link is wrong: ${copied}`,
  );
  await page.evaluate(() => {
    window.__timeMachineDocument = true;
  });
  await page.getByRole("link", { name: "1980", exact: true }).click();
  await page.waitForURL(/year=1980/);
  await page.getByRole("heading", { level: 2, name: "Finland 1980" }).waitFor();
  const arrived = await page.evaluate(() => ({
    sameDocument: window.__timeMachineDocument === true,
    focused: document.activeElement?.id ?? "",
    status: document.querySelector("#time-machine-status")?.textContent?.trim() ?? "",
    title: document.title,
  }));
  assert(
    arrived.sameDocument &&
      arrived.focused === "tm-stop-1980" &&
      arrived.status.startsWith("Finland, 1980:") &&
      arrived.title.includes("Finland, 1980"),
    `time-machine: changing the year lost focus, title or announcement: ${JSON.stringify(arrived)}`,
  );
  // The share control arrives with the swapped content and must work there too.
  await share.getByRole("button", { name: "Copy the link" }).waitFor();
  await waitForSettledPage(page);
  await assertAxe(page, "time-machine/year-changed");
  await page.goBack();
  await page.getByRole("heading", { level: 2, name: "Finland 1972" }).waitFor();

  await page.getByText("See the numbers by decade").click();
  await page.getByText("How we worked this out").click();
  await page.locator("#time-machine-more > summary").click();
  await waitForSettledPage(page);
  await assertAxe(page, "time-machine/expanded");
  await assertNoHorizontalOverflow(page, "time-machine/expanded");
  await page.getByLabel("Amount", { exact: true }).fill("1,500");
  await page.locator("#time-machine-view form button[type=submit]").click();
  await page.getByText("That trip needs a small fix.", { exact: false }).waitFor();
  await waitForSettledPage(page);
  await assertAxe(page, "time-machine/error");
  // The browser reports the deliberate 400 response as a console error.
  const unexpected = consoleErrors.filter((text) => !text.includes("400"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);
}

async function assertHowItWorksScroll(page) {
  await page.getByRole("heading", { name: "So we turn it into something you know." }).waitFor();
  const counter = page.locator(".qa-tour__counter");
  const old = page.locator(".qa-landmark-cover--tour-year").last();
  // Without scroll-driven motion both photographs stand side by side and nothing counts.
  if (!(await page.evaluate(() => CSS.supports("animation-timeline: view()")))) {
    assert(await counter.isHidden(), "how-it-works: a still page must not show a counter");
    await assertAxe(page, "how-it-works/still");
    return;
  }
  const readYear = () =>
    counter.evaluate((element) =>
      Number(getComputedStyle(element).getPropertyValue("--qa-tour-year")),
    );
  const scrollInto = async (share) => {
    await page.locator(".qa-tour__past").evaluate((section, part) => {
      const top = section.getBoundingClientRect().top + window.scrollY;
      const travel = section.offsetHeight - window.innerHeight;
      window.scrollTo({ top: top + travel * part, behavior: "instant" });
    }, share);
    await page.waitForTimeout(150);
  };
  await scrollInto(0.05);
  assert((await readYear()) === 2020, "how-it-works: the count must start with the scroll");
  await scrollInto(0.4);
  const middle = await readYear();
  assert(middle > 1971 && middle < 2020, `how-it-works: the year did not follow: ${middle}`);
  await scrollInto(0.9);
  assert((await readYear()) === 1971, "how-it-works: the count must end in 1971");
  const clip = await old.evaluate((element) => getComputedStyle(element).clipPath);
  assert(/^inset\(0(px|%)?( 0(px|%)?)*\)$/.test(clip), `how-it-works: old photo hidden: ${clip}`);
  await assertAxe(page, "how-it-works/end");
  await page.emulateMedia({ reducedMotion: "reduce" });
  assert(await counter.isHidden(), "how-it-works: reduced motion must show a still page");
  await assertNoHorizontalOverflow(page, "how-it-works/still");
  await page.emulateMedia({ reducedMotion: null });
}

async function assertTripCoverFlow(page, tripPath) {
  await page.getByRole("link", { name: "Cover", exact: true }).click();
  await page.getByRole("heading", { name: "The cover of your trip", level: 1 }).waitFor();
  const picture = page.locator("#trip-cover-picture");
  const loaded = () =>
    page.waitForFunction(() => {
      const image = document.querySelector("#trip-cover-picture");
      return image?.complete && image.naturalWidth === 1080;
    });
  await loaded();
  const before = await picture.getAttribute("src");
  // The keyboard moves between photographs like between any radio buttons.
  await page.locator("#trip-cover-view input[type=radio]:checked").focus();
  await page.keyboard.press("ArrowRight");
  await page.locator("#trip-cover-status").getByText("Saved.", { exact: false }).waitFor();
  assert((await picture.getAttribute("src")) !== before, "trip-cover: the picture did not change");
  await loaded();
  assert(
    await page.evaluate(() => document.activeElement?.getAttribute("name") === "cover_photo"),
    "trip-cover: focus was lost after a change",
  );
  await assertAxe(page, "trip-cover");
  await assertNoHorizontalOverflow(page, "trip-cover");
  await page.goto(new URL(tripPath, BASE_URL).toString(), { waitUntil: "networkidle" });
}

async function assertTripCheckFlow(page, tripPath) {
  await page.getByRole("link", { name: "Before you go", exact: true }).click();
  await page.waitForURL(/\/saved\/scenarios\/\d+\/check\/$/);
  await page.getByRole("heading", { name: /^Before you go to /, level: 1 }).waitFor();
  await page.getByRole("heading", { name: "Your money there", exact: true }).waitFor();
  // Which device holds a copy is known only here, so the shared control has to wake up.
  await page.getByText("Not saved on this device yet.", { exact: true }).waitFor();
  await waitForStableLayout(page);
  await assertAxe(page, "trip-check");
  await assertNoHorizontalOverflow(page, "trip-check");

  await page.getByRole("button", { name: "Check the rate now", exact: true }).click();
  await page.waitForURL(/\/check\/$/);
  await page.locator(".qa-flash-message").waitFor();
  await page.goto(new URL(tripPath, BASE_URL).toString(), { waitUntil: "networkidle" });
}

async function assertTripShareFlow(page, tripPath) {
  await page.getByRole("link", { name: "Share", exact: true }).click();
  await page.getByText("Your name, dates and spending stay private.", { exact: false }).waitFor();
  await page.waitForFunction(() => {
    const image = document.querySelector(".qa-share-preview__image");
    return image?.complete && image.naturalWidth === 1200;
  });
  await page.evaluate(() =>
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: async () => {} },
    }),
  );
  await page.getByRole("button", { name: "Copy the link" }).click();
  await page.locator("[data-share-status]").getByText("Link copied.").waitFor();
  await assertAxe(page, "trip-share");
  await assertNoHorizontalOverflow(page, "trip-share");
  await page.goto(new URL(tripPath, BASE_URL).toString(), { waitUntil: "networkidle" });
}

/**
 * Drop a "truncated" report only for a WebP photograph that the server sends in full.
 * The page that cut it off may show other photographs, so the reported file itself is read.
 */
async function forgetInterruptedPhotographs(page, consoleErrors, startIndex) {
  const kept = [];
  for (const text of consoleErrors.slice(startIndex)) {
    const address = /Image corrupt or truncated.*?file: "([^"]+)"/.exec(text)?.[1];
    if (!address || !(await isWholeWebp(page, address))) kept.push(text);
  }
  consoleErrors.splice(startIndex, consoleErrors.length, ...kept);
}

async function isWholeWebp(page, address) {
  const response = await page.request.get(address);
  if (!response.ok()) return false;
  const file = await response.body();
  // A WebP file names its own length, without the first eight bytes.
  return (
    file.length > 12 &&
    file.toString("latin1", 0, 4) === "RIFF" &&
    file.toString("latin1", 8, 12) === "WEBP" &&
    file.readUInt32LE(4) + 8 === file.length
  );
}

// Four plain English words in a row are a sentence that somebody forgot to translate. Names of
// sources and authors have capital letters, and English kept on purpose is marked with lang="en".
async function assertNoForgottenEnglish(page, label) {
  const found = await page.evaluate(() => {
    const sentences = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const parent = walker.currentNode.parentElement;
      if (!parent || parent.closest('script, style, [lang="en"]')) continue;
      const text = walker.currentNode.textContent.replace(/\s+/g, " ");
      if (/(?:\b[a-z]{2,}\b[ ,]+){3,}[a-z]{2,}\b/.test(text))
        sentences.push(text.trim().slice(0, 90));
    }
    return sentences;
  });
  assert(found.length === 0, `${label}: English text on a Ukrainian page: ${found.join(" | ")}`);
}

/** Euros in 1976: the page says why there is no rate and one press uses the money of that day. */
const RESULT_PAGE =
  "/?convert=1&amount=100&source_country=FI&source_currency=EUR&destination_country=JP&destination_currency=JPY";

/** A request that never arrives, or is answered by the hosting, must say so and change nothing. */
async function assertLostConnection() {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    serviceWorkers: "block",
  });
  try {
    const page = await context.newPage();
    await page.goto(`${BASE_URL}${RESULT_PAGE}`);
    const convert = async (amount) => {
      await page.locator("#id_amount").fill(amount);
      await page.locator("[data-current-conversion-form] button.qa-primary-button").click();
    };
    const notice = page.locator("#page-notice");

    await context.setOffline(true);
    await convert("250");
    await notice.getByText("No connection. Nothing has changed.").waitFor();
    assert(
      (await page.locator("[data-previous-result-note]").first().innerText()).startsWith(
        "Previous result",
      ),
      "current-converter: a lost request still says that it is updating",
    );
    await assertAxe(page, "current-converter/offline");
    await context.setOffline(false);

    const waking = "**/*";
    await page.route(waking, (route) =>
      route.request().headers()["hx-request"]
        ? route.fulfill({
            status: 502,
            contentType: "text/html",
            body: "<!DOCTYPE html><html><body><h1>Bad Gateway</h1></body></html>",
          })
        : route.continue(),
    );
    await convert("300");
    await notice.getByText("The site is starting up.").waitFor();
    assert(
      (await page.getByText("Bad Gateway").count()) === 0,
      "current-converter: the hosting's own error page landed inside the converter",
    );
    await page.unroute(waking);
    await convert("300");
    await page.locator(".qa-result__input").getByText("300").waitFor();
    assert((await notice.count()) === 0, "current-converter: the message outlived the problem");
  } finally {
    await context.close();
  }
}

/** A page opened before a release asks for a file that the release has replaced. */
async function assertOldVersionOfThePage() {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    serviceWorkers: "block",
  });
  try {
    const page = await context.newPage();
    await page.route("**/rate-chart-*.js", (route) => route.fulfill({ status: 404, body: "" }));
    await page.goto(
      `${BASE_URL}/historical/series/?base=EUR&quote=JPY&selected_date=2026-06-24&period=10y&amount=100`,
    );
    const notice = page.locator("#page-notice");
    await notice.getByText("The site has a new version.").waitFor();
    await page.unroute("**/rate-chart-*.js");
    await notice.getByRole("button", { name: "Reload the page" }).click();
    await page.locator("[data-rate-chart][data-rate-chart-enhanced=true]").waitFor();
    // Ten years are drawn as months, and a month never pretends to be a day.
    assert(
      (await page.getByText("was on average worth").count()) === 1,
      "historical-series: ten years do not say that they are averages",
    );
  } finally {
    await context.close();
  }
}

/** The day of the person, and not the day in London, ends the three lists. */
async function assertTodayOfTheReader() {
  for (const timezoneId of ["Pacific/Kiritimati", "Pacific/Pago_Pago"]) {
    const context = await browser.newContext({ timezoneId, serviceWorkers: "block" });
    try {
      const page = await context.newPage();
      const lastDay = () => page.locator("[data-when]").getAttribute("data-today");
      const today = () =>
        new Intl.DateTimeFormat("en-CA", { timeZone: timezoneId }).format(new Date());
      await page.goto(`${BASE_URL}/`);
      assert((await lastDay()) === today(), `current-converter: ${timezoneId}: first page`);
      await page.reload();
      assert((await lastDay()) === today(), `current-converter: ${timezoneId}: next page`);
    } finally {
      await context.close();
    }
  }
}

async function assertOldMoney() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    await page.goto(
      `${BASE_URL}/?convert=1&amount=100&source_country=FI&source_currency=EUR&destination_country=AU&destination_currency=AUD&rate_mode=historical&requested_date=1976-12-25`,
    );
    // Finland had no euro in 1976, so the answer comes in markkaa and says so.
    const note = page.locator("[data-old-money]");
    await note.getByText("this is 100 FIM, not 100 EUR").waitFor();
    await page.locator("#current-conversion-result", { hasText: "FIM" }).waitFor();
    await assertAxe(page, "current-converter/old-money");
    await assertNoHorizontalOverflow(page, "current-converter/old-money");

    // The full answer goes to another year together with the rate beside the sum.
    await page.locator("#years-ago-10").click();
    await note.getByText("this is 100 EUR, not 100 FIM").waitFor();
    await page.locator("#current-conversion-result", { hasText: "EUR" }).waitFor();

    // A currency without a country is never replaced: the problem is named, the old money offered.
    await page.goto(
      `${BASE_URL}/?convert=1&amount=100&source_currency=EUR&destination_country=AU&destination_currency=AUD&rate_mode=historical&requested_date=1976-12-25`,
    );
    await page.locator("#converter-panel > [role='alert']").getByText("EUR began").waitFor();
    await assertAxe(page, "current-converter/no-euro-yet");
  } finally {
    await context.close();
  }
}

/** The name of the question field stays in sight and clear of the words typed under it. */
async function assertQuestionFieldKeepsItsName() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    for (const path of ["/", "/uk/"]) {
      await page.goto(`${BASE_URL}${path}`, { waitUntil: "networkidle" });
      for (const [width, size] of [
        [1280, 16],
        [390, 16],
        [360, 16],
        [320, 16],
        [320, 32],
      ]) {
        await page.setViewportSize({ width, height: 844 });
        const where = await page.evaluate((fontSize) => {
          document.documentElement.style.fontSize = `${fontSize}px`;
          const input = document.querySelector("#quick-phrase-input");
          const name = document.createRange();
          name.selectNodeContents(document.querySelector("label[for='quick-phrase-input']"));
          const style = getComputedStyle(input);
          const box = input.getBoundingClientRect();
          const top = box.top + Number.parseFloat(style.paddingTop);
          const middle = (top + box.bottom - Number.parseFloat(style.paddingBottom)) / 2;
          const words = name.getBoundingClientRect();
          return {
            height: words.height,
            right: words.right,
            page: document.documentElement.clientWidth,
            // The tops of capitals start about 0.4 of the size of the letters above the middle.
            gap: middle - Number.parseFloat(style.fontSize) * 0.4 - words.bottom,
          };
        }, size);
        assert(
          where.height > 0 && where.right <= where.page && where.gap >= 4,
          `current-converter/question: at ${width} px and ${size} px text ${JSON.stringify(where)}`,
        );
      }
    }
  } finally {
    await context.close();
  }
}

/** No name of a country breaks inside a word, on the narrowest plates of a phone and a tablet. */
async function assertPlaceNamesStayWhole() {
  const context = await browser.newContext();
  try {
    const page = await context.newPage();
    for (const path of ["/", "/uk/"]) {
      await page.goto(`${BASE_URL}${path}`, { waitUntil: "networkidle" });
      for (const width of [320, 360, 390, 768, 900, 1023, 1280]) {
        await page.setViewportSize({ width, height: 900 });
        const broken = await page.evaluate(() => {
          const name = document.querySelector(
            "#source-picker-trigger .qa-selector-trigger__country",
          );
          const shown = name.textContent;
          const places = [...document.querySelectorAll("#id_source_country option")]
            .filter((option) => option.value)
            .flatMap((option) => option.textContent.trim().split(/\s+/));
          const long = places.filter((word) => {
            name.textContent = word;
            const lines = document.createRange();
            lines.selectNodeContents(name);
            return lines.getClientRects().length > 1;
          });
          name.textContent = shown;
          return places.length > 20 ? long : ["no places to check"];
        });
        assert(
          broken.length === 0,
          `current-converter/names: at ${width} px ${path} breaks ${broken.join(", ")}`,
        );
      }
    }
  } finally {
    await context.close();
  }
}

/** The button that chooses a place stands ready from the start, so nothing jumps when scripts come. */
async function assertPlatesWaitForScripts() {
  const context = await browser.newContext({
    viewport: { width: 1023, height: 900 },
    serviceWorkers: "block",
  });
  try {
    const page = await context.newPage();
    const plates = () =>
      page.evaluate(async () => {
        await document.fonts.ready;
        return [...document.querySelectorAll(".qa-country-plate")].map(
          (plate) => plate.offsetHeight,
        );
      });
    await page.goto(`${BASE_URL}/uk/`, { waitUntil: "networkidle" });
    const ready = await plates();

    // The same page when its scripts are lost: first the same plates, then lists to choose from.
    await page.route("**/*.js", (route) => route.abort());
    await page.goto(`${BASE_URL}/uk/`, { waitUntil: "domcontentloaded" });
    const waiting = await plates();
    assert(
      ready.length === 2 && ready.every((height, side) => Math.abs(height - waiting[side]) <= 1),
      `current-converter/waiting: the plates jump from ${waiting} to ${ready}`,
    );
    // They change places in one step: a frame between the two would show both.
    const between = await page.evaluate(() => {
      const change = document
        .getAnimations()
        .filter(({ animationName }) => ["qa-lists", "qa-no-button"].includes(animationName));
      const seen = (part) => getComputedStyle(document.querySelector(part)).visibility;
      const both = [3999, 4000, 4000.5, 4001].filter((time) => {
        for (const animation of change) animation.currentTime = time;
        return seen("#id_source_country") === seen("#source-picker-trigger");
      });
      for (const animation of change) animation.currentTime = 0;
      return change.length === 4 ? both : ["no change to look at"];
    });
    assert(
      between.length === 0,
      `current-converter/waiting: the lists and the button are both there at ${between} ms`,
    );
    await page.locator("#id_source_country").waitFor({ state: "visible", timeout: 8000 });
    assert(
      !(await page.locator("#source-picker-trigger").isVisible()),
      "current-converter/waiting: a button that cannot work stayed beside the lists",
    );
  } finally {
    await context.close();
  }
}

/** From today to a past day the card keeps its order, and only today has a filled button. */
async function assertQuietRateCard() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const label = "current-converter/card";
  try {
    const page = await context.newPage();
    const card = () =>
      page.evaluate(() => {
        const box = (part) => document.querySelector(part).getBoundingClientRect();
        const line = [".qa-past", ".qa-live-line"].map(box).find(({ height }) => height > 0);
        const button = document.querySelector(".qa-workspace__action > [type=submit]");
        return {
          switchAbovePlates: box(".qa-choose").bottom <= box(".qa-workspace__pair").top,
          gap: button.getBoundingClientRect().top - line.bottom,
          filled: getComputedStyle(button).backgroundColor !== "rgba(0, 0, 0, 0)",
          sum: box("#live-answer").bottom,
        };
      });
    for (const [path, filled] of [
      ["/", true],
      ["/historical-rates/", false],
    ]) {
      await page.goto(`${BASE_URL}${path}`, { waitUntil: "networkidle" });
      const seen = await card();
      assert(seen.switchAbovePlates, `${label}: the switch left its place on ${path}`);
      assert(seen.gap <= 24, `${label}: ${seen.gap} px of nothing above the button on ${path}`);
      assert(seen.filled === filled, `${label}: the button of ${path} has the wrong weight`);
      assert(seen.sum <= 760, `${label}: the sum ends at ${seen.sum} on ${path}`);
    }
  } finally {
    await context.close();
  }
}

/**
 * The ordinary converter: two currencies and no countries. The answer stands on the first screen,
 * the list finds money by its country, and the way back keeps the sum and the places.
 */
async function assertMoneyAlone() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const label = "current-converter/currencies";
  try {
    const page = await context.newPage();
    const answers = async (figure, money) =>
      page
        .waitForFunction(
          ([words, code]) => {
            const answer = document.querySelector("#live-answer:not(.qa-live-sum--old)");
            const plate = document.querySelector(".qa-workspace__context--destination");
            return (
              answer?.querySelector(".qa-live-sum__figure")?.textContent?.replace(/\s/g, "") ===
                words && plate?.textContent?.includes(code)
            );
          },
          [figure, money],
          { timeout: 5000 },
        )
        .catch(async () => {
          const got = await page.locator(".qa-workspace__context--destination").innerText();
          throw new Error(`${label}: expected ${figure} ${money}, got ${got}`);
        });
    const inMoney = page.locator("[data-current-conversion-form][data-by-currency]");

    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await page.locator("#id_amount").fill("200");
    await answers("34900", "JPY");
    await page.locator("#choose-currency").click();
    await inMoney.waitFor();
    await answers("34900", "JPY");
    assert(
      (await page.evaluate(() => document.activeElement?.id)) === "choose-currency",
      `${label}: the switch loses the keyboard`,
    );

    for (const [width, height] of [
      [390, 844],
      [1280, 800],
    ]) {
      await page.setViewportSize({ width, height });
      const lowest = await page.evaluate(() =>
        Math.max(
          ...["#id_amount", "#live-answer", ".qa-live-line__date"].map(
            (part) => document.querySelector(part)?.getBoundingClientRect().bottom ?? Infinity,
          ),
        ),
      );
      assert(lowest <= height, `${label}: the rate ends at ${lowest} of ${height}`);
      const lines = await page.locator(".qa-live-sum__figure").evaluate((figure) => {
        const words = document.createRange();
        words.selectNodeContents(figure);
        return words.getClientRects().length;
      });
      assert(lines === 1, `${label}: the sum breaks into ${lines} lines at ${width} px`);
    }
    await page.setViewportSize({ width: 390, height: 844 });

    // Money whose country has no guide is found by that country.
    await page.locator("[data-picker-trigger=destination]").click();
    await page.keyboard.type("hung");
    const found = page.locator("[data-picker-dialog='destination'] [data-picker-option]");
    const forint = found.filter({ hasText: "Hungarian forint" });
    // The whole list stands there until the answer to the search replaces it.
    await page
      .waitForFunction(
        () =>
          document.querySelectorAll("[data-picker-dialog='destination'] [data-picker-option]")
            .length === 1,
        null,
        { timeout: 5000 },
      )
      .catch(async () => {
        throw new Error(`${label}: the search for Hungary brought ${await found.count()} rows`);
      });
    await forint.waitFor();
    // The only answer to a search needs no arrow key.
    await page.keyboard.press("Enter");
    await answers("78000", "HUF");
    assert(
      (await page.locator(".qa-round-sums dt").count()) === 8,
      `${label}: the table of round sums is missing`,
    );
    assert(
      (await page.locator('[value="what-it-buys"]').count()) === 0,
      `${label}: prices are promised for a country without a guide`,
    );

    // Enter gives a fresh rate and never opens the long result.
    await page.locator("#id_amount").press("Enter");
    await page.waitForTimeout(300);
    assert(
      (await page.locator("[data-has-result=true]").count()) === 0,
      `${label}: Enter opened the long result`,
    );

    // The next visit opens the same way, and the way back finds the countries.
    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await inMoney.waitFor();
    await page.locator("#swap-contexts").click();
    await page.waitForFunction(
      () =>
        document.querySelector("#id_source_currency")?.value === "HUF" &&
        document.querySelector("#id_destination_currency")?.value === "EUR",
    );
    await page.locator('[value="what-it-buys"]').click();
    await inMoney.waitFor({ state: "detached" });
    assert(
      (await page.locator("#id_destination_country").inputValue()) === "FI",
      `${label}: the prices did not open for the country of the euro`,
    );
  } finally {
    await context.close();
  }
}

/** The first job of the product: a sum and its answer, together, before anything is pressed. */
/** A person looks at another page and returns: the sum and its own answer are still there. */
async function assertSumComesBack() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    const answered = (sum, figure) =>
      page.waitForFunction(
        ([typed, words]) =>
          document.querySelector("#id_amount")?.value === typed &&
          document
            .querySelector("#live-answer:not(.qa-live-sum--old) .qa-live-sum__figure")
            ?.textContent?.replace(/\s/g, "") === words,
        [sum, figure],
        { timeout: 5000 },
      );

    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await page.locator("#id_amount").fill("1234");
    await answered("1234", "215333");
    await page.goto(`${BASE_URL}/explore/`);
    await page.goBack();
    await answered("1234", "215333");
    await page.reload();
    await answered("1234", "215333");
  } finally {
    await context.close();
  }
}

/** The menu opens every tool with the money, the place and the sum of the last question. */
async function assertMenuRemembers() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    const kept = () =>
      page.waitForResponse((answer) => new URL(answer.url()).pathname === "/rate/");
    const opens = async (what, fields) => {
      for (const [name, expected] of Object.entries(fields)) {
        const value = await page.locator(`main [name="${name}"]`).first().inputValue();
        assert(value === expected, `menu/${what}: ${name} opened with "${value}"`);
      }
    };
    const menu = async (path) => {
      await page.locator(`nav a[href="${path}"]:visible`).first().click();
      await page.waitForURL(`**${path}`);
    };

    await page.goto(
      `${BASE_URL}/?load=1&source_country=PL&source_currency=PLN&destination_country=JP&destination_currency=JPY`,
      {
        waitUntil: "networkidle",
      },
    );
    await Promise.all([kept(), page.locator("#id_amount").fill("750")]);
    await menu("/compare/");
    await opens("compare", { amount: "750", source_currency: "PLN", left_destination: "JP" });
    await menu("/price-check/");
    await opens("price", { amount: "", home: "PLN", there: "JP:tokyo" });

    // A question asked in a tool goes on as well, and the converter keeps its own two countries.
    await page.goto(`${BASE_URL}/enough/`, { waitUntil: "networkidle" });
    await opens("enough", { amount: "750", currency: "PLN", there: "JP:tokyo" });
    await page.locator("#id_amount").fill("900");
    await page.locator("#id_there").selectOption("GB:london");
    await page.locator(".qa-tool-form .qa-primary-button").click();
    await page.waitForURL(/amount=900/);
    await menu("/destination/");
    await opens("plan", { amount: "900", source_currency: "PLN", destination: "GB:london" });
    await menu("/");
    await opens("converter", { source_country: "PL", destination_country: "JP", amount: "900" });
  } finally {
    await context.close();
  }
}

async function assertLiveRate() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    const sum = page.locator("#id_amount");
    const figure = async (expected, what) =>
      page
        .waitForFunction(
          (words) =>
            document
              .querySelector("#live-answer:not(.qa-live-sum--old) .qa-live-sum__figure")
              ?.textContent?.replace(/\s/g, "") === words,
          expected,
          { timeout: 5000 },
        )
        .catch(async () => {
          throw new Error(
            `current-converter/live: ${what}, got ${await page.locator("#live-answer").innerText()}`,
          );
        });

    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await figure("17450", "the page did not open with an answer");
    const lowest = await page.evaluate(() =>
      Math.max(
        ...["#id_amount", "#live-answer", "#live-rate"].map(
          (part) => document.querySelector(part)?.getBoundingClientRect().bottom ?? Infinity,
        ),
      ),
    );
    assert(lowest <= 844, `current-converter/live: the rate ends below the screen at ${lowest}`);

    // The same on a small laptop: a photograph never pushes the rate off the first screen.
    await page.setViewportSize({ width: 1280, height: 800 });
    const laptop = await page.evaluate(
      () => document.querySelector("#live-rate").getBoundingClientRect().bottom,
    );
    assert(laptop <= 800, `current-converter/live: on a laptop the rate ends at ${laptop}`);
    // A sum of billions stays on one line of its plate, clear of the code in the corner.
    const apart = await page.evaluate(() => {
      const part = document.querySelector("#live-answer .qa-live-sum__figure");
      const [words, size] = [part.textContent, part.dataset.sum];
      part.textContent = "2\u00a0393\u00a0759\u00a0575,00";
      part.dataset.sum = "very-long";
      const lines = document.createRange();
      lines.selectNodeContents(part);
      const rows = lines.getClientRects().length;
      part.textContent = words;
      if (size === undefined) delete part.dataset.sum;
      else part.dataset.sum = size;
      return rows === 1;
    });
    assert(apart, "current-converter/live: a long answer breaks into two lines on its plate");
    await page.setViewportSize({ width: 390, height: 844 });

    // Both plates carry the mark of their money, put together from the petals the page brings.
    const marksAreDrawn = () =>
      page.waitForFunction(() => {
        const marks = [...document.querySelectorAll(".qa-engraving--plate")];
        return (
          marks.length === 2 &&
          marks.every((mark) =>
            [...mark.querySelectorAll("path")].every((ring) => ring.getBBox().width > 300),
          )
        );
      });
    await marksAreDrawn();

    // A tap selects the old sum, so typing replaces it. Nothing moves and nothing is pressed.
    const mark = page.locator("#plate-mark-destination");
    await mark.evaluate((plate) => {
      plate.dataset.seen = "yes";
    });
    await sum.click();
    await page.keyboard.type("20");
    await figure("3490", "typing did not bring the answer for the new sum");
    assert(
      (await mark.getAttribute("data-seen")) === "yes",
      "current-converter/live: a new sum pressed the mark of the same money again",
    );
    assert(
      (await sum.inputValue()) === "20",
      "current-converter/live: a tap did not select the sum",
    );
    assert(
      await page.evaluate(() => window.scrollY === 0 && document.activeElement?.id === "id_amount"),
      "current-converter/live: the answer moved the page or took the keyboard away",
    );
    await page.waitForFunction(
      () =>
        document.getElementById("conversion-announcer")?.textContent?.replace(/\s/g, "") ===
        "3490JPY",
    );

    // Half of a number is not a mistake to be told off for.
    await sum.fill("");
    await figure("—", "an empty sum kept the old answer");
    assert(
      (await page.locator(".qa-live-line__rate").isVisible()) &&
        (await page.locator(".qa-live-line__note").count()) === 0,
      "current-converter/live: an empty sum hid the rate or was called a mistake",
    );

    await sum.fill("20");
    await figure("3490", "the answer did not come back");
    await page.locator("#swap-contexts").click();
    await figure("0.11", "the turned pair has no answer of its own");
    await marksAreDrawn();
    await page.locator("#plate-mark-destination [data-engraving='EUR']").waitFor({
      state: "attached",
    });
    assert(
      (await mark.getAttribute("data-seen")) === null,
      "current-converter/live: the plate kept the mark of the money it had before",
    );
    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    assert(
      (await page.locator("#id_source_currency").inputValue()) === "JPY",
      "current-converter/live: the next visit did not open with the last pair",
    );
    assert(
      (await sum.inputValue()) === "20",
      "current-converter/live: the page opened anew forgot the sum of this visit",
    );

    // Back to the first pair, and then to another time: three lists beside the same sum.
    await page.locator("#swap-contexts").click();
    await figure("3490", "the pair did not turn back");
    await sum.fill("100");
    await figure("17450", "the turned pair has no answer for another sum");
    await sum.fill("20");
    await figure("3490", "the sum of the turned pair has no answer");
    const money = page.locator("#amount-currency");
    const list = (part) => page.locator(`#id_${part}`);
    const chosen = async () =>
      [
        await list("year").inputValue(),
        await list("month").inputValue(),
        await list("day").inputValue(),
      ].join("-");
    const today = await page.locator("[data-scene-landmark]").last().innerText();
    await page.getByLabel("Historical rate", { exact: true }).check();
    await list("year").waitFor();
    await page.locator("#past-rate").getByText("Rate of").waitFor();
    // The day stands under the rate, and what the same money costs today may follow below.
    const endOfDay = () =>
      page.evaluate(() => {
        const day = document.createRange();
        day.selectNode(document.querySelector("#past-rate .qa-live-line__date").firstChild);
        return day.getBoundingClientRect().bottom;
      });
    assert(
      (await endOfDay()) <= 844,
      `current-converter/past: the rate and its day end below the screen at ${await endOfDay()}`,
    );
    await page.setViewportSize({ width: 1280, height: 800 });
    assert(
      (await endOfDay()) <= 800,
      `current-converter/past: on a laptop the rate and its day end at ${await endOfDay()}`,
    );
    await page.setViewportSize({ width: 390, height: 844 });
    await list("year").selectOption("1971");
    await money.getByText("FIM").waitFor();
    await list("month").selectOption("0");
    await page.getByText("Average for 1971, from 261 working days").waitFor();
    await page.getByText("so this is 20 FIM, not 20 EUR.").waitFor();
    await page.getByText("What it bought:").waitFor();
    assert(await list("day").isDisabled(), "current-converter/past: a whole year has a day");
    // The card of the day may show the same street, so only the plate is asked.
    await page.locator("[data-scene-landmark]", { hasText: "Ginza, Tokyo, 1971" }).waitFor();
    await assertAxe(page, "current-converter/past");
    await assertNoHorizontalOverflow(page, "current-converter/past");

    // The table leads from a year to a month and from a month to a day, and the address follows.
    const history = page.locator("#rate-history");
    await history.getByRole("link", { name: "June", exact: true }).click();
    await page.getByText("Average for June 1971, from 22 working days").waitFor();
    await history.getByRole("link", { name: "Tue, 15 June" }).press("Enter");
    await page.locator("#past-rate").getByText("Rate of 15 June 1971").waitFor();
    await page.waitForFunction(
      () => document.activeElement?.closest("tr")?.getAttribute("aria-current") === "date",
    );
    assert((await chosen()) === "1971-6-15", `current-converter/past: ${await chosen()}`);
    const address = page.url();
    assert(
      address.includes("/historical-rates/?") && address.includes("year=1971&month=6&day=15"),
      `current-converter/past: the address does not name the day: ${address}`,
    );

    // The line says the rate under the pointer, and a press on it opens that time.
    await history.locator("#history-span-year").click();
    await history.getByRole("heading", { name: "FIM to JPY, 1971" }).waitFor();
    const line = history.locator(".qa-history-svg:visible");
    await line.hover();
    assert(
      /1971: \d/.test(await history.locator("[data-history-read]").innerText()),
      "current-converter/past: the line does not say the rate under the pointer",
    );
    const { width } = await line.boundingBox();
    await line.click({ position: { x: width - 40, y: 60 } });
    await page.waitForFunction(() => Number(document.querySelector("#id_month").value) > 10);

    // A person's own dates, a year in every row.
    await history.locator("#history-span-own").click();
    await page.locator("#own-from").fill("2010-01-01");
    await page.locator("#own-to").fill("2015-12-31");
    await page.locator("#own-step").selectOption("year");
    await page.locator("#own-show").click();
    await history.getByRole("heading", { name: "January 2010 – December 2015" }).waitFor();
    // The lists follow a moment after the table.
    await page.waitForFunction(() => document.querySelector("#id_year").value === "2015");
    assert(
      (await history.locator("tbody tr").count()) === 6 && (await chosen()) === "2015-12-31",
      `current-converter/past: own dates show other rows or another day: ${await chosen()}`,
    );
    await assertAxe(page, "current-converter/past-own-dates");
    await assertNoHorizontalOverflow(page, "current-converter/past-own-dates");
    await history.locator("summary").click();
    await history.getByRole("rowheader", { name: "US dollar" }).waitFor();

    // The address brings all of it back, without a press.
    await page.goto(address, { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "Historical currency converter" }).waitFor();
    await page.locator("#past-rate").getByText("Rate of 15 June 1971").waitFor();
    assert((await sum.inputValue()) === "20", "current-converter/past: the address lost the sum");

    // The two places change sides and the day stays. Enter in the sum is not that button.
    await sum.press("Enter");
    await page.locator("#swap-contexts").click();
    await money.getByText("JPY").waitFor();
    assert((await chosen()) === "1971-6-15", "current-converter/past: a swap lost the day");
    await page.locator("#swap-contexts").click();
    await money.getByText("FIM").waitFor();

    // Without a connection no old figure stays beside another date, and the reason is given.
    await context.setOffline(true);
    await list("year").selectOption("1980");
    await page.locator("#past-rate", { hasText: "Check the connection." }).waitFor();
    assert(
      (await page.locator("#live-answer .qa-live-sum__figure").innerText()) === "—",
      "current-converter/past: the answer of another day stayed",
    );
    await context.setOffline(false);

    // Today brings back the present money, the present places and the newest rate.
    await page.getByLabel("Today", { exact: true }).check();
    await figure("3490", "today did not come back");
    assert(
      (await money.innerText()) === "EUR" &&
        (await page.locator("[data-scene-landmark]").last().innerText()) === today,
      "current-converter/live: the old money or the old street stayed",
    );

    await page.waitForTimeout(400);
    await page.evaluate(() => {
      window.__qaPressed = [];
      document.addEventListener("animationstart", ({ target }) => {
        const mark = target.closest(".qa-plate-mark");
        if (mark) window.__qaPressed.push(mark.id);
      });
    });
    // Two quick taps are two choices, so Today can be tapped in every frame after the past: nothing
    // may cover it, not even for the length of a transition.
    const covered = await page.evaluate(async () => {
      const [now, then] = document.querySelectorAll("[name='rate_mode']");
      let missed = 0;
      then.click();
      const end = performance.now() + 500;
      while (performance.now() < end) {
        await new Promise((frame) => requestAnimationFrame(frame));
        const { left, top, width, height } = now.getBoundingClientRect();
        if (document.elementFromPoint(left + width / 2, top + height / 2) !== now) missed += 1;
      }
      now.click();
      return missed;
    });
    assert(covered === 0, `current-converter/live: Today took no taps for ${covered} frames`);
    await figure("3490", "today did not come back after two quick taps");

    // The euro came back after the markka and the yen was there all the time.
    await page.waitForTimeout(400);
    assert(
      await page.evaluate(() => !window.__qaPressed.includes("plate-mark-destination")),
      "current-converter/live: the mark of money that stayed was pressed again",
    );
    await page.evaluate(() => {
      window.__qaPressed = [];
    });

    // The full answer and every sum after it bring a new panel. The same money is not pressed again.
    await page.locator(".qa-workspace__action button").click();
    await page.locator(".qa-note-plate").first().waitFor();
    await sum.fill("200");
    await figure("34900", "the full answer did not follow the sum");
    await page.waitForTimeout(400);
    assert(
      (await page.evaluate(() => window.__qaPressed.length)) === 0,
      "current-converter/live: a new panel pressed the marks of the same money again",
    );
    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });

    // Without a connection the figure for another sum leaves, and the reason is given.
    await context.setOffline(true);
    await sum.fill("30");
    await page.locator("#live-rate").getByText("The rate could not be loaded.").waitFor();
    assert(
      (await page.locator("#live-answer .qa-live-sum__figure").textContent()) === "—",
      "current-converter/live: the old answer stayed next to a new sum",
    );
  } finally {
    await context.close();
  }
}

async function assertUkrainianConverterFlow(page) {
  await page.getByRole("button", { name: "Що на це можна купити", exact: true }).click();
  await page.getByRole("heading", { name: "Що ці гроші означають там?" }).waitFor();
  await waitForSettledPage(page);
  await assertNoForgottenEnglish(page, "ukrainian-converter/result");
  await assertNoHorizontalOverflow(page, "ukrainian-converter/result");
  await assertAxe(page, "ukrainian-converter/result");

  // The other language opens the same page, and the browser keeps the last choice.
  await page.goto(`${BASE_URL}/uk/explore/`);
  await page.locator("a[hreflang=en][lang=en]").first().click();
  await page.waitForURL("**/explore/");
  assert(
    (await page.evaluate(() => document.documentElement.lang)) === "en" &&
      !page.url().includes("/uk/"),
    "ukrainian-converter: the language link did not open the English page",
  );
  if (BROWSER_ENGINE === "chromium") await assertLanguageOutlivesTheWorker();
}

/** Nobody asked for the copy, so a copy that did not arrive, or a page left meanwhile, says nothing. */
async function assertLostPocketCopyIsQuiet() {
  const context = await browser.newContext({ serviceWorkers: "block" });
  try {
    const page = await context.newPage();
    await page.route(/pocket-copies/, (route) => route.abort());
    const lost = page.waitForEvent("requestfailed", (request) =>
      request.url().includes("pocket-copies"),
    );
    await page.goto(`${BASE_URL}/city/JP/tokyo/`);
    await lost;
    await page.waitForTimeout(300);
    assert(
      (await page.locator("#page-notice").count()) === 0,
      "pocket-guide: a lost copy in the background interrupts the person",
    );
  } finally {
    await context.close();
  }
}

/** A place that was looked at opens without a connection, and so does a conversion into its money. */
async function assertPocketGuides() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    const kept = page.locator("[data-pocket-copy]:not([hidden])");
    await page.goto(`${BASE_URL}/money-feel/?home=PL:warsaw&there=GB:london`);
    await kept.waitFor({ timeout: 15000 });
    await page.goto(`${BASE_URL}/city/JP/tokyo/`);
    await kept.waitFor({ timeout: 15000 });
    await page.waitForFunction(() => navigator.serviceWorker.controller !== null);

    await context.setOffline(true);
    await page.goto(`${BASE_URL}/city/JP/tokyo/`);
    await page.getByText("opens without a connection").waitFor();
    // The guide does not know the visitor's money; the place kept before it does.
    await page.locator("[data-local]").fill("10,000");
    const home = await page.locator("[data-home]").inputValue();
    assert(Number(home) > 0, `pocket-guide: the kept rate converts to "${home}"`);
    await page.locator("[data-home]").fill("abc");
    assert(
      (await page.locator("[data-local]").inputValue()) === "",
      "pocket-guide: a sum that is no number left an old answer",
    );
    await assertNoHorizontalOverflow(page, "pocket-guide/offline");
    await assertAxe(page, "pocket-guide/offline");

    await page.goto(
      `${BASE_URL}/?convert=1&amount=250&source_currency=PLN&destination_country=GB&destination_currency=GBP`,
    );
    assert(
      (await page.locator("[data-home]").inputValue()) === "250",
      "pocket-guide: a conversion opened offline lost its sum",
    );

    await page.goto(`${BASE_URL}/explore/`);
    await page.getByRole("link", { name: "Tokyo, Japan" }).waitFor();
    assert(
      (await page.locator("[data-offline-place-items] a").count()) === 2,
      "pocket-guide: the offline page does not list both places",
    );
    await assertNoHorizontalOverflow(page, "pocket-guide/list");
    await assertAxe(page, "pocket-guide/list");
    await page.getByRole("button", { name: "Remove these places from this device" }).click();
    await page.locator("[data-offline-place-list]").waitFor({ state: "hidden" });
    await page.goto(`${BASE_URL}/city/JP/tokyo/`);
    await page.getByRole("heading", { name: "You’re offline." }).waitFor();
  } finally {
    await context.close();
  }
}

/** The service worker repeats page requests with other headers; the choice must survive that. */
async function assertLanguageOutlivesTheWorker() {
  const context = await browser.newContext();
  try {
    const page = await context.newPage();
    await page.goto(`${BASE_URL}/explore/`);
    await page.evaluate(async () => {
      await navigator.serviceWorker.register("/service-worker.js", { scope: "/" });
      await navigator.serviceWorker.ready;
    });
    await page.goto(`${BASE_URL}/explore/`);
    await page.waitForFunction(() => navigator.serviceWorker.controller !== null);
    await page.locator("a[hreflang=uk][lang=uk]").first().click();
    await page.waitForURL("**/uk/explore/");
    await page.goto(`${BASE_URL}/`);
    assert(
      new URL(page.url()).pathname === "/uk/",
      `ukrainian-converter: the start page forgot the language: ${page.url()}`,
    );
  } finally {
    await context.close();
  }
}

async function assertEnoughFlow(page, consoleErrors) {
  const answer = page.locator("h2[data-enough-level]");
  await page.locator("#more-days").click();
  await answer.getByText("5 days").waitFor();
  await waitForSettledPage(page);
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "more-days",
    "enough: changing the days lost keyboard focus",
  );
  assert(page.url().includes("days=5"), "enough: the address does not hold the new stay");

  // The answer becomes a trip that keeps the stay it was asked for.
  await page.getByText("Save this trip").click();
  await page.locator("#enough-save-start").fill("2030-05-01");
  await page.getByRole("button", { name: "Save trip on this device" }).click();
  await page.locator("[data-device-trip-status] a").waitFor();
  await assertAxe(page, "enough/saved");
  await page.evaluate(() => sessionStorage.setItem("enough-page", location.href));
  await page.goto(`${BASE_URL}/saved/`);
  await page.locator("[data-device-trip]").getByText("5 days and 2 people").waitFor();
  await page.goto(await page.evaluate(() => sessionStorage.getItem("enough-page")));

  // A smaller sum has to give a lower level, and the scale has to mark the same one.
  await page.locator("[name=amount]").fill("60");
  await page.locator("[name=amount]").press("Tab");
  await answer.getByText("Not enough").waitFor();
  assert(
    (await page.locator(".qa-enough-scale [aria-current] strong").innerText()) === "Not enough",
    "enough: the scale marks another level than the answer",
  );
  await assertAxe(page, "enough/changed");

  // Where meals have no checked price, two checked marks answer instead.
  await page.locator("[name=there]").selectOption("DE:berlin");
  await answer.getByText("in Berlin").waitFor();
  await page.getByText("3 Big Macs, or 80 EUR").waitFor();
  assert(
    (await page.locator(".qa-enough-scale > li").count()) === 3,
    "enough: the two marks do not give three levels",
  );
  await waitForSettledPage(page);
  await assertAxe(page, "enough/two-marks");

  // A mistake is named in place of the old answer. The browser reports the 422 as an error.
  await page.locator("[name=amount]").fill("a lot");
  await page.locator("[name=amount]").press("Tab");
  await page.locator("#enough-errors").waitFor();
  assert((await answer.count()) === 0, "enough: an old answer stayed beside a mistake");
  await assertAxe(page, "enough/error");
  const unexpected = consoleErrors.filter((text) => !text.includes("422"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);
}

async function assertAtlasFlow(page, consoleErrors) {
  const headline = page.locator("#atlas-headline");
  const poland = page.locator("[data-place=PL]").first();
  await page.locator("[data-atlas-ready]").waitFor();
  const before = { words: await headline.innerText(), fill: await poland.getAttribute("fill") };

  // The map follows the slider at once; the words follow when it rests.
  await page.locator("#atlas-year").focus();
  for (let step = 0; step < 6; step += 1) await page.keyboard.press("ArrowRight");
  assert(
    (await poland.getAttribute("fill")) !== before.fill,
    "money-atlas: the map did not follow the slider",
  );
  await page.waitForURL(/year=1996/);
  await waitForSettledPage(page);
  assert((await headline.innerText()) !== before.words, "money-atlas: the words did not follow");
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "atlas-year",
    "money-atlas: the slider lost the focus after the answer",
  );
  assert(
    (await page.evaluate(() => document.activeElement?.getAttribute("aria-valuetext"))) === "1996",
    "money-atlas: the slider does not say its year",
  );

  // Every country on the map can be read without seeing it.
  const listed = await page.locator("#atlas-view li").count();
  assert(listed > 10, `money-atlas: only ${listed} countries stand in the lists`);
  await page.locator("#id_home").selectOption("JP");
  await page.waitForURL(/home=JP/);
  await headline.getByText("Japan").waitFor();
  await waitForSettledPage(page);
  await assertAxe(page, "money-atlas/moved");
  consoleErrors.length = 0;
}

async function assertBillFlow(page, consoleErrors) {
  const each = page.locator("#bill-each");
  await page.locator("#id_amount").pressSequentially("84.50", { delay: 30 });
  await each.getByText("48.59 USD").waitFor();
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "id_amount",
    "bill: the field lost the focus while a sum was typed",
  );
  await page.locator("#more-people").click();
  await each.getByText("32.40 USD").waitFor();
  await page.locator(".qa-tip", { hasText: "20" }).click();
  await each.getByText("33.80 USD").waitFor();
  await assertAxe(page, "bill/answered");

  // Another country brings its own custom. The browser reports the 422 as an error.
  await page.locator("#id_country").selectOption("JP");
  await page.locator("#bill-view [role=alert]").waitFor();
  assert(
    (await page.locator("[name=tip]:checked").getAttribute("value")) === "0",
    "bill: the tip of one country followed the person to another",
  );
  await assertAxe(page, "bill/error");
  await page.locator("#id_amount").fill("8450");
  await each.getByText("JPY").waitFor();
  consoleErrors.length = 0;

  await page.getByRole("link", { name: "Show it large" }).click();
  await page.waitForURL(/\/bill\/show\//);
  await assertAxe(page, "bill/shown");
  await page.goBack();
  await page.locator("#id_amount").waitFor();
}

async function assertRatesFlow(page, consoleErrors) {
  const figures = page.locator("[data-rates-figure]");
  await page.locator("form[data-rates-ready]").waitFor();
  const before = await figures.last().innerText();

  // A moving slider changes the sum at once; the address follows when it rests.
  await page.locator("#rates-year").focus();
  for (let step = 0; step < 5; step += 1) await page.keyboard.press("ArrowRight");
  assert(
    (await figures.last().innerText()) !== before,
    "rates-through-time: the sum did not follow the slider",
  );
  await page.waitForURL(/year=1975/);
  await waitForSettledPage(page);
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "rates-year",
    "rates-through-time: the slider lost the focus after the answer",
  );
  await assertAxe(page, "rates-through-time/moved");

  // The years run by themselves until somebody touches them, and then the address follows.
  const play = page.locator("[data-rates-play]");
  await play.click();
  await page.waitForFunction(
    () => Number(document.querySelector("[data-rates-year=year]")?.textContent) >= 1979,
  );
  await play.click();
  await page.waitForURL((url) => Number(url.searchParams.get("year")) >= 1979);
  await waitForSettledPage(page);
  await play.getByText("Play the years").waitFor();
  assert(
    (await page.locator("[data-copy-share-link]").isVisible()) &&
      (await page.locator("[data-share-status]").innerText()) === "",
    "rates-through-time: the link cannot be copied",
  );

  await page.locator("#id_to").selectOption("IT");
  await page.waitForURL(/to=IT/);
  await figures.last().getByText("lire").waitFor();

  for (const [tab, view] of [
    ["Two years", "times"],
    ["Both at once", "both"],
  ]) {
    await page.getByRole("link", { name: tab, exact: true }).click();
    await page.waitForURL(new RegExp(`view=${view}`));
    await page.locator("#rates-later").waitFor();
    await waitForSettledPage(page);
    await assertAxe(page, `rates-through-time/${view}`);
  }

  // A mistake is named in place of the old answer. The browser reports the 422 as an error.
  await page.locator("[name=amount]").fill("a lot");
  await page.locator("[name=amount]").press("Enter");
  await page.locator("#rates-view [role=alert]").waitFor();
  assert(
    (await figures.count()) === 0,
    "rates-through-time: an old answer stayed beside a mistake",
  );
  await assertAxe(page, "rates-through-time/error");
  await page.locator("[name=amount]").fill("50");
  await page.locator("[name=amount]").press("Enter");
  await figures.last().waitFor();
  await waitForSettledPage(page);
  const unexpected = consoleErrors.filter((text) => !text.includes("422"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);
}

async function assertPriceCheckFlow(page, consoleErrors) {
  const answer = page.locator("h1[data-price-standing]");
  // The things to choose follow the city, and a price already typed stays.
  await page.locator("[name=amount]").fill("12");
  await page.locator("#id_there").selectOption("DE:berlin");
  await page.locator("#price-check-items #item-meal").waitFor({ state: "hidden" });
  await assertAxe(page, "price-check/other-city");
  await page.locator("#id_there").selectOption("JP:tokyo");
  await page.locator("#price-check-items #item-meal").waitFor();
  assert(
    (await page.locator("[name=amount]").inputValue()) === "12",
    "price-check: changing the city lost the price",
  );
  await page.locator("[name=amount]").fill("3000");
  await page.locator("#item-meal").click();
  await answer.getByText("Above the usual range").waitFor();
  await waitForSettledPage(page);
  assert(page.url().includes("item=meal"), "price-check: the address does not hold the answer");
  assert(
    await answer.evaluate((title) => title.getBoundingClientRect().top >= 0),
    "price-check: the answer opened above the visible part of the page",
  );
  await assertAxe(page, "price-check/answer");

  // Another kind of thing and another number need no new price.
  await page.locator("[name=count]").selectOption("3");
  await answer.getByText("3 meals").waitFor();
  await page.locator("#item-coffee").click();
  await answer.getByText("3 coffees").waitFor();
  await waitForSettledPage(page);

  // A mistake is named in place of the old answer. The browser reports the 422 as an error.
  await page.locator("[name=amount]").fill("a lot");
  await page.locator("[name=amount]").press("Enter");
  await page.locator("#price-check-errors").waitFor();
  assert((await answer.count()) === 0, "price-check: an old answer stayed beside a mistake");
  await assertAxe(page, "price-check/error");
  const unexpected = consoleErrors.filter((text) => !text.includes("422"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);

  // A photo is sent as soon as it is chosen, and its amount waits for the person.
  await page.locator("form[data-price-photo][data-ready]").waitFor();
  await page.locator('input[type="file"]').setInputFiles(QA_PRICE_PHOTO);
  await page.getByRole("heading", { name: "Is this the price?" }).waitFor();
  assert((await answer.count()) === 0, "price-check: a photo was compared before it was confirmed");
  assert(
    (await page.locator("[name=amount]").inputValue()) === "4800",
    "price-check: the amount from the photo is not in the form",
  );
  await assertAxe(page, "price-check/photo");
  await page.locator("#item-meal").click();
  await answer.getByText("4800 JPY").waitFor();
  await waitForSettledPage(page);
}

async function assertAskFlow(page) {
  const title = page.locator(".qa-ask h1");
  const field = page.locator("#ask-question");
  // Leaving while a photograph still loads makes Firefox report a truncated image.
  const photographsLoaded = () => page.waitForLoadState("networkidle");
  const ask = async (question) => {
    await photographsLoaded();
    await field.fill(question);
    await Promise.all([page.waitForLoadState("load"), field.press("Enter")]);
  };
  await title.getByText("When is the next public holiday in London?").waitFor();

  // A question about "here" is about the place on the page, and its words stay out of the address.
  await ask("my name is Kim, do I need cash here?");
  await title.getByText("Do I need cash in London?").waitFor();
  assert(page.url().includes("about=cash&place=GB%3Alondon"), `ask: went to ${page.url()}`);
  assert(!page.url().includes("Kim"), "ask: the typed words are in the address");

  // A language the rules cannot read goes to the model, which only chooses the topic and place.
  await ask("Tarvitsenko käteistä Japanissa?");
  await title.getByText("Do I need cash in Japan?").waitFor();
  await assertAxe(page, "ask/answer");

  await page.goto(new URL("/ask/", page.url()).href);
  await ask("Do I need cash?");
  await title.getByText("Which place do you mean?").waitFor();
  await assertAxe(page, "ask/place");
  await page.locator("#ask-place").selectOption("JP:tokyo");
  await photographsLoaded();
  await page.getByRole("button", { name: "Show the answer" }).click();
  await title.getByText("Do I need cash in Tokyo?").waitFor();

  // What we do not have is named, with what we do have beside it.
  await ask("How much is a beer in Prague?");
  await title.getByText("Beer in Prague: no checked price yet.").waitFor();
  assert(page.url().includes("thing=beer"), `ask: the beer was forgotten at ${page.url()}`);
  assert((await page.locator(".qa-ask__checked a").count()) >= 3, "ask: no checked prices shown");
  await assertAxe(page, "ask/no-price");
  await ask("Is 300 euros enough for 3 days in Frankfurt?");
  await title.getByText("Frankfurt has no prices here yet.").waitFor();
  await page.getByRole("link", { name: "See Berlin instead" }).waitFor();
  await assertAxe(page, "ask/no-city");
  await ask("Do I need cash in Vienna?");
  await title.getByText("Austria is not in our list yet.").waitFor();
  await ask("Should I pay in local currency or in euros on the terminal?");
  await title.getByText("Local money or my own on the card terminal?").waitFor();
  await assertAxe(page, "ask/terminal");

  await ask("Will the yen fall next month?");
  await title.getByText("We do not say where a rate will go").waitFor();
  await assertAxe(page, "ask/refusal");
  await waitForSettledPage(page);
}

async function assertWorkingTimeFlow(page) {
  const title = page.locator("#where-answer");
  const rows = page.locator("[data-where-row]");
  await title.getByText("Where a Big Mac takes the least work").waitFor();
  const places = await rows.count();
  assert(places >= 20, `where-working-time: only ${places} countries are compared`);
  await page.locator(".qa-where__more > summary").click();
  await assertAxe(page, "where-working-time/all");

  // A home without a pay figure is said, and the list stays.
  await page.locator("[name=home]").selectOption("CA:toronto");
  await page.getByText("We cannot say it for your home").waitFor();
  assert((await rows.count()) === places, "where-working-time: the list changed with the home");
  await waitForSettledPage(page);
  await page.locator("#where-item-taxi").click();
  await title.getByText("a taxi ride").waitFor();
  await assertAxe(page, "where-working-time/no-home");
  await waitForSettledPage(page);
}

async function assertWhereFlow(page, consoleErrors) {
  const title = page.locator("#where-answer");
  const rows = page.locator("[data-where-row]");
  await title.getByText("Where 100 EUR buys the most Big Macs").waitFor();
  const cities = await rows.count();
  assert(cities > 20, `where-further: only ${cities} cities are compared`);

  // The rest opens in place, and the person's own city is marked once.
  await page.locator(".qa-where__more > summary").click();
  await page.locator(".qa-where__row--home").waitFor();
  assert((await page.locator(".qa-where__row--home").count()) === 1, "where-further: no home row");
  await assertAxe(page, "where-further/all");

  // Another thing answers in place, and another money starts from its own round sum.
  await page.locator("#where-item-groceries").click();
  await title.getByText("the most bags of groceries").waitFor();
  assert(
    page.url().includes("item=groceries"),
    "where-further: the address does not hold the list",
  );
  // The new form listens a moment after it appears, sooner than anybody can use it.
  await waitForSettledPage(page);
  await page.locator("[name=home]").selectOption("JP:tokyo");
  await title.getByText("10\u00a0000 JPY").waitFor();
  await waitForSettledPage(page);

  // The browser reports the 422 of a mistake as an error.
  await page.locator("[name=amount]").fill("a lot");
  await page.locator("[name=amount]").press("Enter");
  await page.locator("#where-errors").waitFor();
  assert((await rows.count()) === 0, "where-further: an old list stayed beside a mistake");
  await assertAxe(page, "where-further/error");
  const unexpected = consoleErrors.filter((text) => !text.includes("422"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);
  await page.locator("[name=amount]").fill("20000");
  await page.locator("[name=amount]").press("Enter");
  await title.getByText("20\u00a0000 JPY").waitFor();
  await waitForSettledPage(page);
}

async function assertUsualDayFlow(page, consoleErrors) {
  // The counts wait in a closed field; pressing one keeps the field open and the finger in place.
  await page.locator("#usual-day-count > summary").click();
  await page.locator("#more-coffee").click();
  const title = page.locator("#usual-day-sum-title");
  await title.getByText("3 coffees").waitFor();
  await waitForSettledPage(page);
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "more-coffee",
    "usual-day: changing a count lost keyboard focus",
  );
  await assertAxe(page, "usual-day/changed");

  // Back restores the page from memory; its buttons have to work again.
  await page.goBack();
  await title.getByText("2 coffees").waitFor();
  await page.locator("[data-usual-day-forget]").click();
  await page.getByText("Forgotten.", { exact: false }).waitFor();

  // A mistake is named in place of the old answer. The browser reports the 422 as an error.
  await page.locator("[name=there]").selectOption("GB:london");
  await page.locator("#usual-day-errors").waitFor();
  assert((await title.count()) === 0, "usual-day: an old answer stayed beside a mistake");
  await assertAxe(page, "usual-day/error");
  const unexpected = consoleErrors.filter((text) => !text.includes("422"));
  consoleErrors.splice(0, consoleErrors.length, ...unexpected);
  await page.locator("[name=there]").selectOption("JP:tokyo");
  await title.getByText("2 coffees").waitFor();
  await page.locator("#more-coffee").click();
  await title.getByText("3 coffees").waitFor();
  await waitForSettledPage(page);

  // The day belongs to the person, so another city opens with it.
  // That second opening cuts off the photograph of the first one, which Firefox may report.
  const reopened = consoleErrors.length;
  await page.goto(`${BASE_URL}/my-day/?there=NZ`, { waitUntil: "load" });
  await page.waitForURL(/coffee=3/);
  await title.getByText("3 coffees").waitFor();
  await page.locator("[data-usual-day-forget]").click();
  await page.getByText("Forgotten.", { exact: false }).waitFor();
  await waitForSettledPage(page);
  await forgetInterruptedPhotographs(page, consoleErrors, reopened);
}

async function assertMoneyFeelFlow(page) {
  for (let guess = 1; guess <= 5; guess += 1) {
    const option = page.locator(`#guess-${(guess % 3) + 1}`);
    if ((await option.count()) === 0) break;
    const address = page.url();
    await option.click();
    await page.waitForURL((url) => url.toString() !== address);
    await page.locator(".qa-feel__feedback").first().waitFor();
    await waitForSettledPage(page);
    if (guess === 1) await assertAxe(page, "money-feel/first-answer");
  }
  assert(/answers=\d{3,5}/.test(page.url()), `money-feel: guesses were lost: ${page.url()}`);
  await assertAxe(page, "money-feel/finished");
}

async function assertTripInYearFlow(page) {
  await page.locator("#year-next").click();
  await page.waitForURL(/year=1972/);
  await waitForSettledPage(page);
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "year-next",
    "trip-in-year: changing the year lost keyboard focus",
  );
  await assertAxe(page, "trip-in-year/next-year");
}

async function assertLifeInMoneyFlow(page, consoleErrors) {
  await page.locator("[data-copy-share-link]").waitFor({ state: "visible" });
  assert(
    (await page.locator(".qa-life").count()) === 2,
    "life-in-money: two people need two lines of years",
  );
  const consoleStart = consoleErrors.length;
  await page.locator("#id_other_born").fill("");
  await page.getByRole("button", { name: "Show the years" }).click();
  await page.locator('a[href="#id_other_born"]').click();
  assert(
    (await page.evaluate(() => document.activeElement?.id)) === "id_other_born",
    "life-in-money: the list of mistakes must lead to its field",
  );
  consumeExpectedConsoleErrors(consoleErrors, consoleStart, {
    label: "life-in-money: a mistake in the form",
    expected: ["status of 400"],
  });
  await assertAxe(page, "life-in-money/mistake");
  await assertNoHorizontalOverflow(page, "life-in-money/mistake");
}

async function assertFamilySumFlow(page) {
  const words = "Grandmother\u2019s first pay";
  await page.locator("[name=whose]").fill(words);
  await page.locator("#keepsake-title").getByText(words).waitFor();
  assert(!page.url().includes("whose"), "family-sum: words must not enter the page address");
  await page.getByRole("button", { name: "See what others will see" }).click();
  await page.waitForURL(/\/share\//);
  await waitForSettledPage(page);
  await assertAxe(page, "family-sum/preview");
  await assertNoHorizontalOverflow(page, "family-sum/preview");

  const link = await page.locator("[data-share-url]").getAttribute("data-share-url");
  await page.goto(link ?? "", { waitUntil: "load" });
  await page.locator("#keepsake-title").getByText(words).waitFor();
  await waitForSettledPage(page);
  await assertAxe(page, "family-sum/kept");
}

async function assertCityProfileQuality(page) {
  await page.getByRole("heading", { level: 1 }).waitFor();

  await assertPriceLists(page, "city-profile");
  assert(
    (await page
      .getByText("Every fact below shows its own date and source", { exact: false })
      .count()) === 1,
    "city-profile: current context assembly date is not visible",
  );
  assert(
    (await page.locator(".qa-place-hero .qa-saved-row__actions .qa-primary-button").count()) === 1,
    "city-profile: hero must expose exactly one primary action",
  );
  assert(
    (await page.locator(".qa-place-hero .qa-saved-row__actions .qa-secondary-button").count()) <= 2,
    "city-profile: hero action hierarchy regressed into button soup",
  );

  const converterHref = await page
    .locator(".qa-place-hero .qa-saved-row__actions .qa-primary-button")
    .getAttribute("href");
  assert(converterHref, "city-profile: canonical converter handoff is missing");
  const converterUrl = new URL(converterHref, BASE_URL);
  assert(
    converterUrl.searchParams.get("destination_country") === "JP" &&
      converterUrl.searchParams.get("destination_currency") === "JPY" &&
      converterUrl.searchParams.get("destination_city_slug") === "tokyo",
    `city-profile: converter handoff lost Tokyo scope: ${converterHref}`,
  );

  const compareHref = await page
    .locator(".qa-place-hero .qa-saved-row__actions")
    .getByRole("link", { name: "Compare this city", exact: true })
    .getAttribute("href");
  assert(compareHref, "city-profile: contextual Compare handoff is missing");
  const compareUrl = new URL(compareHref, BASE_URL);
  assert(
    compareUrl.pathname === "/compare/" &&
      compareUrl.searchParams.get("left_destination") === "JP:tokyo" &&
      !compareUrl.searchParams.has("right_destination"),
    `city-profile: Compare handoff lost canonical Tokyo scope: ${compareHref}`,
  );

  await assertPremiumResponsiveTargets(
    page,
    "city-profile/responsive",
    ".qa-place-hero .qa-saved-row__actions a, .qa-city-profile__next-actions a",
  );
  await assertAxe(page, "city-profile/interactive");
}
async function assertExploreFlow(page) {
  await page.getByRole("heading", { name: "Know the money before you know the place." }).waitFor();
  await page.getByRole("heading", { name: "Start with what matters to you." }).waitFor();
  await page.getByRole("heading", { name: "Where are you going?" }).waitFor();

  const jumpNav = page.locator(".qa-explore-jump-nav");
  assert(
    (await jumpNav.getByRole("link", { name: "Same amount", exact: true }).count()) === 1 &&
      (await jumpNav.getByRole("link", { name: "Curated collections", exact: true }).count()) ===
        1 &&
      (await jumpNav.getByRole("link", { name: "Regions & cities", exact: true }).count()) === 1,
    "explore: compact section navigation is incomplete",
  );

  const collectionCount = await page.locator(".qa-explore-collection").count();
  assert(
    collectionCount >= 4,
    `explore: expected at least four curated collections, found ${collectionCount}`,
  );

  assert(
    (await page.locator(".qa-explore-collection[open]").count()) === 0,
    "explore: collections should start closed",
  );
  await page.locator(".qa-explore-collection > summary").first().click();

  const evidence = page.locator(".qa-explore-evidence").first();
  const evidenceSummary = evidence.locator("summary");
  assert(
    !(await evidence.evaluate((element) => element.hasAttribute("open"))),
    "explore: provenance disclosure should be collapsed by default",
  );
  await evidenceSummary.click();
  assert(
    await evidence.evaluate((element) => element.hasAttribute("open")),
    "explore: provenance disclosure did not open",
  );
  assert(
    (await evidence.locator("a[href^='https://']").count()) > 0,
    "explore: opened provenance disclosure has no HTTPS source",
  );

  const regionNav = page.locator(".qa-explore-region-nav");
  for (const region of ["Americas", "Asia", "Europe", "Oceania"]) {
    assert(
      (await regionNav.getByRole("link", { name: region, exact: true }).count()) === 1,
      `explore: missing regional navigation link for ${region}`,
    );
  }
  for (const country of ["Japan", "South Africa", "Finland"]) {
    assert(
      (await regionNav.getByRole("link", { name: country, exact: true }).count()) === 1,
      `explore: missing direct link to the ${country} guide`,
    );
  }
  const openRegions = page.locator(".qa-explore-region:visible");
  assert((await openRegions.count()) === 1, "explore: more than one region is open at first");
  await regionNav.getByRole("link", { name: "Asia", exact: true }).click();
  const opened = await openRegions.evaluateAll((regions) => regions.map((region) => region.id));
  assert(String(opened) === "region-asia", `explore: a click on Asia opened ${opened}`);
  assert(
    new URL(page.url()).hash === "#region-asia",
    "explore: region anchor did not update location",
  );

  const tokyoRow = page.locator(".qa-explore-city-row").filter({ hasText: "Tokyo" }).first();
  const profileHref = await tokyoRow.getByRole("link", { name: /Tokyo/ }).getAttribute("href");
  assert(profileHref === "/city/JP/tokyo/", `explore: Tokyo profile URL drifted: ${profileHref}`);

  const convertHref = await tokyoRow
    .getByRole("link", { name: "Convert", exact: true })
    .getAttribute("href");
  assert(convertHref, "explore: Tokyo direct Convert handoff is missing");
  const convertUrl = new URL(convertHref, BASE_URL);
  assert(
    convertUrl.searchParams.get("destination_country") === "JP" &&
      convertUrl.searchParams.get("destination_currency") === "JPY" &&
      convertUrl.searchParams.get("destination_city_slug") === "tokyo",
    `explore: Tokyo converter handoff lost canonical scope: ${convertHref}`,
  );

  const compareHref = await tokyoRow
    .getByRole("link", { name: "Compare", exact: true })
    .getAttribute("href");
  assert(compareHref, "explore: Tokyo contextual Compare handoff is missing");
  const compareUrl = new URL(compareHref, BASE_URL);
  assert(
    compareUrl.pathname === "/compare/" &&
      compareUrl.searchParams.get("left_destination") === "JP:tokyo" &&
      !compareUrl.searchParams.has("right_destination"),
    `explore: Tokyo Compare handoff lost canonical scope or over-selected a peer: ${compareHref}`,
  );

  const comparisonPage = await page.context().newPage();
  try {
    const comparisonResponse = await comparisonPage.goto(compareUrl.toString(), {
      waitUntil: "networkidle",
    });
    assert(
      comparisonResponse?.ok(),
      `explore/compare: seeded comparison returned ${comparisonResponse?.status() ?? "no response"}`,
    );
    await comparisonPage
      .getByText("The first place is already chosen.", { exact: false })
      .waitFor();
    assert(
      (await comparisonPage.locator('select[name="left_destination"]').inputValue()) === "JP:tokyo",
      "explore/compare: the first place was not preserved in the comparison form",
    );
    assert(
      (await comparisonPage.locator('select[name="right_destination"]').inputValue()) === "",
      "explore/compare: comparison handoff silently selected the second place",
    );
    await assertNoHorizontalOverflow(comparisonPage, "explore/compare-handoff");
    await assertAxe(comparisonPage, "explore/compare-handoff");
  } finally {
    await comparisonPage.close();
  }

  const savePlace = tokyoRow.getByRole("button", {
    name: "Save place: Tokyo, Japan",
    exact: true,
  });
  await savePlace.waitFor();
  assert(
    (await savePlace.getAttribute("aria-pressed")) === "false",
    "explore: unsaved Tokyo did not expose an unpressed save toggle",
  );
  await savePlace.click();
  await page.waitForFunction((key) => {
    const state = JSON.parse(localStorage.getItem(key) ?? "{}");
    return state.places?.some((place) => place.token === "JP:tokyo") === true;
  }, LOCAL_STATE_KEY);
  const savedPlace = tokyoRow.getByRole("button", {
    name: "Remove saved place: Tokyo, Japan",
    exact: true,
  });
  await savedPlace.waitFor();
  assert(
    (await savedPlace.getAttribute("aria-pressed")) === "true" &&
      (await savedPlace.getAttribute("data-saved")) === "true",
    "explore: saved Tokyo did not expose a pressed saved state",
  );
  await tokyoRow.getByText("Place saved in this browser.", { exact: true }).waitFor();

  const aiSection = page.locator("#explore-ai");
  const collectionsSection = page.locator("#explore-collections");
  if ((await aiSection.count()) === 1) {
    const aiFollowsDeterministicContent = await page.evaluate(() => {
      const collections = document.getElementById("explore-collections");
      const ai = document.getElementById("explore-ai");
      return Boolean(
        collections &&
          ai &&
          collections.compareDocumentPosition(ai) & Node.DOCUMENT_POSITION_FOLLOWING,
      );
    });
    assert(
      aiFollowsDeterministicContent,
      "explore: optional AI became more prominent than deterministic discovery",
    );
    assert(
      (await collectionsSection.count()) === 1,
      "explore: curated collections section is missing",
    );
  }

  const aiDestination = page.getByLabel("Place", { exact: true });
  if ((await aiDestination.count()) === 1) {
    await aiDestination.selectOption("JP:tokyo");
    const overviewPrompt = page.getByRole("button", {
      name: "What should I notice here?",
      exact: true,
    });
    const aiResponse = page.waitForResponse(
      (response) =>
        response.url().endsWith("/explore/explain/") && response.request().method() === "POST",
    );
    await overviewPrompt.click();
    const response = await aiResponse;
    assert(response.ok(), `explore/ai: explanation returned ${response.status()}`);

    const aiRegion = page.locator("#conversion-explanation-region");
    await aiRegion.locator('[data-ai-generated="true"]').waitFor();
    assert(
      (await aiRegion.innerText()).includes("Tokyo, Japan"),
      "explore/ai: response lost the selected reviewed destination",
    );
    assert(
      (await aiRegion.getAttribute("aria-busy")) === "false" &&
        (await aiRegion.getAttribute("data-ai-pending-requests")) === "0",
      "explore/ai: result region did not return to idle state",
    );
    assert(
      await aiRegion.evaluate((region) =>
        region.textContent
          ? !/cheapest|winner|best value|purchasing power|PPP/i.test(region.textContent)
          : true,
      ),
      "explore/ai: bounded answer introduced ranking or purchasing-power language",
    );
    assert(
      await page.evaluate(() =>
        document.activeElement?.matches(
          "#conversion-explanation-region [data-ai-explanation-focus]",
        ),
      ),
      "explore/ai: swapped explanation did not receive focus",
    );
  }

  await assertPremiumResponsiveTargets(
    page,
    "explore/responsive",
    ".qa-explore-jump-link, .qa-explore-region-nav a, .qa-explore-city-row .qa-saved-row__actions a, .qa-explore-city-row .qa-saved-row__actions button, .qa-explore-country > .qa-saved-row__actions a, .qa-explore-country > .qa-saved-row__actions button, .qa-explore-prompt",
  );
  await assertAxe(page, "explore/interactive");
}

async function assertPriceLists(page, label) {
  const lists = page.locator("[data-price-list]");
  assert((await lists.count()) > 0, `${label}: missing everyday price list`);
  for (const list of await lists.all()) {
    assert(
      /^(In |For the whole of )/.test(await list.getByRole("heading").innerText()),
      `${label}: every price list must say which place it describes`,
    );
    assert((await list.locator("dt").count()) > 0, `${label}: an empty price list was shown`);
    const evidence = list.locator("details", { hasText: "Sources" });
    assert(
      /seen .*\d{4}/.test(await evidence.locator("summary").innerText()),
      `${label}: a price list does not say when its prices were seen`,
    );
    await evidence.locator("summary").click();
    const sources = list.getByRole("list", { name: "Sources" });
    assert(
      (await sources.locator('a[href^="https://"]').count()) > 0 &&
        /seen .*confidence/.test(await sources.innerText()),
      `${label}: a price list lost its source, date or confidence`,
    );
  }
}

async function assertCountryGallery(page, label) {
  const photos = page.locator("[data-country-gallery] .qa-country-photo");
  const count = await photos.count();
  assert(count >= 4, `${label}: expected at least four gallery photographs, found ${count}`);
  for (let index = 0; index < count; index += 1) {
    const photo = photos.nth(index);
    await photo.scrollIntoViewIfNeeded();
    const image = photo.locator("img");
    await image.waitFor();
    await page.waitForFunction(
      (element) => element.complete && element.naturalWidth > 0,
      await image.elementHandle(),
    );
    assert(
      (await image.getAttribute("alt"))?.trim(),
      `${label}: gallery photograph ${index + 1} has no text alternative`,
    );
    assert(
      (await photo.locator("a[href^='https://commons.wikimedia.org/']").count()) === 1,
      `${label}: gallery photograph ${index + 1} has no credited source`,
    );
  }
  await page.evaluate(() => scrollTo(0, 0));
}

async function assertPlanFlow(page) {
  const form = page.locator(".qa-plan__form");
  const preview = page.locator("#destination-preview");
  await form.locator('input[name="amount"]').fill("260");
  await preview.getByRole("link", { name: "Paris", exact: true }).click();
  await preview.getByText("Paris, France", { exact: true }).waitFor();
  assert(
    (await form.locator('select[name="destination"]').inputValue()) === "FR:paris" &&
      (await form.locator('input[name="amount"]').inputValue()) === "260",
    "destination-mode: a suggested place lost the amount already typed",
  );
  assert(
    await form.locator('select[name="destination"]').evaluate((e) => e === document.activeElement),
    "destination-mode: focus was lost after a suggested place was chosen",
  );
  await form.locator('select[name="destination"]').selectOption("NO");
  await preview.getByText("Norway", { exact: true }).waitFor();
  await assertAxe(page, "destination-mode/chosen");
}

async function assertShoppingFlow(page) {
  const form = page.locator(".qa-shop-form");
  const preview = page.locator("#destination-preview");
  await form.locator('input[name="item_price"]').fill("12800");
  await preview.getByRole("link", { name: "Japan", exact: true }).click();
  await preview.locator("[data-landmark-cover]").waitFor();
  await page.waitForFunction(
    () => document.querySelector('select[name="purchase_currency"]')?.value === "JPY",
  );
  assert(
    (await form.locator('input[name="item_price"]').inputValue()) === "12800",
    "shopping: choosing a country lost the price already typed",
  );
  await form.getByText("Fees and card markup", { exact: true }).click();
  await form.locator('input[name="fx_markup_percent"]').fill("2.5");
  await assertAxe(page, "shopping/chosen");
  await form.getByRole("button", { name: "See the cost at home", exact: true }).click();
  await page.getByRole("heading", { name: "Bought in Japan", exact: true }).waitFor();
  await page.waitForLoadState("networkidle");
  assert(
    (await page.locator(".qa-shop-receipt").innerText()).includes("Card markup, 2.5%"),
    "shopping: the receipt does not name the card markup",
  );
  await assertNoHorizontalOverflow(page, "shopping/result");
  await assertAxe(page, "shopping/result");
}

/** A chosen theme holds from the first paint of the next page, and the device can have it back. */
async function assertAppearance(browser) {
  const context = await browser.newContext({ colorScheme: "light" });
  const page = await context.newPage();
  const paper = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const theme = () => page.evaluate(() => document.documentElement.dataset.theme ?? "");
  await page.goto(`${BASE_URL}/how-it-works/`, { waitUntil: "networkidle" });
  const light = await paper();
  const choice = page.locator("[data-appearance]");

  await choice.getByRole("button", { name: "Dark", exact: true }).click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  const dark = await paper();
  assert(dark !== light, "appearance: the dark theme did not change the page");
  assert(new URL(page.url()).pathname === "/how-it-works/", "appearance: the page was left");

  const response = await page.goto(`${BASE_URL}/saved/`, { waitUntil: "networkidle" });
  assert(
    (await response.text()).includes('data-theme="dark"'),
    "appearance: the server did not send the chosen theme, so the page would flash",
  );
  assert((await paper()) === dark, "appearance: the choice was lost on the next page");

  await choice.getByRole("button", { name: "Device", exact: true }).click();
  await page.waitForFunction(() => !document.documentElement.dataset.theme);
  assert((await paper()) === light, "appearance: the device theme did not return");
  await page.emulateMedia({ colorScheme: "dark" });
  assert((await paper()) === dark, "appearance: the page does not follow the device");
  await choice.getByRole("button", { name: "Light", exact: true }).click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "light");
  assert((await paper()) === light, "appearance: a light choice lost to a dark device");
  await page.emulateMedia({ colorScheme: "dark", media: "print" });
  assert(!(await page.locator(".qa-shell__footer").isVisible()), "appearance: the foot is printed");
  await choice.locator("button[value='dark']").evaluate((button) => button.click());
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  assert((await paper()) !== dark, "appearance: paper was printed dark");
  assert((await theme()) === "dark", "appearance: printing changed the choice");
  await context.close();

  const plain = await browser.newContext({ javaScriptEnabled: false, colorScheme: "light" });
  const still = await plain.newPage();
  await still.goto(`${BASE_URL}/explore/`);
  await still.locator("[data-appearance] button[value='dark']").click();
  // The form returns to the same address, so only the new page itself shows that it has arrived.
  await still.locator("html[data-theme='dark']").waitFor({ state: "attached" });
  assert(
    new URL(still.url()).pathname === "/explore/",
    "appearance: the switch left the page without JavaScript",
  );
  await plain.close();
}

async function assertDestinationComparisonQuality(page) {
  const form = page.locator(".qa-destination-comparison__form");
  await form.waitFor();

  const before = await page.locator("#left-preview").innerHTML();

  await form.locator('input[name="amount"]').fill("500");
  await form.locator('select[name="source_currency"]').selectOption("EUR");
  await form.locator('select[name="left_destination"]').selectOption("JP:tokyo");
  await page.locator("#left-preview [data-landmark-cover]").waitFor();
  assert(
    (await page.locator("#left-preview").innerHTML()) !== before,
    "destination-comparison: the first photograph did not follow the choice",
  );
  await form.locator('select[name="right_destination"]').selectOption("NO");
  // The trip and the day are one line until somebody wants other numbers.
  assert(
    await form.locator("#id_duration_days").isHidden(),
    "destination-comparison: the trip fields must stay folded until they are needed",
  );
  await form.locator(".qa-destination-comparison__more > summary").click();
  await form.locator("#id_duration_days").fill("3");
  await form.locator("#id_travelers").fill("1");

  const comparisonResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" && new URL(response.url()).pathname === "/compare/",
  );
  await form.getByRole("button", { name: "Compare destinations", exact: true }).click();
  const comparisonResponse = await comparisonResponsePromise;
  assert(
    comparisonResponse.status() === 200,
    `destination-comparison: comparison returned ${comparisonResponse.status()}`,
  );
  // The result is a new page, so wait for its content first and then for its scripts. A click
  // before they run opens the explanation as a page of its own, which is the fallback without
  // JavaScript and not what is checked here.
  const results = page.locator(".qa-destination-comparison__results");
  await results.waitFor();
  await waitForSettledPage(page);
  await results.getByText("No winner is calculated.", { exact: true }).waitFor();
  assert(
    (await page.getByRole("link", { name: "Explore", exact: true }).count()) === 1,
    "destination-comparison: Explore discovery handoff is missing",
  );
  const sides = results.locator(".qa-destination-comparison-side");
  assert(
    (await sides.count()) === 2,
    `destination-comparison: expected two result sides, found ${await sides.count()}`,
  );
  for (const side of await sides.all()) {
    // Both cards count the same day, and each purchase says its price or that we have none.
    const day = await side.locator(".qa-destination-comparison-side__facts").innerText();
    for (const line of ["Coffee × 1", "Casual meal × 1", "Big Mac × 1", "Transit × 2"]) {
      const after = day.split(line)[1]?.trim() ?? "";
      assert(
        /^(\d|not checked yet)/.test(after),
        `destination-comparison: ${line} has neither a price nor a reason: ${day}`,
      );
    }
    assert(
      (await side.locator(".qa-context-freshness-note").count()) === 1,
      "destination-comparison: local-context availability/freshness is not explicit per side",
    );
    assert(
      (await side.getByRole("link", { name: "Open conversion", exact: true }).count()) === 1,
      "destination-comparison: canonical conversion handoff is missing on a side",
    );
    assert(
      (await side.getByRole("link", { name: "Build budget", exact: true }).count()) === 1,
      "destination-comparison: canonical budget handoff is missing on a side",
    );
    const reviewedPayment = side.locator(".qa-destination-comparison-side__payment");
    if ((await reviewedPayment.count()) === 1) {
      assert(
        (await reviewedPayment.getByText("Full payment guide", { exact: true }).count()) === 1,
        "destination-comparison: reviewed payment context is missing its full guide",
      );
    } else {
      assert(
        (await side.getByText(/no checked payment advice/i).count()) === 1,
        "destination-comparison: payment-context absence is not explicit",
      );
    }
  }
  assert(
    (await sides.first().getByRole("link", { name: "City money guide", exact: true }).count()) ===
      1,
    "destination-comparison: city-scoped side lost its City Money Profile handoff",
  );
  await assertSharedPlaces(page, "500 EUR in Tokyo or Norway?");
  const deterministicBeforeAi = await results
    .locator(".qa-destination-comparison__grid")
    .innerText();

  const aiRegion = page.locator("#comparison-explanation-region");
  const aiPrompt = page.getByRole("button", {
    name: "Explain this comparison",
    exact: true,
  });
  await aiPrompt.waitFor();
  const aiResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/compare/explain/",
  );
  await aiPrompt.click();
  const aiResponse = await aiResponsePromise;
  assert(
    aiResponse.status() === 200,
    `destination-comparison/ai: explanation returned ${aiResponse.status()}`,
  );
  await aiRegion.locator('[data-ai-generated="true"]').waitFor();
  assert(
    (await aiRegion.getAttribute("aria-busy")) === "false" &&
      (await aiRegion.getAttribute("data-ai-pending-requests")) === "0",
    "destination-comparison/ai: explanation region did not return to idle state",
  );
  assert(
    await page.evaluate(() =>
      document.activeElement?.matches("#comparison-explanation-region [data-ai-explanation-focus]"),
    ),
    "destination-comparison/ai: swapped explanation did not receive focus",
  );
  assert(
    (await results.locator(".qa-destination-comparison__grid").innerText()) ===
      deterministicBeforeAi,
    "destination-comparison/ai: explanation changed the deterministic comparison result",
  );
  assert(
    !/cheapest|best value|more affordable|less affordable|you should choose/i.test(
      (await aiRegion.innerText()) ?? "",
    ),
    "destination-comparison/ai: explanation introduced ranking or affordability language",
  );
  await aiRegion.getByText("Facts used", { exact: false }).waitFor();

  await assertNoHorizontalOverflow(page, "destination-comparison/interactive");
  await assertAxe(page, "destination-comparison/interactive");
}

async function assertConstrainedNetworkCoreFlow(browser) {
  if (BROWSER_ENGINE !== "chromium") return { applicable: false };

  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 180,
    downloadThroughput: 128 * 1024,
    uploadThroughput: 64 * 1024,
    connectionType: "cellular3g",
  });

  try {
    const url = new URL("/", BASE_URL);
    url.searchParams.set("convert", "1");
    url.searchParams.set("amount", "100");
    url.searchParams.set("source_country", "FI");
    url.searchParams.set("source_currency", "EUR");
    url.searchParams.set("destination_country", "JP");
    url.searchParams.set("destination_currency", "JPY");
    url.searchParams.set("rate_mode", "latest");

    const response = await page.goto(url.toString(), {
      waitUntil: "networkidle",
      timeout: 30_000,
    });
    assert(response?.ok(), "constrained-network: converter request failed");
    const result = page.locator("#current-conversion-result");
    await result.waitFor();
    const output = result.locator(".qa-result__output");
    await output.waitFor();
    const normalizedOutput = (await output.innerText()).replace(/[\s,\u00a0]/g, "");
    assert(
      normalizedOutput.includes("17450JPY"),
      `constrained-network: visible converter output drifted from the deterministic 17450 JPY result: ${JSON.stringify(normalizedOutput)}`,
    );
    await assertNoHorizontalOverflow(page, "constrained-network/current-converter");
    await assertAxe(page, "constrained-network/current-converter");
    return {
      applicable: true,
      latencyMs: 180,
      downloadBytesPerSecond: 128 * 1024,
      uploadBytesPerSecond: 64 * 1024,
      conversionVisible: true,
    };
  } finally {
    await context.close();
  }
}

async function assertPwaFoundation(browser) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
  });
  try {
    const page = await context.newPage();
    const response = await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
    assert(
      response?.ok(),
      `pwa/foundation: root failed with ${response?.status() ?? "no response"}`,
    );

    const manifestHref = await page.locator('link[rel="manifest"]').getAttribute("href");
    assert(manifestHref, "pwa/foundation: manifest link is missing");

    const manifestResponse = await context.request.get(new URL(manifestHref, BASE_URL).toString());
    assert(manifestResponse.ok(), "pwa/foundation: manifest request failed");
    const manifest = await manifestResponse.json();
    assert(manifest.scope === "/", "pwa/foundation: manifest scope must stay root-scoped");
    assert(
      manifest.icons?.some((icon) => icon.sizes === "512x512" && icon.purpose.includes("maskable")),
      "pwa/foundation: 512px maskable icon is missing",
    );

    const workerResponse = await context.request.get(`${BASE_URL}/service-worker.js`);
    assert(workerResponse.ok(), "pwa/foundation: service worker request failed");
    assert(
      workerResponse.headers()["service-worker-allowed"] === "/",
      "pwa/foundation: root Service-Worker-Allowed header is missing",
    );

    const registrationState = await page.evaluate(async () => {
      if (!("serviceWorker" in navigator)) return { supported: false };
      const registration = await navigator.serviceWorker.register("/service-worker.js", {
        scope: "/",
      });
      await navigator.serviceWorker.ready;
      const keys = await caches.keys();
      const requests = [];
      for (const key of keys) {
        if (!key.startsWith("cultural-currency-shell-")) continue;
        const cache = await caches.open(key);
        for (const request of await cache.keys()) requests.push(new URL(request.url).pathname);
      }
      return {
        supported: true,
        scope: registration.scope,
        cacheKeys: keys.filter((key) => key.startsWith("cultural-currency-shell-")),
        cachedPaths: requests.sort(),
      };
    });
    assert(registrationState.supported, "pwa/foundation: service workers are unavailable");
    assert(
      registrationState.scope === `${new URL(BASE_URL).origin}/`,
      `pwa/foundation: unexpected registration scope ${registrationState.scope}`,
    );
    assert(
      registrationState.cacheKeys.length === 1,
      `pwa/foundation: expected one shell cache, got ${JSON.stringify(registrationState.cacheKeys)}`,
    );
    assert(
      registrationState.cachedPaths.includes("/offline/"),
      "pwa/foundation: generic offline shell was not precached",
    );
    assert(
      registrationState.cachedPaths.every(
        (path) =>
          !path.startsWith("/saved/") &&
          !path.startsWith("/accounts/") &&
          !path.startsWith("/admin/"),
      ),
      `pwa/foundation: private HTML leaked into Cache Storage: ${JSON.stringify(registrationState.cachedPaths)}`,
    );

    await context.setOffline(true);
    const offlineResponse = await page.goto(`${BASE_URL}/saved/`, {
      waitUntil: "domcontentloaded",
    });
    assert(
      offlineResponse?.ok(),
      `pwa/foundation: cached offline shell failed with ${offlineResponse?.status() ?? "no response"}`,
    );
    await page.getByRole("heading", { name: "You’re offline.", level: 1 }).waitFor();
    await page.getByText("Your account pages are never stored on this device.").waitFor();
    await assertAxe(page, "pwa/foundation/offline-shell");

    return registrationState;
  } finally {
    await context.close();
  }
}

async function assertHeadingIsNotCovered(page, label) {
  const problems = await page.evaluate(() => {
    const main = document.querySelector("main");
    const heading = document.querySelector("h1");
    if (!main || !heading || !main.contains(heading)) return [];
    const frame = main.getBoundingClientRect();
    const title = heading.getBoundingClientRect();
    const found = [];
    for (const block of main.querySelectorAll("h2, form")) {
      const box = block.getBoundingClientRect();
      if (box.width === 0 || box.height === 0 || block.contains(heading)) continue;
      const name = `${block.tagName.toLowerCase()} "${(block.textContent ?? "").trim().slice(0, 40)}"`;
      const overlapX = Math.min(box.right, title.right) - Math.max(box.left, title.left);
      const overlapY = Math.min(box.bottom, title.bottom) - Math.max(box.top, title.top);
      if (overlapX > 1 && overlapY > 1) found.push(`${name} covers the page heading`);
      if (box.top < frame.top - 1) found.push(`${name} escapes above the page content`);
    }
    return found;
  });
  assert(problems.length === 0, `${label}: ${problems.join("; ")}`);
}

async function openSurface(page, surface) {
  // Playwright's own "networkidle" is not used here: Firefox once never reported it for a page that
  // had loaded with every request answered. The condition is the same, counted from the requests.
  const pending = new Set();
  let quietSince = Date.now();
  const start = (request) => {
    pending.add(request);
    quietSince = Date.now();
  };
  const finish = (request) => {
    pending.delete(request);
    quietSince = Date.now();
  };
  page.on("request", start);
  page.on("requestfinished", finish);
  page.on("requestfailed", finish);
  const open = () => [...pending].map((request) => request.url()).join(", ");
  const deadline = Date.now() + 30_000;
  const response = await page
    .goto(`${BASE_URL}${surface.path}`, { waitUntil: "load", timeout: 30_000 })
    .catch((error) => {
      throw new Error(`${surface.name}: ${error.message} Still open: ${open()}`);
    });
  while (pending.size > 0 || Date.now() - quietSince < 500) {
    assert(Date.now() < deadline, `${surface.name}: the network never settled. Open: ${open()}`);
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  page.off("request", start);
  page.off("requestfinished", finish);
  page.off("requestfailed", finish);
  await waitForStableLayout(page);
  assert(
    response?.ok(),
    `${surface.name}: request failed with ${response?.status() ?? "no response"}`,
  );
  await assertContentSecurityPolicyHeader(response, surface.name);
  const h1Count = await page.locator("h1").count();
  assert(h1Count === 1, `${surface.name}: expected exactly one H1, found ${h1Count}`);
  await assertHeadingIsNotCovered(page, surface.name);
  return response;
}

await mkdir(OUTPUT_DIR, { recursive: true });
const browser = await browserType.launch();
const activeSurfaces =
  BROWSER_SCOPE === "full"
    ? SURFACES
    : SURFACES.filter((surface) =>
        [
          "current-converter",
          "destination-mode",
          "destination-comparison",
          "shopping",
          "explore",
          "city-money-profile",
          "time-machine",
          "rates-through-time",
          "daily-riddle",
          "usual-day",
          "enough",
          "price-check",
          "where-further",
          "ask",
          "money-feel",
          "trip-in-year",
          "family-sum",
          "life-in-money",
          "thing-prices",
          "country-history",
          "how-it-works",
          "ukrainian-converter",
          "money-culture-story",
          "currency-story",
          "currency-pair",
          "pictures",
          "saved-state",
          "rate-series",
        ].includes(surface.name),
      );
const activeViewports =
  BROWSER_SCOPE === "full"
    ? VIEWPORTS
    : VIEWPORTS.filter((viewport) => ["wide-1440", "mobile-390"].includes(viewport.name));
const evidence = {
  browserEngine: BROWSER_ENGINE,
  scope: BROWSER_SCOPE,
  generatedAt: new Date().toISOString(),
  surfaces: {},
  budgets: {
    ...PERFORMANCE_BUDGETS,
    source: PERFORMANCE_BUDGET_SOURCE,
  },
};

try {
  for (const surface of activeSurfaces) {
    evidence.surfaces[surface.name] = {};

    for (const viewport of activeViewports) {
      // The slowest page takes about half a minute, so four minutes means that it hangs.
      const watchdog = setTimeout(() => {
        console.error(`${surface.name}/${viewport.name}: the page hangs`);
        process.exit(1);
      }, 240_000);
      const context = await browser.newContext({
        viewport: { width: viewport.width, height: viewport.height },
        deviceScaleFactor: 1,
      });
      const page = await context.newPage();
      await installLayoutShiftObserver(page);
      const consoleErrors = [];
      page.on("console", (message) => {
        if (message.type() === "error") consoleErrors.push(message.text());
      });

      console.log(`${surface.name}/${viewport.name}`);
      await openSurface(page, surface);
      const initialPerformanceEvidence = await collectPerformance(page);
      assert(
        initialPerformanceEvidence.requestCount <= PERFORMANCE_BUDGETS.initialRequestCount,
        `${surface.name}/${viewport.name}: initial request count ${initialPerformanceEvidence.requestCount} exceeds ${PERFORMANCE_BUDGETS.initialRequestCount} request budget: ${initialPerformanceEvidence.requestPaths.join(", ")}`,
      );
      if (BROWSER_ENGINE === "chromium" && initialPerformanceEvidence.layoutShiftScore !== null) {
        assert(
          initialPerformanceEvidence.layoutShiftScore <= PERFORMANCE_BUDGETS.initialLayoutShift,
          `${surface.name}/${viewport.name}: initial layout shift ${initialPerformanceEvidence.layoutShiftScore} exceeds ${PERFORMANCE_BUDGETS.initialLayoutShift} budget: ${JSON.stringify(initialPerformanceEvidence.layoutShiftEntries)}`,
        );
      }
      await assertNoHorizontalOverflow(page, `${surface.name}/${viewport.name}`);
      await assertPageBlocks(page, `${surface.name}/${viewport.name}`);
      await assertKeyboardFocus(page, surface.name);

      if (viewport.name === "wide-1440" || viewport.name === "mobile-390") {
        await assertAxe(page, `${surface.name}/${viewport.name}`);
      }

      if (
        BROWSER_SCOPE === "full" &&
        surface.name === "converter" &&
        viewport.name === "wide-1440"
      ) {
        await assertConverterTransitionLayout(page);
      }

      if (
        surface.name === "current-converter" &&
        (viewport.name === "wide-1440" ||
          (BROWSER_SCOPE === "full" && viewport.name === "mobile-390"))
      ) {
        // First, because the flow below must stay the last navigation that asset evidence measures.
        await assertCountryScene(page);
        await assertCurrentConverterFlow(page, consoleErrors);
      }

      if (surface.name === "destination-comparison" && viewport.name === "wide-1440") {
        await assertDestinationComparisonQuality(page);
      }

      if (surface.name === "saved-state" && viewport.name === "wide-1440") {
        await assertSavedStateFlow(page);
      }

      if (surface.name === "explore" && viewport.name === "wide-1440") {
        await assertExploreFlow(page);
      }

      if (surface.name === "same-amount" && viewport.name === "wide-1440") {
        await assertSameAmountQuality(page);
      }

      if (surface.name === "city-money-profile" && viewport.name === "wide-1440") {
        await assertCityProfileQuality(page);
      }

      if (surface.name === "country-money-guide") {
        await assertCountryGallery(page, `${surface.name}/${viewport.name}`);
      }
      if (surface.name === "country-money-guide" && viewport.name === "wide-1440") {
        await assertCountryMoneyGuideQuality(page);
      }

      if (surface.name in TOOL_ANSWERS && ["wide-1440", "mobile-390"].includes(viewport.name)) {
        await assertToolBuild(page, surface.name, viewport.name);
      }

      if (surface.name === "time-machine" && ["wide-1440", "mobile-390"].includes(viewport.name)) {
        await assertTimeMachineFlow(page, consoleErrors);
      }

      if (["wide-1440", "mobile-390"].includes(viewport.name)) {
        if (surface.name === "destination-mode") await assertPlanFlow(page);
        if (surface.name === "shopping") await assertShoppingFlow(page);
        if (surface.name === "daily-riddle") await assertDailyRiddle(page, consoleErrors);
        if (surface.name === "usual-day") await assertUsualDayFlow(page, consoleErrors);
        if (surface.name === "enough") await assertEnoughFlow(page, consoleErrors);
        if (surface.name === "price-check") await assertPriceCheckFlow(page, consoleErrors);
        if (surface.name === "rates-through-time") await assertRatesFlow(page, consoleErrors);
        if (surface.name === "money-atlas") await assertAtlasFlow(page, consoleErrors);
        if (surface.name === "bill") await assertBillFlow(page, consoleErrors);
        if (surface.name === "where-working-time") await assertWorkingTimeFlow(page);
        if (surface.name === "where-further") await assertWhereFlow(page, consoleErrors);
        if (surface.name === "ask") await assertAskFlow(page);
        if (surface.name === "money-feel") await assertMoneyFeelFlow(page);
        if (surface.name === "trip-in-year") await assertTripInYearFlow(page);
        if (surface.name === "family-sum") await assertFamilySumFlow(page);
        if (surface.name === "life-in-money") await assertLifeInMoneyFlow(page, consoleErrors);
        if (surface.name === "how-it-works") await assertHowItWorksScroll(page);
        if (surface.name.startsWith("ukrainian-")) {
          await assertNoForgottenEnglish(page, `${surface.name}/${viewport.name}`);
        }
        if (surface.name === "ukrainian-converter") await assertUkrainianConverterFlow(page);
      }

      if (["wide-1440", "mobile-390"].includes(viewport.name)) {
        if (surface.name === "money-culture-story") await assertMoneyCultureStoryQuality(page);
        if (surface.name === "currency-story") await assertCurrencyStoryPage(page);
        if (surface.name === "currency-pair") await assertCurrencyPairPage(page);
        if (surface.name === "pictures") await assertPicturesPage(page);
      }

      if (surface.name === "rate-series" && viewport.name === "wide-1440") {
        await assertHistoricalSeriesQuality(page);
      }

      if (
        surface.name === "city-money-profile" &&
        viewport.name === "mobile-390" &&
        BROWSER_ENGINE === "chromium"
      ) {
        await Promise.all([assertPocketGuides(), assertLostPocketCopyIsQuiet()]);
      }

      if (viewport.name === "mobile-390") {
        await assertReducedMotion(page, surface.name);
        if (BROWSER_SCOPE === "full") {
          await assertForcedColors(page, surface.name);
        }
      }

      if (BROWSER_SCOPE === "full" && ["reflow-640", "reflow-320"].includes(viewport.name)) {
        await assertTextExpansion(page, `${surface.name}/${viewport.name}`);
      }

      dropCancelledRequests(consoleErrors);
      await forgetInterruptedPhotographs(page, consoleErrors, 0);
      assert(
        consoleErrors.length === 0,
        `${surface.name}/${viewport.name}: console errors: ${consoleErrors.join(" | ")}`,
      );

      const performanceEvidence = await collectPerformance(page);
      evidence.surfaces[surface.name][viewport.name] = {
        ...performanceEvidence,
        initial: initialPerformanceEvidence,
      };

      await prepareScreenshotState(page);
      await page.screenshot({
        path: resolve(OUTPUT_DIR, `${surface.name}-${viewport.name}.png`),
        fullPage: true,
      });

      if (
        BROWSER_SCOPE === "full" &&
        surface.name === "account-signup" &&
        viewport.name === "wide-1440"
      ) {
        await assertAuthenticatedRecentHistoryFlow(page, consoleErrors);
        assert(
          consoleErrors.length === 0,
          `account-history/e2e: console errors: ${consoleErrors.join(" | ")}`,
        );
      }

      await context.close();
      clearTimeout(watchdog);
    }
  }

  await assertAppearance(browser);
  if (BROWSER_SCOPE === "full") {
    await assertShoppingBarcodeScanner(browser);
    await assertQuickPhrase(browser);
    evidence.csp = await assertCspEnforcement(browser);
    evidence.noJavaScript = await assertNoJavaScriptSavedStateFallback(browser);
    evidence.noJavaScriptExplore = await assertNoJavaScriptExplore(browser);
    evidence.serverRenderedExploreAccessibility =
      await assertServerRenderedExploreAccessibility(browser);
    evidence.constrainedNetwork = await assertConstrainedNetworkCoreFlow(browser);
    evidence.pwa = await assertPwaFoundation(browser);
    evidence.compressedAssets = await measureBuildAssets();
    assertBuildPerformanceBudgets(evidence.compressedAssets);

    const dynamicAssetNames = new Set(
      evidence.compressedAssets.dynamicFiles.map((file) => file.name),
    );
    const dynamicAssetsFromPaths = (paths) =>
      new Set(
        (paths ?? [])
          .map((path) => path.split("/").at(-1))
          .filter((name) => dynamicAssetNames.has(name)),
      );
    const requestedDynamicAssets = (surfaceName) =>
      new Set(
        Object.values(evidence.surfaces[surfaceName] ?? {}).flatMap((measurement) => [
          ...dynamicAssetsFromPaths(measurement.jsPaths ?? []),
        ]),
      );
    const initiallyRequestedDynamicAssets = (surfaceName) =>
      new Set(
        Object.values(evidence.surfaces[surfaceName] ?? {}).flatMap((measurement) => [
          ...dynamicAssetsFromPaths(measurement.initial?.jsPaths ?? []),
        ]),
      );

    // The copy of a place is asked for only after its page has settled, and nothing else is.
    assert(
      initiallyRequestedDynamicAssets("city-money-profile").size === 0 &&
        [...requestedDynamicAssets("city-money-profile")].every((name) =>
          name.startsWith("pocket-copies-"),
        ),
      "city-money-profile unexpectedly loaded route-only dynamic JavaScript",
    );
    for (const surfaceName of ["shell", "same-amount"]) {
      assert(
        requestedDynamicAssets(surfaceName).size === 0,
        `${surfaceName} unexpectedly loaded route-only dynamic JavaScript: ${JSON.stringify([
          ...requestedDynamicAssets(surfaceName),
        ])}`,
      );
    }

    for (const surfaceName of ["current-converter", "explore", "saved-state", "rate-series"]) {
      assert(
        requestedDynamicAssets(surfaceName).size > 0,
        `${surfaceName} did not load its demand-driven enhancement JavaScript`,
      );
    }

    assert(
      requestedDynamicAssets("current-converter").size >
        initiallyRequestedDynamicAssets("current-converter").size,
      "current converter did not defer result-only enhancements until after HTMX interaction",
    );
  }

  await writeFile(
    resolve(OUTPUT_DIR, `performance-evidence-${BROWSER_ENGINE}.json`),
    `${JSON.stringify(evidence, null, 2)}\n`,
    "utf8",
  );
} finally {
  await browser.close();
}
