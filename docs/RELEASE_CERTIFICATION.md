# Release Certification Scorecard

This document records what can be demonstrated for the current web product and what still requires deployment-specific evidence.

The core functional roadmap is shipped, including signed trusted Budget and Destination Comparison AI. Three scoped items are **not** fully implemented and are not claimed: user-chosen covers in #20 (automatic landmark covers are shipped), voice in #33 beyond dictating one conversion phrase, and the native widget half of #37 (in-app quick actions and PWA shortcuts exist). None of them blocks certification, which is therefore a **release-evidence exercise** rather than a feature-development phase.

## Candidate baseline

- Feature-complete master before the final certification pass: `495ce394d6fa31148d173039859c699fd2892cae`.
- Final certification implementation merge (#217) produced `650d07729b8ed91c9380394d2ed4ad6e478b0dca` before the later frontend-completeness work.
- Historical media/provenance completion PR #224 passed its full required matrix on head `39fa79deb5081a9754a1869ecdd6ebfbec99d44e` and merged to `master` as `e2131f1a66bee66498395ee7fba2c2c1058ce291`.
- The **actual release/deployment SHA must be recorded in immutable release evidence outside this self-referential source file**. Do not try to hard-code this file's own containing commit as "the final SHA"; any such edit creates a new SHA.
- Repository issue snapshot checked on **2026-10-03**: **0 open issues, 0 open P0, 0 open P1**.
- Repository hygiene snapshot checked on **2026-10-03**: **0 TODO and 0 FIXME code-search hits**.
- Final P0/P1 query must be repeated immediately before release.

### Current blocker evidence — 2026-12-22 (not a certification)

A fresh GitHub query on December 22 found **two open P1 issues**:

- [#268 — Enforce required CI and review protections on master](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/268): still open; passing CI is not yet an enforced merge policy.
- [#302 — Verify Render data persistence](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/302): initial migrations repeat on each deploy, so saved user data may not survive a restart.

[#266](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/266) was closed on October 10, but the scheduled "Production deployment drift" workflow still failed on December 22 with `revision_mismatch`: the live site did not run the current `master`. Two non-P1 issues are also open: [#298](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/298) (PostgreSQL CI image rate limit) and [#291](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/291) (UX roadmap).

**Current gate outcome: P1 = 2; final production 100/100 = BLOCKED.**

### Superseded blocker evidence — 2026-10-08

The October 3 issue snapshot above is **historical and superseded**, not a
current zero-P1 result. A fresh GitHub query on October 8 found **two open P1
issues** and no additional open issues:

- [#266 — Restore Render auto-deploy and certify live revision](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/266): the Render service's latest **live** deployment was still `93dda21f238e9ed942ac58131487dbb442a083f2` (created October 3), while reviewed `master` had advanced. The actual Render auto-deploy trigger and readiness health path also differed from `render.yaml`. The cause and deployment recovery evidence remain unresolved.
- [#268 — Enforce required CI and review protections on master](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/268): GitHub reported `master.protected=false`, required status enforcement `off`, and no required checks. Passing CI is not yet an enforced merge policy.

**Gate outcome on that date: P1 = 2, BLOCKED.**
This is a timestamped external-state snapshot. It must be queried again
immediately before release, and no future Git commit or README claim can
substitute for verified Render live-SHA evidence, enforced branch policy,
operational smoke and recoverability checks. The green CI matrix validates
source code; it does not establish deployment of that code.

Green evidence from a commit other than the final candidate SHA is background evidence only.

### Repository CI evidence before certification merge

The final certification implementation branch head `71b54988da10fe163a9f90413d95ead1ecc90e28` completed the following green matrix before PR #217 merged:

- Required merge quality: run `37096108372` — success, including Python 3.13 required, PostgreSQL 18.6 required, Frontend required and Chromium required.
- Python quality: run `37096108424` — success on Python 3.13, Python 3.14 and PostgreSQL 18.6 / Python 3.13.
- Browser quality: run `37096108390` — success on Chromium full, Firefox smoke and WebKit smoke.
- Frontend quality: run `37096108364` — success.
- Converter primitive preview: run `37096108434` — success.
- Quiet Atlas shell preview: run `37096108375` — success.

Post-merge `master` quality for PR #217 also completed successfully on Python/PostgreSQL, Frontend, Chromium full, Firefox smoke and WebKit smoke.

The later PR #224 head completed Required merge quality, Python quality, Frontend quality, Chromium/Firefox/WebKit Browser quality, Converter primitive preview and Quiet Atlas shell preview successfully before merge. The merge commit itself does not have a separate duplicate workflow run, so the PR-head evidence remains the exact code-quality evidence for that change set.

## Repository-side scorecard

| Category | Repository evidence | Status |
| --- | --- | --- |
| Financial correctness | Decimal domain contracts, canonical FX/conversion paths, budget/comparison invariants, Python/PostgreSQL suites | Candidate evidence available |
| Trust / provenance | effective-date/provider semantics, reviewed destination context, explicit city/national fallback, media/data provenance | Candidate evidence available |
| Reliability | provider-failure tests, deterministic fallback, shared-cache semantics, browser interaction recovery | Candidate evidence available |
| Security | signed tokens, owner scoping, CSRF/CSP/deploy checks, upload normalization, dependency audit | Candidate evidence available |
| Accessibility | axe, keyboard, focus, reflow, reduced-motion, forced-colors, touch-target/browser checks | Candidate evidence available |
| Core UX | full Chromium flows plus Firefox/WebKit smoke; canonical re-entry/re-check semantics | Candidate evidence available |
| City/context quality | canonical city contract, freshness/provenance checks and coverage reporting | Candidate evidence available |
| AI boundaries | conversion/Explore/Budget/Comparison grounded packets, strict validation, deterministic fallback, no financial recalculation | Candidate evidence available |
| Camera privacy boundary | real browser upload through sanitizer, signed candidate confirmation and separate spend handoff using a test-only extractor | Candidate evidence available |
| Offline semantics | server tests plus browser download/open/self-contained HTML and stored-not-live assertions | Candidate evidence available |
| PWA privacy boundary | server manifest/worker/icon tests plus full-Chromium registration, Cache Storage inspection and offline private-route fallback | Candidate evidence available |
| Performance | deterministic bundle/request/query/layout budgets | Candidate evidence available |
| Database recovery | executable PostgreSQL backup → fresh restore → verification CI drill | Candidate evidence available |
| Documentation | canonical architecture/quality/integration docs plus release runbook | Candidate evidence available |

## Deployment-side evidence still required

A read-only Render audit on **2026-10-03** previously proved that the hosted service could lag materially behind `master`. That exact old-deploy observation is intentionally not treated as timeless release evidence. Deployment truth must be re-read from Render for the current release attempt and recorded outside this self-referential source file together with the deployed commit/deploy ID.

The following cannot be honestly certified from repository CI alone:

| Evidence | Why it is deployment-specific | Required proof |
| --- | --- | --- |
| Production backup schedule/retention | CI creates an isolated test backup, not the operator's real schedule | backup policy plus a current recoverable backup |
| Measured RPO/RTO | depends on real backup age, database size, infrastructure and cutover | timed recovery drill |
| Managed-media object recovery | CI validates application media contracts but not the production bucket's retained object versions | versioning/retention evidence + restore of a known object/version |
| RC infrastructure smoke | depends on deployed networking, TLS/proxy, database/cache/object store and provider configuration | execute the release runbook against the RC |
| Live revision and auto-deploy integrity | GitHub tests cannot prove that Render runs the candidate SHA or follows the intended trigger/readiness policy | make the drift monitor pass, confirm exact live SHA and run the fail-closed revision verifier |
| Enforced source release gate | a passing `Required merge quality` check is advisory while `master` is unprotected | close [#268](https://github.com/MykolaDotsenko/cultural-currency-converter/issues/268); verify branch rules deny direct pushes and failing merges |
| Real provider reachability | CI intentionally avoids depending on public/live providers for deterministic acceptance | bounded RC/provider smoke without changing deterministic truth semantics |

Until those items are recorded, the correct release state is:

> **Repository-side release candidate ready; final production 100/100 certification pending deployed operational evidence.**

## Final RC smoke contract

The deployed release candidate must complete:

```text
Convert → Context → Budget → Save → Reopen → Re-check
→ Camera → Confirm → Spend → Offline Pack → Explore → Compare
```

The smoke is invalid if it bypasses canonical paths, relies on hidden administrative writes, or treats cached/saved values as automatically current.

## Zero-P1 gate

Immediately before release:

1. query open GitHub issues;
2. confirm open `P0` count is zero;
3. confirm open `P1` count is zero;
4. inspect any unlabeled open defect for severity before treating the gate as passed;
5. record the query time and release SHA in release evidence.

An empty tracker is evidence only for tracked known defects, not proof that defects cannot exist.

## Certification rule

Call the current web scope **100/100 certified** only when:

- every applicable CI gate is green on the exact final release SHA;
- final P0/P1 counts are zero;
- the RC smoke succeeds;
- production database recovery evidence is current;
- managed-media recovery evidence is current when managed media is deployed;
- measured RPO/RTO claims, if published, come from an actual timed recovery drill;
- no release exception contradicts a financial, security, privacy, ownership or accessibility invariant.

Do not round a pending operational category up to 100.
