# Domain Model

This document describes the meaning of the main concepts. Field-level details live in Django models and migrations.

## Country

A geographic/political country identity used for travel context.

Important distinction: a country is not a currency.

Typical identity fields include ISO codes and display name.

## City

A canonical city identity scoped to one country.

The city slug is the stable product identifier used by current city-level Money Context, Budget, Destination Comparison, Explore/City Money Profile and both browser-local and account-owned My Places flows. Display names may evolve without changing saved references. A city slug is unique only within its country.

## Currency

A monetary unit identified by a currency code plus metadata such as name, symbol and decimal behaviour.

Historical/archived currencies remain valid domain entities.

An active currency may have no country here: the converter knows its rate and nothing else about it (ADR-052). `Currency.objects.with_guide()` gives the money of the countries we have prices for, and every page about places uses it. The names, decimals and places of the others come from `apps/countries/data/currency_list.json` through `seed_reference_data`.

## CountryCurrency

Represents a country ↔ currency relationship over a period of time.

This supports:

- shared currencies;
- historical currency transitions;
- country-first selection for a requested date.

Temporal boundaries are part of the relationship, not inferred from current data.

Primary-currency periods for the same country are inclusive, non-overlapping intervals. Adjacent eras are valid; ambiguous or overlapping eras fail closed rather than relying on query ordering. Supported model writes serialize on the country row before validating this invariant, while database uniqueness constraints remain a second line of defense for active relationships.

## FX quote / conversion result

A normalized quote/result should carry enough information to explain its financial meaning:

- base/quote currency;
- rate;
- requested date/mode;
- effective observation date when applicable;
- provider/provenance;
- stale/reference/exact semantics where relevant.

Money and rate arithmetic uses `Decimal`.

A currency has two separate beginnings: the first day of the money itself (`active_from`) and the first day of its daily rates (`coverage_from`). Seven euro countries in the catalogue have their old money until 31 December 2001. Month-end rates may stand behind daily ones under the limits of [ADR-041](09_ADR_LOG.md).

## Historical series

A time series represents normalized FX observations for a pair and interval.

Chart presentation should not invent observations or imply trading-quality market data.

## Trusted conversion snapshot

A signed trusted conversion snapshot carries the already-established conversion inputs/results needed by optional follow-up calculations without trusting editable browser fields as financial truth.

The current payment-estimate flow uses this boundary so a user cannot replace the reference amount/rate by posting arbitrary hidden fields.

A trusted snapshot is not a new FX observation and does not extend the freshness or historical meaning of the underlying quote.

## MoneyContext

A MoneyContext composes one trusted `ConversionResult` with optional current destination meaning.

Its stable destination identity consists of a country code plus an optional canonical city slug. City scope never changes conversion truth; it only narrows optional local-value enrichment. If returned destination enrichment identifies a different city than the requested MoneyContext scope, the enrichment degrades rather than being exposed as trusted context.

Historical conversion remains financially valid but current city/destination enrichment stays not-applicable unless a separate historical context dataset exists.

## BudgetInterpretation

A budget interpretation is a deterministic comparison between one trusted current MoneyContext amount and an explicit daily reference basket.

Its assumptions are intentionally narrow:

- trip duration in days;
- traveller count;
- one or more unique category assumptions expressed as units per person per day;
- an explicit amount basis: reference conversion or an attached Real Payment Estimate.

The engine uses only sourced `TypicalPriceContext` rows already present in the MoneyContext. A country-level budget does not silently treat a city observation as nationally representative. A city-level budget may combine the requested city with clearly labelled national fallback rows when the destination-context layer supplied them.

The result carries known low/high reference totals, per-person daily budget, source/scope metadata for each matched line and any missing categories. If a requested category is missing, the interpretation is **insufficient data** and no band or level is given.

Current neutral bands are **below reference**, **within reference range** and **above reference range**. They compare only against the explicit reference basket. `BudgetInterpretation.level` turns the same comparison into one of the four levels described under Enough; neither is a label for a place or financial advice.

Historical FX is not eligible for current budget interpretation because current typical-price context is not historical purchasing-power data. The time machine is a separate read-only estimate from yearly price indexes (ADR-024): it stores nothing, and its figures are never used for budgets, saved results or conversions.

## DestinationComparison

A DestinationComparison is a deterministic side-by-side interpretation of the **same source amount and source currency** across two different current destination scopes.

The first domain slice deliberately reuses:

- one trusted MoneyContext per destination;
- the same explicit BudgetAssumptions on both sides;
- each destination's full ConversionResult, including effective-date/provider/stale semantics;
- each destination's own quote currency and minor-unit semantics;
- each side's MoneyContext availability state, sourced city/national price scopes and payment guidance.

The comparison does **not** compute a winner, universal cost-of-living index, purchasing-power parity claim or direct cross-currency price ratio.

If one side lacks one or more requested budget categories, the result is partial and keeps the known lines visible while preserving the missing-category state. City/national scope and provenance remain properties of each budget line rather than being flattened into a single comparable number.

The current comparison basis is the reference conversion only. Payment-estimate comparison remains future work until the same explicit fee assumptions can be carried transparently and consistently across both destinations.

## SameAmountDestinationSnapshot

Same Amount Across Destinations is a descriptive multi-destination view over canonical current conversion and MoneyContext outputs, not a new financial model.

For each of two to four explicit destination scopes it preserves:

- the trusted ConversionResult;
- provider/effective-date/stale semantics;
- destination currency and canonical country/city identity;
- MoneyContext availability and city/national scope;
- provenance-bearing local context.

The aggregate preserves submitted order and may contain both successful and failed destination entries. It has no winner, cost-of-living score, PPP result, affordability band or automatic reordering primitive.

## Enough

`LastRate` holds the newest reference rate read for a pair and a source policy, one row each, in the same form as the cache (ADR-047). It is a spare for current conversions, never a history: a new reading replaces the row.

`apps/exchange/enough.py` answers whether a sum covers some days for some people in one city (ADR-030). It prices one person's day from the six counts of `UsualDay`, using only prices observed in that city, and compares the whole stay, so rounding a daily share never moves a limit:

- **not enough**: the money is below the low end of those days;
- **tight**: from the low end up to and including the high end;
- **moderate**: above the high end, up to and including 1.5 times it;
- **comfortable**: above that. The factor 1.5 is a judgement, not a measurement.

It also gives the whole days the money covers at the high and at the low end. A counted item without a reviewed price gives neither a level nor days; then `apps/exchange/yardsticks.py` compares the stay with two marks (ADR-044): three Big Macs, and the work-trip allowance of `apps/culture/daily_allowance.py`, each with the priced rides, taxis and tickets of the day. A sum on a mark belongs to the higher level. The allowance is in euros and becomes local money at the rate already used, or at one more rate when neither side is the euro. A sum the reader sets aside for a hotel, flights and shopping is taken off first. Days run from 1 to 365 and people from 1 to 20. Nothing is stored: the whole question lives in the address. Under a conversion the starting stay is three days for one person, or one day when the sum does not cover three cheap ones.

## UsualDay

`apps/exchange/usual_day.py` holds seven counts (coffees, meals out, Big Macs, rides, bags of groceries, short taxi rides, museum tickets; 0–9 each; a new day starts with two coffees, one Big Mac and two rides) and prices them from current `TypicalPrice` rows in two or more cities. A line counts only when every compared city has a reviewed price for it, so totals always cover the same things. Totals stay ranges. Without an exchange rate the local total remains and no comparison is made. One day is called cheaper only when its high end stays at least a tenth below the other's low end, always 'in the prices we have'; anything closer counts as an overlap. The day is input, not a fact: it lives in the address and in the browser, which remembers only a day the person changed there and never one that arrived in a link, and becomes a `BudgetPreset` only when a signed-in person saves it.

## LookNext

`apps/exchange/look_next.py` suggests at most two cities after a current conversion, in this order:

1. **Lower price.** The first of Big Mac, bag of groceries for which a city within 2500 km has both ends of its reviewed range at least a fifth below the chosen city's. Only the two currencies of the conversion are compared, because their rate is already known. No other rate is requested.
2. **Near.** The nearest remaining city within 2500 km in a straight line, from the city centres in `apps/countries/city_positions.py`.
3. **Same money.** The nearest remaining city with the destination's currency, only while a place is free.

The nearest city wins every tie, so the same data always gives the same answer. A city without prices is never offered; one without a position is never called near. A new city with prices needs a line in `city_positions.py`; a test fails without it. When a country was chosen, its first priced city stands in and is named.

## HeadRule

`apps/exchange/head_rule.py` finds the easiest way to do a conversion in the head: at most three steps from a fixed list (move the point, halve, double, add or take away a simple share). The least effort within 5% of the dated rate wins, and the rule carries its own error, rounded up. If nothing is close enough there is no rule. It is worked out again on every page view; a stored copy says which rate it came from and to check it once the rate has moved more than 3%. A rule is never used for a calculated amount.

## FamilySum

`apps/culture/family_sum.py` joins a time machine trip with two optional lines of the family's own words. It is not a stored entity: a shared one is a signed token inside its link (ADR-031). `FamilySumReport` keeps the digest of a reported link, the reported words and the moderator's decision.

## PaymentEstimate

A payment estimate is a deterministic scenario calculation layered on top of a trusted current conversion.

Current explicit inputs are:

- non-negative FX markup percentage within the product bound;
- non-negative source-currency fixed fee;
- non-negative destination-currency fixed fee.

The calculation uses Decimal arithmetic and destination-currency minor-unit rounding. Every sum on a page is written by `money_text` and `money_range_text` (`apps/common/number_text.py`): coins appear only when there are some (“500”, “108.40”). Sums are rounded the way people round by hand: a half goes up (174.5 yen is 175). One rule everywhere keeps two pages from showing two answers for one sum. Non-negative assumptions must never produce a better destination result than the trusted reference conversion.

It is not a bank/card/ATM quote, does not infer provider fees and is not currently defined for historical payment costs.


## BudgetPreset

A BudgetPreset is an authenticated user's reusable **Budget Interpretation assumption bundle**.

It stores only:

- owner;
- bounded display name;
- duration in days;
- traveler count;
- normalized category rows with units per person per day;
- created/updated timestamps.

It does **not** store destination, city, currency, FX observations, converted amounts, payment-fee assumptions, TypicalPrice rows, interpretation bands or AI output. Those remain current-context/result concerns.

Preset writes reuse the BudgetAssumptions domain contract for duration/traveler/category validation, serialize writes per owner, cap each account at 12 presets and replace normalized category rows atomically when the same preset name is updated.

Applying a preset is owner-scoped. The preset values populate only the BudgetInterpretation form assumptions. Missing current price coverage remains explicit: a preset category without a current anchor is preserved through a hidden form value and produces an insufficient-data result rather than disappearing.

## PaymentFeeProfile

A PaymentFeeProfile is an authenticated user's reusable set of **explicit Payment Estimate assumptions** for one exact source/destination currency pair.

It stores only:

- owner;
- bounded display name;
- source currency;
- destination currency;
- FX markup percentage;
- source-currency fixed fee;
- destination-currency fixed fee;
- created/updated timestamps.

The pair must contain two different currencies. Markup is bounded by the same Payment Estimate product limit; fixed fees are non-negative and representation-bounded. Profiles do **not** store an FX quote, payment-provider identity, card/bank/ATM metadata, executable rate, merchant fee claim or conversion result.

Profile application is owner-scoped and exact-pair scoped. A profile may populate the explicit Payment Estimate assumptions only after the current signed conversion snapshot establishes the matching pair. It cannot modify the signed reference conversion.

Profile writes serialize per owner and the first slice limits each account to 12 profiles. Saving an existing exact name for the same currency pair is an explicit update rather than an unbounded duplicate. The same human-readable name may exist for another pair without silently repurposing the first profile.


## CulturalProfile / destination context

Curated current destination guidance such as:

- cash/card usage;
- ATM guidance;
- tipping/customs.

It is current context unless an explicit historical dataset says otherwise.

## TypicalPrice

A scoped price observation used to give rough everyday-value intuition.

Important meaning includes:

- city/national scope;
- canonical `City` relationship for published city-scoped observations;
- legacy city display text retained only for migration/unpublished compatibility;
- normalized category/unit semantics (`coffee→serving`, `casual_meal→meal`, `burger→item`, `transit→ride`, `groceries→basket`, `museum→ticket`, `taxi→trip`, `lodging→night`, `other→item`);
- positive ordered range/value;
- the country's current primary currency for published current-context data;
- observation date within the shared freshness policy;
- source name and credential-free HTTPS provenance;
- explicit verification;
- duplicate identity scoped by canonical destination, category, unit, normalized label and observation date;
- confidence/trust class.

Museum, taxi and lodging rows carry a public `detail` line: which ticket, which ride and tariff, which month or season. Without it a published row is refused. A taxi price is worked out by `apps/culture/taxi_fare.py` from the published tariff for 5 km and 10 minutes on a weekday by day; it is never a quote for a ride.

A conversion result shows the first three prices. Guides and the budget form read up to eight (`MAX_PRICE_KINDS`), so a new category never makes the result longer.

When the same item was observed twice, the newer observation is the current one and the older one stays only as history, for example for the check before a trip.

A typical price is an example, not a universal price for a country. Published city observations must satisfy the reusable city-price quality contract; stale or otherwise invalid records are not promoted into current destination context.

Everyday prices come with the release, in two files read by `apps/culture/everyday_prices.py`. `everyday_prices.json` is built by `scripts/build_everyday_prices.py` from open data of eleven statistical offices and the Big Mac prices of The Economist; each row keeps its licence, its month and, for a basket, the four averages it was worked out from. London and Mexico City have no published average for some kinds, only the single prices that collectors wrote down. There the row runs from the first quarter of those prices to the third, says how many there were, and is not built from fewer than 60 in London. `everyday_reviewed.json` holds what a person keeps by hand: the cities, the official fares and a reason for every missing price. A row without a city is the average of the whole country. The loader makes stored rows match the files and never touches rows of other sources.

Average pay for an hour of work comes with the release too: `apps/culture/hourly_pay.py` reads `hourly_pay.json`, which holds the yearly wage and the weekly hours of each country and year. It is reference data, not a table in the database, and never a user's own pay.

City coverage health is a derived maintenance view, not a persisted domain entity. For each active canonical city it reports the current primary currency, currently usable fresh city categories, stale city categories, fresh national fallback categories and provenance gaps. `total_supported_categories` means categories currently usable by runtime city context (fresh city evidence plus fresh national fallback). The diagnostic `coverage_score` uses only the four core maintenance categories and must never be exposed as affordability, value, cost-of-living or destination quality.

When a city is explicitly requested, city-scoped observations take priority and only clearly national observations may fill missing categories. Data from another city must never be substituted silently. National fallback remains visibly labelled as a national estimate.

## Story/cultural facts

Published story facts/moments are reviewed factual content with provenance and temporal scope where needed.

A deterministic composer can create user-facing stories from those facts.

A currency has up to three stories: a surprising fact, the origin of its name (`name_origin`) and its beginning. They live in `apps/culture/data/currency_stories.json`, each with the sentence of the source that supports it, and `seed_story_data` publishes them as `StoryMoment` rows. Published rows never change: a correction gets a new version number, and the seed retires the version before it.

Source rule: a central bank or mint that speaks about its own money is enough alone. For anything else two independent sources are preferred, and the second one is stored and shown beside the first. Some surprising facts rest on one official source. A claim without an open source is not published.

## MediaAsset

Managed media represents a reviewed media candidate/asset with:

- role;
- source/creator/licence/provenance;
- optional country/currency/time association;
- stored file/derivatives;
- publication state.

Large editorial imagery comes from reviewed managed raster assets. Missing media is a valid state; country/editorial surfaces do not require a decorative static-image fallback.

## FavouritePair

A saved semantic source/destination pair owned either by local browser state or a signed-in account, depending on the persistence mode.

Account-owned records should be scoped to the authenticated owner.

## RecentConversion

A bounded record of a successful conversion used for repeat convenience.

Browser-local recents and account recents are intentionally distinct privacy surfaces.

Account recent history is only recorded after explicit opt-in and does not silently import existing local browser history.

## SavedCurrency / browser-local saved currencies

Favourite currencies are convenience shortcuts, not financial observations.

**Browser-local saved currencies** keep only a three-letter currency code, display name and save time in the versioned local-preferences record. They remain device-local after sign-in until the user explicitly imports them.

**Account-owned SavedCurrency** stores only the authenticated owner, canonical Currency reference and created/updated timestamps. The account record never stores an amount, country, exchange rate or historical observation. Re-entry merely preselects the currency on one side of the canonical converter. Duplicate owner/currency rows are prevented in the database.

Explicit browser-local → account import is additive and idempotent. It clears only the local records confirmed by the server; if local cleanup fails after the account write, the browser copy remains safely retryable.

## SavedPlace / browser-local My Places

My Places has two intentionally separate persistence modes.

**Browser-local My Places** stores validated, versioned and retention-bounded convenience records containing country/city labels, canonical country/city identity, current currency shortcut metadata and save time. This state remains device-local and is never uploaded merely because the user signs in.

**Account-owned SavedPlace** stores only:

- authenticated owner;
- canonical country;
- optional canonical city;
- created/updated timestamps.

The account model intentionally does **not** persist a current currency snapshot. Canonical re-entry resolves the country's current primary currency again at read time, so a later currency transition cannot turn an old shortcut into stale financial truth. Country-level and city-level duplicates are prevented per owner. City/country coherence is validated before supported writes.

Local→account migration is explicit and idempotent. The browser posts only canonical country/city identities; the server validates all requested scopes before any write, unions them with existing owner records, and the browser removes confirmed local copies only after account commit succeeds. If local cleanup fails after the server commit, the account records remain valid and the browser copies are retained for safe manual cleanup.

## SavedComparison

A SavedComparison is an owner-scoped reusable **input contract**, not a persisted comparison result.

It stores:

- source amount and source currency;
- canonical left/right country scopes plus optional cities;
- trip duration and traveler count;
- normalized reference-basket category assumptions;
- a deterministic per-owner fingerprint for idempotency.

It does **not** store an FX quote, local-price result, ranking, PPP output or rendered comparison answer. A short-lived signed token is produced only after a successful canonical comparison and carries those same canonical inputs. Saving verifies the token and current canonical identities before persistence.

**Reopen** serializes the saved inputs back into the GET form and performs no provider call. **Re-check** is a separate explicit POST through the canonical Destination Comparison path, so current FX/context truth is recalculated only when the user asks.

## ShoppingEstimate

A ShoppingEstimate is a deterministic **foreign-purchase cost** layered on one trusted current conversion.

The canonical direction is:

```text
purchase currency → home currency
```

The conversion input is exactly the explicit purchase-currency total:

```text
item price + shipping + known fees
```

An optional user-entered FX markup is applied transparently to the trusted reference home-currency cost. It is an assumption, not a bank/issuer fact. Non-negative assumptions may never improve the reference cost.

Duties, taxes and issuer/merchant fees remain unknown unless they are authoritative or explicitly entered as a known fee. The shopping domain does not infer or estimate them silently.

Historical FX and same-currency purchases are outside this foreign-shopping estimate contract. Saved Shopping scenarios reuse `SavedScenario` ownership and immutable FX observations rather than creating a parallel persistence model. Their exact item price, shipping, known fees and FX-markup assumption live in a normalized one-to-one `SavedScenarioShoppingAssumptions` payload; derived home-currency values are recomputed from that payload plus the immutable initial observation.

## ScenarioNotificationPreference

A ScenarioNotificationPreference is explicit notification intent/configuration attached to one account-owned SavedScenario.

It stores:

- scenario identity (ownership is inherited from the scenario);
- notification type: pre-trip, context/offline freshness, or scenario rate alert;
- enabled/disabled state;
- validated IANA timezone;
- explicit cadence;
- supported delivery channel (`in_app` in the current slice);
- optional explicit rate-change threshold for rate alerts;
- last-delivered timestamp;
- created/updated timestamps.

There is at most one row per scenario + notification type. Writes serialize through the owned SavedScenario, and foreign users cannot create, inspect, disable or delete another user's preference. Pre-trip opt-in requires an explicit saved travel start date. An enabled rate alert requires a bounded explicit threshold; the product does not infer a trading target.

## ScenarioNotificationDelivery

A ScenarioNotificationDelivery is an owner-visible in-app message created from an enabled preference. It stores only the preference, a deterministic dedupe key, bounded title/body copy, creation time and optional user-controlled read time.

The due generator is safe to rerun. Cadence is evaluated in the preference's IANA timezone, `last_delivered_at` prevents over-delivery across local-day/week boundaries, and the database unique constraint on `preference + dedupe_key` makes scheduler retries idempotent. In-app creation is the delivery side effect; there is no external email/SMS queue in this slice.

Pre-trip reminders use the explicit saved start date. Freshness reminders are allowed only close to departure when the newest stored FX reference is already stale or old enough to justify an explicit re-check and offline-pack replacement. Rate alerts use a transient canonical current quote and compare it with the immutable initial saved observation. The probe is never appended to scenario history, and stale/provider-failed probes fail closed without a notification.

## SavedScenario

A SavedScenario is a signed-in user's reusable planning state for a **trip**, **budget** or **shopping** workflow.

It is deliberately separate from `FavouritePair` and `RecentConversion`:

- a favourite is a lightweight pair shortcut;
- a recent conversion is bounded history;
- a saved scenario carries explicit planning assumptions that should survive reopening and re-checking.

Current scenario identity includes source/destination currencies, optional source/destination countries, optional canonical destination city, source amount, optional trip dates, explicit duration and traveller count.

Travel timing is explicit planning metadata, not inferred itinerary state. An end date cannot exist without a start date, and when both dates are present the end date cannot precede the start date. This invariant is enforced at form/domain and database boundaries. Date-aware readiness is derived at read time from the configured application-local date and does not mutate the scenario or trigger background work.

Trip and budget scenarios require destination-country context. A destination city must belong to that country. Country/currency associations are validated against the current temporal mapping when the scenario is created.

`cover_photo` holds the key of one reviewed photograph of the destination, or nothing for the default one. A key that no longer belongs to the place falls back to the default. `cover_shows_amount` is false until the owner turns it on. Neither affects money, observations or what a share link contains.

### SavedScenarioBudgetItem

Budget assumptions are normalized child rows rather than an opaque JSON payload. Each scenario can store at most one assumption per category, expressed as positive units per person per day.

This keeps saved assumptions reusable by the deterministic BudgetInterpretation engine while allowing current price/provenance data to be reloaded on re-open instead of freezing old local-price claims into the scenario.

### SavedScenarioObservation

A scenario observation is an immutable trusted current FX observation recorded when the scenario is first saved or explicitly re-checked.

It stores the scenario amount, output amount, rate, effective date, provider attribution, fetch timestamp and stale state. Historical FX is not accepted into this current travel-scenario path.

Observations are append-only, and an explicit re-check does not add a duplicate row when the latest stored observation already represents the same effective date, rate, output, provider attribution and stale state. A bounded per-scenario observation history prevents accidental/unbounded growth while preserving the original baseline.

The account scenario detail can compare the immutable initial observation with the latest distinct re-check using deterministic Decimal arithmetic. The comparison reports the rate/output difference neutrally and does not attach investment or exchange-timing meaning.

## TripCheck

`apps/travel/trip_check.py` compares what was known when a trip was saved with what is known now. Nothing is stored and nothing is fetched. The rate is compared from the first and the newest kept observation; a move of less than 1% is not a change, and a newest rate older than three days asks for a check instead. A price counts as changed only against the newest earlier observation of the same item that was already verified when the trip was saved. A budget keeps the rate it was saved with, so its money for a day does not move with the market.

## PriceCheck

`apps/exchange/price_check.py` puts one price beside the newest reviewed `TypicalPrice` of the same category in the same place: the city's own row, else the national one with its label. A price at either end of a range is inside it. A range whose high end is at least `WIDE_RANGE_RATIO` (3) times its low end answers only for prices outside it. A row with one price, and any museum, is one checked price: the answer is less, the same within a tenth (`CLEAR_GAP`), or more. Nothing is stored.

## Comparable cities

`apps/exchange/ask.py` reads a typed question by fixed rules into `Asked`: a topic from the closed list `About`, a country and city, and where named a thing, sum, currency, days, people and year. `apps/exchange/ask_places.py` holds the names it knows. `with_choice` lets a model fill only what is empty. Nothing about a question is stored. `python manage.py evaluate_ask` checks the versioned set in `apps/exchange/data/ask_questions.json`.

`apps/exchange/further.py` orders cities by one thing. `comparable_prices` keeps the source class that covers the most cities and the rows seen within `COMPARABLE_WITHIN` (365 days) of its newest one; the rest is returned by reason (`no_price`, `other_source`, `older`, `no_rate`). `goes_furthest` orders by the high end of the price. `dearer_than_home` needs both ends at least `CLEAR_GAP` (a tenth) above home. Nothing is stored.

`CulturalProfile.cash_level` (`often`, `some`, `rare` or empty) records only what the reviewed source says about cash. It is empty when the source gives no clear advice, and it is never filled by comparison with a neighbour.

## Camera amount extraction

Camera input has no durable database model in the first slice.

`SanitizedCameraImage` is an ephemeral in-memory value produced only after file-size/type, decoded-pixel and single-frame validation. It is metadata-stripped and normalized before external processing.

`CameraAmountCandidate` contains only:

- positive bounded Decimal amount;
- blank or normalized three-letter currency code;
- semantic kind (`total`, `line_item`, `atm_amount`, `other`);
- bounded confidence class.

A provider response may contain at most six candidates. Empty output is a distinct “no amount found” state; malformed provider data is not accepted as a valid extraction.

A signed camera candidate token binds one normalized candidate to a narrow scenario scope for a short time. User confirmation may correct the amount but cannot silently reinterpret an explicit conflicting currency. The resulting confirmed-camera token contains scope, amount, currency code and a signed unique confirmation id. It is not a spend record and carries no image, merchant, receipt text, account/card field or provider prose. The confirmation id becomes the spend idempotency key only if the user performs the later explicit **Add to my spending** action.

### SavedScenarioSpendEntry

A spend entry is a minimal immutable record of **confirmed destination-currency spend** for a saved budget scenario.

Current identity is deliberately narrow:

- parent saved budget scenario;
- positive amount representable in the scenario destination currency's minor units;
- confirmation source (`manual` or explicitly user-confirmed `camera`);
- opaque submission idempotency key;
- recorded timestamp.

The model does not store merchant identity, receipt/media bytes, arbitrary purchase notes or an inferred category. Corrections are explicit delete-and-add operations rather than in-place mutation. Replaying one confirmed submission key returns the existing entry instead of recording spend twice.

Scenario creation establishes one `initial` FX observation, and a database uniqueness constraint prevents a second `initial` row for the same scenario. The creation-service contract plus that constraint make the original observation the unique immutable reference-budget baseline used by Trip Budget Remaining.

The original `SavedScenarioObservation(kind=initial)` output amount is the reference-budget baseline. Later re-check observations must not change remaining-budget arithmetic. This keeps **rate movement** and **confirmed spending** as separate meanings.

`TripBudgetSummary` is derived state, not persisted financial truth: confirmed spend is summed, remaining never goes below zero, over-reference is reported separately, and a per-day reference is shown only when explicit duration/date semantics support it.

The first account-facing budget save flow persists only normalized scenario assumptions plus the trusted FX observation. Current TypicalPrice rows and rendered budget results are intentionally **not** copied into the scenario: when the product later re-checks a scenario, current local-price context should be recomputed from the canonical provenance-aware data layer rather than presenting an old local-price snapshot as current truth.

Scenario read/delete operations are always owner-scoped. Anonymous browser-local scenario persistence is a separate future privacy surface and must not be inferred from account persistence.


## OfflineDestinationPack

`OfflineDestinationPack` is derived, versioned export state rather than a database table.

The first format contains:

- scenario/destination identity and optional saved travel timing;
- the newest already-stored FX observation as a stored reference;
- Trip Budget Remaining derived from the immutable initial observation plus confirmed spend;
- destination-context availability state;
- reviewed local-price/payment context captured from the canonical data layer at generation time;
- explicit pack generation time and context as-of date.

The pack is intentionally regenerated rather than persisted server-side. It cannot refresh while offline and therefore never calls itself “current” merely because the original observation was fresh when saved. Local destination-context failure is represented as `degraded`, while saved FX/budget state remains exportable.

The first HTML representation contains no executable script, remote stylesheet or managed-media dependency. Provenance links remain ordinary links and naturally require connectivity if the user chooses to open them.

## Account preferences

Privacy-affecting persistence preferences belong to the account and should have explicit defaults.

## Data provenance

For externally sourced or editorial factual data, provenance is part of the product meaning rather than optional metadata.

The exact schema can evolve, but the UI should be able to communicate enough source/time context to avoid misleading precision.

## Domain invariants worth protecting

Examples of durable invariants:

- country and currency identity remain separate;
- temporal country/currency relationships are explicit and primary eras do not overlap;
- financial arithmetic uses Decimal semantics;
- FX rates must remain within a deliberately generous numeric representation envelope before they can enter cached or presentation-facing domain objects, preventing malformed upstream exponents or precision from expanding responses without bound;
- historical requested date and effective observation date are not silently conflated;
- provider observations cannot be dated after the time they were fetched;
- synthetic exact same-currency identity quotes may bridge at most one calendar-day local/UTC rollover because they are not provider observations;
- cached/provider retrieval timestamps beyond bounded clock skew are rejected rather than treated as fresh;
- latest/reference observations stay within the accepted window for their publication frequency;
- "today" is the day of the reader: a script writes the device's IANA zone into the `time-zone` cookie and `apps/common/device_time.py` activates it for the request. Without the cookie, in the public API and in our own counts the day is UTC;
- a date is in the future only when it lies after both the reader's day and the UTC day, because in America the rate of the next UTC day is already out in the evening;
- the rate of a day that has just passed stays in the cache for an hour, and for a year only after the allowed gap is over;
- current context is not silently backdated;
- user-owned data is ownership scoped;
- account recent history requires explicit opt-in;
- sourced factual enrichment keeps provenance;
- optional enrichment cannot invalidate a valid conversion.

These invariants deserve tests. Other implementation details can evolve more freely.


## ExplanationPreferences

Account explanation preferences are presentation metadata, not financial or destination truth.

The current account-owned preference set contains:

- optional AI explanation language: English, Finnish or Ukrainian;
- answer-detail level: concise, balanced or detailed;
- travel emphasis: balanced, budget-conscious or comfort-first.

These values may alter only the locale and server-owned focus instruction of an optional grounded AI explanation. They do not alter ConversionResult, MoneyContext, TypicalPrice evidence, payment assumptions, BudgetAssumptions, DestinationComparison, SavedScenario observations or any fact/number/date/currency allow-list.

Budget-conscious emphasis may prioritize already-supplied price/budget/payment-cost facts when relevant. Comfort-first emphasis may prioritize already-supplied payment/cash/card/ATM facts. Neither mode may infer affordability, service quality, savings, recommendations or missing evidence.

Anonymous users and preference-read failures use safe defaults. Preferences are never inferred from location, conversion history, saved trips or spending.
