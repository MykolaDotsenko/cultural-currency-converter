# Decision Log

This file records durable decisions that help future developers understand *why* the current architecture looks the way it does.

A decision is not permanent. Each entry includes a reason to revisit it.

## ADR-001 — Django server-rendered web

**Status:** active

The web product currently uses Django templates with HTMX and focused TypeScript enhancements.

**Why:** the product is form/content heavy, benefits from server ownership and does not require SPA-wide client state.

**Revisit when:** a concrete user flow is materially simpler or better with a larger client application.

## ADR-002 — Modular monolith

**Status:** active

Business capabilities live in Django apps inside one deployable application.

**Why:** current scale does not justify distributed-system overhead.

**Revisit when:** independent scaling/deployment/ownership becomes a measured requirement.

## ADR-003 — Decimal and explicit financial semantics

**Status:** active

Money/rate calculations use Decimal semantics and preserve source/date meaning.

**Why:** binary floating point and implicit date semantics can produce misleading financial results.

**Revisit when:** only if an alternative preserves or improves correctness and explainability.

## ADR-004 — Country and currency are separate temporal concepts

**Status:** active

Country/currency relationships are modelled explicitly with time scope.

**Why:** currencies can be shared and can change over history.

**Revisit when:** domain requirements demonstrate a better equivalent model without losing temporal meaning.

## ADR-005 — External providers stay behind adapters

**Status:** active

Provider payloads are normalized before application/domain use.

**Why:** this limits vendor coupling and centralizes validation/failure semantics.

**Revisit when:** a provider becomes a durable first-party domain source whose schema is intentionally adopted.

## ADR-006 — PostgreSQL as production durable store

**Status:** active

All deployed modes (`demo`, `preview`, `production`) require an explicit PostgreSQL `DATABASE_URL`; SQLite remains available for `local` and `test` only.

**Why:** PostgreSQL supports the constraints/concurrency behaviour expected for user-owned state, and the hosted demo already exposes account-owned trips. Repeated first-time migration logs on deployments motivated removing the unsafe deployed-SQLite fallback. The backend choice is a necessary configuration gate, **not** proof of storage durability, retention or recovery. The rollout stays blocked on a verified database topology, backup, disposable-record restart/deploy drill and approved cutover.

**Revisit when:** deployment constraints or scale justify another durable store.

## ADR-007 — Progressive enhancement and accessibility

**Status:** active

Core web tasks are server-rendered and usable with minimal client behaviour; accessibility is considered in normal implementation/QA.

**Why:** resilience, simpler ownership and broader usability.

**Revisit when:** individual enhancements can improve UX without losing these properties.

## ADR-008 — AI is enrichment, not truth

**Status:** active

AI may synthesize trusted facts into bounded explanatory output. It does not establish FX rates, historical observations or published factual provenance.

**Why:** factual/financial correctness needs deterministic and attributable sources.

**Revisit when:** never based solely on model capability; only if the product can preserve equivalent trust/provenance guarantees.

## ADR-009 — Media authenticity over spectacle

**Status:** active

Use curated managed photography for premium destination imagery and authentic sourced archival media for historical evidence. Country hero/teaser surfaces do not fall back to cartoon or decorative illustrations; if suitable photography is unavailable, the layout remains image-free.

**Why:** weak or synthetic-looking imagery lowers trust and perceived product quality, while historical imagery can easily imply false authenticity.

**Revisit when:** a new visual medium can match the same premium, provenance and authenticity bar.

## ADR-010 — Current context is not automatically historical

**Status:** active

Historical conversion does not backdate current prices/payment customs.

**Why:** temporal truth matters more than filling a contextual card.

**Revisit when:** explicit historical context datasets exist.

## ADR-011 — Account recent history is opt-in

**Status:** active

Signing in does not silently upload browser-local recent history. Cross-device recording starts only after explicit opt-in.

**Why:** recent conversion history can reveal travel/financial context and deserves a clear privacy boundary.

**Revisit when:** only with an equally explicit consent/privacy model.

## ADR-012 — Future mobile technology is selected at implementation time

**Status:** active

React Native/Expo is a current candidate, not a permanently pinned roadmap commitment.

**Why:** mobile ecosystem versions and best practices change faster than the product roadmap.

**Product trigger:** mobile becomes active when point-of-use value is ready to reuse safely—specifically a stable external/mobile API, the Money Context Engine, and explicit offline/stale-rate semantics. Mobile is strategically important for in-trip use, but that does not justify prematurely replacing the server-rendered web architecture.

**Revisit when:** mobile work becomes active; benchmark the then-current stable options.

## ADR-013 — Shared cache for deployed coordination

**Status:** active

Preview and production use a shared Redis-compatible Django cache; local/test execution can remain process-local unless a Redis URL is explicitly supplied.

**Why:** FX freshness/stale entries and short-lived AI cooldown/duplicate-generation locks must have coherent meaning across multiple application instances. Redis is used as an optimization/coordination layer, not a financial truth source, so cache failures fail open to provider access or deterministic fallback instead of corrupting domain semantics.

**Revisit when:** measured scale, hosting constraints or reliability evidence justify a different shared cache with equivalent cross-instance atomic add/TTL behaviour and failure semantics.

## ADR-014 — CSP is enforced on the public web surface with an explicit rollout mode

**Status:** active

The public application uses a same-origin Content Security Policy that blocks inline/eval script execution, embedded objects and framing. Test runs enforce the policy. Preview and production must explicitly choose report-only or enforcement mode. Django admin receives a separate compatibility policy rather than weakening public pages.

**Why:** CSP is most valuable when it is an executable browser boundary, but deploying a strict policy without compatibility evidence can break HTMX/Vite or framework-owned admin templates. Separating the public and admin policies preserves a stronger default while keeping rollout observable and reversible.

Violation reporting is bounded and privacy-minimized: raw document URLs/query strings are not persisted or logged.

**Revisit when:** Django admin no longer needs inline compatibility, Trusted Types becomes practical for the current browser/runtime surface, or deployment telemetry justifies tightening/removing a directive.

## ADR-015 — Health checks distinguish serving dependencies from degradation

**Status:** active

Process liveness has no dependency probes. Readiness treats PostgreSQL as a hard dependency, while shared-cache failure reports a degraded-but-ready state. External FX and AI providers are never called by health endpoints; their availability is measured from bounded operational telemetry on real application requests.

**Why:** PostgreSQL unavailability prevents safe use of durable application state, but Redis and external providers already have explicit fail-open/fallback semantics. Turning every dependency incident into readiness failure would unnecessarily remove otherwise useful instances and could amplify provider incidents with synthetic probe traffic.

Operational logs use a stable field allowlist and avoid request/provider payloads and user conversion details.

**Revisit when:** a dependency becomes mandatory for every safe request, or the deployment platform requires a different health contract with equivalent semantics.

## ADR-016 — Database recovery restores into a fresh database

**Status:** active

PostgreSQL backups use native custom-format logical archives with a separate SHA-256 integrity record. Recovery verifies the archive, refuses a non-empty target and restores in a single transaction. Application cutover happens only after migration and data smoke checks against the recovered database.

**Why:** destructive in-place restore combines recovery with deletion and makes operator mistakes harder to contain. Restoring into a fresh database keeps the original database available for comparison/fallback, gives verification a clear boundary and makes failed restore attempts disposable.

The project does not infer production RPO/RTO from CI and does not treat database backup as media/object-storage backup.

**Revisit when:** the production platform provides a stronger tested point-in-time recovery mechanism or managed database workflow with equivalent integrity, verification and rollback properties.

## ADR-017 — Performance gates use deterministic growth budgets

**Status:** active

Production-build asset size, lazy-chunk boundaries, initial request count and selected ORM query counts are hard merge budgets derived from measured green-build baselines. Browser navigation timings remain evidence-only until the CI environment can produce sufficiently stable distributions.

**Why:** deterministic byte/query growth is highly actionable and repeatable, while strict wall-clock thresholds on shared CI runners create false failures. A budget should catch meaningful regressions without pretending that one lab run represents real-user performance.

The browser and non-browser frontend gates share one asset-budget definition so thresholds cannot drift between workflows.

**Revisit when:** real-user monitoring or a controlled performance runner provides stable Core Web Vitals/latency distributions suitable for regression thresholds.

## ADR-018 — Production managed media uses durable object storage

**Status:** active

Production managed-media bytes live in S3-compatible object storage rather than the application filesystem. Local, test, demo and preview execution may use filesystem storage when persistence across deploys is not part of the environment contract.

The application validates a public HTTPS media origin separately from the object-storage API endpoint. That origin is added only to the CSP image allowlist. Managed content-addressed objects use long-lived immutable browser caching; provider credentials stay in the standard S3/IAM credential chain rather than application metadata.

**Why:** the application database stores media provenance and object names, but a successful PostgreSQL restore cannot recover media bytes that disappeared from an ephemeral web-service filesystem. Object storage decouples managed media lifetime from application deploys and instances.

Durable object storage does not itself prove backup quality. Bucket versioning/retention and restore evidence remain deployment responsibilities and must not be inferred from CI.

**Revisit when:** the deployment platform provides an alternative durable media store with equivalent cross-deploy persistence, public delivery, provenance-compatible naming and tested restore properties.

## ADR-019 — Money Context Engine is a shared application contract

**Status:** active

Trusted conversion output and optional destination money context are composed through a project-owned Money Context application contract. The conversion remains the authoritative financial result; local-value/payment enrichment has explicit availability state and may degrade without invalidating conversion truth.

Historical and currency-only conversions do not silently receive current destination context. The contract also checks destination-country/date/price-currency consistency before exposing enrichment to downstream workflows.

**Why:** budget, destination comparison, saved trips, camera and mobile/offline use cases all need the same money meaning. A shared contract prevents each feature from inventing its own rate/local-value/payment semantics while preserving current fail-open and provenance boundaries.

**Revisit when:** a future domain boundary can provide the same semantics more cleanly without duplicating financial truth or coupling all consumers to web presentation structures.

## ADR-020 — Camera media is ephemeral and confirmation-gated

**Status:** active

User-selected Camera media is processed only after explicit action, normalized in memory and not persisted by the application. Before any external multimodal call, the image is decoded, size/pixel bounded, orientation-normalized, metadata-stripped and re-encoded. Provider output is restricted to a project-owned monetary candidate schema.

An extracted value is not financial truth. Explicit currency conflicts are blocked and the user must confirm or correct the amount before a short-lived scope-bound confirmation token is created. This token contains no source image, merchant text, receipt body or banking identifier. Camera extraction itself does not write `SavedScenarioSpendEntry`; persistence is a separate explicit **Add to my spending** step through the existing idempotent spend service, using the token's signed confirmation id as the submission key.

**Why:** receipts, ATM screens and screenshots may contain sensitive information, while OCR/multimodal extraction is probabilistic. Ephemeral processing plus confirmation keeps sensitive media out of durable state and prevents model output from becoming silent financial input.

**Revisit when:** a proven on-device extraction path can provide equal or better accuracy with less external data transfer, or a user requirement justifies durable media storage with an explicit retention/deletion model.

## ADR-021 — Offline destination packs are explicit snapshots

**Status:** active

The first offline destination surface is a versioned, self-contained export generated from an account-owned saved budget scenario. It uses already-stored FX observations plus reviewed project-owned destination context and performs no live FX-provider call during export.

The downloaded pack labels FX as stored reference data with provider/effective-date/fetch/stale semantics, keeps Trip Budget Remaining anchored to the immutable initial observation, and records its own generation/context dates. The HTML representation contains no executable script or remote asset dependency and does not auto-refresh when reopened.

**Why:** offline utility is valuable only if stale/current meaning remains unambiguous. Caching an arbitrary live page or silently reusing an old rate would blur the project’s core financial trust boundary. A small explicit snapshot contract is portable to future PWA/mobile clients and can degrade destination enrichment without losing saved financial state.

The server does not persist generated pack files. A newly downloaded pack is the explicit refresh action.

**Revisit when:** native mobile or PWA work needs managed pack storage/background refresh. Any replacement must preserve explicit freshness, versioning, provenance and the separation between stored FX reference and live rates.

## ADR-022 — PWA cache is public-shell-only by default

**Status:** active

The web application may install a root-scoped service worker, but it does not cache arbitrary navigation HTML. Navigation remains network-only and falls back to a generic public offline shell when the network is unavailable. Cache Storage is limited to that shell plus public same-origin application/PWA static assets.

**Why:** account pages, saved scenarios, notifications and form responses can reveal travel/financial context. Automatically caching a page merely because the user viewed it would create a silent local persistence channel and could also make stored FX/context appear current offline. Installability is useful, but it must not erase the existing privacy and freshness boundaries.

The explicit Offline Destination Pack remains the portable saved-trip snapshot. A future active-trip PWA view must be a separate user-initiated/versioned snapshot contract rather than a broader navigation-cache rule.

**Revisit when:** a reviewed encrypted/user-controlled offline-state design can preserve ownership, deletion, freshness and stale/live semantics across sign-out and device-sharing scenarios.

## ADR-023 — Converter halves show licensed landmark photographs as static files

**Status:** active

Choosing a country or currency turns that half of the converter into the country: its palette plus a photograph of its best-known landmark. The photographs are cropped WebP files in `static/images/country-backdrops/`, described by a code-reviewed registry in `apps/countries/backdrops.py` with creator, licence and source page.

**What changed:** earlier guidance treated landmarks as a last resort and rejected split-screen country styling. The product owner asked for exactly this effect, because the choice of a country should be felt immediately. Restraint now comes from the boundaries in the design system (opaque control plates, no flags or motifs, visible credit) instead of from avoiding the landmark.

**Why static files and not managed media:** the scene is the first thing a visitor sees, so it must survive a fresh deployment, an empty database and the unresolved Render storage question (#302). The set is small, changes rarely and needs no runtime editing. Managed media keeps owning editorial, historical and social roles.

**Where it applies:** the converter halves, Explore country cards, country money guides, city money profiles whose own landmark is pictured, saved-trip covers, and the result cards of Compare and Same amount. Trip and result cards stand for the destination country, so a city trip may show a landmark elsewhere in that country; the caption always names it. A city's own page never does. All read the same registry; none stores a photo choice with user data.

**Loading:** catalogue photos are requested by one small observer when their card is on screen, not by the browser's own lazy-loading distance, which differs enough between engines to break the request budget in Firefox. The plain image stays in `<noscript>`. A strip as thin as a twentieth of the screen at its bottom edge does not count as on screen.

**Consequences:** adding a country means adding one registry entry and two files in the same reviewed change; tests fail when either is missing or too heavy. Share-alike photographs stay under their own licence, and the credits file ships next to them.

**Revisit when:** editors need to change the photographs without a release, or the set grows enough to matter for repository size.

## ADR-024 — The time machine estimates past purchasing power from yearly consumer price indexes

**Status:** active

`/time-machine/` answers "what was this money worth?" for 27 countries, from 1960 where the record allows. It replaces the earlier position that purchasing power over time stays research until a defensible method exists: this is that method, with its limits on the page.

**Method:** an amount is converted to the current currency at the fixed official changeover ratio, then multiplied by the ratio of two yearly national consumer price indexes. Estimates are rounded to three significant digits and always called "about". A trip across a border uses the average market exchange rate of the year and then the destination's own index; both sides are compared in the last year both records cover.

**Data:** World Bank consumer price index (CC BY 4.0), Federal Reserve H.10 yearly average rates through the `datasets/exchange-rates` package (PDDL) and The Economist's Big Mac prices (CC BY 4.0). `scripts/build_money_history.py` turns reviewed local copies into `apps/culture/data/money_history.json`, which records retrieval date and file checksums. The page never calls a provider and never reads the database for these figures.

**What it does not claim:** wages, rent, living standards, what one person could afford, or which country was cheaper. An index follows a changing national basket, so distant years are rougher. Missing evidence is stated and never filled in: Poland, Czechia and Türkiye have no exchange-rate row, and Big Mac prices start in different years. The record starts later for China (1986) and Czechia (1993, the first year of its own koruna). Chinese rates before 1994 are left out, because an official and a market rate ran side by side, and so are Indian burger prices, because that burger is not a Big Mac. Brazil, Indonesia and the United Arab Emirates are not offered: their currency changes or index years are not confirmed well enough. Poland before 1990 carries an extra note, because official prices hid shortages.

**Relation to historical FX:** they stay separate. A historical exchange rate alone still says nothing about purchasing power, and Historical Series, saved results and budgets do not use this index.

**Photographs:** a trip shows a licensed street photograph from those years when one is on file (`apps/culture/period_photos.py`), captioned with its real place and date. Otherwise it shows today's landmark, labelled "Today". A photograph never supports a price.

**Styles:** the page has its own stylesheet under a separate 3 KiB budget, so other pages do not pay for it.

**Revisit when:** a source changes its method or licence, a country joins the euro, or wage data of equal quality becomes available.

## ADR-025 — The time machine weighs a sum against income per person

**Status:** active

Prices alone understate how heavy a sum was: people also earned less. Next to today's price equivalent, a trip shows how many days of the country's income per person the sum was then, and how many its equivalent is now.

**Method:** GDP per person in current US dollars (World Bank GDP divided by World Bank population, CC BY 4.0) is turned back into the money of that year with the yearly average rate the page already uses, then divided by 365. The World Bank converts at market rates too, so the round trip stays close to the national figure.

**Why not wages:** no open wage series of equal quality covers these countries and years. GDP per person is not a wage. It includes profits and public spending and counts children, so the page never says "earned", names it "income per person" and explains it next to the number.

**Limits:** the card is absent where a yearly rate is missing: before 1971 for most countries, later where a currency joined the rate source later, before 1994 for China and Mexico, and always for Poland, Czechia and Türkiye. Countries are never compared or ranked by it.

**Sharing:** a trip can be sent as its question (`ask=1`), with three possible answers and no answer in the page, title or link preview. Links hold only the country, year and sum.

**Revisit when:** a reviewed wage or household-income series becomes available.

## ADR-026 — Trips without an account are signed by the server and kept by the browser

**Status:** active

Saving a trip used to start with a sign-in wall, so most first visits left nothing to come back to.

**Decision:** the server signs the shown result (sum, rate, date, destination, title and travel dates) and returns it as opaque text. The browser keeps up to ten such texts. The server stores no copy. It draws the cards and checks a new rate only when the browser sends a trip back.

**Why signed:** a trip moved to an account becomes an immutable FX observation. The signature proves that this service really showed that rate, so nobody can plant an invented one. The offer on the result expires after a day; a kept trip does not, because its own signature covers it.

**Moving to an account:** only by an explicit action after sign-in. Each trip has an identifier that is unique per account (`import_key`), so a repeated or interrupted move cannot create a copy, and only confirmed trips leave the browser.

**Limits:** clearing site data deletes the trips. Rotating `SECRET_KEY` without a fallback key makes them unreadable, and the card then says so. Budget and shopping scenarios still need an account.

**Older drafts:** input-only trip drafts are shown in the same list and drawn in the browser. They are not converted into trips automatically: that would send their inputs to the server and attach a rate the person never saw.

**Revisit when:** trips need to reach a second device without an account.

## ADR-027 — The conversion result answers before it offers tools

**Status:** active

The result had grown to about thirteen phone screens. The same coffee price appeared three times, two sections in a row linked to the same tools, and provider metadata stood above what the money buys.

**Decision:** the order is the amount, one line of rate and date, what it buys at home and there, how to pay, one row of next steps, then culture, history and saving. Each fact appears once. Provider, data class and sync time live in "Source details". Fee and budget tools are collapsed and open from their links.

**Pairing prices:** reviewed prices from both places share a row only when they have the same category. "Other" is never paired. Each side keeps its own amount, price range, place, date and source, and a missing side is named. The counts are not a price index or a ranking.

**Trust stays visible:** the rate date and the warning that a bank or card may charge differently are never collapsed. Historical and cached results keep their explicit sentence, and historical results show no current prices.

**Without JavaScript:** the collapsed tools are native `<details>`, so they still open by hand.

**A saved trip follows the same order.** Its page had grown to about eleven phone screens, with the remaining budget near the bottom and the dates repeated three times. It now opens with one card: the landmark, the sum left to spend (or the converted sum, or the cost of a saved purchase) and the next action. Spending, the rate, local prices, the plan, reminders and the offline copy follow, each once. Reminders are collapsed rows with their On or Off state, and local payment advice is not repeated beside the holiday check.

**Revisit when:** reviewed evidence covers enough categories that three rows hide something people need.

## ADR-028 — An editorial serif and an engraved plate carry the brand

**Status:** active

Rendered next to each other, every screen used the system font and the same light cards. The converted sum, which the design system calls the main visual moment, looked like any other block, and nothing on the page belonged only to this product.

**Decision:** titles, places and large sums use Newsreader (SIL Open Font License), self-hosted. The result sits on a dark plate in the ink of the destination, with a rosette drawn from the letters of the currency code. This replaces the earlier rule of no web font.

**Why the earlier reasoning no longer wins:** that rule protected the first paint. One preloaded 36 kB file with a metric-matched fallback keeps the layout still, and the layout-shift gate stays at 0.15. Letters outside Latin-1 come from a second file that loads only when needed.

**Why drawn from the code:** a mark that depends only on three letters covers every currency, past ones included, needs no licence and cannot be taken for a real note.

**Rejected:** Bodoni, whose hairlines vanish at text sizes; Playfair Display, whose default figures are old-style and uneven in sums; Source Serif, which looked ordinary at display size; photographs of banknotes, because of reproduction rules and clutter.

**Revisit when:** measurements show the font delaying the first paint for real users.

*Cyrillic, which Newsreader lacks, was settled in ADR-035.*

## ADR-029 — Every country ships at least five real photographs

**Status:** active

A country guide showed one landmark and then only text and prices, and a city guide without its own landmark had no picture at all. Fifteen countries from the curated index were missing from the product.

**Decision:** the product owner set a minimum of five photographs for every supported country: the landmark (ADR-023) and at least four more from `apps/countries/gallery.py`. Together they cover at least three sides of the place: city life, food and markets, getting around, nature. The supported set grew to the 30 countries of the curated index, and a new country joins only with its five photographs.

**Relation to P01–P06:** the prompt pack in `docs/media` stays the plan for managed editorial media. Its interface concepts are design references and never count towards the five. Generated images do not count either.

**Same rules as the landmark:** free licence, creator and source on the picture and in `static/images/country-gallery/README.md`, WebP crops with a size limit, requested when on screen. A picture taken in a guide city also opens that city's page; a city never shows another place.

**What it does not claim:** the photographs show places, not prices, habits or a typical day.

**Cost:** the repository carries a few megabytes of reviewed images. That is accepted, because it keeps a fresh deployment complete without an import (#302).

**Revisit when:** the image files pass about 40 MB, or editors need to change them without a release.

## ADR-030 — A bounded answer about enough, usual and further

**Status:** accepted by the product owner on 23 December 2026

People come with "Is this enough?", "Is this price normal?" and "Where does it go further?". The rules until then forbade an affordability label, a ranking and free text to AI, so the product showed the evidence and left the conclusion to the reader. The product review of December 2026 rated these answers among the largest missing features.

**Decision:** allow four narrow answers and nothing wider.

- **Enough (T-02):** four levels computed from the daily amount per person against a visible reference day: not enough below its low end, tight up to its high end, moderate up to 1.5 times the high end, comfortable above. No level when any part has no reviewed price.
- **Usual (T-04):** below, within or above a published range for one item in one place.
- **Further (T-09):** order by one named item, one amount and comparable dates, never by an overall cost of living.
- **Own question (T-12):** free text may only choose among intents the server already defines.

**What stays:** rules in code decide, AI only words the result. Source, date and coverage stay beside the answer. No advice on when to exchange, no judgement about sellers.

**Why the earlier reasoning no longer wins:** the ban protected against guessed answers when little was reviewed. All 30 countries now have reviewed price examples, and an answer that names its evidence and its gaps is more honest than a page that leaves people to guess.

**Risk:** 1.5 is a judgement, not a measured limit. Examples are few. Test the wording with real people before wide release.

**In force:** the answer about enough shipped first, in `apps/exchange/enough.py`, together with the matching changes in the product documents and the AI instructions. The answer about a usual price followed in `apps/exchange/price_check.py`. A range too wide to say anything about a price inside it still answers for a price outside it, and a place with only one checked price compares with that price instead of calling it a range. The answer about where a sum goes further followed in `apps/exchange/further.py`: one thing at a time, the same kind of source, prices within twelve months, and every city left out named with its reason. The own question followed in `apps/exchange/ask.py`: fixed rules read a typed question first, and a model is asked only what they left open. It chooses one topic, one place and one thing from closed lists, cannot replace what the rules read, and never writes a word of the answer. The question itself is not stored, logged or put in an address.

## ADR-031 — A family's words travel in the link, not in the database

**Status:** active

A family sum is worth sending only with the words that belong to it: whose money it was and what it was for. That is the first free text from visitors that other people can read.

**Decision:** nothing is published or stored when someone shares. The server checks the words, signs them together with the country, year and sum, and returns them inside the link. Whoever has the link can read them; without the link they are nowhere. The person first sees the exact page others will see. No account is needed.

**Limits:** 60 characters for whose it was and 160 for the story, one line each, no markup, no control or direction characters. Pages are kept out of search and shared caches. No AI reads or writes the words. Our own logs record the path without the query (`scripts/render-start.sh`); the hosting provider's router may still log full addresses, which is outside our control.

**Reports:** anyone with the link can report it. The words disappear at once for every copy of that link, the sum stays, and a moderator restores or keeps them hidden in the admin. Restored words are not hidden again by a second report. One address may send ten reports in ten minutes.

**What this costs:** a link cannot be edited, and the sender cannot withdraw it except by reporting it. It is long. A changed signing key ends all old links. The page tells people that anyone with the link can read the words.

**Rejected:** a table of shared stories, which would need retention, deletion and ownership rules for people without accounts; words in a plain query string, which anyone could alter on our domain.

**Revisit when:** people ask to edit or withdraw a shared page, or reports show abuse.

## ADR-032 — Public holidays come with the release

**Status:** active

A traveller should learn that the shops may be closed on Monday. The import from Nager.Date existed but could not deliver that: it failed for Australia, Switzerland and the United States, had nothing for the United Arab Emirates, India and Thailand, and one failure stopped all 30 countries. Its terms also ask for sponsorship when the use is commercial.

**Decision:** the calendar is a file in the repository, built once a year from the open `holidays` package (MIT licence) and reviewed as a difference. Every installation has it from the first minute, no page depends on an outside service, and the holidays of regions are included. The Nager.Date client is gone.

The OECD price level is gone for a similar reason. It covered fewer countries and used another basis than the World Bank index that replaces it, so two countries could not be read side by side.

**What this costs:** someone has to rebuild the file each autumn. `sync_public_holidays` fails from October until they do. A holiday announced at short notice is missing until the next release, unless an editor adds it in the admin.

**Rejected:** the package as a dependency of the application, because its rules would change what people see without a review.

**Revisit when:** more than one short-notice holiday a year has to be added by hand.

## ADR-033 — A country at war is covered, and never suggested

**Status:** active

Ukrainians, their families abroad and people who work there need the hryvnia, Kyiv prices and the history of their money as much as anyone. At the same time most of the country is under official advice against all travel. A page that offers Kyiv as a cheap city break would be wrong and could put somebody in danger.

**Decision:** `apps/countries/travel_notice.py` names such countries, with a dated official source.

- The country keeps everything: rate, prices, payment advice, story, time machine, photographs, questions in one's own words.
- The warning stands before the prices on every page about the country: guides, plan, conversion result, answers, "Is it enough?", saved trip and the check before it.
- The product does not bring the country up by itself. It is left out of the places to look at next, the trip of the day, the discovery collections and the order of cities where money goes further. That last page names the city it left out and says why. A person who lives there can still compare other cities with home.
- Under martial law public holidays are working days, so the product says that and lists no days off.

**What this costs:** someone reads the official advice again before each release and updates the date. The warning quotes one government; a person is asked to read their own.

**Rejected:** leaving the country out, which would fail the people who live there; a small note at the bottom, which is read after the decision.

**Revisit when:** the official advice changes, or a second country needs a notice.

## ADR-034 — Everyday prices come only from open official data

**Status:** accepted by the product owner on 24 December 2026

115 of 181 prices came from Numbeo. Its terms ask companies for a paid licence and forbid reading its pages by script. The product could not be sold or launched with them.

**Decision:** an everyday price ships only when its source allows commercial reuse in writing. The licence is read before the first value is taken.

- **Averages of statistical offices** for coffee, a meal and groceries: the United Kingdom, Japan, Canada, Singapore, Czechia, Switzerland, New Zealand, Mexico and Ukraine.
- **Single prices of the same offices** when they publish no average for the city, as for London and Mexico City. The row then runs from the first quarter of those prices to the third and says how many there were.
- **Fares of the operator** or of the statistical office.
- **The Big Mac prices of The Economist** (CC BY 4.0) for all 31 countries, as their own kind of price and never called a meal. They are the only everyday price here that means the same thing everywhere, so rankings, suggestions and the starting day rest on them.
- A price without a city is the average of the whole country and always says so.
- What is missing stays missing, with a written reason in the data and in `report_city_coverage`.
- Migration `culture.0013` removes the old rows from every filled database.

**What this costs:** fewer prices. Coffee has a price in 5 countries, a meal in 6, groceries in 8. "Is it enough?" keeps the rule of ADR-030, no level when any part of the day has no price, so its first answer works only in Tokyo, Auckland and Singapore. Elsewhere it names what is missing. A burger says little about local food, and the Big Mac prices are updated about twice a year.

**Rejected:** a paid licence, for now, because of its price; asking for permission, because the answer is uncertain; guessing a meal from a burger, because it would be an invented number.

**Revisit when:** another office opens its averages, or there are enough notes from travellers (P-01).

## ADR-035 — The address holds the language, and Cyrillic gets its own face

**Status:** active

The product owner asked for the whole product in Ukrainian.

**Decision on addresses:** English keeps `/explore/`, Ukrainian is `/uk/explore/`, and each page names the other with `hreflang`. A cookie remembers the last language and is read only for the bare start page. A shared link therefore opens as it was sent, search engines see both versions, and caches need no extra rule. The language of the device is not guessed.

**Decision on texts:** English stays the source in code and database. Interface and reviewed data have separate catalogues, so a change of prices never touches the wording of buttons. A data text without a translation is shown in English and marked so. A missing one stops the build.

**Decision on the face:** Newsreader has no Cyrillic. Those letters come from Source Serif 4 (SIL Open Font License) at a display size, with its weights shifted so that letters and digits in one heading look equally dark. One file of 36 kB holds them together with the digits and basic Latin letters of Newsreader, so a Ukrainian page loads as much as an English one. ADR-028 rejected this face for the Latin brand; as a companion it was the closest match we rendered.

**What this costs:** every new text needs a translation before it can ship. Titles of a brand and names of sources stay in Latin letters.

**Rejected:** a cookie or an account setting alone, because one address would show two languages; machine translation when a page is opened, because nobody would have read it before the visitor; a second serif for both alphabets, which would replace the brand.

**Revisit when:** a language needs another script or direction, or real use shows people landing in the wrong language.

## ADR-036 — One main city speaks for a country with several

**Status:** accepted, 24 December 2026.

**Context:** Kyoto and Osaka joined Tokyo. The code took the first city by name, so a person who chose only "Japan" would have landed in Kyoto, and the country guide could have put the coffee of one city next to the lunch of another.

**Decision:** `apps/countries/main_city.py` names the main city of every country that has more than one. A country chosen without a city opens on it. A country guide shows national prices and the prices of the main city only, and links every city that has checked prices of its own. Explore lists the main city first. A test fails when a country gets a second city and no main one.

**What this costs:** one line to add with each second city. A kind of price that only another city has does not appear in the country guide; that city's own guide shows it.

**Result for "Is it enough?":** Kyoto and Osaka have a price for every part of a day, so the page now gives a level in five cities: Tokyo, Kyoto, Osaka, Auckland and Singapore. Sapporo, Fukuoka and Hiroshima joined the same day, which makes eight.

**Ten more cities (25 December 2026):** Italy, Spain, France, Poland and Ukraine now have three cities each, led by Rome, Madrid, Paris, Warsaw and Kyiv. The statistics office of Ukraine publishes prices by region, not by city, so Lviv and Odesa show the average of their region and the page says so. Such a figure belongs to the city guide, because it is the closest official one, and never to the whole country.

**Fourteen more cities (27 December 2026):** Germany, the United Kingdom, the United States, Turkey, Thailand, Mexico and Norway now have more than one city and got a main one: Berlin, London, New York, Istanbul, Bangkok, Mexico City and Oslo. The office of the United Kingdom marks its single prices by region, so Edinburgh shows what was seen across Scotland and Manchester what was seen across North West England, and the line under the price says so.

**Photographs:** a country guide shows its landmark and at most five more photographs (`GUIDE_GALLERY_LIMIT`), because its page spread is drawn for five. A photograph listed after them opens the guide of its own city.

## ADR-037 — Working time uses one OECD definition of pay

**Status:** accepted, 24 December 2026.

**Context:** "A Big Mac takes 9 minutes of work in one country and an hour in another" is only fair when pay means the same everywhere. Income per person (ADR-025) is not pay. The ILO table had recent hourly pay for only 12 of our countries, from different surveys.

**Decision:** pay for an hour = the OECD average annual wage, divided by 52 weeks of the usual hours of a full-time employee. The wage is before tax and converted to full time by the OECD. `scripts/build_hourly_pay.py` builds `apps/culture/data/hourly_pay.json` from two OECD tables. The OECD terms allow any use, including commercial, when the dataset is named.

- The price and the pay are of the same country and the same money, so no exchange rate takes part.
- They are at most two years apart. Today's prices are of 2026, the pay is of 2025, and of 2024 in New Zealand.
- A past year takes the price and the pay of that year. It starts in 2002, because older wages are in euros while the prices are in currencies that are gone, and it is shown only when at least ten years lie between the two ends. The averages for the whole euro area are not used.
- Everyday prices follow the same rules as "Where money goes further": the same thing, the same kind of source, no suggestion to go to a country at war.

**Left out:** Canada, whose usual hours are empty in the table; Türkiye, whose newest wage is of 2024 while prices have changed a lot since; Brazil, China, India, Indonesia, Singapore, South Africa, Thailand, Ukraine and the United Arab Emirates, which the wage table does not cover. The page names their cities.

**What the reader must know:** Japan and Korea give the hours of everyone who works full time, not of employees alone. Mexico and Korea report hours worked, not usual hours. Take-home pay is lower than pay before tax, so real people work longer. An average hides low and high pay. The page says all of this.

## ADR-038 — The brand leads with place and time

**Status:** accepted, 24 December 2026. The owner asked for a new first screen, mark, slogan and positioning, and fixed the full name.

**Context:** the first screen promised only "there". The time machine, which we found nowhere else, stood below the converter. A price check, once our strongest claim, is offered by others for more countries. The header had three linked Cs, the app icon had one, and three letters became a smudge in a browser tab.

**Decision:** the slogan is "Your money, there and then." / "Ваші гроші там і тоді." The first screen shows one postcard from the past beside the words. The mark is one C that is also a coin and a clock, on the bridge the app icon already had. The name is always written in full.

- The trip of the day (now the riddle of the day, ADR-046) visits only countries and years for which we hold a photograph of that time. Fewer countries take turns, and every turn shows the past instead of a modern view.
- The card below the converter asks about the year a person was born. A country and a year are enough; the sum is then a usual one of that year.
- The page keeps its limit of eight requests. The styles of the first screen therefore live in the shared file, and styles that only the guides need moved to the sheet of the guides. The script of the converter is part of the main file, under the same limit of 32 KiB for it, and still acts only on a page with a converter. The card below has a quiet button: Convert stays the only strong one.

**Rejected marks:** two nested Cs, which read as a copyright sign; a plain clock in a ring, which looks like a timer; a globe with hands, too fine for a tab.

**Rejected:** a full-screen photograph with a slogan before the converter. It looks grand once and is in the way every time after.

**Revisit when:** measurements show that people miss the converter, or a name check by a lawyer finds a conflict. We searched the web only.

## ADR-039 — A setting loads the facts of a release

**Status:** accepted, 24 December 2026; amended by ADR-053: the facts are loaded once for each release, not at every start.

**Context:** an ordinary start of the server changes the shape of the database and nothing else. Migration `culture.0013` removed the old prices from the live site, and the new ones waited for a command that nobody could run: the free plan has no console. Pages then said that a price was missing while the release held it.

**Decision:** `RENDER_LOAD_RELEASE_DATA=true` makes every start run `seed_reference_data`, `seed_story_data` and `seed_destination_context`. The default stays off. The loaders can run many times, write no account, trip or saved comparison, and keep a payment profile that an editor reviewed later. A database without a catalog still stops the start: that is an installation and has its own guarded way.

**What this costs:** a few seconds at each start. An editor who changes a price or a country that also stands in the release file gets the value of the file back.

**Revisit when:** editors change release facts in the admin, or the site gets a console or a job runner.

## ADR-040 — Count actions, not people

**Status:** accepted, 25 December 2026. Counting is off until the owner turns it on.

**Context:** decisions about cities, reminders and a paid plan need to know what people use. Usual analytics recognise a visitor by a cookie or by an address, which needs consent and a promise we would have to keep. Behind the proxy of our host all visitors also share one address, so counting people by it would be wrong.

**Decision:** keep one number for each day and action, and nothing else. No cookie, address, account, sum, place or typed text takes part. A visit is a page opened from outside the site; a first conversion is an answer asked from a page that shows none; a return is a saved plan opened on a later day from another page. The browser sends all of this with the request, and we keep none of it. Numbers leave after 400 days. A person can switch counting off, and `Sec-GPC` or `DNT` counts as no.

**What this costs:** the numbers are actions. One person can visit twice, a reload can count again, and we cannot say how many people return after a week. Somebody could inflate a number on purpose; nothing depends on it.

**Rejected:** a third-party script, against our content policy and our promise; a visitor number in a cookie; a daily hash of address and browser, which still handles personal data and fails behind the proxy.

**Revisit when:** a decision truly needs to follow people, and then only with consent.

## ADR-041 — Old rates: one service, month-end rates behind the daily ones, honest limits

**Status:** accepted, 25 December 2026.

**Context:** somebody converted euros into Australian dollars for 25 December 1976 and read only that there was no rate. The euro began in 1999. The page knew Finland's markka, but offered it far below, and knew no old money for Germany, Italy, Spain, Portugal or the Netherlands. A proposal asked for our own archive with several new sources.

**What we checked:** Frankfurter already joins 133 sources, among them the Federal Reserve, the Bundesbank, the Reserve Bank of New Zealand and the BIS. For 24 December 1976 it has 1 FIM = 0.24352 AUD from two of them, and the way through the US dollar gives the same number.

**Decision:**

- No archive and no second integration. The daily mix stays first. When it does not go back far enough, the month-end rate of the BIS comes from the same service and the page calls it monthly.
- The BIS restates old money in today's units. A pair may use it only from the first month end after the present unit began (`apps/exchange/old_rates.py`). A currency without an opened source for that day stays out.
- The release carries the first day of each currency and of its daily rates, so the page explains a gap without asking the service.
- The number never changes its money silently. One button names the sum, the old money and the target, and appears only when a rate is expected. The time machine is offered when the year is in it.

**What this costs:** the markka has no rate before 17 July 1972, and the baht, the dirham and the Singapore and New Zealand dollars get no monthly rates yet. The dates in the release age until `sync_fx_currency_coverage` runs, which matters little because they lie in the past.

**Rejected:** a year's average shown as the rate of a day; money of 1965 restated in a currency that did not exist.

**Revisit when:** people ask for days the service does not have, and a source with clear terms has them.

## ADR-042 — Rates are checked against the real service, and the reader's day is today

**Status:** accepted, 25 December 2026.

**Context:** the tests used an invented rate provider that was tidier than the real one. We compared our answers with the real service, with the daily file of the European Central Bank since 1999 (144 128 values, 22 currencies), with the National Bank of Ukraine and with our yearly averages.

**What we found:**

- Charts of five and ten years never opened. The service dates a week or a month by its first day, which lies before the range, and repeats one row. We refused both. A chart of one year failed when it began on a day without a rate, and could run out of time: the list of sources made a year 2 MB instead of 23 KB, and in our measurement its first byte came after 4.6 seconds, while our limit is three.
- The Portuguese escudo of 1986 was half of the true rate, because one bank reported another unit.
- A question for today asked before the banks publish got yesterday's rate, and we kept that answer for a year.
- The daily rates themselves agree: the median difference from the ECB is 0.07 to 0.23 percent for each currency.

**Decision:**

- Rows before the range and exact repeats are left out. Two different numbers for one day are still an error. A series never asks for its sources; a single rate does.
- The test provider returns rows of the same shape as the real one and goes through the same parser.
- The escudo of 1986 comes from the Bundesbank alone. A pair the Bundesbank does not have gets no rate for that year.
- "Today" follows the time zone of the device. The cookie holds only the name of the zone, such as `Europe/Kyiv`.

**What this costs:** a chart names the service and not each bank. The first page of a new visitor is made in UTC, and a script corrects the end of its calendar. The franc before 1960 is the old franc, so a chart across 1 January 1960 shows a step of one hundred.

**Rejected:** asking for the time zone in a form; guessing it from the address of the visitor.

**Revisit when:** the service corrects the escudo, or offers short attribution for a series.

## ADR-043 — A question we understand but cannot answer names the gap

**Status:** active

We asked the question page 120 questions written by someone who had not seen its rules. About two thirds got a useful answer. About one in five was answered about something else and did not say so: beer in Prague became the price of a day, and coffee in Vienna lost its city.

**Decision:** the rules also recognise what we do not have: some 300 cities and countries, about 60 things and services, and an unknown noun after a price word. The page then names the gap and offers the nearest checked answer with the same numbers. An answer for a whole country says so when a city without a guide was named. The address holds only tokens of these closed lists, so the rule of ADR-030 stays: the typed words are never stored, logged or shown.

Four topics were added because people ask them and we have a source: average pay, two places side by side, working time, and the currency of a payment terminal. The last rests on the answers of the European Commission about payments abroad.

**What we measured:** three sets of about 120 questions, each new to the rules at its first run. On the third, about 81 of 100 answers were useful or honest, 12 said that we have no answer, and 7 were about something else. We then corrected those as well, so this is an estimate for new questions and not for the fixed set.

**What this costs:** the lists are kept by hand, in two languages. When a city gets its own guide, its name has to leave the list of the others.

**Rejected:** letting a model name the missing thing, because its words would reach the page; answering with the nearest city in silence.

**Revisit when:** measured use shows which gaps people meet most.

## ADR-044 — Two checked marks answer "Is it enough?" where meals have no price

**Status:** active; changes one rule of ADR-030

ADR-030 gives no level when a part of the day has no reviewed price. After ADR-034 that left 39 of 47 cities without an answer, among them every city in Europe, although this is the question people ask most.

**Decision:** when the visible day cannot be priced in full, the sum is compared with two marks instead:

- **a simple day:** three Big Macs, a price we have checked in every country;
- **a day at the work-trip level:** what the Finnish Tax Administration lets an employer pay without tax for food and small costs on a work trip there. It covers every country with one definition, is renewed each year and leaves out hotels and transport.

The rides, taxis and tickets of the reader's own day are added to both. The answer is then "Not enough", "Enough for simple days" with the share of the upper mark, or "Enough". What has no checked price is named and left out. `apps/exchange/yardsticks.py` holds the rule and `apps/culture/daily_allowance.py` the figures.

**What stays:** a day with a price for every part still gets the four levels of ADR-030. A day without food gets no level from these marks. The page names the source, says that the upper mark is a limit and not an average price, and that both sums hold for a country unless the source has one for the city.

**Terms:** the allowances are a decision of a public authority. Section 9 of the Finnish Copyright Act (404/1961) leaves such decisions, and their official translations, without copyright.

**What this costs:** the space between the marks is wide, so the share of the upper mark says more than the word. Three Big Macs are a measure and not advice about food. The figures end with their year: without the decision for 2028 the marks disappear on 1 January 2028 and the page names the gap again.

**Rejected:** the daily rates of the European Commission, one sum for hotel, food and transport; the overseas rates of the British tax office, unchanged since 2020; the German rates, because their site refuses automated reading; an average guessed from a burger.

**Revisit when:** a meal price with open terms exists for most cities.

## ADR-045 — Places that were looked at open without a connection

**Status:** active; adds one thing to ADR-022

A traveller needs prices and a rate most when there is no connection: underground, abroad without data. Until now only a trip saved by hand opened offline, and a guide read an hour before did not.

**Decision:** the browser keeps a *pocket guide* of a place after its guide, its reading rule or a conversion into its money was open for a few seconds. `/pocket/<country>/<city>/` is a separate short page with the prices, a dated reference rate and a converter at that rate, the rule for the head, how to pay and the next holidays. `frontend/src/behaviors/pocket-copies.ts` fetches it without cookies and stores it; the service worker only reads it, when a navigation about that place fails. The offline page lists the kept places and can remove them all.

**What stays of ADR-022:** the worker still writes no page, and no page that a person sees online is ever stored. The pocket guide is made for storing: it does not read the account, is the same for everybody who counts in that currency, and its policy allows no request. Trips keep their own cache and their own button.

**What is kept about a person:** which places they looked at and the currency they count in, the same as in the history of the browser. The privacy page says so. At most twelve places stay; the oldest leaves first.

**Freshness:** every copy carries its day in the first lines and says when it is more than two weeks old. A copy with a rate is never replaced by one without. The rate is a reference rate of its date and is never called current.

**Why not keep the pages themselves:** they hold the account menu, forms with tokens and links to files of one release. A page of its own stays readable after any release.

**Revisit when:** people ask to choose the places themselves, or a copy grows beyond text.

## ADR-046 — One riddle a day, shared without its answer

**Status:** active

The time machine had a question of the day with three ready answers. One tap ended it, one in three was right by luck, and there was nothing to tell a friend.

**Decision:** `/riddle/` asks for a sum in five guesses. The country, the year and the photograph come from the daily choice that already existed, so everybody has the same riddle on a day. Even days bring an old sum to today, odd days take a sum of today back. After a guess the page says *right* (within 10 %), *very close* (within 1.25 times), *warm* (within 2 times) or *far*, and whether the answer is more or less. The limits are ours: the answer is an estimate from a yearly price index, and asking for it to the cent would claim more than ADR-024 allows. A sum whose answer would be under 2 is made ten times larger.

**Where the game lives:** the guesses travel in the address. The server stores nothing and reads no account; the browser remembers the guesses of the current day only, and the privacy page says so. The game works without JavaScript.

**What a shared result may say:** the date, the number of guesses and one square for each. Never the country, the year, the sum or a guess. The link opens the riddle of that day from the start.

**What we do not do:** no count of days in a row, points, tables of players or reminders. The product specification rules out manufactured return visits; a new question is reason enough. Tomorrow’s riddle cannot be opened early.

**Revisit when:** measured visits show that people do not finish, or more dated photographs allow more countries to take turns (19 now).

## ADR-047 — The last rates stay in the database

**Status:** active

A rate lived only in the shared cache. The cache is empty after a release and after the server has slept, so one failure of the rate service at that moment left a person without any answer.

**Decision:** `LastRate` keeps the newest reference rate of each pair that was read. When the service does not answer and the cache holds nothing, the gateway takes the kept rate. It is marked as saved, with its own date, on every page that already knows that state.

**Pairs nobody has asked for:** after the service has answered, at most once in 24 hours, the server also reads one table of rates against the euro for the main currencies of our countries. A missing pair is worked out from two rows of that table. Its date and its time of reading are those of the older row, and all sources of both rows are named.

**Age:** seven days, the limit the cache already had. An older rate is not used. We rather say that there is no rate.

**While the service is down:** after one failure the server does not ask again for 60 seconds, so people do not wait for the same failure one after another.

**What stays as it was:** the kept rates are for current conversions only. A saved trip keeps its own immutable rate, historical rates are never filled from this table, and a failure of the database only means that there is no older rate.

**Revisit when:** a second independent rate source is chosen. Then a fresh rate from it is better than a kept one.

## ADR-048 — Yearly rates since 1960, and a past day in the money of that day

**Status:** active

People come to a historical converter to look around, not to read one number. Daily rates begin late for many pairs, so a question like "100 EUR in Japan in 1976" ended in an error.

**Decision, the page:** `/rates/` answers three questions over yearly average rates of 31 countries: two countries in one year, one country in two years, and both at once. Each answer is a pair of pictures with the sum on them, one line over the years and a slider. The address holds the whole question.

**Data:** World Bank official exchange rate, period average (`PA.NUS.FCRF`, from the IMF, CC BY 4.0), 1960–2025. `scripts/build_rate_history.py` turns one reviewed answer of the source into `apps/culture/data/rate_history.json`. The page never calls a provider. Every rate goes through the US dollar.

**Old money:** a country that joined the euro is recounted at the fixed changeover rate, and Türkiye at the million that was struck off, so a line never jumps when the money changes its name. The sum itself is always shown in the money of its year.

**Where a line starts:** at the first full year of the money, or at the first year with one honest rate. China starts in 1994 and Poland in 1990, because the state set several rates before. The page says why.

**Decision, the converter:** when a country is chosen and the day lies before its present money, the converter answers at once in the money of that day and says so above the result: "The money then was the German mark, so this is 100 DEM, not 100 EUR." The next link leads to the other reading. This replaces the earlier rule that such a change is only offered. A currency chosen without a country is still never replaced.

**Two kinds of number stay apart:** a rate says what a sum became at the border. What it bought needs the price index of ADR-024, and the page says in words when it uses it.

**What it does not claim:** a yearly average is not the rate of any day, and an official rate is not what a bank or the street gave. Years without a figure are not filled in.

**Revisit when:** the source changes its method or licence, or a country changes its money.

## ADR-049 — The answer stands next to the sum, before anything is pressed

**Status:** active

The first job of a converter is to say what a sum is in other money. Ours asked for a press first. On a phone the button stood below the first screen, the answer came about 900 pixels under the sum, and the page jumped to it. Changing the sum meant scrolling back.

**Decision:** the sum and its answer share one line across the two countries. The answer is there when the page opens and follows every change of the sum, the country or the direction. The button no longer means "calculate" but the next question: "See what it buys there".

**Where the rate comes from:** the page is drawn with the rate kept on the server (ADR-047), so opening it still asks no provider. When the kept rate is older than six hours or missing, the page asks `/rate/` once, after it has been drawn. That address uses the same gateway, cache and limits as a full conversion, so the provider is still asked at most once in six hours for a pair. This replaces the rule that the home page never asks for a rate without a press.

**Before the first visitor:** `warm_last_rates` reads one table of the main currencies when the server starts, unless the kept one is younger than six hours. So a release or a sleep never leaves the first visitor without an answer. If the rate service is silent, the server starts all the same. Without this, the question for the rate would also be the ninth request of the page in Safari, one over our limit. When the server has run for more than six hours without that pair, that ninth request can still happen.

**The day is always shown** beside the rate. A small rate is written with a round sum, "100 JPY = 0.57 EUR", because "1 JPY = 0.0057 EUR" helps nobody.

**The last pair:** a cookie, `last-pair`, holds the two currencies and countries of the last answer, so the next visit opens with them. It holds no sums, scripts cannot read it, and the privacy page names it. The pair the page opens with is not stored until somebody chooses another. Since ADR-063 the other pages read it too.

**Rejected:**

- Writing in both fields. 5000 yen become 28.65 euros, and those are 4999 yen again; it would look like a mistake. The button between the countries turns the direction instead.
- A separate page for quick rates. It would split the product in two.
- Counting in the browser. Rounding and the reading of a written sum would then exist twice.

**The postcard** follows the converter in the page. On a wide screen it is drawn beside the words. It is a link of its own, so its place in the keyboard order changes no meaning.

**Revisit when:** the provider limits how often we may ask, or measurements show that people do not find the full answer behind the button.

## ADR-050 — A past year answers beside the sum; an exact day is a separate question

**Status:** replaced by ADR-055 in the converter; the slider of years stays on `/rates/`

With "Historical date" chosen, the converter showed an empty answer and a date field, and asked for a press. People had to know a day before they could look around, and most of them want to know what a time was like, not what a Tuesday was.

**Decision:** choosing the past opens a slider of years beside the same sum. It starts in 2000. The answer, the name of the money, the code beside the sum and the street in the photo follow the slider at once. An exact day opens below on request and keeps its button, because a day needs a provider and a year does not.

**The figures** are the yearly averages of ADR-048. `/rate/year/` sends every year of the pair in one answer, so a moving slider asks nothing and works without a connection once it is there. It never calls a provider. The panel says "Average rate of 1986", so a year is not taken for a day.

**Old money** follows ADR-048: the number stays and the money changes, 100 FIM and not 100 EUR, with a link to the other reading. The way back to today returns to the present money.

**Two sentences, never one number:** the rate says what the sum became at the border. "What it bought" says in today's prices what that was worth there. It appears only for the 28 countries with a price index.

**What this replaces:** ADR-049 showed nothing for a past day until Convert was pressed, so that today's figure never stood beside a date in the past. That reason still holds for an exact day. For a year the figure is of that year, so there is nothing to confuse.

**The page `/rates/`** keeps the wider questions. Its sums and slider now share the first screen. "Play the years" moves the slider by itself; it starts only from a press, stops at **Stop** or a touch of the form, and the figures it passes are not read aloud one by one.

**Rejected:**

- Daily rates under the slider. They would need a request for every step and stop in the 1970s for most pairs.
- A slider for days. No finger can stop on one day out of 24,000.
- Playing by itself when the page opens. Movement that nobody asked for draws the eye away from the sum.

**Revisit when:** people who choose the past open the exact day more often than they move the slider.

## ADR-051 — Today and then are the two doors of the converter

**Status:** active; amends ADR-049 and ADR-050. Since ADR-055 the second door is called **Historical rate** and opens three lists instead of the slider

The past was a radio button called "Historical date" under the two sums. A person who came for a rate of another year had to find it below the answer, and nothing on the first screen said that the converter knows other years at all.

**Decision:** the same two choices stand at the top of the converter as two doors, **Today** and **In the past**, in the two colours of the slogan above them. They are still the two radio buttons of `rate_mode`, so the form, the addresses, the keyboard and a page without JavaScript work as before: one stop for Tab, and the arrows move between the two. What each door opens has not changed: today answers at once (ADR-049), then opens the slider of years, and an exact day is asked below it (ADR-050).

**What left the first screen** to make room, as the rule in `docs/01_PRODUCT_SPEC.md` asks: the row "Rate date" under the sums. The name of the field for a question in one's own words moved inside the field, above the example, and stays there while a person types. On a very narrow screen or with enlarged text it stands above the field.

**The plates are drawn as money.** Each one carries the engraved rosette of its currency (ADR-028) as a watermark, a band in the ink of its country along the top edge, the sum in that ink and the code in the corner. On a wide screen the place stands on the left of its plate and the sum beside it. The page tells each answer which two marks it shows, so a plate changes its mark with its money and not with every digit. Only the plate with new money gets a new mark; the other one is left alone, and a new panel keeps both standing still. In a past year that is the money of the year: a Finnish plate of 1972 has the mark of the markka.

**Nothing jumps while the page loads.** The button that chooses a place stands on its plate from the start, before the scripts arrive. If they do not arrive within four seconds, or JavaScript is off, two lists stand there instead. The name of a place takes the whole width of its plate and never breaks inside a word.

**The marks come as petals.** A ring is one petal in some two hundred turns, so the page brings the petal, and the browser puts the ring together after the sums are on the screen. The page is no heavier than it was without the marks. Without JavaScript the plates simply have no watermark.

**On a wide screen the photographs follow the height of the screen**, from 16 to 31 rem, so the sums and the rate stand no lower than they did before the doors, and fit on a laptop of 1280 × 720.

**Motion** follows the rules of `docs/03_UI_DESIGN_SYSTEM.md` and stops under reduced motion:

- a new mark is engraved once and catches the light once;
- the marks turn a little with every year of the slider, and the line of years draws itself when the past opens;
- a photograph settles from slightly larger when a place or a year changes.

**A stale answer loses its ink** and turns grey while the next one is on its way. It used to fade to 38 %, which could not be read when a lost connection left it there.

**Rejected:**

- Two separate pages. The sum and the places would be typed twice, and the past would again be somewhere else.
- A third door for an exact day. Few people know a day, and it would make the common choice harder.
- A dissolve of the whole page between today and then (View Transitions). The page takes no taps while it runs, so a quick second tap was lost, and the photographs already fade by themselves.
- Dark glass, gradients and glow. They would look like any other product and not like money.

## ADR-052 — The converter can also be asked by currency alone

**Status:** active; amends ADR-049 and ADR-051

A person who thinks "euros to forints" had to choose countries, and only money of the countries with a guide was on offer: 25 currencies. For a plain rate that is a detour, and for a forint there was no way at all.

**Decision:** a quiet pair of words, **Countries** and **Currencies**, stands beside the two doors of the converter. It is the same form, the same address and the same answer; only what stands on the two plates changes.

- **By currency** a plate carries the name of the money, its sum, its code and its engraved mark. There are no photographs, because they would say something about a country that nobody chose.
- Under the rate stands a table of eight round sums. They grow with small money, so one yen is never worth "0.01".
- A link, **What this buys in Japan**, opens the countries with the same sum and shows the prices. It appears only when we have a guide. The green button gives way to a quiet **Fees and details**, because the answer is already there.
- **Historical rate** works the same way for every pair with rates (ADR-055).
- The way back finds the countries a person came from.

**New people see the countries.** The prices behind a sum are what sets this product apart, and a list of currencies is what everybody else has. A person who chose by currency finds it that way next time: the `last-pair` cookie remembers it. `recent-money` keeps the last six currencies for the top of the list. Neither holds a sum.

**The list has 152 currencies:** the 25 with a guide and 127 more, in `apps/countries/data/currency_list.json`. A country that uses the money finds it too: "Hungary" brings the forint. Money without a guide is offered only where a rate is the whole answer. Plan, Compare, Shopping, the price check and the account still list only money we have prices for (`Currency.objects.with_guide()`).

**A rate nobody gets says so.** For twelve currencies the published rate is an official one, and people on the spot meet a clearly different one. The page says this beside the rate. `docs/INTEGRATIONS_AI_MEDIA.md` has the list and the findings.

**A phrase understands the new money** in both languages, in any Ukrainian form: "100 євро в аргентинських песо". A word that already had a meaning keeps it, so "pesos" are still Mexican. "Rubles" alone are not understood, because most people mean the Russian ones, which are not in the list.

**Rejected:**

- A page of its own for the plain converter. The sum would be typed twice, and the prices would be one more page away.
- Opening with currencies for everybody. It would make the first screen the same as any other converter.
- Putting currencies without a country into the list of countries. One search would answer two questions, and "Hungary" would promise a guide.
- Crypto, metals and units of account. Nobody pays for a coffee with them.

## ADR-053 — A start does only what is new

**Status:** active; amends ADR-039

The free server sleeps when nobody visits and starts again with the next person. That person waited about three minutes. We rebuilt the start on a tenth of a processor core with a PostgreSQL database beside it, and it took 177 seconds until the first page. Most of it was the facts of the release: about 6,200 questions to the database, at every start, to write what was already there. The rest was seven Python programs, one after another, each reading all the code again.

**Decision:**

- `prepare_start` does everything in one program: migrations, the check of the catalog, the facts of the release if the owner asks for them, and the rates for the first visitor.
- The facts are loaded once for each release. The table `ReleaseData` holds the Git revision that loaded them last, in the same database and the same transaction. An empty or older database, a new release or a load that was cut off is therefore loaded again.
- Without a known revision the facts are loaded at each start, as before.
- The server reads the code once and then makes its workers (`--preload`, and `config/wsgi.py` reads the addresses of all pages).
- The Google AI library is imported with the first question to AI.
- The build compiles the code, because the server forgets its own compiled files when it sleeps.

**Result:** 21 seconds in the same rebuilt start instead of 177. The first start of a new release still loads the facts. The numbers are from our copy; the live server has to be timed after a release.

**What stays strict:** a database without a catalog or with a failed migration still stops the start. Only the rates may fail.

**To load the facts of the same release again**, delete the row of `ReleaseData` and start the server.

**Revisit when:** the site moves to a server that does not sleep.

## ADR-054 — The Culture button is always there and opens a window of its own

**Status:** active; amends ADR-023

The button appeared only after a full answer and never on a phone, so after the new first screen people could not find it. What it opened was a text about money, the same as under the answer.

**Decision:**

- A coin with a question mark stands on both photographs from the first moment, on every screen. In the mode with currencies alone it lies on the note, and only for money whose story we have checked.
- It opens `/culture/`: photographs to leaf through, one price to guess in the reader's own money, how people pay, the stories of the money, what people paid with before, and a street of another year with the way to its prices.
- Everything in it was already in the application, with its source beside it. The window asks no outside service: the guess uses the last rate kept here, and without one there is no guess.
- A price that differs by more than half from place to place is not guessed. The two wrong answers are 0.4 and 2.5 times the right one, so nobody loses by a cent.
- The guess is plain HTML and works without a script. The same address in a new tab is a page of its own, closed to search engines, because the country guide says the same at more length.
- The styles come with the first person who opens the window, so the first screen does not grow.

**Rejected:** the window as another country guide. It would be long, and the guide is one link away.

## ADR-055 — The past rate is a historical converter as people know it

**Status:** active; replaces ADR-050 in the converter and amends ADR-051 and ADR-052

The door "In the past" opened a slider of years. It was pleasant to move, but it did not show what it was for: there was no way to choose a month, an exact day was a second question that needed a press, and the name said nothing to a person who came for a historical exchange rate.

We looked at how XE, OANDA, X-Rates, Wise, OFX, fxtop, Minfin and the European Central Bank do it. They agree on a small set: a day, a month and a year to choose; the rate both ways; a line; a table with the highest, the lowest and the average; other currencies on the same day; a file. We took the functions and none of their data.

**Decision:**

- The door is called **Historical rate**, and it has an address of its own, `/historical-rates/`, with the title **Historical currency converter**.
- The time is three lists: day, month, year. "All days" gives the average of a month and "All months" the average of a year, so one control answers all three questions. Two arrows step by whatever was chosen, and five links go 1, 5, 10, 25 and 50 years back.
- The answer needs no press. It stands where today's answer stands, with the rate both ways, its day, and today's rate beside it when both kinds of money still exist.
- Under the converter are the line and the table: the month by days, the year by months, ten years, all years, or a person's own dates. A row or a point of the line opens its own time. The highest, the lowest, the average and the change stand between them.
- The table can be saved as a CSV file, the address holds the whole question, and every currency of that day is one press away.
- What only we do stays: the sum is counted in the money of that time, the street in the photograph is of those years, and one sentence says what the sum bought then.

**The figures.** Single days come from Frankfurter, as for a conversion. An average counts working days only, because at the weekend a source repeats Friday. Before the daily rates of a pair, the monthly rates of the Bank for International Settlements lead in, and before those the yearly averages of ADR-048 answer, and the page says so. A day without a rate takes the last one before it, at most seven days old.

**What it costs.** The page opens with what is kept here and asks for the rest after that; an address with a date brings its answer along. The styles of the line and the table come with the first person who opens the past.

The older page of daily charts, `/historical/series/`, still opens for people who kept its address. Nothing in the converter leads there now, because the line and the table stand under the answer.

**On a phone** the three lists take the row of "Countries / Currencies", which moves under the answer. So the plates do not move, and the sum, the answer and the rate with its day stay on the first screen.

**Rejected:**

- Both the slider and the lists. Two ways to choose one year made the first screen hard to read.
- A calendar window. It is slow for 1976: people press the arrow of a month hundreds of times.
- The buttons `1D 5D 1M` of trading sites. Our sources give one rate a day.

**Revisit when:** people open their own dates more often than the ready periods.

## ADR-056 — A collection of real pictures, each with one sourced fact

**Status:** active; extends ADR-029 and ADR-054

People asked for more to look at: old banknotes, days that changed money, more famous places. The galleries of the countries show what a place looks like, but they have no stories, and no page showed what money itself looked like.

**Decision:**

- One collection with four kinds: banknotes, days that changed money, unusual money, famous places. It has a page of its own, `/pictures/`, and every picture has an address, `/pictures/<name>/`.
- Every picture carries **one short fact** and the source of that fact. The exact sentence of the source is kept beside the fact in `apps/culture/data/pictures.json`, so a reviewer can compare the two without a search. The page shows our words and a link, never the sentence itself.
- The fact says no more than the source does. When a source was more careful than a good story, the source won.
- A picture is taken only under a free licence that allows commercial use: public domain, CC0, CC BY or CC BY-SA. Its author, licence and file page are on the page and in `static/images/pictures/README.md`.
- **Banknotes that may still be under copyright are left out**, even where a photograph of them can be found. American notes are shown from the front only and in a small size.
- Notes are shown whole, on a mat, like in a museum. Photographs of places and events fill their frame.
- The pictures ship with the code, as two WebP sizes with a size limit each. No page asks another site for a picture.
- Money comes before places in the Culture window, in the country guides and in Explore, because the galleries show places already.

**Rejected:**

- Loading pictures from Wikimedia Commons when a page opens. It would tell another site who reads what, and pages would break when that site is slow.
- Facts from encyclopaedias anybody can edit, blogs and auction sites. The facts come from central banks, mints, museums, archives and UNESCO.
- Drawn or generated notes in place of a missing one. A gap is better than a note that never existed.

**Revisit when:** a country has a story of money we could not tell because no free picture exists.

## ADR-057 — A fare may come from the public act that sets it

**Status:** active; adds one kind of source to ADR-034

ADR-034 asks for a written licence before the first price is taken. Most cities publish their fares on the operator's site, where all rights are reserved or scripts are refused. Eighteen cities had no fare, among them Rome, Istanbul and Bangkok.

**Decision:** a fare is also taken from the act of the public authority that sets it: a decision of a city council, an order of a ministry or a transport office, a tariff attached to a regional contract, an official gazette. Copyright law leaves such texts free in the countries where we use them, as it does for the Finnish allowances of ADR-044. We take the number and the day it starts, never the text.

- The address points to the act itself, and the note names its number or day when it has one.
- A price in the news of a city is not an act. São Paulo names its fare in the news only, and Cape Town announced its fares before the council voted, so both gaps stay.
- A public body can still keep rights in some countries. London names its fares in a decision of the Mayor, but British law protects such texts and its terms allow no reuse that we could find, so its gap stays.
- Open data with a licence come first when there are both, as in Sydney.

**What this costs:** acts change without notice to us. The day of the check stands beside each fare, and the half-yearly round of the runbook covers them.

**Rejected:** fares from travel sites and from news, because nobody answers for them; reading a site that refuses scripts through another door.

**Revisit when:** an operator complains, or London and New York open their fares.

## ADR-058 — One scale of text sizes for the whole site

**Status:** active; builds on ADR-028

Every page had been polished on its own. Together the style sheets set the size of text in more than two hundred different ways, and two pages next to each other in the menu had titles of different sizes. A person feels that as untidiness without being able to name it.

**Decision:** nine sizes in `tokens.css` serve the titles, headings and running text of all pages: answer, title, two headings, large body, body, small, note and caption. The header, content and footer share one width.

- A page has one title or one answer.
- Sums and years on a plate follow the width of the plate, because they are pictures as much as text. In a list they are 1.25, 1.5 or 1.75rem.
- The sizes that depend on the width of the screen also have an upper limit, so a long word stays whole on a small phone with enlarged text.

**What this costs:** a new page cannot fit a long heading by making it a little smaller. The words have to become shorter.

**Rejected:** a separate scale for each kind of page. That is how the difference grew.

**Revisit when:** a third language needs longer headings.

## ADR-059 — We draw our own notes and list the real ones

**Status:** active; adds to ADR-056

A person who holds foreign money for the first time wants to know what each note is worth. Photographs of notes in use would answer best, but central banks limit such copies, each in its own way, and the designs are often under copyright.

**Decision:** the wallet shows our own drawing for every note and coin, with its value and its currency. The list of values is a small reviewed file, `apps/culture/data/cash.json`, with the page of the central bank or the mint for each currency and the day of the check.

- The drawings carry no portrait, building, signature or number of a real note, and the page says that real ones look different.
- A currency without an official list has no page in the wallet. Nothing is guessed.
- A test compares the short way to make up a sum with the true minimum for every currency.
- For five currencies (the Canadian, New Zealand, Singapore and United States dollar and the Chinese yuan) at least one official page refuses scripts, and its list was read through a search engine. The data file marks them. A person should look at these pages once.

**What this costs:** a new note or a coin that leaves use has to be entered by hand. The half-yearly round of the runbook covers it.

**Rejected:** photographs of notes in use; pictures made by a model, which would invent a note that does not exist.

**Revisit when:** a central bank offers pictures of its notes under a free licence.

## ADR-060 — The atlas compares a country only with itself

**Status:** active; builds on ADR-024 and ADR-030

A map of the world asks to be read as "cheap here, expensive there". Our data cannot say that: a price index tells how prices moved in one country, not how high they are beside another.

**Decision:** the atlas answers one question: did the money of one country go further in that place in a past year than in 2024? The figure is the rate of the year against the rate of 2024, times the change of prices there, divided by the change of prices at home.

- "× 2" means twice as much as the same money, by home prices, buys there now. The page says in words that it does not mean a cheap country.
- Half as far is as strong a tone as twice as far, so the map does not lean to one side.
- A country without a rate or a price record for the year has its own quiet tone and is named.
- Shapes come from Natural Earth, with borders as the United Nations draws them. They ship with the code; no map service learns who looks.

**What this costs:** the world is coloured only where we have a record, 28 countries.

**Rejected:** a globe that turns, because half of it is always hidden and it is heavy on a phone; a ranking of cheap countries, because we cannot prove it.

**Revisit when:** we have comparable price levels for past years.

## ADR-061 — One scale, kept by a check

**Status:** active; extends ADR-058

Pages were made one by one, and each brought a size or a weight of its own. A count of 19 pages found 25 sizes, 13 weights and 14 shadows on them. Nobody notices one of these, but together they make a product look assembled from parts. On Windows, where the sans is Segoe UI, 650 and 600 even came out as two different weights.

**Decision:** seven sizes of text, three of figures, three weights, two corners and a round one, and two shadows. `npm run css:contracts` fails when a style sheet uses a value outside the scale.

- Labels of fields are ordinary phrases of 14 px instead of small capitals of 12 px.
- Headings grow further than before when a person enlarges the text.
- Sums on a plate, chart text, and drawn things such as a coin stay free. The check names these exceptions.
- The rate card keeps its order when a person goes from today to a past day, and its only filled button is the one that brings something new.

**What this costs:** a new look for one page needs a token first.

**Rejected:** a rule in the documents alone. ADR-058 was one, and the pages drifted.

**Revisit when:** a page has a real need that no step serves.

## ADR-062 — Every tool asks on top and answers right below; a result says its sum once

**Status:** active; replaces the order "answer first, form after it" of the visitor's pages and changes the order of the result in ADR-027

The tools grew one by one. Six of them opened with a filled-in answer and kept the fields under it, at 890–1,580 px on a phone, others had the fields on top. A person who came with a sum of their own had to look for the place to type it. The result repeated the same sum three times and was about 6,200 px long on a phone, without the footer.

**Decision, for tools:** the question as the page heading, then one card with the fields and one button, then the answer, then the explanation. The answer is still there before anybody types. Anything a person rarely changes is a closed field in the same card, and it says what it holds ("One Big Mac and two rides"). `assertToolBuild` in `browser-quality.mjs` checks the order on ten pages.

**Decision, for the result:** one plate with the sum in one line and "Is it enough?" as the large answer. Then what the money buys and how to pay. Everything else is a closed line that already tells one fact: the rate over the years, one ordinary day, the money itself, questions, places to look next. The page is about 4,200 px long on a phone, a third shorter.

- The lines are ordinary `<details>`: they open without scripts and the browser's search finds what is in them.
- Nothing was removed. Links that only jumped down the same page went away, because their targets are now lines of their own.

**Rejected:** a sentence with gaps to fill in ("I have 100 € for 3 days in Tokyo"). Ukrainian changes the endings of the words around each gap, the fields lose their own labels, and at 200 % text the sentence falls apart. The answer is the sentence instead.

**What this costs:** some people will not open a line. The one fact in it has to be good enough to be read alone.

**Revisit when:** measurement shows that a line is opened by most people, or by nobody.

## ADR-063 — Every tool opens with the last question

**Status:** active; extends "The last pair" of ADR-049

Links under a result carried the sum, the money and the place. The menu and the footer did not. A person who had just asked about 500 złoty in Japan found 100 euros in Plan, euros in Compare and Price, and Helsinki as their home. Whoever lives in Finland and pays in euros never noticed.

**Decision:** a page without values in its address opens with what this browser asked last. `apps/exchange/web/remembered.py` holds all the rules.

- `last-pair` (ADR-049) says who the person is: two currencies and two countries, one year, no sums.
- `this-visit` says what they are asking now: a sum, its currency and a place. It goes after two hours, because an old sum would only surprise. Scripts cannot read it and the privacy page names it.
- The order is: the address, this visit, the home currency of the account, the last pair, our own example.
- A sum belongs to its currency. In other money the page keeps its own example.
- The sum a page opened with was typed by nobody, so it is not carried. A comparison of whole trips keeps its larger example.
- "Is it enough?" and Compare write `this-visit` too. They do not move the two countries of the converter: somebody who checks the same pair every morning should find it there.
- Only a question asked on our own pages is remembered (a sent form, or `Sec-Fetch-Site: same-origin`). A link from a friend names the friend's money. Before this decision an opened link to a conversion changed `last-pair` as well.

**Left alone:** pages with a worked example that belongs to a year and a photograph, such as the money of one life, the family sum, a trip in another year and `/rates/`. Online purchases take the home currency only: a price in a shop is not the sum for a trip.

**Rejected:** adding the values to every link of the menu. The addresses would be long, the menu would differ on every page, and the service worker and search engines would see many addresses for one page.

**Revisit when:** somebody is surprised by a value they did not enter on that page.

## ADR-064 — A page of its own for each question people type

**Status:** active

A visit of every public address on 30 December 2026 (1,138 in two languages) found nothing broken and three things missed:

- 871 titles were longer than a list of results shows, because each ended with the name of the site.
- Guides described themselves in general words, although they hold prices.
- Two of our best answers had no address: the price of one thing in all cities, and the worth of money year by year. They lived behind a query, which `robots.txt` keeps out of search.

**Decision:**

- `/prices/` and `/prices/<thing>/` list one thing in every city or country with a checked price. Big Macs, groceries and taxi rides stand in order of price, by the rule of ADR-030. Coffee, meals, museums, rides and hotels are too different to rank, so they stand by country and each names what it is for. A checked price that cannot be ranked is shown below the others, never dropped in silence.
- `/time-machine/<country>/` shows one round sum every five years since 1960 and in the last year of each money, beside the rate of one US dollar. The figures come from `build_trip` and from the record behind "Rates through time", so no page can disagree with another.
- These pages read kept rates only (`LatestQuoteGateway.stored_many`). A robot that opens every list must not spend the limit of the rate provider. Money without a kept rate uses the average of the latest full year, and the page says so.
- A title longer than 60 characters leaves out the name of the site. Results show the name above the title anyway.
- Descriptions of cities start with real prices and descriptions of countries with the local money.
- Every picture page states its author, licence and source to image search.

**Left out:** dates of change in the sitemap, because we cannot state them truthfully for every page; questions and answers written for robots; texts generated to fill pages. A thing or a country without data has no page.

**Revisit when:** Search Console has four weeks of queries.

## Adding/changing a decision

Create or update an ADR when a change affects a durable project-wide choice.

Do not use ADRs for routine refactors, one-off UI details or dependency patch versions.

When replacing a decision, explain:

- what changed;
- why the previous reasoning no longer wins;
- what new evidence/requirement justifies the change.
