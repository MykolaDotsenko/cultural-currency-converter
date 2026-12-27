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
- Every figure shows its source and date. A missing figure is named, never filled in. AI never supplies a rate, a price or a level.
- Plain words, WCAG 2.2 AA, 320 px and 200% text, no-JavaScript fallback, the budgets in `frontend/scripts/performance-budgets.mjs`.
- Tests for the domain rule, the page and the degraded state. Render at 1280, 390 and 320 px and judge the result as a user.
- Real photographs follow ADR-023 and ADR-029.

## Overview

| ID | Feature | Score | Effect on uniqueness | Needs first |
| --- | --- | --- | --- | --- |
| T-01 | Launch on a persistent database | 100 | none, but nothing counts without it | owner access to Render |
| T-06 | More cities | 90 | supports | open prices per city, photographs |
| T-07 | Push and email reminders | 89 | keeps up | T-01, scheduler |
| T-18 | Sign in with Google or Apple | 70 | none | T-01, provider accounts |
| T-19 | Travel Pro | 68 | none | numbers from real use, T-18 |
| T-23 | Partner links | 45 | none | T-19 |

Suggested order: T-01 → turn on [measurement](01_PRODUCT_SPEC.md#product-measurement) → T-07 → T-06 → the rest.

---

## T-01 — Launch on a persistent database

**Outcome:** an account and a saved trip survive a restart and a new release.

**Today:** the release tools exist, but Render logs from October show initial migrations running on two releases in a row, which suggests a new database each time (#302). The cause is not confirmed.

**Build:** follow the runbook. The owner confirms that `DATABASE_URL` is set and points to persistent PostgreSQL, without sharing its value. Then run the persistence drill with a disposable account.

**Before launch:** a native speaker reads the Ukrainian texts. They were translated with care but not by a professional.

**Done when:** a test trip survives a restart and a second release; initial migrations do not repeat; backup and restore are proven; the deployed revision equals `master`.

## T-06 — More cities

**Outcome:** the cities people really go to, not only one for each country.

**Today:** 61 cities for 31 countries. Eleven countries have three cities or more. Kyoto, Osaka, Sapporo, Fukuoka and Hiroshima stand next to Tokyo, each with its own coffee, meal, groceries, fares, museum, taxi and photograph.

**Prices:** only sources that allow commercial reuse ([ADR-034](09_ADR_LOG.md)). The Japanese table prices about eighty cities one by one, so another Japanese city needs only fares, a museum, a taxi tariff and a photograph. Most other countries have only a price for the whole country, so a second city there differs only by what its own operator, museum, taxi office or regional statistics publish.

**Second step, 25 December 2026:** Milan and Venice, Barcelona and Valencia, Nice and Lyon, Kraków and Gdańsk, Lviv and Odesa. Every one has at least one price of its own from an official page:

| City | Ticket | Museum | Taxi | Groceries |
|---|---|---|---|---|
| Milan, Barcelona, Kraków | yes | yes | yes | no |
| Gdańsk | yes | yes | no | no |
| Nice, Lyon | no | yes | yes | no |
| Venice | no | yes | no | no |
| Valencia | no | yes | yes | no |
| Lviv, Odesa | region average | yes | no | region average |

The gaps have their reasons in the data. Four transport offices (Venice, Nice, Lyon, Valencia) refuse automated requests or did not answer, so their fares were not taken from anywhere else.

**Prices added on 27 December 2026** to cities that were already there: a fare in Shanghai, Bangkok, Rome, Istanbul and Sydney, set by a public act or published as open data ([ADR-057](09_ADR_LOG.md)), and a bag of groceries for the United States and Turkey. 33 of 47 cities now have a fare, 17 have groceries. The same day brought tickets for nine museums (Madrid, Valencia, Singapore, Auckland, Toronto, Kyiv, Lviv, Odesa, Turku) and taxi tariffs for Rome, Prague and Turku. A second search the same day added hotel rooms in Barcelona, Valencia, Turku and Mexico City, a newer hotel figure for Madrid, and coffee and a main course seen in London itself. 13 of 47 cities now have a hotel price. The other hotel gaps name what was looked for.

**Third step, 27 December 2026:** Munich and Hamburg, Edinburgh and Manchester, Los Angeles and San Francisco, Izmir, Chiang Mai and Phuket, and five cities that were not on the first list: Seville, Nara, Rovaniemi, Bergen and Cancún. Their own prices:

| City | Coffee, meal | Groceries | Ticket | Museum | Taxi | Hotel |
|---|---|---|---|---|---|---|
| Munich, Hamburg, Los Angeles, San Francisco | no | no | no | yes | yes | no |
| Edinburgh | seen across Scotland | no | no | yes | no | no |
| Manchester | seen across North West England | no | no | no | no | no |
| Izmir | no | no | yes | no | yes | no |
| Chiang Mai, Phuket | no | no | no | yes | no | no |
| Seville | no | no | yes | yes | yes | yes |
| Nara | yes | yes | no | no | yes | no |
| Rovaniemi | no | no | no | yes | no | yes |
| Bergen | no | no | no | yes | no | average of the region |
| Cancún | meal only | yes | no | no | no | yes |

With them 35 of 61 cities have a fare and 17 have a hotel price. Many fares are known but not taken: the operators of Munich, Hamburg, Los Angeles and San Francisco forbid reuse, and those of Bergen, Edinburgh and Manchester do not say that they allow it. Every gap has its reason in the data.

**Next:** Antalya. It was looked at in the third step and left out, because no price of its own could be shown. Its museums are priced in euros while a guide shows prices in lira, the page with the fares gives no terms for reuse, and the council's document site did not answer. A city page never opens empty.

**Build:** at least two more cities in each of the ten countries with the strongest demand (from the owner's page of numbers and Search Console, or the owner's list before that). Each city needs at least one price of its own, a reviewed photograph and a source per price. `report_city_coverage` is the check.

**Done when:** a city page never opens empty; city and national figures stay apart; comparing two cities of one country works.

## T-07 — Push and email reminders

**Outcome:** "You leave for Tokyo in three days. The yen moved 2% since you planned." reaches a closed phone.

**Today:** pre-trip, freshness and rate reminders exist with consent, time zone, cadence and deduplication, but only inside the application. No scheduler runs them in production.

**Build:** new delivery channels beside `in_app`: Web Push through the existing service worker, and email. Separate consent for each, off by default, one-tap unsubscribe. The recovery email is not reused without a separate consent. A failed channel retries without a duplicate.

**Needs:** T-01; a scheduled job that runs `scripts/render-notification-job.sh`, a paid Render resource the owner must approve; an email provider and push keys as secrets.

**Done when:** a real scheduled run delivered one message; retries do not duplicate; a lock-screen text shows no amounts unless the person allowed it.

## T-18 — Sign in with Google or Apple

**Outcome:** saving a trip to an account takes one tap.

**Build:** a maintained library with verified identity tokens. Linking to an existing account needs its password, never a matching email alone. Ask for the least data. Username and password stay, and account deletion covers the link.

**Needs:** the owner's Google and Apple developer accounts (Apple's is paid) and secrets.

**Done when:** account takeover through an unverified email is covered by a test; trips on the device can move to the new account.

## T-19 — Travel Pro

**Outcome:** a paid plan people choose because it saves money or effort.

**Build:** entitlements separate from payment; a payment provider that hosts the checkout; candidates from [Product](01_PRODUCT_SPEC.md#market-strategy-and-monetization-guardrails): more saved trips, camera checks beyond the free number, offline copies, reminders.

**Boundaries:** conversion, sources, dates and warnings stay free. Cancelling keeps the person's data readable.

**Start only when:** the numbers show that people return. Legal texts, tax and the price are the owner's decisions.

## T-23 — Partner links

**Outcome:** income without harming trust.

**Boundaries:** marked as advertising, on separate blocks, never inside payment advice, prices or a verdict. No partner receives trip or amount data. Start after T-19, with the owner's contracts.

---

## Ideas that set the product apart

Most tasks above bring the product up to the market. Six ideas joined the plan on 23 December 2026 because they are hard to find elsewhere. Five have shipped and moved to the canonical documents: my usual day (P-04), a feel for the money (P-05), a trip in another year (P-02), a family sum (P-06) and a price in working time (P-03). One remains, waiting for its own evidence and a separate go-ahead.

| ID | Idea | Score | Closest found elsewhere | Needs first |
| --- | --- | --- | --- | --- |
| P-01 | Traveller price notes | 94 | Fair Price uses traveller reports with an AI estimate | T-01 |

"Found" means the search results of 23 December 2026, not a full market study. Figures in the example sentences are illustrative unless a task says otherwise.

Order: P-01 after T-01.

### P-01 — Traveller price notes

**Outcome:** "Lunch in Kyoto: 1100–1600 yen in 14 notes from travellers this autumn", data that exists only here.

**Build:**

- After a price check (`/price-check/`), one optional question: "Add this price for other travellers?" Off by default, asked each time.
- A note keeps the city, the category, the amount and the month. No photo, shop name, exact time, account or device is shown or exported.
- Notes appear only as a range, after at least ten notes from different people within twelve months, with the count and the period.
- The range is a separate row under the published price. It never overwrites `TypicalPrice` and never enters a verdict until its own quality rule is approved.

**Boundaries:** outliers wait for review; limits per person and address; a person can withdraw a note while it can still be linked to them, and the page says when it no longer can. A business cannot be named or rated. Needs a privacy review and a retention rule before the first note.

**Done when:** a test shows that nine notes display nothing; repeated notes from one person count once; deleting an account handles its notes as promised.

## Not planned

National anthems and background audio, a 3D globe, pictures generated while browsing, full itinerary planning, a social network, financial forecasts. The concept documents advise against them. The stack named there (Next.js, Prisma) is not adopted either: ADR-001 stands, and a rewrite gives users nothing.

Finnish: the owner decided on 24 December 2026 to keep English and Ukrainian only. A new language needs no new code for pages, addresses or checks ([ADR-035](09_ADR_LOG.md)), so this can change later.
