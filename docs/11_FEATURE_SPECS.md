# Feature Specifications

Technical tasks for the features the product still lacks, from the product review of 23 December 2026. The review compared the owner's four concept documents with the code and the running application.

How this file relates to the others:

- [Roadmap](08_IMPLEMENTATION_ROADMAP.md) owns priority and status. This file owns what to build and how to tell it is done.
- [Product](01_PRODUCT_SPEC.md) owns what the product promises. Nothing here is a current capability until it ships.
- When a task ships, move its lasting facts to the canonical document and delete the task here.

IDs starting with T are features the concept documents ask for. IDs starting with P are new ideas from the review.

Scores (0–100) are the review's judgement of how much a feature adds to distinctiveness, appeal and perceived value. They are not measurements.

## Rules for every task

- The conversion never waits for the new feature and still works when the feature fails.
- Every figure shows its source and date. A missing figure is named, never filled in. AI never supplies a rate, a price or a verdict.
- Plain words, WCAG 2.2 AA, 320 px and 200% text, no-JavaScript fallback, the budgets in `frontend/scripts/performance-budgets.mjs`.
- Tests for the domain rule, the page and the degraded state. Render at 1280, 390 and 320 px and judge the result as a user.
- Real photographs follow ADR-023 and ADR-029.

## Overview

| ID | Feature | Score | Effect on uniqueness | Needs first |
| --- | --- | --- | --- | --- |
| T-01 | Launch on a persistent database | 100 | none, but nothing counts without it | owner access to Render |
| T-02 | "Is it enough?" answer | 96 | raises | ADR-030 |
| T-03 | Currency stories for every country | 94 | raises | sources |
| T-04 | Camera: is this price usual here? | 93 | raises | ADR-030 |
| T-05 | Lodging, taxi and museum prices | 92 | supports T-02 and T-04 | sources |
| T-06 | More cities | 90 | supports | sources, photographs |
| T-07 | Push and email reminders | 89 | keeps up | T-01, scheduler |
| T-08 | Public pages for search and links | 88 | keeps up | T-01 |
| T-09 | "Where 100 goes further" collections | 87 | raises | ADR-030 |
| T-10 | Share a comparison | 85 | raises | — |
| T-11 | Ukrainian and other languages | 84 | keeps up | Cyrillic typeface |
| T-12 | Ask your own question | 82 | keeps up | ADR-030 |
| T-13 | Ukraine and the hryvnia | 81 | raises slightly | five photographs, sources |
| T-14 | Before-you-go check | 80 | raises | T-16 for holidays |
| T-15 | What to look at next | 78 | keeps up | — |
| T-16 | Holidays and official figures in use | 76 | supports | T-01, scheduler |
| T-17 | Privacy-conscious measurement | 75 | none | T-01 |
| T-18 | Sign in with Google or Apple | 70 | none | T-01, provider accounts |
| T-19 | Travel Pro | 68 | none | T-17, T-18 |
| T-20 | Personal trip cover | 62 | raises slightly | — |
| T-21 | Dark theme | 60 | none | — |
| T-22 | Presentation page with motion | 58 | raises slightly | T-08 |
| T-23 | Partner links | 45 | none | T-19 |

Suggested order: T-01 → T-02 with T-05 → T-04 → T-03 → T-08, T-10, T-09, T-15, T-17 → T-16, T-14, T-07 → T-06, T-13 → T-11, T-12 → the rest.

---

## T-01 — Launch on a persistent database

**Outcome:** an account and a saved trip survive a restart and a new release.

**Today:** the release tools exist, but Render logs from October show initial migrations running on two releases in a row, which suggests a new database each time (#302). The cause is not confirmed.

**Build:** follow the runbook. The owner confirms that `DATABASE_URL` is set and points to persistent PostgreSQL, without sharing its value. Then run the persistence drill with a disposable account.

**Done when:** a test trip survives a restart and a second release; initial migrations do not repeat; backup and restore are proven; the deployed revision equals `master`.

## T-02 — "Is it enough?" answer

**Outcome:** a traveller enters an amount, days and people and reads one plain answer, such as "Comfortable for 4 days in Tokyo, without your hotel".

**Today:** Budget Interpretation compares the amount with a daily basket the person sets, and says "Less than", "About what" or "More than this basket costs". It gives no level for the trip and no number of days, and it sits behind a form.

**Build:**

- A pure domain function next to `interpret_budget`. Input: daily amount per person and the reference day (low, high) built from published `TypicalPrice` rows.
- Four levels, computed and never written by AI: **Not enough** (below low), **Tight** (low to high), **Moderate** (high to 1.5 × high), **Comfortable** (above that). ADR-030 fixes the limits.
- "Lasts about N to M days" from the same numbers.
- A default reference day visible under the answer, editable in one step.
- The same answer on the result, the saved trip and both sides of a comparison.

**Boundaries:** the answer always names what it covers. Until T-05 ships it says that lodging is not included. If any part of the reference day has no reviewed price, there is no level, and the page names the gap. It is not financial advice.

**Done when:** limits have boundary tests including rounding and currencies without minor units; a missing price gives no level; stale rates keep their label; five people unfamiliar with the product can say what the answer covers.

## T-03 — Currency stories for every country

**Outcome:** "I did not know that" for every supported country, in 20–30 seconds of reading.

**Today:** five published moments for Finland, France and Japan. The time machine already knows which money people used each year in 27 countries. There is no origin of a currency's name anywhere.

**Build:** for each of the 26 currencies: where the name comes from; when the currency began and what it replaced; one surprising fact. Reuse `StoryMoment` with a new category for name origin, its review states and `seed_story_data`. Show one story on the country guide and beside the result's culture link, the rest on the story page.

**Sources:** central banks and national mints first, then museums and academic works. Two independent sources for a surprising claim. No causal claim without `supports_causality`.

**Done when:** all 26 currencies have all three parts, or the page honestly omits a part; every claim opens its source; a check command reports gaps; nobody needs to scroll on a phone to read one story.

## T-04 — Camera: is this price usual here?

**Outcome:** a photo of a menu gives "Lunch here usually costs 900–1500 yen. This one is above that."

**Today:** the camera reads an amount, the person confirms it, and it converts or joins the trip's spending. It opens only from a saved budget and compares the price with nothing.

**Build:**

- After the amount is confirmed, the person picks what it is: coffee, meal, ride, groceries and, after T-05, museum, taxi or a night's stay. A suggestion may be preselected, never applied silently.
- Compare with the published row for the city, or the country with that label. Answer: below, within or above the usual range, with the range, its place, source and date.
- An entry from the city guide and the main menu, not only from a saved trip.

**Boundaries:** no "overpriced", "scam" or "tourist price". No comparison when the range is too wide to help (the rule behind "At least" today) or the row is out of date. The image stays temporary (ADR-020) and the AI limit applies.

**Done when:** a wrong category can be changed without a new photo; every branch, including "we have no price for this", has a test; the AI provider being down still leaves manual entry with the same comparison.

## T-05 — Lodging, taxi and museum prices

**Outcome:** the reference day covers what a real trip costs.

**Today:** 126 examples in four categories: coffee, casual meal, transit, groceries.

**Build:** three categories with their own units: a night in a mid-range double room, a short taxi ride of a stated distance, one adult ticket to a named major museum. The category/unit constraint, `price_quality`, seeds, API and basket limits change together in one migration.

**Sources:** official tariffs for taxis and museums; for lodging a statistics office or tourist board, with season stated. No scraped booking prices.

**Done when:** each category covers at least 20 countries or its gap report says why not; one lodging price is never shown as the price for all seasons.

## T-06 — More cities

**Outcome:** Kyoto and Osaka as well as Tokyo.

**Today:** 31 cities for 30 countries, so nearly every country has one.

**Build:** at least two more cities in each of the ten countries with the strongest demand (from T-17, or the owner's list before that). Each city needs prices in every category, a reviewed photograph and a source per price. `report_city_coverage` is the check.

**Done when:** a city page never opens empty; city and national figures stay apart; comparing two cities of one country works.

## T-07 — Push and email reminders

**Outcome:** "You leave for Tokyo in three days. The yen moved 2% since you planned." reaches a closed phone.

**Today:** pre-trip, freshness and rate reminders exist with consent, time zone, cadence and deduplication, but only inside the application. No scheduler runs them in production.

**Build:** new delivery channels beside `in_app`: Web Push through the existing service worker, and email. Separate consent for each, off by default, one-tap unsubscribe. The recovery email is not reused without a separate consent. A failed channel retries without a duplicate.

**Needs:** T-01; a scheduled job that runs `scripts/render-notification-job.sh`, a paid Render resource the owner must approve; an email provider and push keys as secrets.

**Done when:** a real scheduled run delivered one message; retries do not duplicate; a lock-screen text shows no amounts unless the person allowed it.

## T-08 — Public pages for search and links

**Outcome:** someone searching "100 euro in yen" finds a page that also says what it buys, and a shared guide link has a picture.

**Today:** country and city guides are public, without a canonical address, link picture or sitemap. `/robots.txt`, `/sitemap.xml`, `/convert/eur/jpy/` and `/currency/jpy/` return 404.

**Build:** `/convert/<from>/<to>/` and `/currency/<code>/`; `robots.txt`, `sitemap.xml`, canonical links; title, description and a link picture per page, as PNG because many services do not show SVG.

**Boundaries:** a crawler must not trigger calls to the rate provider: pages use the last stored rate with its date. Only pairs with reviewed prices on at least one side get a page, so there are no thin copies. Saved, shared and account pages stay `noindex`.

**Done when:** a test proves a page view makes no provider call; the sitemap holds only pages that open; link previews work in three messengers.

## T-09 — "Where 100 goes further" collections

**Outcome:** a reason to open the application without a trip.

**Today:** Explore has neutral collections: city guides, currency stories, card and cash, shared currencies, latest checks.

**Build:** "Where 100 buys the most lunches", "Costs more than you may expect", "Bring cash". The first two order places by one named item at a time, for one amount, with dates. The third needs a reviewed cash/card level on `CulturalProfile`, because today it is only prose.

**Boundaries:** ADR-030. Never one overall "cheapest country" list. Compare only rows of the same category, unit and source class observed within twelve months of each other.

**Done when:** each row shows why it is there; a place without a comparable price is left out and counted.

## T-10 — Share a comparison

**Outcome:** "600 € in Warsaw or Copenhagen?" as a picture for a friend.

**Today:** cards exist for a conversion, a saved trip and the time machine.

**Build:** a signed snapshot of a two-place comparison and of Same Amount, in the pattern of `share_snapshot`: amount, places, two or three price pairs, dates and sources. Opening it makes no provider call and starts a fresh comparison in one tap.

**Boundaries:** no account, trip dates, notes or spending. No winner in the headline.

**Done when:** a changed token fails; the card reads at phone size; the preview follows T-08.

## T-11 — Ukrainian and other languages

**Outcome:** the whole product in the reader's language.

**Today:** the interface is English only. The optional AI explanation can answer in English, Finnish or Ukrainian.

**Build:** Django translation for templates, Python and the TypeScript messages; a language choice in the header, kept without an account; localised numbers, dates and plurals; language in the address of public pages with `hreflang`. Ukrainian first, then Finnish. Payment advice, price labels and stories need translated, reviewed text, and an untranslated one is marked as English.

**Watch:** ADR-028 asks for a new look at the serif when a language it does not cover arrives; check Newsreader for Cyrillic before starting. Ukrainian text is often longer, so every page needs the 320 px check again.

**Done when:** no mixed-language sentence on main journeys; plural forms are tested; a check fails on missing translations.

## T-12 — Ask your own question

**Outcome:** "Do I need cash in Kyoto?" typed freely, answered from checked facts.

**Today:** the person picks from questions the server defines.

**Build:** a short text field that maps to an existing intent and place. If a match exists, the current grounded answer is shown. If not, the page says what it can answer. The typed text is data for choosing an intent and never becomes an instruction to the model.

**Boundaries:** ADR-030 changes the current rule only this far. Same limits per person, same required fact IDs, no conversation history. Questions about safety, law, health or investment get a plain refusal and, where one exists, an official link.

**Done when:** an evaluation set of at least 100 questions, including attempts to misuse the field, passes before release; with AI off, keyword matching still finds the common intents.

## T-13 — Ukraine and the hryvnia

**Outcome:** Ukraine is a country in the product like any other.

**Today:** neither the country nor UAH is supported.

**Build:** country and currency records, landmark and four more photographs, Kyiv prices, payment advice from the National Bank of Ukraine and other official sources, the story of the hryvnia, the time machine from the first full year of the hryvnia.

**Check first:** that the rate provider serves UAH (`report_fx_reference_coverage`), how old a rate can be, and the price index for recent years. The guide links dated official travel advice and does not present the country as an ordinary holiday destination during the war.

**Done when:** `check_reference_catalog` covers it; every page that lists countries includes it; a missing rate is stated plainly.

## T-14 — Before-you-go check

**Outcome:** one screen before the trip: what changed and what to do.

**Today:** the parts exist apart: rate since saving, local prices and holidays during the trip after an explicit refresh, payment advice, the offline copy.

**Build:** one page from the saved trip and the reminder: the rate then and now, what the budget covers now (T-02), prices checked since saving, holidays during the stay, two payment tips, "save the offline copy". Changes come first; unchanged parts fold into one line.

**Boundaries:** opening the page writes nothing. The rate check stays an explicit action and never replaces the first saved rate.

**Done when:** each part degrades alone; "nothing changed" is a complete and calm answer.

## T-15 — What to look at next

**Outcome:** after Copenhagen the product suggests Stockholm or a place where the same lunch costs less.

**Build:** at most two suggestions by fixed rules: same region, same currency, or a lower reviewed price for the same item. Each says its reason and opens a comparison with the amount filled in. No profile, no tracking, no AI.

**Done when:** the rule is deterministic and tested; there is no block when no honest reason exists.

## T-16 — Holidays and official figures in use

**Outcome:** "The shops may be closed on Monday: national holiday" where a visitor needs it.

**Today:** import commands, checks, pages and the short fact list exist. A freshly seeded deployment holds no rows.

**Build:** run `sync_public_holidays` and `sync_economic_context` on a schedule for the 30 countries, following the runbook; add the coming holidays to the offline copy.

**Boundaries:** a holiday does not prove a shop is closed; wording stays "may".

**Done when:** each country has next year's holidays or a named gap; a failed import keeps the earlier rows and raises an alert.

## T-17 — Privacy-conscious measurement

**Outcome:** decisions rest on what people do: the first conversion, opening local prices, saving, returning before a trip.

**Build:** a small list of named events counted on our side, without third-party scripts, amounts, places or typed text. The events and goals are in [Product](01_PRODUCT_SPEC.md#product-measurement). State what is counted on a privacy page, keep raw events a short time, respect opt-out.

**Done when:** a test fails if an event carries a field outside its list; one internal page shows activation, save rate and trip return.

## T-18 — Sign in with Google or Apple

**Outcome:** saving a trip to an account takes one tap.

**Build:** a maintained library with verified identity tokens. Linking to an existing account needs its password, never a matching email alone. Ask for the least data. Username and password stay, and account deletion covers the link.

**Needs:** the owner's Google and Apple developer accounts (Apple's is paid) and secrets.

**Done when:** account takeover through an unverified email is covered by a test; trips on the device can move to the new account.

## T-19 — Travel Pro

**Outcome:** a paid plan people choose because it saves money or effort.

**Build:** entitlements separate from payment; a payment provider that hosts the checkout; candidates from [Product](01_PRODUCT_SPEC.md#market-strategy-and-monetization-guardrails): more saved trips, camera checks beyond the free number, offline copies, reminders.

**Boundaries:** conversion, sources, dates and warnings stay free. Cancelling keeps the person's data readable.

**Start only when:** T-17 shows people return. Legal texts, tax and the price are the owner's decisions.

## T-20 — Personal trip cover

**Outcome:** the saved trip has a cover worth keeping.

**Today:** the cover is the landmark photograph of the country.

**Build:** choose among the reviewed photographs of the place and set title, dates and amount in the engraved style (ADR-028). It is composed by the server without an image model. Generated pictures stay optional, labelled, and never show real people.

**Done when:** it prints and shares well; the amount can be hidden.

## T-21 — Dark theme

**Build:** a second set of colour tokens, following the device with a manual switch, no flash on load. Photographs, the engraved plate, charts and the 30 country tones are all checked for contrast.

**Done when:** contrast tests run in both themes and forced colours still win.

## T-22 — Presentation page with motion

**Outcome:** a page that shows a newcomer the idea in one scroll: two countries, a line between them, the sum becoming lunches, then the year changing.

**Build:** a separate public page. The converter stays the home page. CSS scroll-driven motion where supported, a still page elsewhere and with reduced motion. No scroll-jacking, no autoplaying sound.

**Done when:** it stays inside its own style and script budget and adds nothing to the converter.

## T-23 — Partner links

**Outcome:** income without harming trust.

**Boundaries:** marked as advertising, on separate blocks, never inside payment advice, prices or a verdict. No partner receives trip or amount data. Start after T-19, with the owner's contracts.

---

## Ideas that set the product apart

Most tasks above bring the product up to the market. These six are hard to find elsewhere, and the first is hard to copy. The owner asked for them to join the plan on 23 December 2026. Like every task here, each waits for a separate go-ahead before work starts.

| ID | Idea | Score | Closest found elsewhere | Needs first |
| --- | --- | --- | --- | --- |
| P-01 | Traveller price notes | 94 | Fair Price uses traveller reports with an AI estimate | T-01, T-04 |
| P-04 | My usual day, there | 93 | city cost indexes; none found that price a person's own day | — (better after T-05) |
| P-05 | A feel for the money in one minute | 92 | rule generators and cheat sheets; no practice with real local prices found | — |
| P-02 | Your trip in another year | 91 | nothing found | — |
| P-06 | A family sum | 89 | inflation calculators; no keepsake with a photograph of the time found | — |
| P-03 | Price in working time | 86 | published studies, mostly from 2015–2018 | wage source |

"Found" means the search results of 23 December 2026, not a full market study. Figures in the example sentences are illustrative unless a task says otherwise.

Suggested order: P-04 and P-05 with wave 1, because they need no new data; P-02 and P-06 with wave 2, because people share them; P-01 after T-04; P-03 when a wage source is approved.

### P-01 — Traveller price notes

**Outcome:** "Lunch in Kyoto: 1100–1600 yen in 14 notes from travellers this autumn", data that exists only here.

**Build:**

- After a camera or manual price check (T-04), one optional question: "Add this price for other travellers?" Off by default, asked each time.
- A note keeps the city, the category, the amount and the month. No photo, shop name, exact time, account or device is shown or exported.
- Notes appear only as a range, after at least ten notes from different people within twelve months, with the count and the period.
- The range is a separate row under the published price. It never overwrites `TypicalPrice` and never enters a verdict until its own quality rule is approved.

**Boundaries:** outliers wait for review; limits per person and address; a person can withdraw a note while it can still be linked to them, and the page says when it no longer can. A business cannot be named or rated. Needs a privacy review and a retention rule before the first note.

**Done when:** a test shows that nine notes display nothing; repeated notes from one person count once; deleting an account handles its notes as promised.

### P-02 — Your trip in another year

**Outcome:** a saved trip gets a second life: "In 1985 your 600 € would have been about 1500 Finnish markka, and 57 700 yen in Tokyo: as much as 77 000 yen buys there now." These figures come from the shipped time machine.

**Today:** the time machine already carries a sum across a border in a chosen year, for the pairs and years its data covers. It is not connected to a saved trip.

**Build:** an entry from the result, the saved trip and the trip's share card that opens the time machine with the home country, destination and amount filled in, a year suggested from the photographs on file, and arrows to other years. The home country comes from the trip; if only the euro is known, the page asks.

**Boundaries:** ADR-024 as it stands: always "about", no claim about living standards. If the pair has no exchange rate that year, show the nearest year that has one and say so. Nothing is written to the trip.

**Done when:** every supported pair gives an answer or a clear reason; the amount is the trip's own and the original saved rate stays untouched.

### P-03 — Price in working time

**Outcome:** "A coffee takes 9 minutes of work in Helsinki and 21 in Lisbon."

**Build:** reviewed price ÷ hourly pay, for home and destination side by side, and a line for past years once wages of equal quality exist.

**Check first:** one source with the same definition for enough countries, such as the ILO or the OECD, its licence, and whether pay is before or after tax. Income per person (ADR-025) must not be used as pay. This needs its own ADR.

**Boundaries:** the page names the kind of pay (median or average, before or after tax) and its year. Countries without comparable pay are left out. It describes local pay, not the visitor's.

**Done when:** at least 20 countries share one definition; price and pay dates are at most two years apart.

### P-04 — My usual day, there

**Outcome:** "Your ordinary day costs about 24 € in Helsinki. The same day costs about 11 € in Bangkok." A person measures a country by their own life, not by an average tourist.

**Today:** a daily basket exists inside the budget tool and named presets exist for accounts, but a person must first convert, then open a form. The result does not price the same day at home.

**Build:**

- A short question on the result and in the guides: how many coffees, lunches out, rides, and whether you buy groceries. Four counters, a starting day already filled in, no account needed; it stays in the browser like other local items and can move to a `BudgetPreset`.
- The same day priced at home and there from reviewed rows, as low–high, with each line open to its source.
- Reused by "Is it enough?" (T-02) as the person's own reference day, by comparisons and by Same Amount: "your day in four cities".
- A share picture following T-10.

**Boundaries:** only what the person counted is included, and the page says what is not (home, hotel, tax). A missing price removes that line on both sides, so the two days stay comparable. No "cheaper country" claim beyond this day.

**Done when:** the first answer needs no typing; both sides always hold the same lines; it works without JavaScript through an ordinary form.

### P-05 — A feel for the money in one minute

**Outcome:** the traveller stops reaching for the phone. "Yen to euro: drop two zeros, then take away 40%."

**Build:**

- A rule worked out by code from the dated rate, chosen from a small set of steps people can do in the head (move the point, halve, double, a third, a tenth more or less). The simplest rule within 5% wins, and the page shows how far off it is.
- Five quick guesses with reviewed local prices: "This lunch is 1200 yen. About how many euros?" Then one line: how close you were and what to remember.
- The rule and three anchor prices ("a coffee is about 500, a lunch about 1200, a ride about 200") go into the offline copy, the before-you-go check (T-14) and a small card to save as a picture.

**Boundaries:** the rule carries the date of its rate and is recalculated when the rate moves more than 3%. If no easy rule is close enough, the page says so and gives anchors only. Practice results stay on the device; no streaks or pressure to return.

**Done when:** tests over all supported pairs prove that the stated error is true; the exercise works with a keyboard and a screen reader; nothing here can be mistaken for an exact conversion.

### P-06 — A family sum

**Outcome:** "Grandmother's first pay in Turin, 1965: 80 000 lire." The page answers that it buys what about 1030 € buys now (a figure from the shipped time machine), shows a street of that time and becomes a keepsake for the family.

**Today:** the time machine answers the sum. There is no place for the story behind it, and nothing to keep or print.

**Build:**

- A gentle entry in the time machine: "Is there a sum your family remembers?" Whose it was, what it was for, the country, year and amount. All words are optional.
- A keepsake in the engraved style (ADR-028): the sum then and now, the money people used, the period photograph when one is on file, sources in small print. A picture to send and a page made for printing.
- The person's words stay in the browser until they choose to share. A shared link shows a preview of exactly what others will see.

**Boundaries:** ADR-024: the page says what the sum buys at today's prices, never how rich the family was or how the pay compares with today's pay. The photograph is captioned as the place and year it shows, not as the family's street. Shared text is escaped, length-limited, kept out of search and can be reported. No AI writes the memory.

**Done when:** all 27 countries work, including those with a changed currency; the print fits one A4 page; a shared link holds no more than its preview showed.

## Not planned

National anthems and background audio, a 3D globe, pictures generated while browsing, full itinerary planning, a social network, financial forecasts. The concept documents advise against them. The stack named there (Next.js, Prisma) is not adopted either: ADR-001 stands, and a rewrite gives users nothing.
