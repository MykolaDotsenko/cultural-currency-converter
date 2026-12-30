# UX

## Experience goal

The product should feel like a trustworthy currency converter that gradually reveals useful local meaning.

The primary screen should answer the conversion task first and make deeper exploration discoverable without overwhelming the user.

## Primary flow

A typical flow is:

1. see an answer at once, for the pair used last or for a first example;
2. change the sum or either country: the answer, the rate both ways and its day follow by themselves;
3. press **See what it buys there** for everyday prices, payment advice, culture and history;
4. optionally save or repeat the pair.

Country selection is useful context, but currency-only conversion should remain possible when country context is unknown or irrelevant.

## Bilateral workspace

Source and destination should remain understandable at the same time.

They stand side by side, on phones too. Only where two halves cannot fit, for example with very large text, do they stack, in the same order.

Avoid repeating country/currency wording in multiple adjacent controls when one clear identity label is enough.

## Current country/currency picker behaviour

Without a search the list has three parts: the choice of now, the countries used last (up to six, in the cookie `recent-places`), and every country by name. Each row is a name, its money and the code on one line, so a phone shows eight rows instead of six. Money without a country has its own list behind **Currencies** and is found here by a search.

The shipped picker searches country/currency options through temporal country/currency relationships. The beginning of a country's name offers the country first and its money alone after it; an exact currency code offers the money first. After a search the first option is marked and Enter chooses it.

Current behaviour includes:

- country-context options and currency-only options;
- current selection labelling;
- historical labelling for archived/date-scoped options;
- date-aware option lookup in historical mode;
- preservation of currency-only conversion when country context is unnecessary.

Form validation remains the final authority: a submitted country/currency mismatch is rejected before any FX provider call.

## Core states

### Initial

Show the sum and its answer side by side, each on the plate of its country, and the rate with its day below them. The page draws the rate that is kept on the server, so opening it asks no provider. When that rate is older than six hours, or there is none, the page asks for the newest one after it has been drawn (ADR-049). Without scripts the button gives the full answer, as before.

### Editing

Preserve user input while selections change. Do not erase a valid previous result merely because the user is preparing the next request.

A tap on the sum selects it, so the next digit replaces it. While the sum changes, the old answer fades until the right one comes, and the page does not move. An empty field keeps the rate and shows no answer; it is not called a mistake. If the answer cannot come, the old figure leaves and the reason is given.

When **Historical rate** is chosen, three lists open above the same sum: day, month and year, one year ago to begin with. "All days" and "All months" give the average of a month or a year (ADR-055). The answer, the money, the street in the photo and the address follow at once; until the answer is there no figure is shown, so today's figure never stands beside a date in the past. The line and the table below lead from a year to a month and from a month to a day.

### Loading/updating

Show progress without causing avoidable layout shifts. Existing trustworthy information may remain visible while a refresh is pending if its status is clear.

### Success

Emphasize:

1. converted amount;
2. rate/date/source trust context;
3. contextual interpretation;
4. secondary save/explore actions.

### Validation error

Keep entered values. Explain the problem close to the field and provide a useful error summary when multiple fields fail.

### Provider/degraded state

Explain whether the result is unavailable, stale or using a safe fallback. Do not silently transform a failure into apparently fresh data.

### Empty enrichment

If price/culture/media data is missing, show a concise neutral state or omit the block. Never fabricate filler.

## Historical conversion

Historical mode should make the temporal boundary obvious:

- requested date can differ from the provider’s effective observation date;
- archived currencies are legitimate historical entities;
- historical FX and historical purchasing power are separate concepts;
- current payment/price context should not be backdated implicitly.

When a day has no rate, the message says which currency is the reason and since when it, or its rates, exist. It names the money people used that day, offers one button that converts the same number in it, and links to the time machine for that year. The button names both currencies, because 100 markkaa are not 100 euros, and never leads to a second dead end. "Try again" appears only when trying again can help. Under the date the form says how far back the chosen pair goes, in the money people had: "FIM and JPY: rates since 17 July 1972".

Historical charts and Then & Now are explanatory features, not trading/investment surfaces.

When a country is chosen, a day before its present money needs no choice at all: the answer comes in the money of that day, with one sentence above it that says so and a link to the other reading (ADR-048). Four buttons under the date go to the same day 10, 25, 40 and 50 years ago.

### Currencies without countries

The words **Countries** and **Currencies** beside the two doors change what a person chooses (ADR-052). The sum and the money stay.

1. The list opens with the last six currencies of this browser, then the eight chosen most often, then all the others by name. The search reads a name, a code or a country in either language.
2. The answer follows every change without a press, as it does with countries. Enter asks for the newest rate and keeps the page where it is.
3. Under the rate stands a table of round sums, and a link to the prices where we have a guide.
4. Without JavaScript the switch is a button, the lists are ordinary lists and **Fees and details** gives the answer.

### Rates through time

`/rates/` is for looking around. Three tabs ask three questions: **Two countries** (a sum taken across a border in one year), **Two years** (what the same foreign money cost in one country then and later) and **Both at once**. It opens with an answer, so the first visit needs no typing.

- Two pictures stand side by side, each with its year, its country and its sum. A street from those years is used when we have one; a photo of today says "Today".
- Under them is one line over all years and a slider for each year. While a slider moves, the sums, the mark and the streets follow at once; the sentences and the address follow when it rests. The buttons − and + move by one year, and **Play the years** runs to the last year, or until **Stop** is pressed or the form is touched.
- The sums and the slider share the first screen. On a wide screen the line stands beside the pictures; on a phone the slider comes right under the sums.
- One sentence says what the sum bought then, in today's prices, apart from the rate.
- The strip under the line shows which money was used. When the change is so large that a plain scale would hide the early years, the scale grows by multiples and the page says so.
- The highest year, the lowest year and the biggest change in a year are links. Six ready stories stand below.
- Without JavaScript the same form and links work, and every number is in a table.

A small line, "This rate through the years", leads here from a result and from the page of each pair. It is left out where the rate hardly moved.

### Time machine

The time machine starts with a question, not a form: the riddle of the day names a country, a year and a sum. The answer leads with one number in today’s money; prices, the border crossing, the currency and the price line follow. Every step onward is one tap: the next year, another decade, another country, a surprise. A trip can also be sent to a friend as a question, with the answer hidden until they choose. All trips are plain links, so they work without JavaScript and can be shared. There are no streaks, points or reminders; the reason to return is a new riddle each day.

**Riddle of the day** (`/riddle/`, ADR-046). One field and one button. After each guess the page says how near it was in words, with a colour beside them, and whether the sum was more or less. A slip of the finger costs no guess and keeps what was typed. After the right guess, or the fifth, the answer takes the focus, then come the way to send the result and the link to the whole story. A person who leaves and comes back on the same day goes on with the same game. An earlier day can still be played; tomorrow’s riddle cannot be opened.

### From a person's own life

Six pages measure a place by the visitor instead of an average tourist: is it enough, my usual day, a feel for the money, a trip in another year, the money of one life and a family sum. They share one shape. The question is the heading, the fields stand right below it and the answer right below the fields (ADR-062). The answer is there before anybody types, so the first visit needs no typing, and a person with a sum of their own finds the place for it at once. What is rarely changed waits in a closed field that says what it holds. The time machine and the pages under "Where money buys more" follow the same order. Every step is a link or an ordinary form and works without JavaScript; the address holds the state, so a page can be sent or reopened. The exception is a family's words, which never enter an address until the person asks for a link.

They are reached where the question comes up: under a conversion result, in the country and city guides, on a saved trip ("Before you go"), in the time machine and in Explore. They stay optional and never delay the conversion.

Every tool opened from the menu starts with the money and the place of the last question, and for two hours with its sum (ADR-063). A first visit sees our own example.

A practice question never repeats a price that is printed above it, and a wrong guess is answered with the right figure and the way to reach it, not with a mark.

## Current Real Payment Estimate

The shipped current-conversion flow includes a progressive Real Payment Estimate for non-identity currency pairs.

It starts from a signed trusted conversion snapshot and accepts only explicit user assumptions:

- FX markup percentage;
- a fixed fee in the source currency;
- a fixed fee in the destination currency.

The result shows the estimated destination value and the difference from the trusted reference conversion. Currency-specific minor-unit rounding is preserved.

Important current boundaries:

- current reference conversions only;
- no estimate for exact same-currency 1:1 conversion;
- no inferred bank/card/ATM/DCC/merchant fee;
- no historical payment-cost estimate;
- signed-in users may save named reusable fee profiles for the exact source/destination currency pair; applying one replaces only the explicit assumption fields and never the signed reference conversion;
- HTMX enhancement has a full-page no-JavaScript fallback.

This is a scenario estimate, not an executable quote.

A saved fee profile is deliberately pair-scoped because fixed fees carry currency meaning. It stores only a name, source/destination currencies, FX-markup assumption and source/destination fixed-fee assumptions. Profiles are account-owned, capped, manually saved from a validated Payment Estimate and manually applied. The product does not infer a bank/card/ATM provider or auto-apply a profile from history.

## Local meaning as a primary contextual surface

After the trusted conversion result, the strongest contextual question is:

**What does this amount mean here?**

Everyday-value anchors should be treated as a primary product surface, not a novelty card buried beneath culture or AI. The UX can summarize categories such as food, transport, coffee or other sourced local spending anchors without implying universal prices.

Prefer a small number of useful, scoped examples over a long list. City/country scope, freshness and uncertainty should remain visible enough to prevent false precision.

## Explore layer

The compact first-level exploration is:

- **Everyday value** — sourced examples that help interpret an amount;
- **Payment context** — cash/card/ATM/tipping guidance;
- **Currency stories** — reviewed facts about the money itself.

Prices and payment advice stand side by side. Coming holidays and official figures follow below them without links of their own, so the choice stays at three.

These paths can evolve. Their purpose is more important than a fixed card layout.

### One useful insight at a time

Progressive context should prioritize the most useful next insight rather than showing every possible warning, fact and recommendation at once. A single strong payment warning or local-value takeaway is usually better than a dense advice grid.

## Contextual AI interaction

AI should not open as an empty general-purpose chat box by default. When AI adds value, prefer context-aware entry points derived from the current conversion, destination or saved scenario.

A useful pattern is:

- **Smart result summary** — one short sentence explaining the most relevant implication of trusted conversion/context data;
- **Quick prompts** — a small set of relevant next questions such as budget fit, cash need, payment warning or destination comparison;
- **Structured insight panel** — short answer, what matters most, one caution and a useful next action.

The first Smart result summary slice is now shipped as a deterministic part of the successful conversion result, before optional AI. It uses one concise sentence, and only when the result is not an ordinary current rate: historical, exact same-currency or cached. An ordinary result goes straight from the amount to what it buys at home and there (ADR-027), so no price is repeated in a summary above it.

Explore now reuses the same trust boundary for destination-level AI: there is no empty chatbot and no arbitrary prompt. The user selects one reviewed destination plus a bounded intent such as overview, cash/card or price evidence. The server revalidates that destination against current Explore state, rebuilds trusted DestinationContext and sends only structured fact IDs/values to the existing validated explanation stack. Provider failure falls back deterministically and does not weaken discovery truth.

A person can also type a question in their own words (`/ask/`). It is still not a chatbot: the words only choose a topic and a place, the answer is the one we have already checked, and nothing is remembered. When we understand a question and have no answer, the page names what is missing and shows what we do have there. The page always shows examples and, after an answer, the next questions that have one.

Budget Interpretation and Destination Comparison now follow a stricter post-result pattern. After the deterministic calculation finishes, the server creates one bounded structured fact packet per suggested question and signs the entire packet plus its capability. The browser sends only that signed packet to the explanation endpoint; it cannot edit the intent, rate, converted amount, basket totals, coverage or destination scopes. Budget and comparison explanations therefore remain optional interpretation layers over an unchanged deterministic result, with no additional FX request and no destination ranking. AI may repeat the level the application worked out for a basket, never give one of its own.

AI answers must remain downstream of trusted structured data. The interface should make it easy to dismiss or ignore AI without weakening the core conversion experience.

### Counts first, sources one tap away

A list of prices shows the count, the usual price, the place and the month. What exactly was counted, how sure we are and who recorded it open under the list, in one fold per list. The month is never hidden: a reader must see how old a price is without opening anything. The converter result, Compare and the guides follow the same rule. On a phone it took the result from about 7500 to 6900 points and a country guide from about 8100 to 6600.

An address of a money story without a pair of currencies opens the collection of pictures instead of an error.

### Where to look next

The suggestions close the result, after the practical steps and the story of the money, so they never compete with the answer. A reason must make sense to somebody already going somewhere: a cheaper burger counts only within 2500 km, because Rome is no advice on the way to Sydney. Both prices, their dates and their sources stand in the card. Home, the chosen country and a second city of the same country are never suggested.

### Arriving from a search or a link

Somebody who searches for two currencies lands on `/convert/<from>/<to>/` and sees the number first, then what it buys. The words keep the two kinds of rate apart: "is about" and a day for a kept rate, "was about" and a year for an average. The way to the rate of today is one field and one button below. A pair without any rate shows local prices and says why there is no sum; search engines are asked not to list it.

A link to a guide, a story, a pair or a past year shows a JPEG picture of that very page in a messenger: the place, its own photograph and one or two figures.

## Pictures with a story

`/pictures/` is for the minutes when nobody needs a sum. It opens with one picture of the day, then a row of each kind: banknotes, days that changed money, unusual money, famous places. On a phone the rows move sideways, so the page stays short. A card holds the year in large figures, a title and one fact of two or three short sentences; a person learns something without opening anything.

Opening a picture shows it as large as the screen allows, with the source of the fact, the author and the licence, the next and the previous one, and a way to the prices of that country.

People meet the pictures where they already are: in the Culture window, in the guide of a country and in Explore.

## The story of the money

Every currency has a page, `/currency/<code>/`, with up to three short stories: something worth retelling, where the name comes from, and how the currency began. Each takes 20–30 seconds to read, fits one phone screen and names its source. A part we could not confirm is left out, and nothing on the page pretends otherwise.

People meet the stories where they already are:

- under a conversion result, one story of the destination's currency. It waits in a closed line with its headline in sight; **More about this money** opens the rest below it without repeating that story, together with the dates on which either country changed its money;
- in the country guide, one story and a link to the currency page;
- in Explore, a few surprising facts that change every day;
- from any currency page, through the list of all the others.

`/story/` keeps the page of a pair of currencies for links and for people without JavaScript. The conversion never waits for a story and works without one.

## Historical quick exploration

The shipped historical-series surface exposes **1 year / 5 years / 10 years** plus a custom range when provider coverage supports it.

One year is drawn by days, five years by weeks and ten by months. A week or a month is the average of its days, and the page says so in the summary, the table and the label ("Week of 22 Jun 2026", "Jun 2026"). "Then and now" asks for the rate of the chosen day itself and never takes an average for it.

A sum that rounds to nothing is shown as "< 0.01 EUR", never as "≈ 0.00 EUR".

When a request is lost, one message at the foot of the screen says why (no connection, the site is starting up, a newer version) and what to do. The earlier result stays and is named as the earlier one.

Current presentation includes:

- the normalized chart;
- selected, minimum, maximum and last observations when present;
- provider attribution and stale state;
- requested/effective-date context;
- a concise summary derived from the actual series;
- Then & Now comparison where the required observations are available.

Do not turn range controls into a trading surface, and do not invent continuity where historical observations are missing.

## Destination mode

The first **Destination mode** slice is implemented as a manual destination-first entry point.

The current explicit flow is:

**Amount + source currency → country or canonical city → current primary local currency → canonical converter + Money Context**

Current UX rules:

- manual destination selection is the baseline and requires no device location;
- country choices resolve through current primary CountryCurrency relationships;
- city choices use canonical active City records and preserve city scope into the converter;
- choosing a place shows its photograph, its currency and a link to its guide beside the form at once; without scripts a link that already names a place shows the same;
- while nothing is chosen, four well-known places can be picked with one tap, and an amount already typed stays;
- the destination page itself does not request an FX rate;
- the trusted conversion, provider attribution, effective date, stale state and downstream payment/budget semantics remain owned by the canonical converter/Money Context path;
- changing the destination country or swapping sides clears stale city scope rather than applying a city to the wrong country;
- users can still change currency manually once they reach the converter.

My Places now supports both browser-local and owner-scoped account persistence for reviewed Explore country/city scopes. Anonymous saves remain device-local. Signed-in saves go directly to the account, while older browser-local places move only through an explicit import control on Saved & recent; sign-in alone never migrates them. Account re-entry resolves current currency from canonical country/currency relationships rather than replaying a stored currency snapshot. Optional coarse location assistance remains future work and must stay opt-in.


## Shopping calculation flow

Shopping is an explicit foreign-purchase planning surface, not a second converter engine.

**Item price + shipping + known fees → purchase-currency total → current reference FX → home-currency reference cost → optional markup assumption**

- the entry GET performs no FX request;
- purchase country is optional; choosing one shows the place and sets the purchase currency, and the pair is still validated before provider access;
- fees and card markup are folded until somebody uses them or must correct them;
- the answer is one engraved plate beside a photograph of the country, then a receipt that adds up line by line, then what is not included in plain words;
- purchase currency and home currency must differ;
- item price, shipping and known fees are all purchase-currency inputs;
- only the explicit total is sent through the canonical current FX path;
- optional FX markup is labelled as a user assumption and shown separately from the reference cost;
- provider/effective-date/stale semantics stay visible;
- duties, taxes and issuer/merchant fees remain unknown unless the user explicitly supplies a known fee;
- provider failure keeps the bound form intact and never substitutes a guessed result;
- the workflow remains usable without JavaScript.

Shopping persistence reuses SavedScenario rather than introducing a parallel save model. A signed Shopping result handoff binds the exact explicit inputs to the exact trusted current FX observation. Saving creates an account-owned Shopping scenario with a normalized one-to-one assumptions payload plus the shared immutable initial observation. Detail/reopen shows the original saved estimate, while explicit rate re-checks append observation history without changing that baseline. Reopen repopulates the Shopping form without provider access; a new rate is requested only after the user explicitly submits again.


## Destination comparison flow

The shipped comparison surface answers a bounded question: **what does the same source budget roughly mean across two explicit destinations under the same visible assumptions?**

The current flow is:

**Source amount/currency → First place + Second place → shared duration/traveller/reference basket → two trusted conversions → side-by-side Money Context**

UX rules:

- the GET/entry page is provider-free; current rates are requested only after explicit submit;
- both sides use the canonical current converter/Money Context path rather than a comparison-specific rate calculation;
- country and canonical-city scope remain explicit per side;
- each side keeps its own rate provider/effective date/stale state, price provenance and payment guidance;
- the same visible basket assumptions apply to both sides;
- missing categories stay visible as partial coverage instead of being guessed;
- comparison language stays descriptive: no winner, no “cheapest destination”, no PPP claim and no direct cross-currency price ratio;
- a provider failure on either required side produces a neutral recoverable state rather than silently comparing one real side with one inferred side;
- the surface remains usable without JavaScript and has browser QA coverage.

SavedComparison continuity is now shipped for authenticated users as input-only persistence: amount, source currency, two canonical destination scopes, duration, travelers and basket assumptions are saved, while rates, local-price results and rankings are not. Reopen restores those inputs provider-free; Re-check explicitly reruns the canonical comparison path. Explore, My Places, saved scenarios, favourites and recent conversions can seed exactly one canonical Destination Comparison side when they already know a destination; the second side and all comparison assumptions remain explicit user choices.

## Discovery / Explore experience

Explore is now a provider-free GET over reviewed current destination context with five provenance-bearing deterministic collections and canonical region → country → city navigation. Direct city evidence is required before a city scope is exposed; national fallback remains visibly scoped. Unknown geography falls into an explicit reviewed fallback group rather than disappearing.

Current Explore actions can:

- open the canonical Converter or City Money Profile with exact country/city scope;
- seed exactly one side of Destination Comparison without choosing a peer;
- save/remove reviewed country/city identity in browser-local My Places;
- open Same Amount Across Destinations, where one source amount is viewed across two to four explicit destinations without ranking, and share the result as a picture whose page starts a fresh comparison in one tap;
- request a bounded contextual AI explanation only after the user explicitly chooses a reviewed destination and server-approved intent.

Explore GET itself performs no live FX or AI call. The AI POST rebuilds trusted current context server-side and sends only a bounded structured fact packet; it cannot manufacture discovery cards, FX, prices, payment guidance, affordability, PPP or rankings.

Future discovery expansion may still add richer destination alternatives or additional evidence-backed cash/card-oriented exploration, but only when the underlying data is comparable enough to support it. Avoid pseudo-precise global “cheapest/most expensive” claims built from inconsistent country or city data.

## Saved and recent state

Anonymous browser storage is useful for convenience but should be described as local-only. Browser-local controls that require JavaScript should not render as inert actions before enhancement, and empty-state claims should appear only after the browser state has actually been inspected.

Saving a trip must not start with a sign-in wall. The result offers “Save trip on this device” first and an account second. Saved then shows each trip as a card with the place's landmark, the sum as it was saved and one main action, “Check the rate now”. After sign-in the same trips are offered with “Move to my account”; nothing moves by itself.

Saved has one list of trips. The separate “Trip drafts” form asked for codes such as `JP:tokyo` and stored no rate, while Destination Mode already starts a trip with a proper picker, so the form was removed. Drafts people already have stay in the same list and open in Destination Mode.

Repeated saved/recent row actions should keep concise visible verbs while exposing row-specific accessible names. Collection-wide clear operations are destructive actions and should be visually distinguishable from routine secondary navigation without adding unnecessary confirmation friction.

Signed-in data should respect ownership. Cross-device recent history is separately opt-in; signing in should not silently upload existing local recent activity.

**Current continuity slice:** Saved & recent now gives account-owned scenarios, SavedComparison, My Places, favourites and opt-in recent history a restrained hierarchy beside remaining browser-local places/favourites/recent conversions. For an authenticated user with an active/started/upcoming dated trip, the same provider-free continuity ranking used by converter home is promoted above the catalogue as **Continue your trip**. The focused scenario is not duplicated below it; opening and viewing the page never refreshes FX, while **Re-check reference rate** is a separate explicit CSRF-protected POST and later observations remain informational against the immutable original baseline. Remaining scenario rows are lifecycle-aware rather than dashboard-like: one concise active/upcoming/unscheduled/ended/shopping state, the date the newest observation was stored plus its effective reference date, and an explicit **Re-check rate** action only when the saved currency pair is currently re-checkable. Rows are stably grouped by travel relevance without changing persistence. Primary actions reopen canonical flows, destructive actions remain explicit, and browser-local place migration is opt-in. SavedComparison keeps the same trust distinction: **Reopen inputs** is provider-free and restores the form only; **Re-check now** explicitly submits the saved inputs through canonical Compare and requests current reference values.

**Saved page order:** trips and plans come first, then comparisons, recent conversions, places, pairs and currencies. A list appears once it holds something. While nothing is saved, one welcome with the landmark of the day and three next steps stands in for all of them; the form that adds a currency stays, and its choices come with the page. With an account, items kept only in this browser appear only when there are any, with one button that moves them; nothing is moved without it. Removing an item is always the quietest action in its row.

### Actionable history

History should support useful re-entry, not only archival viewing. Where the required data exists, a previous conversion may offer concise actions such as:

- repeat/reopen;
- compare destination;
- save as a scenario/trip;
- open the relevant cultural/history context;
- ask a bounded AI question about the saved conversion.

Do not expose actions that cannot preserve the original rate/date/source semantics.

## Returning-user home

For a new or anonymous user, the primary entry can remain converter-first. For a returning user with an upcoming saved trip, the home surface should prioritize continuity.

A useful returning-user summary can show:

- upcoming destination and dates;
- saved budget and approximate daily amount;
- latest reference conversion and change since the last saved observation;
- destination-context/offline-pack freshness;
- concise quick actions such as **Scan price**, **Check budget**, **Money tips** and **Open trip**.

Do not turn this into a dense travel dashboard. The purpose is to remove repeated setup and surface the next useful action.

**Current production slice:** on a clean authenticated converter home and on the authenticated Saved surface, the product selects one account-owned active/started/upcoming trip without making a live FX request. Active travel takes priority, then a started trip without an end date, then the nearest upcoming trip. The continuity surface can show remaining saved-trip budget, the latest stored re-check difference from the immutable saved baseline, reviewed city/country context freshness and quick actions into the saved trip. Saved adds a distinct explicit reference-rate re-check action; converter home may additionally expose Camera or offline-pack shortcuts. Anonymous users, explicit conversion deep links, loaded pairs, ended trips and unscheduled scenarios remain converter-first and do not receive a false focus trip.

### Camera confirmation → trip budget handoff

Camera extraction and spend persistence remain two separate user decisions.

After the user confirms or corrects an extracted amount:

1. the page shows the confirmed destination-currency amount;
2. no spend is written yet;
3. **Add to my spending** performs a separate CSRF-protected POST;
4. the server reloads and verifies the short-lived scenario-scoped signed confirmation token;
5. the signed token—not an editable amount field—is the authoritative handoff value;
6. the existing idempotent saved-scenario spend service records only amount, source and timestamp;
7. the token carries a signed unique confirmation id used as the spend idempotency key, so replaying the same confirmation cannot double-count spend while a separate confirmation remains distinct.

A user can always return without adding the amount. The source image, receipt text and merchant identity remain outside saved-trip persistence.

## Trip-cycle retention flow

Saved scenarios should support a deliberate lifecycle rather than ending at a bookmark:

**Plan → Save → Re-check → Travel → Use → Finish → Next trip**

### Before travel

When a user reopens a saved scenario, the product can surface:

- the latest reference observation;
- the change from the last relevant saved observation;
- refreshed local-value/payment context;
- whether the saved budget interpretation changed under the same explicit assumptions;
- destination-pack freshness and whether an offline refresh is useful.

The saved page opens with one card that answers the question people return with: how much is left to spend, or what the saved sum is worth. Its main action is **Add spending** for a budget and **Check the rate now** for a trip (ADR-027).

The shipped account scenario detail supports an explicit reference-rate re-check. It reuses the exact saved source amount/currency pair, appends a new immutable observation only when the provider observation is distinct, and compares the latest stored reference with the original saved observation. The copy uses neutral **more / less / unchanged** language for the same source amount and never frames the movement as a recommendation to exchange money.

Current local money context is a separate explicit refresh. Opening the saved detail page performs no local-price lookup. **Refresh local money guide** rebuilds reviewed destination price/payment context through the canonical DestinationContext contract, uses the latest already-stored FX output only as the amount anchor for purchase examples and persists nothing. Empty or unavailable context degrades locally without changing the saved scenario, its observation history or Trip Budget Remaining.

Provider failure must leave the saved scenario and its original observations unchanged. Repeated checks of the same effective provider observation should not create duplicate history rows.

The shipped save flow can optionally store a travel start/end date, and the edit page can add or change it for a trip or a budget. Saved scenario detail derives a deterministic **upcoming / active / started-without-end / ended** readiness state from those explicit dates. A saved end date requires a start date at form, domain and database boundaries. Timing metadata must never imply a hidden itinerary, auto-refresh or notification subscription.

Scenario-based in-app notifications are now explicit end to end. A saved scenario can opt into a pre-trip reminder, context/offline freshness reminder or rate alert; type, enabled state, IANA timezone, cadence and channel are stored independently from financial observations. Pre-trip opt-in still requires an explicit saved travel start date. Rate alerts require an explicit percentage threshold and compare a transient canonical current quote with the immutable initial observation without persisting the probe as scenario history. Due generation is repeat-safe: local calendar cadence plus a database dedupe key prevents duplicate messages when the scheduler retries, and last-delivered time remains visible to the user. Provider/stale failures create no rate alert. Disable/delete and read/unread actions remain owner-scoped, and all wording stays informational rather than encouraging exchange timing.

### During travel

The saved trip should become a fast point-of-use surface rather than forcing the user back through setup. Useful actions include:

- convert a price immediately;
- scan a menu, receipt, shelf price or ATM screen;
- confirm the extracted amount/currency before any financial calculation;
- optionally add a confirmed expense amount to the active trip;
- see a simple remaining budget and approximate amount-per-day remaining;
- open destination payment/ATM/DCC guidance;
- use explicitly stale-labelled offline context when connectivity is limited.

The budget view should remain intentionally lightweight. It is not a general bookkeeping or expense-management product.

The first shipped remaining-budget slice is account-owned and explicit:

- the immutable **initial saved FX observation** establishes the destination-currency reference budget;
- later FX re-checks can inform the separate since-saved comparison but never move the remaining-budget baseline;
- only user-confirmed destination-currency amounts are subtracted;
- manual entries store amount, confirmation source and timestamp, not merchant/receipt/free-text purchase history;
- corrections use explicit remove-and-add behaviour rather than silently editing history;
- remaining-per-day uses the explicit saved travel window when both dates exist, otherwise an explicit planning duration only when that does not pretend to know how many travel days remain;
- an ended trip or a started trip with no end date keeps the remaining amount visible but does not invent a per-day figure.

The Camera flow for saved budget scenarios is explicit end to end:

- entry is explicit; no camera/device access occurs without the user selecting/capturing a file;
- accepted uploads are JPEG/PNG/WebP, bounded to 8 MiB and a bounded decoded image size;
- the application strips metadata/orientation ambiguity by decoding and re-encoding the image in memory before any provider call;
- raw uploaded media is not persisted by the application;
- the provider is asked for monetary amount candidates only, not surrounding receipt/menu/account content;
- an explicit detected currency that conflicts with the saved scenario currency cannot cross the confirmation boundary;
- the user can correct the amount before confirmation;
- confirmation creates a short-lived signed amount/currency/scope token with a unique confirmation id and still performs no spend write;
- **Add to my spending** is a second explicit action that re-verifies the token and persists through the same idempotent Trip Budget Remaining contract used by manual spend;
- replaying one confirmation cannot double-count spend, while a separately confirmed identical amount remains a separate user action.


### Is this a usual price?

**Check** in the menu opens one screen: a frame that takes a photo, a price field and seven things a price can be for. The thing is the button: naming it gives the answer, so there is no separate step to confirm. A line above the things says so. Enter in the price field without a thing moves the screen to them and says that one step is left. After a photo the form comes first and asks "Is this the price?"; other amounts in the photo are one tap each. The answer opens at the top with the range drawn on one line under it, and another thing, city or number needs no new photo. Choosing a photo sends it by itself; it is made smaller on the device first, because people use this on a connection abroad. Without scripts the same photo form has a button. When photos cannot be read, the page says so and the typed price gives the same answer.

### Long forms on a phone

A form first shows only what has no sensible answer of its own. In **Compare** these are two places and a sum; the days, the people and the normal day stay in one fold that says in words what is counted without them. The fold opens by itself when a value in it was changed or is wrong. **Same amount** shows the chosen places first, then one closed row for each part of the world with the number of its cities, then whole countries. A chosen place is never inside a closed row.

### Where money goes further

**Explore** leads to three lists under one row of tabs, and a city guide leads to the first. The answer is already on the page: the first visit shows about sixteen Big Macs' worth of the home currency in every place, and only the home city is worth changing. A tap on a thing or another home answers in place and keeps the scroll position. Another currency starts from its own round sum, because 100 euros is not 100 yen. Each row holds the count, a bar over the same bar for home, and the price in both currencies. Ten places are shown, the rest open in place. An empty list is an answer too: "Nowhere we checked."

### A cover for a saved trip

**Cover** on a saved trip opens a page with the finished cover first and the choices beside it: which photograph, and whether the amount is shown. The amount starts hidden, because a cover is made to be shown to others. Each choice saves at once; without JavaScript the same form has a button. The chosen photograph also stands on the trip and in the saved list. The picture is private to the account and is never cached; the person decides whether to save, print or send it.

### Before a saved trip

**Before you go** leads from the trip, from the home card of an upcoming trip and from the reminders. The heading is the answer: "Two things changed", "Nothing has changed" or "One thing to check: the rate" when the newest kept rate is more than three days old. Each change shows its new figure large and the old one beside it; things without a change share one line. Below are the money for a day, the holidays of the stay, two payment tips and the offline copy. **Check the rate now** is the only way to a newer rate and returns here; the first saved rate stays. A part that cannot be read is named in one sentence and the rest stands. A finished trip says so and offers nothing to do.

### Shareable conversion snapshot

A successful canonical conversion exposes **Share conversion** as an explicit downstream action. The generated link is public-by-link but contains no account identity: it carries a signed immutable conversion snapshot with input/output, rate, requested/effective date, fetched-at time, provider attribution, historical granularity and stale state. Opening the link or its picture does not call an FX provider and does not silently refresh the number. Current, cached, historical and exact-identity states remain visibly distinct. Native Web Share is enhancement-only; a visible copyable URL and a picture to save remain the durable fallback. The page speaks to the person who received it: what the sum is, which day's rate it uses, and a way to convert their own.

### Shareable saved-scenario snapshot

A signed-in user may explicitly choose **Share** on a saved scenario. The private detail page explains the boundary before sharing: the link contains only the newest stored FX observation and a non-sensitive destination/purchase label. It does **not** contain account identity, scenario ID, private title, trip dates, duration/travellers, confirmed spend, Camera data or notification settings.

The public page is read-only and public-by-link. Opening it performs no account/database lookup and no FX refresh; it renders only the signed immutable projection plus effective date, fetched time, provider and stale semantics. A later private re-check does not update an already-shared link. The visible URL, copy action and picture follow the same progressive-enhancement model as conversion sharing.

### Offline destination pack

The installable web shell is now a separate progressive-enhancement layer from trip snapshots. When the network is unavailable, ordinary navigation falls back to a generic offline page that contains no account or scenario data. The service worker never caches navigation HTML, so signing in, opening Saved, editing a scenario or viewing notifications cannot silently leave private pages in Cache Storage. Only public build/PWA assets and the generic offline shell are eligible for service-worker caching.

**Places open without a connection (ADR-045).** After a guide, the reading rule or a conversion has been open for a few seconds, a quiet line says that the place is kept on this device. Without a connection the same address then opens the pocket guide of the place: the day of the copy first, a converter with two fields at the rate of that day, the rule for the head, prices in both currencies, how to pay and the next holidays. The sum of a conversion is already filled in. Any other address opens the offline page, which lists the kept places by name and day and offers to remove them. The message "No connection" on an open page links there too.

The portable offline slice is a deliberate download from an account-owned saved budget scenario, not a hidden cache.

The exported HTML file is self-contained: it carries its own restrained styling, no executable scripts and no remote asset dependency. It includes:

- the newest already-stored FX observation, with amount, rate, provider attribution, effective date, fetch time and stored stale flag;
- Trip Budget Remaining derived from the immutable initial saved FX observation and confirmed spend;
- saved destination/city and explicit trip timing assumptions;
- currently reviewed local-price anchors and payment guidance with scope, observation/verification dates and provenance;
- an explicit pack-generation timestamp and versioned pack-format marker.

The file must say clearly that **offline means stored, not live**. Opening it later never refreshes FX or context. A user who wants fresher meaning must return online, explicitly re-check as needed and download a new pack.

If local destination context is unavailable while generating the file, the pack still exports the saved FX/budget state and shows a degraded context notice instead of inventing prices or advice.

The pack intentionally excludes receipt images, merchant identities, account/card data and individual purchase descriptions. Because the file may still contain a user’s saved budget/travel details, the download UI should remind the user to store it privately.

The installed-app active-trip slice is explicit rather than automatic. On an authenticated saved budget scenario, **Save trip for offline** fetches the same canonical snapshot representation and stores it in a dedicated private Cache Storage namespace only after the click. The service worker itself never writes private scenario data. The generic offline shell can list only these explicit device copies and route an offline saved-scenario navigation to its matching read-only snapshot.

Lifecycle stays visible:

- a snapshot carries a version, generated timestamp and deterministic saved-scenario revision;
- confirmed spend, a new stored FX observation or saved planning changes make the device copy **out of date** on the next online reopen;
- **Refresh offline copy** explicitly replaces that snapshot;
- snapshots older than 24 hours receive a conservative refresh reminder even if the saved-scenario revision is unchanged;
- **Remove offline copy** deletes both the private cache entry and its local metadata;
- returning to an anonymous page after sign-out clears private PWA trip storage as a privacy backstop.

The offline app snapshot is still **stored, not live**. It never refreshes FX while offline, never turns reviewed context into current truth merely because the page opens, and remains read-only. The portable HTML pack continues to work independently when service workers, Cache Storage or JavaScript are unavailable.


### After travel

The product may preserve reusable preferences such as home currency, language, travel style and explicit fee assumptions when the user has chosen to save them. Starting the next trip should reuse these defaults without silently copying destination-specific spending history or building a sensitive travel profile.

The first shipped preference is home currency. Account → Home currency is the only place that creates or clears this default. Fresh Converter, Destination Mode and Destination Comparison may use it as their starting source currency; explicit deep links/reopen state and all submitted values win over the preference. An unavailable preference lookup degrades to the product's ordinary default instead of blocking planning.

### Scenario-based notifications

Notifications should be tied to a saved scenario or upcoming trip, not generic market noise.

Prefer messages such as:

- the saved trip budget now converts to a materially different local amount;
- the trip starts soon and destination money context should be re-checked;
- an offline destination pack is old enough to refresh before travel.

Avoid messages that encourage timing the FX market or imply that a rate move is a recommendation to exchange money.


## Accessibility

Key expectations:

- full keyboard operation;
- visible focus;
- useful labels and error associations;
- no state communicated only through colour;
- sensible live-region announcements;
- resilient reflow and text zoom;
- reduced-motion support;
- touch targets that remain practical on mobile.

Exact CSS dimensions are implementation details unless needed to satisfy an accessibility requirement.

## Responsive behaviour

Design from semantic order first.

Prefer:

- natural DOM order;
- no CSS-only reordering that changes reading/focus meaning;
- containers that can wrap and reflow;
- full-screen or roomy picker treatment on compact devices when it improves usability.

Test the real interaction on narrow widths rather than only inspecting screenshots. Ukrainian texts are often longer, so check them at 320 px and with 200% text as well.

## UX change policy

A UX pattern is not permanent because it appears in this document.

When evidence, browser QA or user value suggests a better pattern:

1. improve the experience;
2. protect the new behaviour with appropriate tests;
3. update this document if the product-level interaction meaning changed.


## Budget interpretation flow

The first shipped budget UX is a transparent reference-basket comparison layered on top of a trusted current conversion.

**Conversion → Budget interpretation → Edit assumptions → Compare**

The progressive surface should:

- start from the signed conversion result rather than trusting a posted reference amount;
- require a destination country and current sourced price anchors;
- keep trip duration and traveller count explicit;
- expose the actual daily reference items and editable units per person/day;
- preserve city versus national scope and source/provenance for every line;
- show available destination amount, per-person daily amount and the known basket range;
- show one of the four levels of ADR-030 (**not enough / tight / moderate / comfortable**), always for the visible basket and beside what it leaves out; never call a place “cheap” or “expensive” and never use financial-advice language;
- return **insufficient data** rather than inventing a level when selected categories cannot be supported;
- work with HTMX enhancement and as a complete no-JavaScript page.

The current slice uses the reference conversion basis in the UI. The domain already supports an attached explicit Real Payment Estimate basis, but that should only become a user-facing option once the payment-assumption handoff is designed so the exact assumptions remain visible and trustworthy.

Budget interpretation is not a full trip-cost forecast. Flights, shopping and anything left empty must never be silently added.

Museum tickets, taxi rides and hotel nights appear as **empty** fields when the city has a reviewed price: the person decides that they belong to the day. The hotel field explains "1 for a room of your own, 0.5 when two people share". Beside each price stand what exactly it is and when it was true, because a room in January is not a room in June. The page speaks plainly ("One day for one person", "This basket costs"); words such as anchor, coverage and confidence stay in the code.

### Reusable budget presets

After a successful interpretation, a signed-in user may save the current **assumption bundle** as a named budget preset. A preset contains only duration, traveler count and selected daily category units. It deliberately omits destination, currency, FX, current price anchors, payment-estimate basis and result labels.

Applying a preset is an explicit submit action. It replaces the current assumption fields and immediately reruns the deterministic interpretation against the current signed planning context. Categories saved in the preset remain explicit even when the current destination lacks a sourced anchor; the result then shows **A price is missing** rather than silently dropping that category.

Presets are owner-scoped, capped, listed in Account and deletable there. Saving the same name updates that user's existing preset instead of multiplying duplicates.

### Saved budget handoff

After a successful budget interpretation, a signed-in user may explicitly save that planning state.

The save handoff must preserve these boundaries:

- the trusted conversion and destination scope come from the signed budget-context token;
- only the explicit duration, traveller count and selected daily basket assumptions are persisted;
- saving does not silently copy browser-only favourites or recent history;
- the save action does not require a second live local-price lookup after the interpretation has already been produced;
- the saved detail page shows the stored assumptions and immutable FX observation as saved, rather than silently refreshing them;
- **Re-run conversion** is an explicit action and future **Re-check** must append a new observation rather than overwrite the original;
- owner scoping applies to view and delete operations;
- anonymous users get an opt-in sign-in affordance rather than silent account persistence.

The current saved-budget detail remains intentionally narrower than a full travel ledger. Rate-change comparison, deterministic trip readiness, explicit Trip Budget Remaining, explicit Camera-confirmed spend and explicit current local-money-guide refresh are now present. Automatic/background context refresh and deeper trip-day workflows remain later iterations.

