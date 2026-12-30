# Release and Incident Runbook

This runbook is the operational checklist for the current Cultural Currency Converter web product.

It distinguishes **repository evidence** from **deployment evidence**. CI can prove application contracts, clean PostgreSQL restore behaviour and browser quality. It cannot prove a production backup schedule, measured RPO/RTO, object-storage version recovery or a real deployment smoke unless those actions are performed against the target environment.

## Release authority

A release candidate is eligible for deployment only when all applicable gates are green on the exact candidate commit:

- Required merge quality;
- Python 3.13 and Python 3.14;
- PostgreSQL + Redis;
- frontend type/lint/build/performance budgets;
- Chromium full browser quality;
- Firefox and WebKit smoke;
- migration drift and Django deploy checks;
- PostgreSQL backup → clean restore drill;
- accessibility/reflow/keyboard/CSP evidence;
- zero known open P0 and P1 defects at the release cut.

Never reuse green evidence from an older SHA as certification for a newer candidate.

### Enforced repository admission gate

Before approving the release cut, check GitHub's actual effective branch
rules/rulesets for `master`, not merely the existence of CI workflow files:

- branch protection or an equivalent repository ruleset must be **enforced**;
- normal direct pushes, force pushes and branch deletion must be denied;
- failing, missing or stale required checks must block the merge of a PR;
- the required aggregate quality check must correspond to the **exact head SHA**;
- human review and documented audited break-glass authority must match the
  repository's adopted release policy.

A green standalone CI run with `protected=false` is insufficient. See
[#268](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/268)
for the known 2026-10-08 branch-protection gap. Do not mark this gate passed
until the actual GitHub setting and negative enforcement test have been
observed and recorded alongside the pinned release candidate.

## Strict deployed database configuration (PR-02)

The database config now rejects missing `DATABASE_URL` for **every deployed environment** (`demo`, `preview`, `production`). `local` and `test` retain SQLite by default. Existing hosted demo settings may still be using ephemeral SQLite until an approved cutover, so **do not merge/deploy this rule into the active Render service without first validating and provisioning a durable PostgreSQL database and any existing user-data migration/backup requirements**. A startup failure is expected when `APP_ENV=demo` lacks `DATABASE_URL`; this is a safety guard, not evidence of a broken database.

Pass the PR-01 read-only audit after migrations, then verify a disposable owner-scoped scenario survives a controlled restart **and** separate deploy. Preserve current user data, never assume an empty database is safe to replace, and retain the rollback/restore path. PostgreSQL credentials, connection names and hosts must not appear in shared reports.

## Strict production configuration

The hosted portfolio demo is not evidence that strict production infrastructure is configured.

Before a strict production release, verify:

- `APP_ENV=production`;
- a unique production `DJANGO_SECRET_KEY`;
- explicit `DJANGO_ALLOWED_HOSTS`;
- correct HTTPS mode and trusted proxy topology;
- positive HSTS configuration after HTTPS topology is verified;
- explicit CSP mode;
- PostgreSQL `DATABASE_URL`;
- shared Redis `CACHE_URL`;
- optional `API_TRUSTED_PROXY_CIDRS` only after verifying actual proxy CIDRs, right-to-left X-Forwarded-For provenance, and direct-access behavior; without this opt-in quotas use the server peer and shared proxies may aggregate users;
- S3-compatible managed-media storage with bucket, region and public HTTPS origin;
- provider credentials only when the corresponding optional runtime capability is enabled.

Test-only fixtures are never production capabilities. Production configuration must reject:

- `AI_RUNTIME_TEST_FIXTURE_ENABLED=true`;
- `AI_CAMERA_TEST_FIXTURE_ENABLED=true`.

## Read-only Render deployment configuration contract (PR-04)

Before promoting a release, compare the actual Render service's **nonsecret
metadata** with `render.yaml`: service name, branch, build/start commands,
health-check path, auto-deploy mode/trigger. The repository currently expects
`checksPass` and `/health/ready/`; the observed Render service used
`commit` and an empty health-check path on 2026-10-10.

Export only the public/nonsecret service configuration as a local JSON object
(`name`, `branch`, `autoDeploy`, `autoDeployTrigger`,
`serviceDetails.{buildCommand,startCommand,healthCheckPath}`). Do **not**
export tokens, deployment secrets or environment variable values.

```bash
python scripts/check_render_service_contract.py --service-json /secure/operator/render-service.json
```

The checker reads the single web-service scalar fields from `render.yaml`,
compares them with that export, returns exit code 1 on drift/incomplete input,
and prints **field names only**, never observed values. A matching contract
does not prove Render health, data durability or an auto-deploy trigger fired;
use the exact live SHA check and database recovery drill separately.
Resolving actual Render settings is an explicitly reviewed operator action,
not an automatic change made by this diagnostic.

## Deployed revision identity and drift gate

The read-only, DB-free **GET/HEAD** `/health/revision/` endpoint is independent
of liveness/readiness. It returns exactly:

```json
{"status":"known","revision":"<full-40-character-git-sha>"}
```

or `{"status":"unknown","revision":null}` with HTTP 200 when no trustworthy
revision is available. Both responses use `Cache-Control: private, no-store`.
An unknown revision does **not** mean liveness failure; it does mean that a release
**cannot be certified**. Only the public commit SHA is returned—no deployment
credentials, bucket IDs, runtime settings, environment variables or raw errors.

Render supplies `RENDER_GIT_COMMIT` at runtime. For other hosting platforms,
set `APP_RELEASE_SHA` to the **exact deployed** 40-character commit SHA, never a
floating branch name. If both are configured they must match. Absent, malformed,
truncated or conflicting values fail closed to `unknown`.

After the target deploy is reported live, compare the **pinned release SHA**
(the revision actually approved in CI, not an automatically refreshed branch):

```bash
python scripts/check_deployment_revision.py \
  --url https://cultural-currency-converter-mykola.onrender.com/health/revision/ \
  --expected-sha <APPROVED_FULL_RELEASE_SHA>
```

The verifier exits **0** only for a complete exact match; it exits **1** for
unknown, mismatch, invalid payload, redirect, transport failure or invalid input.
It rejects non-HTTPS remote URLs and never follows redirects. Local test servers
on `localhost`, `127.0.0.1` or `::1` may use HTTP. No external provider,
Render API key or database permission is required.

Keep the raw output and timestamp with the Render deploy ID, exact approved Git
SHA and CI run IDs in **external immutable release evidence**. Compare that ID
against the actual live deployment in the hosting dashboard. A matching endpoint
SHA alone does **not** prove database recovery, media readiness, infrastructure
correctness or full production certification; those have separate gates below.

## Scheduled detection of deployment drift

The repository's `.github/workflows/production-deployment-drift.yml` is
configured for twice-daily checks (08:17 and 20:17 UTC) and explicit manual
dispatch. Confirm a real completed run and its exact observed SHA; the presence
of the YAML/schedule alone is not execution evidence.
It checks out the latest `master` and runs the same standalone fail-closed
revision verifier against the public Render service. A bounded six-attempt
retry window allows the free instance to wake up without requiring Render
API credentials, production database access, user data or any write
permission. Every attempt must match the **full 40-character commit SHA**.
Unknown revisions, 404s, redirects, persistent timeouts and mismatches keep
the workflow red; no passing result is inferred from an HTTP 200 alone.

**Important scope:** this monitoring policy expects the configured
auto-deploying `master` demo to run the latest reviewed commit. It detects
drift at scheduled observation times, not continuously, and a failed monitor
does **not** prove which GitHub/Render integration component is responsible.
If the production release policy later intentionally pins an older
independently approved candidate, update the monitor's expected-revision
policy in a reviewed PR rather than weakening the verifier or accepting
permanent false alarms.

On failure, compare the workflow's expected SHA, the exact Render live
deploy commit and the deployment event history. Review the GitHub integration,
configured branch, actual auto-deploy trigger and readiness health path
against `render.yaml`. Track findings in the deployment incident
([#266](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/266))
and keep any repair/deploy separate from this read-only monitor. Once a
new deploy is live, independently perform the pinned release-SHA check above
and the full smoke/recovery certification gates below; a scheduled green
check does **not** grant 100/100 release certification.

### Read-only database persistence preflight (PR-01)

Before changing any database, schema or Render environment variable, run the
operator-only diagnostic inside the application runtime:

```bash
python manage.py audit_persistence
# Gate for a deployment intended to use durable PostgreSQL:
python manage.py audit_persistence --require-postgresql
```

The command performs one read-only `SELECT 1` and Django migration-plan
inspection. It emits **only** the allow-listed environment/engine family,
connection state, migration state, a deployed-SQLite risk flag and
`"durability": "unverified"`. It does not print connection URLs, hosts, paths,
user data or exception details; it has no HTTP endpoint and never writes a probe
record. The optional flag exits nonzero if PostgreSQL is not reachable or
migrations are not current.

**Important:** PostgreSQL preflight success is *not* proof of persistence,
backups, retained media, data ownership, or actual recovery. A deployed SQLite
risk indicates a potentially ephemeral runtime, **not** proven data loss.
Record only the sanitized output and release SHA. For issue #302, an explicitly
approved, disposable test-user/test-scenario drill must still demonstrate
survival of **restart and a separate deploy**, without touching real users'
records. If the storage is ephemeral, pause user-data writes or restrict the
demo while planning a reviewed backup, migration, rollback and data-preservation
procedure. Never infer a safe cutover from the diagnostic alone.

## Read-only FX metadata coverage preflight (PR-14)

`seed_reference_data` writes the first day of the daily rates that shipped with the release, and leaves every synchronised currency alone. These dates explain gaps to people; they are not the recent evidence this preflight asks for.

After a separately reviewed `sync_fx_currency_coverage` run, inspect active
catalog currencies via:

```bash
python manage.py report_fx_reference_coverage --json
python manage.py report_fx_reference_coverage --strict
```

This is **stored provider metadata only**, not a live rate request, not a
guarantee for any particular currency pair, and not a profitability/ranking
score. A currency is only `metadata_recent` when its Frankfurter v2 coverage
record is nonterminal and within the chosen 1–90-day freshness threshold
(default 21 days). Other states are `metadata_missing`,
`metadata_stale` or `provider_coverage_terminal`. The strict mode fails
if any active currency lacks recent provider evidence; it is intended for
review, not as an automatic startup gate while the demo may lack the
provider snapshot. Always verify the **actual requested pair** through
the canonical FX gateway before claiming conversion availability.

## Reviewed international reference wave (PR-13)

The deterministic reference seed also contains a small reviewed extension:
UK/GBP, Switzerland/CHF, Australia/AUD and Poland/PLN (with central-bank
provenance links and ISO-style currency precision). This extends **country
and currency metadata** only. It does not publish local-price observations,
guarantee FX-provider availability or imply a fresh exchange rate.

The live application deliberately does not run `seed_reference_data` on
every start. Before applying the expanded reference seed to an existing
persistent DB, obtain a verified backup, rehearse on an isolated copy and
review effects on existing source-owned metadata. A new approved initial
bootstrap will include these additional rows automatically; an existing
database requires a separately reviewed operator import. The original
minimum baseline pairs remain the startup readiness threshold so this
catalog expansion does not force older retained DBs offline prematurely.

## Existing-category quantity adjustments (PR-21B)

Re-planning now accepts **optional** changes to the quantities for already
selected saved budget categories; no category can be added or removed in
this workflow. Each value must be 0.01–100 units per traveler per day with
at most two decimal places. Blank fields keep their existing amounts.

Changes are owner-only and serialized under the same locked scenario/version
guard as travelers and duration. Each new revision captures the category
quantities with no FX rate, fees, merchant data, receipt media or customer
identity. An unchanged post generates no new revision. Earlier PR-21A
revision rows are not retroactively reconstructed: absent JSON category
history denotes **not captured**, not zero usage. The immutable initial FX
observation, original budget reference, provider details and confirmed spend
remain unaffected. The quantity inputs represent consumption assumptions;
they must not be interpreted as fresh retail price observations.

## Versioned budget re-planning (PR-21A)

A saved owner-scoped **budget** may now be explicitly re-planned through
`/saved/scenarios/<id>/replan/` for traveler count (1–20) and an optional
duration (1–365). The first edit records the original plan as revision 0,
then each changed plan as an append-only revision. Concurrent tabs are
checked against the saved scenario's last updated timestamp under a
database lock; stale submissions receive HTTP 409, rather than overwriting
newer changes. Identical submissions create no revision.

This affects planning/day-count interpretation **only**. The original
trusted FX observation, payment-adjusted spending baseline, category
assumptions, account owner, re-check history and confirmed spending
cannot be modified by this route. A 20-edit cap bounds storage growth.
The feature does not provide category-value editing or change a fixed
saved-trip date; those require separately reviewed product semantics.

## First Render PostgreSQL deployment without shell access

**Why the current deployment is blocked:** the deployed app requires a PostgreSQL
`DATABASE_URL` and a complete seed catalog, but a brand-new database has neither
tables nor seed rows. On Render Free, web services have no interactive SSH/shell
and their local SQLite data disappears on redeploy, restart or spin-down.
Never redirect the existing app to another project's database and never treat
a successful fresh seed as proof that previous user data was preserved.

The web start script now supports **a reviewed one-time installation only**:

1. Before changing the live service, inspect whether any old demo accounts,
   budgets, confirmed spending or media need preservation. On Render Free
   there is no supported live shell, so if such data matters, do **not**
   redeploy or change `DATABASE_URL` until you have a separately reviewed
   extraction/migration procedure. Avoid copying the other app's PostgreSQL.
2. Provision a *separate, private PostgreSQL database* with appropriate backup
   and retention. A free Render PostgreSQL database is **not suitable for
   production**: it expires after 30 days, has no managed backups, and each
   workspace permits only one active free database. The current workspace's
   free database is allocated to another service. Choosing any paid resource
   requires the owner's explicit cost approval.
3. Configure the existing web service's `DATABASE_URL` through Render
   Environment Variables / a managed connection reference **without placing
   the URL or credentials in git or command output**. Preserve existing
   `APP_ENV=demo`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
   `DJANGO_HTTPS_MODE` and other settings. Never rotate the secret key during
   migration without a session/account impact review.
4. Only after verifying that the target PostgreSQL is **brand-new and
   intentionally empty** and that any original user data has been dealt with,
   set `RENDER_BOOTSTRAP_EMPTY_POSTGRES=true` and
   `RENDER_BOOTSTRAP_APPROVED_SHA=<exact full 40-character commit to deploy>`
   in the Render service. The running commit must equal this SHA as
   `RENDER_GIT_COMMIT`. This bootstrap is **only allowed in demo/preview**,
   never production.
5. Deploy that exact approved commit. The startup migrates, verifies a
   reachable PostgreSQL with current migrations, checks the catalog, and
   **atomically seeds only if all product-managed tables and auth users are
   empty**. A failed story/city seed rolls back the reference catalog as well,
   and PostgreSQL advisory locking serializes concurrent bootstrap attempts.
   A partial database or existing users block seeding. Existing complete
   catalogs never get rewritten. Startup then runs the normal catalog gate
   and Gunicorn. Follow live logs, `/health/live/`,
   `/health/ready/` and `/health/revision/`.
6. **Immediately remove both bootstrap environment variables** after the
   first successful deployment, and verify a subsequent normal restart
   and separate deploy using a disposable owner-scoped test record. Never
   leave an opt-in enabled indefinitely: an unexpectedly empty database on
   the *same* pinned release might be repopulated and hide data loss.
   Verify backup/restore, exact live SHA, data retention and rollback
   separately before certifying production.

Without the bootstrap variables, startup behavior is **unchanged**: it
migrates and performs the read-only catalog check; missing or partial data
fails closed. The one-time bootstrap is an installation mechanism, **not a
database migration/retention guarantee**, and does not by itself justify a
deployment of this specific Render service.

## Reference data initial bootstrap and startup gate (PR-03)

The Render web start command runs migrations and a **read-only reference-catalog
check**; it no longer seeds the database on every restart. A new empty database
therefore **fails closed** after schema creation instead of being silently
populated and hiding data-loss incidents. Lack of reference data is not proof
of data loss, but must be investigated before activating account writes.

Only after an operator verifies a **new isolated database with no existing
user or application records**, and has documented a backup/recovery and cutover
plan, run the following once with web traffic stopped:

```bash
bash scripts/render-initial-bootstrap.sh
```

The script migrates, verifies that there are **no existing auth users** and that
*all managed product-owned model tables* are empty (without misclassifying built-in
Django permissions as user data), runs the explicit seed commands and verifies baseline
country/currency relationships. It refuses initial seeding when any app record
already exists; it neither deletes records nor bypasses an incomplete catalog.
A partially populated target must be reviewed or restored, never automatically
reseeded. Run ingestion/update commands on their own reviewed schedule later;
they are not an application process startup concern.

The ordinary deployed startup still applies schema migrations because the
current Render free service does not use a separately verified release-phase
migration job. Move migrations to an approved single-writer release step when
the hosting setup supports it; do not confuse the absence of repeated seeds
with a proof of data durability.

## Opt-in scheduled scenario notification delivery (PR-06)

The generation service and management command already deduplicate owner-scoped
in-app messages. The reviewed scheduler entrypoint is deliberately **not**
activated by this PR; it must not run against the existing ephemeral demo.

Once a durable PostgreSQL deployment, recoverability, seed readiness and
notification preference ownership are verified, the operator may configure a
separate scheduler job using the same reviewed code SHA and environment,
with this command:

```bash
SCENARIO_NOTIFICATIONS_SCHEDULER_APPROVED=true \
  bash scripts/render-notification-job.sh
```

The script requires the exact approval string `true`, then runs the
credential-free PostgreSQL/migration audit and read-only reference catalog
check **before** `deliver_scenario_notifications`. Missing approval,
SQLite, unavailable PostgreSQL, pending migrations or missing baseline
reference pairs aborts without generating notifications. Approval is an
operational decision documented separately; it is **not** automatically
granted by CI and must not be inferred merely from a configured DATABASE_URL.

Deploying a Render Cron Job creates a separate billed infrastructure
resource and requires shared, approved environment configuration. **No cron
service, schedule, credentials or billing changes are created by this PR.**
Once separately authorized, verify exact deployed SHA, scheduled execution,
one enabled disposable pre-trip message, retry deduplication, failure
visibility and timezone cadence. Do not claim "automated delivery" until
a real scheduled run has completed successfully.

### Responsive historical FX table QA

The 320px / 200% text Chromium QA check previously reported horizontal
overflow inside the historical rate observations. Narrow layouts now stack
the semantic table rows, adding explicit Date/Rate/Source labels without
discarding observations. Wide layouts keep their tabular presentation.
This is independent of price seeding; verify it in the full browser matrix.

## Read-only strict city coverage gate (PR-16)

The existing `report_city_coverage` remains a read-only maintenance report,
not an affordability score. Operators can now explicitly require direct,
fresh core-category evidence without allowing a national fallback to count as
a city-specific observation:

```bash
python manage.py report_city_coverage --strict
python manage.py report_city_coverage --country CH --city zurich \
  --strict --min-direct-core 1 --json
```

`--strict` requires **4/4 fresh direct core categories by default**, and
fails with a nonzero exit code for any scoped city below that threshold or
with a provenance gap. `--min-direct-core` permits an explicitly weaker
operator threshold (1–4), for example reviewing cities that have only their
fare. The default existing report and JSON format
are unchanged. This cannot validate whether source tariffs change tomorrow,
and is not a deployment/startup prerequisite until city coverage targets and
freshness ownership are agreed. An unreviewed missing source must not be
invented to satisfy the gate.

## Reviewed payment guidance

`seed_reference_data` covers 31 countries, each with its currency and one city (Finland has
two). `seed_destination_context` adds payment guidance for them. Both commands are idempotent
and never replace a payment profile that was reviewed later than the seeded one.

The guidance was read **through indexed search excerpts of official pages, not the full
pages**, so open each stored source link once before importing these rows into a persistent
database. The Paris fare from RATP needs the same check. Tipping stays empty where no official
page supported it.

## Everyday prices twice a year

Coffee, meals, groceries, city fares and Big Macs live in two files under `apps/culture/data/`
([ADR-034](09_ADR_LOG.md)). Updating a filled database removes the prices of Numbeo by itself
(migration `culture.0013`); then run `seed_destination_context` to load the new ones.
On Render without a console, set `RENDER_LOAD_RELEASE_DATA=true` once and leave it: the first
start of each release then loads its facts ([ADR-039](09_ADR_LOG.md), [ADR-053](09_ADR_LOG.md)).

To refresh them:

1. Read the terms of each source again. Take nothing from a source that forbids commercial
   reuse or automatic reading, and nothing whose terms are unclear.
2. Download the files named in `RAW_FILES` of `scripts/build_everyday_prices.py` into one folder. The
   script never downloads anything. Months and file numbers in it are written by hand: update
   them. `us.csv` is typed by hand from the page in `RAW_FILES`, four rows with their months,
   because that office refuses scripts. The Mexican files are saved with the export button of their page.
   `gb_quotes.csv` is the newest file of price quotes on the page of that name; London is region 2, North West England 9 and Scotland 12.
   There are two Mexican files, one saved for Mexico City (01) and one for Cancún (48).
3. Run the script and read the changed numbers. It stops when a pack changed its size.
4. Check the fares in `everyday_reviewed.json` by hand and set their `checked` date.
5. Open the page of each central bank in `cash.json`. Correct the notes and coins that changed and set `checked`.
6. Try the sources that were unreachable, listed as gaps: Denmark and Italy (connection
   closed) and the Korean file of shop prices (download it in a browser).
7. Run `seed_destination_context`, then `report_city_coverage`. Every missing price must have a reason.

Do not read Numbeo by script and do not take prices from it.

## Pay for the working-time list once a year

The OECD adds a year of wages each summer. Read its terms again, download the two files named in
`RAW_FILES` of `scripts/build_hourly_pay.py` into one folder and run the script. Read what changed,
look again at the countries in `gaps` ([ADR-037](09_ADR_LOG.md)), then run the tests: they stop on
pay that jumps between two years. No database command is needed.

## Museum, taxi and hotel prices once a year

A new installation gets them from `seed_destination_context`. An installation that already
runs needs one command after a release that changes the file:

```bash
python manage.py sync_visitor_prices
python manage.py report_city_coverage
```

The second command also lists every missing price with its reason. Prices age like all
others and disappear from the pages when they are too old, so read the source pages again
every autumn. Known changes: Denmark's taxi maximum and Madrid's tariff in 2027, the
Sydney museum in February 2027, Singapore taxis in March 2027 and the London museum in
April 2027.

## Guarded economic-context scheduled ingestion (PR-07)

The World Bank and Eurostat ingestion command already validates
all external responses **before** its database transaction. For scheduled
runs only, use the new `--require-observations` flag so a successful-but-empty
provider result does not silently count as a completed refresh. This flag
raises a nonzero error before any writes if zero normalized observations are
returned; manual exploratory `--dry-run` still permits empty coverage.

After explicit operator approval of provider licensing, request volume,
freshness expectations and verified PostgreSQL durability, a scheduler may
invoke (example for World Bank, **not activated by this PR**):

```bash
ECONOMIC_CONTEXT_SCHEDULER_APPROVED=true ECONOMIC_SYNC_SOURCE=world_bank \
  bash scripts/render-economic-sync-job.sh
```

The script refuses an absent approval, requires explicit allow-listed provider
selection, verifies PostgreSQL and the reference catalog, then runs the
existing ingestion through the strict nonempty gate. The supported provider
choices are `world_bank`, `eurostat`, `all`; broad `all` sweeps
require separate operational review because of source coverage/volume. It
creates **no Render Cron Job**, subscription, credentials or billing changes.
Actual automated freshness is unverified until a real scheduled execution
and audit trail exist.

## Turn on measurement and the privacy contact

1. Create your own account on the site first. Whoever holds the name can read the totals.
2. Set `PRODUCT_MEASUREMENT_ENABLED=true`, `PRODUCT_MEASUREMENT_READERS=<that username>` and `PRIVACY_CONTACT=<an address for questions about data>`, then deploy.
3. Read `/privacy/` on the live site. It must match what you do; add your company's details if the law of your country asks for them. We are not lawyers.
4. Press "Do not count me" there in your own browsers, so that your visits stay out of the numbers.
5. Open `/measurement/`. Everyone else gets "not found".

## Travel warnings before every release

`apps/countries/travel_notice.py` holds what the product says about a country at war. Open the
official page it links, compare the wording and update both dates. If the advice has been
lifted, remove the entry: the warning disappears and the country may be suggested again.

An installation that already runs gets a new country from the ordinary seeds, once:

```bash
python manage.py seed_reference_data
python manage.py seed_story_data
python manage.py seed_destination_context
python manage.py check_reference_catalog
```

They create what is missing and do not replace a newer editorial review.

## Work-trip allowances every autumn

The Finnish Tax Administration decides in October or November on the allowances of the next year. Open the decision for the new year on vero.fi, copy the sums of section 13 for our countries and cities and the full domestic sum of section 12 into `apps/culture/data/daily_allowances.json`, and change `year`, `retrieved`, `source_name` and `source_url`. Read section 10 again: the sum has to stay without hotels and transport. Do it before 31 December. After that day the old figures are no longer shown, and "Is it enough?" gives no answer where meals have no price.

## Public holidays every autumn

The holidays are a file in the release. A new installation gets them, together with the
official figures, from `seed_destination_context`. An installation that already runs needs
one command after a release that changes the file:

```bash
python manage.py sync_public_holidays --dry-run
python manage.py sync_public_holidays
```

**In October**, when most countries have announced the next year, rebuild the file in a separate
environment, review the difference and compare a few countries with their official pages:

```bash
pip install holidays
python scripts/build_public_holidays.py --years 2027 2028 --retrieved 2027-10-12
```

The dates of 2027 for the United Arab Emirates depend on the moon and are marked. Rebuild the
file again once they are announced.

A scheduled run is only a reminder. It contacts no other service, keeps the rows that are
stored and fails with the names of the countries that have no list yet:

```bash
HOLIDAY_SYNC_SCHEDULER_APPROVED=true bash scripts/render-holiday-sync-job.sh
```

No scheduled task has been created on Render.

## Background job completion telemetry (PR-09)

The three approved *Django management commands* now produce a single structured
`background_job_result` event per completed execution under the
`cultural_currency.jobs` logger. The payload is intentionally limited to:
`job` (`scenario_notifications`, `economic_context`, or `public_holidays`),
`outcome`, `duration_ms`, `dry_run`, optional aggregate
`records_processed/created/updated/retired`, and fixed `error_code=job_failed`
on failure. No owner IDs, scenario details, input amounts, URL/credentials,
provider error text, raw observations or exception tracebacks are included.

For ingestion, `dry_run=true` indicates **rolled-back would-be write counts**,
not persisted changes. Notification `records_processed` counts **newly created
in-app deliveries**, not evaluated preferences. Holiday
`records_processed` counts fetched country/year scopes.

Command outputs and return codes remain unchanged, and exceptions still
propagate to the scheduler. These events can be used by an operator to
monitor jobs **after real jobs are activated**. They do not prove cadence,
last-success freshness across missed invocations or alerts; those require
an external scheduled-run history/monitor. The guarded shell entrypoints
may refuse a job *before the Django process runs*, in which case these
application lifecycle events are correctly absent; inspect scheduler
exit status and job logs as well.

## Recovery-email outbound SMTP safety (PR-17 prerequisite)

Email verification is disabled unless ACCOUNT_EMAIL_VERIFICATION_ENABLED=true.
When enabled, an explicit HTTPS-only public origin, from-address, SMTP host and
port are required; deployed environments additionally require authenticated
SMTP over TLS. Invalid or partial configuration fails startup, and secret
values are never included in configuration errors.

Verification enrollment is available only after explicitly enabling and
reviewing authenticated SMTP/TLS and an HTTPS public origin. A logged-in user
must re-enter their current password to propose an address. The system
sends a signed 30-minute confirmation URL without storing raw token text.
GET displays an owner-scoped confirmation screen **without modifying** the
email identity; POST with CSRF verifies it atomically. The nonce rotates
on each request and on confirmation; replay/expired/foreign tokens fail.
A per-account cooldown limits resend abuse. SMTP/database failures do not
return provider error details. A failed delivery rolls back the pending
identity change. No actual email is sent by simply loading the settings.

**Still not enabled by this PR:** forgotten-password reset, automatic
signup email collection, background email reminders, or live SMTP
configuration. Historical auth.User.email is never automatically trusted.

## Authentication attempt throttling (PR-19)

Login uses two bounded cache-backed buckets: at most **8 failed attempts
per username** and **40 failed attempts per server-visible client address**
over a fixed 15-minute window. A valid sign-in clears the username counter
but preserves the client-level spraying budget. Signup counts **12 POST
attempts per client** in the same window before returning HTTP 429.
These counters store only salted-HMAC key digests, never raw identities,
passwords or source addresses. All counters and reads fail closed with
HTTP 503 if the cache cannot be verified.

The application uses trusted `REMOTE_ADDR`, **not user-controlled
`X-Forwarded-For`**. Operators must verify their proxy correctly sets
the server-visible client address, or the client-level budget can be
shared across many users behind a reverse proxy. A distributed deployment
must use one shared Redis cache rather than per-process local memory.
Thresholds are defensive controls, not proof of protection against
distributed attempts; monitor recurring HTTP 429/503 without logging
credentials. CSRF, password policy, session security and email-verified
reset semantics remain independent controls. Do not activate on the
old hosted Render demo without certified durable PostgreSQL and cache
topology.

## Verified-email forgotten password reset (PR-18)

Forgotten-password recovery is **disabled unless** the existing
`ACCOUNT_EMAIL_VERIFICATION_ENABLED` configuration is explicitly enabled
with authenticated SMTP/TLS and an HTTPS public origin. Only
`VerifiedRecoveryEmail` rows with `verified_at` can receive a reset link.
Neither the legacy `auth.User.email` value nor a pending unverified
enrollment grants reset access.

Reset tokens use Django's password-rotation token semantics, now additionally
bound to the verified email identity and nonce. They expire after **30
minutes**; changing the password or the verified recovery address
invalidates existing links. POST completion uses standard Django password
validators, a row lock, and normal CSRF protection. User/account existence
and mail-provider failures produce the same generic request-page outcome;
address-specific 5-minute and client-specific brief cache cooldowns limit
abusive mail requests. Cache outages fail closed.

Both the confirmation path and signed verification path are redacted in
application access logs. Recovery pages use `Cache-Control: no-store` and
`Referrer-Policy: same-origin`: other sites never see the address, and the
forms still pass the CSRF check, which `no-referrer` breaks in real browsers. This does **not** certify reverse proxy/CDN
logs; configure their access path redaction independently before enabling
outbound mail. Confirm a disposable verified email end-to-end with real SMTP
and delivery logs without publishing full reset links.

This PR does **not** automatically enroll email at signup, import old
addresses, activate SMTP in Render, or modify deployed account records.

## Recovery email identity foundation (PR-18, NOT activated)

`VerifiedRecoveryEmail` is a separate owner-scoped data model to support
future verified forgotten-password recovery without treating historical
`auth.User.email` as trusted. A verified identity requires explicit
`verified_at`, and case-insensitive uniqueness applies only after
verification; multiple pending claims cannot reserve someone else's
contact address permanently.

This PR is **schema-only**, creates no email delivery backend, user-facing
verification route, signup requirement or reset token. No existing
`auth.User.email` values are migrated or declared verified. Admins must
not set `verified_at` without separately validated ownership evidence.
Never enable password reset on pending/unverified addresses. A subsequent
PR must provide secure opt-in confirmation, bounded signed tokens, sender
authentication, per-address anti-abuse controls, no user enumeration, and
safe delivery/failure testing before recovery becomes available.

## Authenticated password change (PR-17 foundation)

Users may now rotate their password from `/accounts/profile/` via
Django's standard `PasswordChangeView`. This requires an authenticated
session, current password and Django's normal password validators. Success
updates the current session authentication hash and does not change saved
financial data; the form uses normal CSRF protection. Confirm invalid old
password, weak replacement, correct rotation, CSRF rejection and current
session continuity in CI.

**Important:** this is **not** email-based forgotten-password recovery.
There is no verified account email or outbound mail delivery in the app yet.
Do not add a reset-by-email endpoint until email ownership, uniqueness,
non-enumeration, safe delivery and abuse prevention are verified.

## Database backup and restore

Before a risky deployment or schema/data migration, produce a PostgreSQL custom-format backup with:

```bash
DATABASE_URL="..." BACKUP_PATH="/secure/path/pre-release.dump" \
  sh scripts/postgres_backup.sh
```

The backup command:

- refuses accidental overwrite unless explicitly authorized;
- validates that `pg_restore` can read the archive;
- writes a SHA-256 sidecar.

Restore only into a **fresh/empty** target database:

```bash
RESTORE_DATABASE_URL="..." \
BACKUP_PATH="/secure/path/pre-release.dump" \
RESTORE_CONFIRM=restore-empty-database \
  sh scripts/postgres_restore.sh
```

Then verify:

```bash
DATABASE_URL="..." python manage.py check --database default
DATABASE_URL="..." python manage.py migrate --check
```

Run application smoke checks before cutover. Keep the old database available until recovery confidence is established.

Do not blindly roll database schema backward after production traffic has used a migration. Prefer roll-forward when safe.

### Disposable relational recovery probe (PR-10)

The PostgreSQL 18.6 integration workflow now creates a **synthetic test-only**
owner with an unusable password, a saved budget, its immutable initial
FX observation and confirmed spending before the custom-format backup.
After restoring into a separate empty target database, it re-runs a
read-only integrity check of ownership, currencies, amounts and relations.

`verify_recovery_fixture` requires `APP_ENV=test` and the explicit
`--confirm-ci-only` flag; an existing fixture is never overwritten.
The synthetic observation represents no real FX provider or customer.
This exercise **does not certify production** storage retention, backup
recency, object recovery, RPO/RTO or actual Render restart/redeploy. Record
those in a separate operator-approved real-environment drill.

## Managed-media recovery

PostgreSQL recovery restores media metadata, not object bytes.

Before claiming operations/recovery certification for a deployment:

1. confirm the production bucket has the intended versioning/retention policy;
2. record the policy/evidence outside application secrets;
3. restore a known managed-media object/version into a safe recovery location;
4. verify its checksum/content and application-facing object name;
   For a specifically restored, published MediaAsset with a recorded
   SHA-256 checksum, run the **read-only byte-level** verification:
   ```bash
   python manage.py verify_media_recovery --asset-id <APPROVED_PUBLISHED_ASSET_ID>
   ```
   This opens the configured Django storage backend, streams up to 64 MiB,
   compares the bytes to the recorded checksum and fails without writing
   anything. The tool prints neither object keys nor storage exceptions.
   A passing test does **not** prove S3 bucket versioning, prior-version
   retention, a successful real restore or unrelated media assets.
5. run:
   ```bash
   python manage.py report_curated_media_coverage --strict
   ```
   against the deployment data where applicable.

A missing optional image must degrade to the intentional no-image state; it must not invalidate conversion truth.

## Exact live revision + health preflight (PR-05)

In addition to the revision-only check, the operator can run a **read-only**
three-endpoint preflight against the exact pinned release SHA:

```bash
python scripts/check_release_smoke.py \
  --url https://cultural-currency-converter-mykola.onrender.com/health/revision/ \
  --expected-sha <APPROVED_FULL_RELEASE_SHA>
```

For a strict production environment expected to provide shared Redis, append
`--require-shared-cache`. The preflight checks full revision equality, process
liveness and DB readiness in order. A degraded or unavailable readiness cannot
be misreported as success. The tool rejects remote non-HTTPS endpoints,
redirects, oversized/non-JSON responses and missing status fields; failure
messages use fixed codes, not provider exception details.

**Scope boundary:** green means revision/HTTP/DB-readiness only. It does not
demonstrate persistent storage, backups, media recovery, real provider
integrations, release governance or successful user journeys. Keep the
disposable-record restart/deploy drill and independent RC smoke below.
Do not automatically deploy, mutate a database or change Render settings
from this preflight.

## Saved trip metadata editing (PR-20)

An authenticated owner can explicitly edit only the **private title and
travel start/end dates** of a saved budget through the account-owned
`/saved/scenarios/<id>/edit/` page. Shopping snapshots can edit the
private title only. The HTML form has CSRF protection and a hidden optimistic
`updated_at` version; stale submissions return HTTP 409 with current values.
Validation errors return 422. Database row locking and a transaction prevent
two concurrent submissions from silently overwriting each other.

Currency pairs, source amount, budget duration/traveller assumptions, fee
profiles, payment-estimate baselines, initial immutable FX observations and
confirmed spends remain untouched. Changing travel dates may alter the
calendar presentation/reminder timing and offline copies must be refreshed
explicitly; it must **never reprice the saved budget** or silently rewrite
a historical observation. Verify ownership, 404 isolation, concurrent edit,
invalid dates and offline out-of-date messaging before production certification.

## RC deployment smoke

After deploying an RC, record the deployment identifier and exact Git SHA, then verify:

1. `/health/live/` returns process liveness;
2. `/health/ready/` confirms the durable database and reports cache state according to its contract;
3. public HTTPS redirect/HSTS/CSP behaviour matches the deployment topology;
4. static assets load from the expected build;
5. the complete user loop succeeds:

```text
Convert
→ Context
→ Budget
→ Save
→ Reopen
→ Re-check
→ Camera
→ Confirm
→ Spend
→ Offline Pack
→ Explore
→ Compare
```

For Camera, verify the upload is explicitly initiated, the extracted amount must be confirmed, and spend requires a separate explicit action.

For Offline Pack, verify the downloaded HTML states that offline data is stored rather than live and opens without network dependencies. For the installed PWA, verify ordinary navigation HTML is absent from Cache Storage before opt-in; explicitly save one trip, open its read-only snapshot offline, change saved scenario state, confirm the copy becomes out of date, refresh it explicitly, and verify removal clears the private cache entry.

For the PWA shell, verify the manifest is installable, the root-scoped service worker precaches only the generic offline shell/public static assets, and an offline navigation to a private Saved/account path resolves to the generic shell rather than a cached private page. Inspect Cache Storage and confirm there is no account/scenario/notification/admin HTML.

For saved scenarios/comparisons, verify reopening never silently refreshes financial values; re-check is a distinct explicit action.

## Optional-capability degradation drill

A release candidate must remain useful when optional systems are disabled or unavailable.

### Runtime text AI

Action:

- disable `AI_RUNTIME_EXPLANATION_ENABLED` or remove the optional provider capability according to deployment config.

Expected:

- conversion, context, budget, Explore and comparison remain deterministic;
- no AI output becomes financial truth;
- supported fallback/error states remain usable.

### Camera

Action:

- disable `AI_CAMERA_EXTRACTION_ENABLED`.

Expected:

- saved budget scenarios remain usable;
- manual confirmed-spend entry remains available;
- no stored scenario state is lost.

### Redis/shared cache

Expected:

- readiness may report degraded cache state according to the documented contract;
- cache-dependent coordination fails open where designed;
- PostgreSQL-backed durable state remains authoritative.

### FX provider

Expected:

- provider errors never fabricate a fresh rate;
- stale fallback is labelled as stale only when the canonical policy permits it;
- with an empty cache, the last rates kept in PostgreSQL answer for up to seven days, each with its own date (ADR-047);
- `prepare_start` runs `warm_last_rates` before the server; a silent rate service prints "Rates read: 0." and does not stop the start (ADR-049);
- after a failure the service is not asked again for 60 seconds;
- provider failure cannot mutate saved immutable observations.

### Destination context/media

Expected:

- optional enrichment/media failure degrades locally;
- the conversion remains intact;
- no city/national fallback becomes silent.

## Incident response

### Database unavailable

1. Treat failed database readiness as a service-impacting incident.
2. Stop unsafe writes/cut traffic according to deployment controls.
3. Establish whether the primary database can be recovered safely.
4. If restore is required, restore into a fresh database using the verified backup path above.
5. Run checks/migration verification and smoke tests.
6. Cut over only after the recovered database is verified.

### AI/provider incident

1. Prefer disabling the optional capability over risking untrusted output.
2. Preserve deterministic application results.
3. Inspect structured provider/error telemetry; do not add raw user financial payloads to logs.
4. Re-enable only after provider behaviour and application validation are verified.

### Managed-media incident

1. Keep application financial surfaces serving without media.
2. Verify object-store version/retention state.
3. Restore known objects independently of PostgreSQL metadata.
4. Run strict media coverage/readiness reporting before declaring recovery complete.

### Bad application release

1. Determine whether the release contains schema/data changes.
2. Prefer a forward fix when production data has already crossed a migration boundary.
3. If application rollback is safe and schema-compatible, redeploy the previous known-good application commit.
4. If database recovery is required, use the fresh-database restore procedure rather than destructive in-place cleanup.

## RPO/RTO evidence

Do not publish aspirational RPO/RTO numbers.

For the actual production deployment, record:

- timestamp of the newest recoverable backup at drill start;
- backup age;
- restore start/end timestamps;
- database verification completion time;
- object-storage restore time where relevant;
- full application-ready time after cutover/smoke.

Only measured values from the real deployment can support an RPO/RTO claim.

## Release evidence completeness contract (PR-12)

`scripts/validate_release_manifest.py` performs an **offline shape and
internal-consistency check** on operator-supplied evidence for one pinned,
40-character release SHA. The evidence object must include the candidate and
actual live SHA, 7 applicable CI lanes and 10 operational gates (enforced
branch protection, zero open P0/P1, durable restart and independent redeploy,
clean database recovery, real media recovery, live identity, full user
journey, provider degradation and offline privacy). Every gate requires its
exact candidate SHA, `status=passed`, and a clean HTTPS evidence URL.

Example:

```bash
python scripts/validate_release_manifest.py \
  --manifest /secure/release-evidence.json \
  --expected-sha <EXACT_FULL_RELEASE_SHA>
```

A successful command reports `evidence_manifest_complete` plus
`production_certification=requires_independent_verification`. It does
**not** authenticate links, access connected services, conduct the checks,
prove retention, or issue certification. Fabricated/obsolete self-attested
evidence must never be treated as a real passed gate. Review the referenced
logs and operator signatures separately. Never commit real private evidence
or credentials to the repository. Any missing or failing gate remains a
release blocker regardless of an otherwise green CI matrix.

## Release evidence record

For every certified release, retain at minimum:

- exact Git SHA;
- PR/release identifier;
- CI run identifiers for Python/PostgreSQL/frontend/browser gates;
- P0/P1 issue query snapshot;
- deployment identifier;
- backup identifier/checksum and creation time;
- clean-restore result;
- object-storage version/restore evidence;
- RC smoke result;
- measured RPO/RTO drill values when claimed;
- any accepted exceptions with owner and follow-up.

If a required item is unavailable, mark certification **pending** rather than inferring success.
