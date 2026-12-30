# Product

## Product statement

Cultural Currency Converter helps a traveller answer three connected questions:

1. **How much is my money worth there?**
2. **What does that amount roughly mean locally?**
3. **What should I know about money and payment culture in that destination?**

The conversion is the primary task. Context and culture should make the conversion more useful, not turn the product into an encyclopedia.

## Product identity and decision model

Cultural Currency Converter is best understood as a **country-aware travel-money decision assistant**: deterministic financial meaning at the core, practical local context around it, and cultural discovery as an optional layer.

### Category framing

Useful category language is **travel-money intelligence** or **destination money companion**. These phrases describe the product's broader role without changing the core trust boundary: the product helps users understand and use money in another country; it does not execute transfers, guarantee payment outcomes or provide regulated financial advice.

The long-term category ambition is a travel-money intelligence product that can support the user before and during a trip through conversion, local-value context, payment guidance, comparison, saved scenarios and optional AI-assisted explanation.

The working product formula is:

**Rate + Real Cost + Local Buying Power + Local Money Behavior + Cultural Context**

### Money Context Engine

The defensible product layer is not the exchange-rate calculation itself. It is the **Money Context Engine** that turns a trusted amount into practical meaning for a specific place.

Its core question is:

**What does this money mean here?**

The engine should combine, when defensible:

- reference FX and effective-date/source semantics;
- sourced everyday-value anchors;
- city/country scope;
- payment behaviour and relevant warnings;
- explicit fee assumptions for real-payment estimates;
- historical/cultural context;
- confidence, freshness and provenance.

“What this buys” should therefore be treated as a first-class product capability rather than decorative post-conversion content. The interface can stay simple, but the underlying context model should be reusable by converter, comparison, budget, trip, camera and mobile/offline flows.

The current implementation establishes the first shared application contract for this engine: a trusted conversion is composed with optional current destination context and an explicit availability state. Known destination-enrichment/data failures degrade locally and do not invalidate the conversion. Historical conversions and currency-only conversions remain explicit non-applicable cases for current destination context.

The result answers first (ADR-062). One plate holds the converted amount in one line and says whether the money is enough for a short stay (see **Is it enough?** below), also when the person has chosen only their currency and no home country, and shows what the money buys at home and at the destination, one row per kind of purchase (coffee, meal, Big Mac, transit, groceries), each side with its own price, date and source, followed by reviewed advice on paying there. Everything else is a closed line that already tells one fact: this rate over the years, one ordinary day, every checked price, the currency, questions to ask and places to look next. Saving a trip, fees and a daily budget open in the same way under **Work it out for your trip**. A missing price is named, never filled in. One deterministic **At a glance** sentence appears only for historical, same-currency or cached results. Nothing here labels destinations cheap or expensive, recommends exchange timing or uses AI.

The budget slice now extends this contract end to end: explicit duration, traveller count and editable daily category-unit assumptions can be compared with sourced city/national price anchors through a progressive web surface. With every price present the result carries one of the four levels of ADR-030; a missing category produces an insufficient-data result and no level. The current UX deliberately uses a visible reference basket rather than opaque “travel style” presets. A successful Real Payment Estimate can now hand off its signed explicit fee assumptions into Budget Interpretation without changing the trusted reference FX result; the budget surface visibly distinguishes the payment-adjusted planning amount from the reference conversion and preserves that basis through subsequent submits. Successful reference-conversion and payment-adjusted budget interpretations can continue into the account-owned SavedScenario experience. Payment-adjusted scenarios persist the deterministic planning amount plus the explicit markup/fixed-fee assumptions while keeping the immutable raw FX observation separate; later rate re-checks never move that spending baseline. Signed-in users can save up to 12 named payment-fee profiles for exact source/destination currency pairs. A profile stores only explicit markup/fixed-fee assumptions, never an FX quote or inferred bank/card identity. Budget Interpretation now also supports up to 12 named reusable budget presets per account. A budget preset stores only trip duration, traveler count and explicit daily category-unit assumptions; it carries no destination, currency, FX result, local price rows or payment basis. Applying a preset replaces those assumption fields only, then the deterministic interpretation runs against the current signed planning amount and current reviewed price evidence.

Saved-scenario persistence now has a normalized domain foundation for account-owned trip/budget/shopping scenarios. User-entered planning assumptions are stored separately from immutable trusted FX observations, so re-check flows can compare against an original baseline without treating local-price context as durable truth. Quick Convert can hand a signed current conversion and explicit destination directly into a lightweight saved **Trip** without budget assumptions: the original FX observation is immutable, optional travel dates remain ordinary planning anchors, and later rate and local-context checks are explicit. Budget Interpretation remains the richer path for duration, traveller and reference-basket assumptions: a signed-in user can save the trusted conversion, destination scope, explicit daily basket assumptions and optional travel dates; reopen them from Saved & recent; explicitly re-check the latest reference rate without overwriting the original baseline; inspect a neutral since-saved comparison; and delete the scenario. Saved travel dates drive deterministic upcoming/active/ended readiness states and remain ordinary planning metadata unless the user explicitly opts into a scenario notification; they never infer an itinerary or trigger hidden background mutation. Saved trip detail can now explicitly load current reviewed price/payment context on demand. That refresh is provider-free, persists nothing, uses the latest already-stored FX output only as the amount anchor for purchase examples, and leaves the immutable observation timeline and Trip Budget Remaining baseline unchanged. Scenario-scoped in-app notifications are now shipped as an explicit opt-in layer over SavedScenario. The user controls notification type, enabled state, IANA timezone and cadence; rate alerts additionally require an explicit 0.1–25% threshold. A repeat-safe delivery generator creates owner-scoped in-app rows for pre-trip reminders, old/stale stored-reference freshness reminders and scenario rate alerts, records last-delivered time, respects local calendar boundaries and uses database dedupe so scheduler retries cannot duplicate a delivery. Rate probes use the canonical current FX path without appending a SavedScenarioObservation, and stale/provider-failed probes create no alert. A person without an account can save a trip straight from a conversion result: up to ten stay in the browser with their original amount, rate and dates, can be compared with the latest rate on request, and move to an account only when the person asks (ADR-026). Input-only trip drafts from an earlier version appear in the same list, where they can be continued in Destination Mode or removed; new ones are no longer created. Budget and shopping scenarios still need an account, and automatic background local-context refresh remains future work. Shopping-specific account save/detail/reopen now reuses the same SavedScenario ownership and immutable-observation model.

Destination-first planning now has a first production slice. A user can begin with an explicit country or reviewed canonical city plus a source amount/currency; the product resolves the destination's current primary currency and redirects into the same canonical converter. City scope travels through the Money Context Engine when selected, while rate/provider/date semantics remain owned by the converter. Destination mode does not request an FX rate on its own and does not use device location.

Shareable conversion cards provide an explicit public-by-link, read-only export from the already-computed canonical ConversionResult. The link carries only a signed immutable conversion snapshot—not account identity—and opening it never requests a new FX quote. The page and its picture (a JPEG, so messengers show it) keep the kind of rate, its date, the source and a stale state attached to the number, in plain words, so an old share cannot masquerade as permanently current. Share responses are noindex/same-origin-referrer/private-no-store, while copy/native-share behavior is optional progressive enhancement.

Saved scenarios also expose an explicit **Share** action, but the public payload is intentionally much smaller than the private scenario. It uses the newest already-stored FX observation plus a non-sensitive destination/purchase label and omits account/scenario identity, the private scenario title, trip timing, duration/traveller assumptions, confirmed spend, Camera data and notifications. Opening that public link or its picture is database-free and provider-free and never changes the private scenario or refreshes its rate.

Destination comparison now has a first production web slice. A user enters one source amount/currency, chooses two explicit country or canonical-city destinations, and applies one shared duration/traveller/reference-basket assumption set. Each side is quoted through the canonical converter/Money Context path and keeps its own effective date/provider/stale state, local currency, city/national price scope, provenance and payment guidance. The result shows both sums, then what each would buy at that place's own prices, then one shared day and how people pay. Each purchase of that day has its own line with a price, a price of one city marked as such, or the words that we have not checked it; a total appears only when every price is known. A new day holds a Big Mac, the one price we have in every country. Prices of one city never fill a gap in a country, and the page offers that city as the place to compare instead. The result can be shared as a picture: "600 EUR in Warsaw or Copenhagen?" with a photograph, the sum and what it buys in each place. The link holds the sum, the places, the rates and a few prices, never the trip, the basket or the person; the page it opens keeps the numbers of that day and asks the same question again at today's rates in one tap. The product intentionally does not compute a winner, universal cost-of-living score, PPP claim or direct cross-currency price ratio.

The first **Shopping** web slice treats a foreign purchase as explicit purchase-currency inputs rather than a generic budget: item price + optional shipping + explicitly known fees form the exact amount sent through the canonical current FX path from purchase currency to home currency. An optional user-entered FX markup is shown separately from the reference home-currency cost. Purchase-country context is optional and, when supplied, validates the current country/currency relationship and can provide restrained presentation atmosphere only. Duties, taxes and unentered issuer/merchant fees remain explicitly unknown; the product does not guess customs or executable card costs. The GET entry surface is provider-free, and provider failure preserves the submitted assumptions without manufacturing a result. Successful Shopping estimates can now be saved by a signed-in user through a signed result handoff. The saved scenario keeps the exact item/shipping/known-fee/markup assumptions in a normalized one-to-one payload, preserves the original FX observation immutably, supports explicit reference-rate re-checks without rewriting the saved estimate, and can reopen the exact inputs provider-free.


**Same Amount Across Destinations** is now a separate descriptive decision surface. One source amount can be viewed across two to four explicit country/canonical-city destinations. Every destination independently keeps its own current FX provider/effective-date/stale semantics, local currency, city/national context scope and provenance. Partial success is allowed without invalidating successful destinations. Results stay in submitted order and are never re-sorted into a winner, “best value”, PPP or generic cost-of-living ranking. Each place shows its photograph, the sum and what the sum buys there, and the view can be shared as the same kind of picture.

The first Trip Budget Remaining slice extends saved budget scenarios into point-of-use planning. Confirmed spend is explicitly entered in the destination currency and subtracted from the immutable original saved FX output, so later rate re-checks never move the user's spending baseline. The surface can derive a remaining-per-day reference only from explicit saved duration/date information; it stops inferring a daily figure when a trip has started without an end date or has ended. Spend persistence is intentionally minimal—amount, confirmation source and timestamp only—and is not a bank balance, receipt archive or general expense ledger.

The Camera flow is an explicit, opt-in extraction/confirmation boundary for saved budget scenarios. A user-selected JPEG/PNG/WebP image is decoded, dimension/size bounded, orientation-normalized and re-encoded in memory without metadata before the configured multimodal provider sees it. The structured provider contract requests monetary amount candidates only and excludes merchant names, personal identifiers, account/card data, addresses and surrounding receipt text. Extracted values are never financial truth by themselves: explicit currency mismatches are blocked, the user can correct the amount, and a short-lived signed confirmation token represents only the confirmed amount/currency/scope.

After confirmation, the user may explicitly choose **Add to my spending**. That POST consumes the scenario-scoped signed token as the sole amount/currency source, uses the token’s signed unique confirmation id as the idempotency key and writes through the existing minimal `SavedScenarioSpendEntry` contract with source `camera`. Replaying the same confirmation cannot double-count spend, while a separate confirmation of the same amount remains a distinct user action. The raw image, provider prose, merchant identity and receipt text remain unpersisted.

Saved budget scenarios can export an **Offline Destination Pack** as a self-contained HTML snapshot and can now explicitly save the same read-only meaning into the installed PWA on the current device. Neither path performs a live FX call while rendering stored financial meaning: both label the newest stored observation with provider/effective-date/fetch semantics, keep Trip Budget Remaining anchored to the immutable initial observation and capture reviewed destination price/payment context with source/freshness metadata. The portable file remains script-free and user-managed. The PWA copy is stored only after an explicit action, gets a deterministic revision + generation timestamp, becomes visibly out of date when scenario/observation/spend state changes and never labels offline FX as live/current.

The web application now also has a first privacy-safe **PWA shell**. A root-scoped install manifest, managed 192/512 icons and same-origin service worker make the product installable and provide a generic offline fallback. The service worker deliberately never caches navigation HTML: account, SavedScenario, notification, admin and form responses remain network-only. Cache Storage is limited to the generic offline shell plus public immutable application/PWA static assets. This shell never makes a previously seen page available offline by itself. A saved trip is readable offline only after the user explicitly saves it to the device, as described above, or exports the portable Offline Destination Pack.

The first **Returning-user Trip Home** slice now brings saved-trip continuity back to the clean converter home for authenticated users. It selects one relevant active/started/upcoming account-owned trip, shows stored trip-budget meaning and stored since-saved FX change when available, surfaces reviewed local-context freshness, and offers direct next actions. It performs no live FX request, never displaces a conversion deep link or explicitly loaded pair, and remains absent for anonymous/new users and ended/unscheduled scenarios.

**Saved & recent** now acts as a bounded continuity hub rather than a passive archive. Account-owned scenarios/favourites/recent history, durable My Places and SavedComparison records sit beside browser-local favourites/recent/My Places. Canonical place identity is preserved without storing a currency snapshot: current primary currency is resolved again at read time. Browser-local places never migrate merely because the user signed in; an explicit idempotent import moves only the selected local place identities after a successful account commit. Saved comparisons persist only canonical source amount/currency, the two destination scopes and explicit reference-basket assumptions. Reopen restores those inputs without a provider call; Re-check submits the same inputs back through the canonical Destination Comparison path.

The shipped **Explore** surface is a provider-free GET over already-reviewed current money context. It reuses the canonical current primary currency, canonical city identity and DestinationContext freshness/provenance rules instead of introducing a second destination-data model. Country scopes may be supported by reviewed national price anchors and/or payment guidance; city scopes require explicit canonical city price evidence and do not appear merely because national fallback exists. Explore renders five deterministic, provenance-bearing collection types plus a region → country → city directory based on canonical `Country.region/subregion` and `City.country` relationships. Evidence is progressively disclosed rather than hidden or duplicated, “recent” is based on evidence date rather than engagement/popularity, and unknown geography remains visible in an explicit fallback group. Explore GET performs no live FX or AI call, does not rank destinations, infer purchasing power or manufacture missing price/payment claims. Country/city actions preserve canonical scope into City Money Profile, Converter and a one-sided Destination Comparison handoff. Reviewed country/city rows can be saved into browser-local My Places anonymously or into owner-scoped account My Places when signed in. Optional collection/navigation failures degrade locally without taking down reviewed destination discovery.

Explore also has an explicit contextual-AI POST. The user selects one currently reviewed destination and one server-approved intent; the server revalidates that destination against current Explore state, rebuilds trusted DestinationContext and sends only a bounded structured fact packet through the existing validated AI delivery stack. Raw prompts and arbitrary destination facts are not accepted, and provider failure degrades to the same deterministic structured result shape.

The first **City Money Profile** slice turns that reviewed city scope into a coherent provider-free destination page without creating new financial truth. It resolves the city's current primary currency, shows reviewed everyday-price anchors with explicit city/national scope, freshness, source class, confidence and provenance, and includes reviewed country-level payment guidance when available. A city profile needs a price of its own, or its own photograph beside national prices; the page then says that no price comes from the city yet. Convert, Budget and Compare handoffs preserve the canonical city scope. Reviewed country/city identity can now be saved through browser-local or account-owned My Places and reopened from Saved & recent. Account-owned records persist only country plus optional canonical city; current currency is resolved again when the place is used.

The completed **city fallback trust audit** makes those scope rules executable rather than editorial. National fallback remains labelled national evidence; wrong-currency and stale rows cannot become current city-price claims; city profiles and Explore city cards require surviving direct city evidence; and cross-country city references are rejected at validation and defensively filtered from current context composition. These protections remain fail-closed for optional context and never invalidate an otherwise valid FX conversion.

Installed PWA delivery now reuses the same saved-observation, trip-budget, destination-context and versioned offline-snapshot meaning rather than creating parallel calculations or silently caching live pages. Ordinary navigation remains network-first; an authenticated trip enters private Cache Storage only after **Save trip for offline**, and revision/generation metadata makes replacement state explicit. Native mobile should reuse this same contract rather than duplicate it.

The product should not treat generic cash/card tips or basic FX conversion as its moat; those utilities are increasingly commoditized. Differentiation comes from trustworthy, scoped money meaning plus cultural/historical context and useful return flows.

- **Rate** — a trustworthy reference FX observation with source/effective-date semantics.
- **Real Cost** — a clearly labelled estimate of card/ATM/exchange outcomes only when inputs or assumptions are defensible.
- **Local Buying Power** — sourced examples that translate an amount into everyday meaning.
- **Local Money Behavior** — practical cash/card/ATM/tipping/DCC context.
- **Cultural Context** — concise historical and cultural meaning that enriches, rather than blocks, the financial task.

### Mission

**To make currency conversion more useful, human, and culturally meaningful.**

### Vision

Turn currency conversion from a mechanical calculation into **understanding of money in place**.

### Product philosophy

- **Utility first. Cultural soul always.**
- **Practical first. Human always. Cultural in small doses.**
- **Two countries. Two worlds. One conversion experience.**

The product should preserve the original **“Bridging cultures through currency conversion”** idea without allowing cultural decoration to overpower trust, speed or practical usefulness.

## Messaging and tagline hierarchy

The product should keep one recognizable brand voice while adapting the message to the surface. Messaging should emphasize useful travel-money context rather than making unsupported claims about executable rates, exact fees or guaranteed savings.

### Name and slogan

The name is **Cultural Currency Converter**, in full, on every surface and in every language. Do not shorten it to "Cultural Currency": that phrase is a common marketing term, so nobody can find us by it.

**Your money, there and then.** In Ukrainian: **Ваші гроші там і тоді.**

"There" is another country today; "then" is another year. It is an everyday idiom, it names both halves of the product, and we found nobody else using it. It is the headline of the first screen, the line in the footer and the words on the picture of a shared link. In colour, "there" takes the green of the brand and "then" its metal accent. ADR-038 has the reasoning.

The line that explains it: **See what a sum buys in another country today, and what it meant in another year.**

### The earlier lines

"Convert money. Understand local value. Discover culture." and "Convert money. Understand local value. Travel smarter." described only the first half and sounded like many other converters. They stay usable as a description inside a longer text, never as a second slogan beside the first.

Further lines for a single feature or campaign:

- **More than exchange rates: understand what your money means there.**
- **Convert money. Understand what it means there.**

### Product-positioning line

**A smarter currency converter for travelers.** — **93/100**

Use for concise product descriptions, directory/App-Store-style copy and portfolio summaries. Follow it with concrete capability copy rather than leaving “smarter” undefined.

Additional market-facing line:

**See what your money means there.** — **94/100**

Use when the surrounding surface already makes conversion explicit and the job is to communicate the product's distinctive local-meaning proposition in the fewest words.

Alternative category/hero line:

**Understand what your money means abroad.** — **95/100**

Use when the audience benefit should be explicit and travel-oriented without implying exact purchasing-power or payment certainty.

Emotional brand line:

**Bridging cultures through currency conversion.** — **86/100**

Use for brand story, portfolio narrative and cultural/editorial surfaces rather than as the primary utility headline.

### Utility / practical campaign lines

Approved high-value alternatives:

- **See what your money is really worth there.** — **95/100**
- **Know the rate. Know the place. Know your budget.** — **91/100**
- **Understand what your budget means abroad.** — **90/100**
- **Currency conversion with real-world context.** — **90/100**
- **Convert with context.** — **90/100**
- **See more than the rate.** — **92/100**
- **Let your money make sense wherever you go.** — **89/100**
- **Convert instantly. Plan confidently.** — **88/100**
- **A better way to understand money abroad.** — **88/100**
- **Make smarter spending decisions abroad.** — **86/100**
- **Understand the cost before you go.** — **87/100**
- **Convert fast. Understand more.** — **85/100**
- **Travel with clarity, not guesswork.** — **85/100**

These are campaign/section lines, not separate product promises. Use the one that matches the surrounding feature rather than rotating slogans arbitrarily.

### Emotional / cultural campaign lines

Approved when a surface intentionally emphasizes the cultural layer:

- **See the rate. Feel the country. Spend smarter.** — **88/100**
- **Convert money. Discover culture. Go with confidence.** — **87/100**
- **Travel beyond the exchange rate.** — **86/100**
- **Understand the rate. Discover the place.** — **84/100**
- **From currency to culture.** — **82/100**
- **Explore the world through money and meaning.** — **80/100**
- **See the rate. Feel the country.** — **82/100**

These should not replace practical rate/source/date information on conversion surfaces.

### Short product / App-style lines

Useful compact options:

- **Local value, instantly.** — **82/100**
- **Your money, in local context.** — **88/100**
- **Your travel money assistant.** — **87/100**
- **See the value behind the currency.** — **84/100**
- **Beyond the exchange rate.** — **86/100**
- **Where exchange meets understanding.** — **79/100**
- **Beyond exchange.** — **74/100**
- **Money meets culture.** — **76/100**
- **Travel smarter.** — **72/100**

Prefer the more specific options when the product name/logo is not already visible.

### Messaging cautions

Avoid or qualify copy that can overstate financial precision.

- **“Real rates. Real value. Real travel context.”** should not be a primary promise because “real rates” can sound like an executable or guaranteed bank/card rate. Prefer **“Reference rates. Local value. Travel context.”** when trust semantics matter.
- Avoid implying exact card, ATM, merchant or DCC outcomes unless they come from explicit user inputs or authoritative data.
- Avoid generic “smart” or “AI-powered” language without immediately showing the practical capability it refers to.
- Keep culture as a meaningful differentiator, but do not let cultural copy obscure the primary travel-money task.

### The first screen and the shared link

The first screen holds, in this order: the slogan, the line that explains it, the field for a question in one's own words, and the converter with its answer already on it (ADR-049). The converter opens with two doors, **Today** and **Historical rate**: the first is the rate of today, the second the rate of any past day, month or year, chosen in three lists (ADR-055). Beside the doors a person chooses between **Countries** and **Currencies**: with currencies alone the two plates hold only money, 152 kinds of it, and a table of round sums stands under the rate (ADR-052). In both ways, on a phone of 390 × 844 the sum, the answer and the rate with its day all fit without scrolling, and so they do on a laptop of 1280 × 800. One postcard from the time machine stands beside the words on a wide screen and below the converter on a phone. It shows a real street of the years it asks about and changes every day. A typed sum stays with its page: after Back or a reload the same sum and its answer return, from the browser's own history entry and not from the server. The converter must stay the first thing a person can finish, so nothing else joins this screen without something leaving it.

A shared link shows one place at two times: Japan today and Tokyo in 1971. `scripts/build_brand_images.py` draws it in both languages.

## Core experience

The intended loop is:

```text
Convert → Understand → Explore → Save → Return
```

### Retention model: trip-cycle habit

The product should not optimize for artificial daily usage across the whole year. Travel-money needs are naturally episodic. The healthier retention model is a **trip-cycle habit**:

```text
Discover destination
→ Create trip/scenario
→ Set budget
→ Save
→ Re-check before travel
→ Refresh/download destination context
→ Use during the trip
→ Track simple remaining budget
→ Finish trip
→ Reuse preferences for the next trip
```

The strongest retention mechanisms are continuity of state and point-of-use utility, not generic engagement mechanics.

Before travel, the product should make it easy to return to a saved scenario and understand what changed. During travel, the product should become more useful through fast conversion, camera-assisted price understanding, offline context and a lightweight remaining-budget view. After travel, it should preserve only the preferences and reusable assumptions that make the next trip faster to set up.

The first explicit account preference is **home currency**. It is unset by default and can only be selected or cleared by the signed-in user. It may prefill the source/home currency on fresh planning surfaces, but explicit query parameters, saved/reopened state and submitted form values always take precedence. The product never derives this preference from IP/location, conversion history, saved destinations or trip spending, and changing it never mutates stored calculations.

Avoid manufacturing retention through streaks, badges, random rate notifications, generic content feeds or forced login.

The signature interaction keeps source and destination identities visible together. Country context can change atmosphere and enrichment while the financial calculation remains stable and independently trustworthy.

## Primary users

The product is mainly for:

- travellers converting money before or during a trip;
- expats and international students building local intuition;
- cross-border shoppers comparing rough value;
- curious users exploring currencies and money culture.

## Current product capabilities

The web product currently supports:

- current and historical FX conversion with explicit requested/effective dates and provider semantics;
- bilateral country/currency selection with smart current, shared and historical relationship filtering;
- the rate over one, five or ten years or a chosen period: the chart first, then the first, lowest, highest, chosen and last day, and Then & Now, including separately selected reviewed Then/Now imagery plus date-scoped historical-timeline evidence when published media exists;
- explicit-assumption Real Payment Estimate for current non-identity conversions, using signed trusted conversion snapshots plus user-entered FX markup and source/destination fixed fees;
- canonical Money Context composition with sourced everyday-value examples and reviewed cash/card/ATM/tipping guidance;
- Destination Mode for reviewed country/canonical-city scopes, preserving city identity into the canonical converter;
- deterministic Budget Interpretation and side-by-side Destination Comparison with explicit shared assumptions, per-side FX/context provenance and no ranking or PPP claims;
- Same Amount Across Destinations for two to four explicit destinations with independent rate/provider/date/scope/provenance semantics;
- a picture and a link for a comparison of two to four places, frozen at the rates and prices of its day;
- provider-free regional Explore discovery with five provenance-bearing collections, canonical region → country → city navigation and direct Converter/City Profile handoffs;
- provider-free City Money Profile pages with direct-city evidence requirements and explicit city/national fallback;
- canonical one-sided Destination Comparison handoffs from Explore, My Places, saved scenarios, favourites and recent conversions, without inferring Destination B;
- browser-local My Places with versioned, validated, deduplicated and retention-bounded storage plus owner-scoped durable My Places with explicit local→account import and current-currency re-resolution;
- SavedComparison persistence for canonical inputs/explicit basket assumptions only, with provider-free Reopen and explicit canonical Re-check;
- a page of short sourced stories for each currency (why it has its name, how it began, something worth retelling), also met under a result, in country guides and in Explore; Historical Series chronology and reviewed currency-era / previous-currency exploration while keeping historical FX separate from historical purchasing power; dated events can carry independently selected date-scoped photographs;
- a **Time machine** that says what a sum meant in one of 28 countries in a past year, from 1960 where the record allows: today’s equivalent, how many days of the country’s income per person it was, a real Big Mac price where one exists, what the money became across a border, the currency people paid with, a riddle of the day, a start from the year a person was born, period street photographs, and a link that asks a friend the same question. Estimates follow ADR-024 and ADR-025 and make no claim about wages, living standards or cheaper countries;
- **Rates through time** (`/rates/`): what a sum from one country was in another in any year since 1960, what the same foreign money cost in one country in two years, or both at once, for 31 countries. Two pictures, one line over the years and a slider; prices are counted in where the question needs them, and the page says when (ADR-048);
- **Historical currency converter** (`/historical-rates/`, and the door **Historical rate** in the converter): the rate of a day, the average of a month or a year, both ways, in the money of that time; a line and a table by days, months or years, ten years, all years or a person's own dates; highest, lowest, average and change; every currency of that day; a CSV file and an address for every answer (ADR-055);
- **Money and the world in pictures** (`/pictures/`): real old banknotes, days that changed money, unusual money and famous places. Each picture has one short fact with its source, its author and its licence. The first page shows a picture of the day and a few of every kind; a person can open one kind in order of time, or everything from one country (ADR-056);
- **A past day in the money of that day**: a conversion for 1986 from Germany is counted in marks at once, with one sentence that says so and a link for a person who meant euros;
- **Museum, taxi and hotel prices**: an adult ticket to one named major museum (23 countries), a taxi ride of 5 km on a weekday, worked out from the published tariff (19), and a hotel night as a statistics office reports it, with its month or season (9). They stand in the city and country guides, and a budget offers them as empty fields. Each missing price has a written reason, and no booking site is read;
- **Ukrainian**: every page, message, price label, payment tip and story, share pictures and questions typed in one's own words, with Ukrainian dates, numbers and place names in the right case. The header switches the language and opens the same page. Each language has its own address, `/uk/…`, so a shared link keeps its language, and the browser remembers the choice without an account. Names of sources, authors and shops stay as they write themselves. A text without a translation is marked as English and never passed off as Ukrainian;
- **Is it enough?** (`/enough/`): one plain answer for a sum, a number of days and people, and a city: not enough, tight, moderate or comfortable, and how many such days the money covers. It compares the money with one visible day of a visitor (a coffee, two meals out, two rides and a bag of groceries to start with), which the reader can change in place. Where a part of that day has no reviewed price, two checked marks answer instead (ADR-044): a simple day on three Big Macs, and a day at the level Finland allows its own people for food and small costs on a work trip. The answer is then not enough, enough for simple days with the share of the upper mark, or enough. The page shows both marks line by line, names what is left out and says that neither is an average. Code decides; no AI takes part. The answer always says that a hotel, flights and shopping are not counted, or that the reader set a sum aside for them; where a hotel price is reviewed the page shows it beside that field. A day without any food whose other parts have no price gets no answer, and the page names the gap. The short answer stands under a current conversion, in "Before you go", in a budget and on both sides of a comparison. **Save this trip** under the answer keeps the sum, the place, the days, the people and the rate of that day, in the browser or in the account, with an optional first day; the last day follows from the length of the stay. Money set aside for a hotel is not part of the saved sum. It is a rough guide and not financial advice;
- **Is this a usual price?** (`/price-check/`, **Check** in the menu): one price, typed or read from a photo, beside the prices we checked for the same thing in that city. The answer is below, in or above the usual range, with the range, its source and date; a bill for several is compared by one. A range three times wide or wider gives no answer for a price inside it. Where only one price was checked (most tickets, taxis and hotels), the answer is less, about the same or more than that price, never a "usual range". A national price is labelled; a missing or outdated one is said. The things to choose follow the city: those with a checked price come first, and the others wait behind one line. For a thing without a price the page shows what we know in that city and what the same thing costs in up to four main cities of other countries, named as a yardstick. It never says that a price is fair, wrong or too high, and never why it differs. A photo only fills in the amount: the person confirms it by saying what it is for, and the page works the same without photos. The confirmed amount of a trip photo gets the same answer before it is added to the spending.
- **Where money goes further** (`/where/further/`): one sum in every place with a reviewed price, counted in one thing that is the same everywhere: Big Macs, bags of groceries or 5 km taxi rides. Meals and coffees are not ranked, because each statistical office counts another kind; a question about them is answered in Big Macs, with the reason. A price for a whole country is one line under the name of the country. The place where it buys the most stands on the plate, and the person's own city is marked in the list. Cities stand in the order of their highest price, so the smaller number is the one to count on. The first sum is about sixteen Big Macs at home, so yen and lira start from their own round sums.
- **What costs more than at home** (`/where/more/`): cities where one thing costs at least a tenth more at both ends of its price range, the widest gap first. When another thing is clearly cheaper there, the row says so: "But a bag of groceries costs less than at home."
- **What it costs in working time** (`/where/working-time/`): how many minutes of average local pay one Big Mac, bag of groceries or taxi ride takes, the fewest first, with the person's own country beside each row. For Big Macs a row also gives the first year with a price and pay of the same kind, back to 2002. The page says that the pay is an average before tax and describes people who work there, not the reader.
- **Where to bring cash** (`/where/cash/`): countries in three groups, often needed, carry a little, a card is enough, each with the reviewed sentence behind it. A country whose source does not say is named as unclear.
  All three follow ADR-030: one named thing, never a cheapest country. Only prices of the same kind of source seen within twelve months of each other stand together; every city left out is named with the reason. Rides, museums and hotels are not ordered, because a ticket, a museum and an average night are not the same thing in two cities;
- **Ask in your own words** (`/ask/`, and a field in Explore, in every guide and on the first page): "Do I need cash in Kyoto?" gets the answer we have already checked, with its source and date. Cash, tips, cash machines, prices, holidays, average pay, the local currency and the choice of currency on a payment terminal are answered on the page itself; a question about two places, working time, enough, a day, a usual price, a rate, a past year or a currency's story opens the page that answers it. A question about the rate itself opens it at once: “dollar rate” the page of the pair, “dollar rate in March 2014” or “on 15.03.2014” the historical converter, and a whole year the rates through time. Two kinds of money without a sum (“eur pln”), or one alone (“yen”), ask for the rate; “what is a yen” opens its story. A sum of long ago is counted in the money of that year: a million lira of 1995 are the old ones. Sums may be said: “thirty pounds”, “2.5k usd”. A sum without money (“how much is 100 in Spain”) is in the money of home. A question without a place asks which one, and a word we do not know is named, with or without a sum. Safety, law, health and investment get a plain refusal and an official link where one exists. A country, city, thing or bank that we do not have is named as missing, with the nearest checked answer beside it, and never replaced in silence. A price of the past (“a coffee in Paris in 1970”) opens that year with the thing in the question: a Big Mac has real prices of many years; for anything else we have only today’s checked price, so the page says what that much money was then and does not call it the price of that year. The questions offered next are only those with an answer. It is not a chat: one question, one answer, nothing remembered;
- **My usual day, there** (`/my-day/`): the coffees, meals, Big Macs, rides, groceries, short taxi rides and museum tickets a person counts for themselves, priced at home and in up to four other cities from reviewed low–high rows. Both sides always hold the same lines; a line without a reviewed price on either side is left out on both and named. The page says what it does not count (hotel, rent, shopping) and calls no country cheaper beyond that day. The counts stay in the browser; an account may keep them as a preset;
- **Where to look next**: under a current result, at most two other cities, each with its photograph and one stated reason: a Big Mac or a bag of groceries costs clearly less there, it is close, or the same money works there. One tap opens a comparison with the sum and both places filled in. The rules are fixed; nothing about the person is read or stored, no AI takes part, and without an honest reason there is no block;
- **A page for each pair of currencies** (`/convert/eur/jpy/`): what somebody finds who searches for "100 euro in yen". A round sum that suits the money, the rate with its date, what the sum buys in a city with checked prices, common sums both ways, the rule for the head and the story of the currency. Only current money with checked prices has such a page. It uses the last rate the converter kept or, without one, the average of the latest full year, says which, and never asks the rate provider;
- **A feel for the money** (`/money-feel/`): the easiest rule for turning local prices into home money in the head, worked out by code from the dated rate, with its real error stated, three anchor prices and up to five quick guesses on reviewed local prices. No score is stored and nothing asks the person to come back. The rule also goes into the offline copy of a trip;
- **Riddle of the day** (`/riddle/`, ADR-046): one country, one year and one sum a day, the same for everybody, in five guesses. It opens from the first screen, Explore and the time machine. The result can be sent as five small squares and a link that do not name the country, the year or the answer;
- **Your trip in another year** (`/time-machine/trip/`): the amount of a conversion or a saved trip taken to a past year for both countries, under ADR-024. It reads a trip and never writes to it. A year without a rate moves to the nearest one that has it and says so; a pair without yearly rates gets the reason;
- **A trip cover** (`/saved/scenarios/<id>/cover/`): the owner of a saved trip picks one of the reviewed photographs of the place and keeps the cover as a picture or one printed A4 page with the title, dates and, only if they ask for it, the amount. The server draws it from a real photograph; no image model takes part;
- **Places without a connection** (`/pocket/<country>/<city>/`): the last twelve places a person looked at open offline as one short dated page with a converter, prices, the rule for the head and how to pay (ADR-045). They can be removed on the offline page;
- **Before you go** (`/saved/scenarios/<id>/check/`): one page for the owner of a saved trip or budget. What changed since they saved it comes first: the sum at the newest kept rate and every local price that moved, each beside its old figure. What stayed the same is one line. Then the money for a day, the holidays of the stay, two payment tips with their source and the offline copy. Beside the money for a day stands the answer of **Is it enough?** for the city of the trip. A price first checked after the trip was saved is named as such and never called unchanged;
- **A travel warning** for a country at war, at present Ukraine. It stands before the prices on every page about the country and links dated official advice. The rate, prices, story and time machine work as for any other country, but no page suggests it as a place to go (ADR-033);
- **Public holidays** of 30 countries, and of the region of a city, for this year and the next: the coming ones in each guide, those of the stay in a saved trip, before you go and in the offline copy. The days of one holiday are one period, and when they fill a good part of the stay the page says so first ("8 of the 9 days fall on a holiday"). It never says that a particular place is closed. For Ukraine the page says that holidays are working days while martial law lasts;
- **Official figures** in each guide: how prices changed over a year, and how the prices of everyday things compare with the United States. The United States shows neither at present;
- **How it works** (`/how-it-works/`): one hundred euros followed from Finland to Japan: the sum, the Big Macs it buys in each city, how to pay, and the same trip in 1971. Every figure is read from the same reviewed data as the rest of the product, and a part without data is left out;
- **One thing in every city** (`/prices/`): what a Big Mac, a coffee, a meal, groceries, a ride, a taxi, a museum and a hotel night cost wherever we have a checked price, in the person's own money and in the local one. Only like things are ranked (ADR-064);
- **One country, every year** (`/time-machine/JP/`): a round sum since 1960 in today's prices, the rate of one US dollar, the days the money itself changed and the year prices rose fastest. Each year opens in the time machine;
- **The money of one life** (`/time-machine/life/`): a country and a year of birth are enough. One sum of today is followed through the ages 0, 7, 18, 30, 45, 60 and 75: what the same things cost then, the price of a Big Mac where it is known, and the day the money itself changed, with a picture. One sentence says what cash left in a drawer since then would buy now. A second person, a parent or a friend abroad, can stand beside the first, and both are compared at the same age. The years are only in the address of the page and are not stored;
- **The year of birth as an engraving** (`/time-machine/life/sheet/`): one A4 sheet to print and frame. Every line of the wreath is one year and lies as far from the middle as prices stood that year, so another country or another year draws another wreath. A year in which the money itself changed is a line of gold. The sheet says in words that it is a keepsake and not money; the year stays only in the address;
- **Notes and coins** (`/wallet/`): every note and coin of 25 currencies as their central bank or mint lists them, each in the money the person thinks in, with one everyday thing it pays for there. A sum to pay is answered with the fewest notes and coins. The drawings are ours; no copy of money in use is shown (ADR-059). The page prints on one sheet;
- **The bill on the table** (`/bill/`): the sum on a restaurant bill, the tip, the share of each person, and all of it in the person's own money. The usual tip is marked only where the reviewed page of the country names a number, and chosen from the start only where that page calls it usual. Shares are rounded up, so together they always cover the bill. One tap shows the total across the whole screen for the waiter;
- **The money atlas** (`/atlas/`): a map of the world with a slider from 1960 to 2023. It shows where the money of one country went further than it does now, and where less far. Each country is compared only with itself (ADR-060). The same answer stands in two lists of words; a country without a record is named as such;
- **Five days that changed money** (`/five-days/`): Berlin 1923, Wall Street 1929, Budapest 1946, London 1971 and the first morning of the euro. Each drawing keeps its true scale, and each figure has a source. The drawings follow the scroll of the reader, without a script, and stand still for a person who asked for less motion;
- **A family sum** (`/time-machine/family/`): a remembered sum, what it buys today, and a page to send or print on one A4 sheet. The family's words follow ADR-031;
- restrained source → destination presentation with provenance-aware managed destination media and graceful no-media rendering; managed media exposes public-safe creator/rights/retrieval/original-source provenance, human-readable authenticity/temporal-match labels, curated Explore country teasers and managed social-preview metadata without exposing internal fallback/selection mechanics;
- optional structured AI explanation with deterministic fallback and server-approved grounded quick prompts; Explore AI uses a separate explicit POST over one reviewed destination and intent while Explore GET remains provider-free;
- trips kept in one browser without an account, with their original rate, an on-request rate check and an explicit move to an account;
- anonymous browser-local favourites and recent conversions, account-owned favourites and separately opt-in account recent history;
- account-owned saved budget scenarios with optional travel dates, immutable FX observations, explicit reference-rate re-check, neutral since-saved comparison, Trip Budget Remaining and confirmed-spend tracking; saved FX history distinguishes provider fetched-at time from user-recorded time;
- returning-user Trip Home continuity based on stored scenario state without silent live-rate refresh;
- optional Camera amount extraction with ephemeral metadata-stripped processing, mandatory confirmation and a separate idempotent step that adds it to the trip's spending;
- self-contained Offline Destination Pack export with stored-FX freshness semantics and reviewed destination context;
- demand-loaded converter/picker, consolidated Saved-state and rate-chart enhancements with HTMX re-discovery and browser route-isolation quality checks.

Current Real Payment Estimate supports owner-scoped reusable fee profiles for exact currency pairs and still does not estimate historical card/ATM/merchant costs. Applying a profile changes only explicit assumptions; the signed trusted conversion remains authoritative. Durable My Places and SavedComparison are shipped with explicit ownership/migration/re-check semantics. Budget and Destination Comparison contextual AI are also shipped as optional interpretation layers over server-signed capability-scoped fact packets built only after deterministic calculation; those endpoints cannot recalculate FX/prices, fill missing coverage, rank destinations or become financial truth.

Current code and tests are the authoritative detail for these capabilities.

## Product principles

### Utility first

A user should be able to convert money quickly without consuming enrichment.

### Context is progressive

Useful destination context should be close to the conversion result. Deeper history/culture can be opened when desired.

### Trust is visible

Rates, historical observations, typical prices and factual cultural claims should carry enough provenance and timing context to avoid false precision.

### Current and historical meaning are separate

Historical FX does not automatically make today’s prices or payment customs historical. Current context should be clearly labelled when shown next to a historical conversion.

### Optional systems are optional

Media, external enrichment and AI should degrade gracefully. Core conversion should not depend on them.

### Country and currency are distinct

A currency can belong to multiple countries and country/currency relationships change over time. Product language and data modelling should preserve that distinction.

### Feature decision guardrail

Before adding a meaningful product capability, ask:

1. Does it help the user understand their money?
2. Does it help them understand the place?
3. Does it help them make a better travel-money decision?
4. Does it add cultural value without adding noise?
5. Can it stay off the critical conversion path?

If the answers are mostly no, the feature should not enter the core product.

### Product North Star

**Does this help the user better understand or use their money in another country?**

This is the shortest decision test for new product work. A feature that cannot answer it clearly should remain outside the core experience.

### Tone of voice

The product voice is **clear utility + warm intelligence + cultural restraint**.

Prefer copy that is calm, concise, human and specific. Avoid tourism clichés, financial jargon for its own sake and vague “AI-powered intelligence” language.

In Ukrainian the product says “ви”, uses everyday words and never a word-for-word copy of an English sentence.

## Product measurement

The product counts useful actions, not people ([ADR-040](09_ADR_LOG.md)). Each day has one number for each of thirteen actions: a visit, the first conversion of a visit, a guide opened, a comparison, an answer about another year, a trip saved to an account or kept on the device, a saved plan opened again before, during or outside the trip, an AI explanation, a picture prepared to share and a shared link opened. Counting is off until the owner turns it on, `/privacy/` lists it in plain words, and one press there stops it for a browser. The owner reads the numbers on `/measurement/`:

- **Start:** first conversions for every 100 visits;
- **Saving:** saved trips for every 100 first conversions;
- **Come back:** returns to a plan for every 100 saved to an account.

There are no targets yet: the first four weeks after launch set the starting point. Return after 1, 7 or 30 days is not measured, because that needs recognising a person.

Any new measure stays small, privacy-conscious and tied to real user value rather than vanity events.

Useful candidate measures include:

- successful first conversion;
- local-context engagement;
- compare usage;
- saved-scenario creation;
- saved-scenario reopen / pre-trip return;
- optional AI quick-prompt usage;
- share-card usage;
- D1 / D7 / D30 return where lawful and proportionate.

### Retention measurement priority

Do not treat generic DAU as the primary success metric for this product. Prefer metrics that reflect the natural travel lifecycle:

1. **Saved Trip / Scenario → Reopen rate** — whether planning state creates a reason to return.
2. **Active Trip → Uses per travel day** — whether the product is genuinely useful at the point of use.
3. **Completed Trip → Return for next trip** — whether the product earns long-term trust and reuse.

Supporting measures can include pre-trip re-check completion, offline-pack refresh/use, camera-to-confirmed-conversion completion, add-to-trip usage, and the percentage of returning users who can start a new trip without re-entering unchanged preferences.

Measurement must not silently turn sensitive travel/financial context into broad behavioural tracking. Collect only what is needed to evaluate product usefulness, document retention, and respect user/account privacy boundaries.

## Market strategy and monetization guardrails

The main product risks are not only technical. The product should explicitly watch:

- **distribution** — a good converter does not automatically acquire users;
- **retention** — currency conversion is naturally episodic unless saved trips, re-checks, comparison and discovery create a reason to return;
- **monetization** — basic conversion alone is a weak recurring-subscription proposition;
- **defensibility** — FX, payment tips and simple local-price cards can be copied, so data quality, scope/provenance, context composition and user workflows matter more than feature count.

Initial monetization should remain a hypothesis, not a requirement for the core product.

A plausible future freemium boundary is:

- **Free:** conversion, core local context, basic culture/history and limited saved state;
- **Travel Pro candidate:** offline destination packs, camera-assisted price understanding, deeper trip/budget workflows, multiple saved trips/comparisons and user-configured payment-fee profiles.

Affiliate or partner revenue may be explored only when it does not bias factual guidance or weaken trust. Commercial relationships must never determine which rate, payment warning or local-money recommendation is presented as factual truth.

## Market position

Reviewed on 23 December 2026, and again on 24 December, from search results only. Competitor pages could not be opened from the working environment, so their claims are second-hand and unverified. Repeat this review with the products in hand before using it in public claims.

| Idea | Already offered by others | What we add |
| --- | --- | --- |
| What a sum buys abroad | [EZ Currency Calculator](https://ezcurrencycalculator.com/world) for 28 countries, [Pack Lightly](https://pack-lightly.com/tool/currency-converter/) with days a budget lasts, [Timm's Travel](https://timmstravel.com/tools/currency-converter) | home and destination in pairs, each price with source and date |
| How to pay and tip | [Cash by Country](https://cashbycountry.com/), [Convertz](https://convertz.app/countries) for 49 countries | the advice sits beside the person's own sum and trip |
| Is this price fair | [TruePrice](https://apps.apple.com/us/app/id6762357469), local and tourist prices in 60 countries, offline, with an AI price check in the paid plan; [Monary](https://apps.apple.com/us/app/monary/id6758604297) by city; [Fair Price](https://fairprice.tech/), from an AI estimate and traveller reports | shipped: a dated published range or one checked price, no AI estimate |
| Money in the past | [navid.me](https://navid.me/free-tools/inflation-calculator) for 187 countries, [RealWorth](https://www.realworth.io/) with salaries | 28 countries, but across a border, with period photographs and a game |
| Rules for converting in the head | [calcurate](https://calcurate.app/blog/mental-math-currency-conversion/), [worldmentalcalculation.com](https://worldmentalcalculation.com/fast-currency-conversion-in-your-head-without-a-calculator/) with a rule generator | planned (P-05): practice with real local prices |
| An everyday habit in other cities | [RoutineSum](https://routinesum.com/) for coffee in nine cities, [Numbeo](https://www.numbeo.com/cost-of-living/comparison.jsp) for averages | planned (P-04): the person's own day, home and there |
| Daily trip cost | [TravelBudget](https://travelbudget.co/) for 68 cities | planned (T-02): an answer for the person's own sum |

**What we lead with:** the past. A price check is no longer rare, and TruePrice covers about twice as many countries. A trip across a border and into another year, a family's own sum and a person's own usual day were not found elsewhere. They open the story; the converter and the prices prove it is useful.

**Reading:** no single idea is unique. We found nobody joining present value, value at home, value in the past, payment advice and a saved trip around one sum. That join is the position.

| Judgement, 0–100 | Now | After T-01–T-23 | With P-01–P-06 as well |
| --- | --- | --- | --- |
| Uniqueness of the whole | 82 (24 December, with P-02 to P-06 shipped) | 82 | 93 |
| Appeal and usefulness | 75 | 90 | 96 |
| Hard to copy | 45 | 60 | 80 |

These are judgements, not measurements, and they assume good content, not only finished code. The gain from the T tasks in uniqueness is smaller than in appeal, because most planned tasks (search pages, languages, sign-in, reminders) are normal elsewhere. Competitors cover more countries. The lasting advantage would be our own dated price data (P-01), the care in presentation and the trust in sources.

## Non-goals

The product is not intended to be:

- a trading terminal;
- a remittance execution service;
- a bank/accounting ledger;
- regulated financial advice;
- a guarantee of merchant/card/ATM fees;
- a universal cost-of-living database;
- a source of unsourced historical or cultural claims.

## Future direction

Likely future areas include:

- a native mobile client on top of the shipped read-only API v1;
- account and saved-trip access through a versioned API;
- spoken answers and voice beyond a single conversion phrase, and personalized trip covers;
- richer sourced destination data;
- wage-based and everyday-goods views of the past, beyond the consumer-price time machine.

These are directions, not fixed implementation commitments. Technology choices should be re-evaluated when each area becomes active.
