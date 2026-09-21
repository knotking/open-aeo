# Changelog

All notable changes to this project are documented here. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); this project doesn't yet
follow strict [SemVer](https://semver.org/) guarantees (pre-1.0, no external API
consumers), but version bumps are still meaningful: patch for fixes, minor for new
backwards-compatible capability, major reserved for an eventual 1.0.

## [Unreleased]

### Changed

- **No credential UI when running locally** — a local launch
  (`OPEN_AEO_REQUIRE_API_KEY` unset/false) has no login and no user to pick, so
  the header no longer offers either: the "Acting as" user dropdown is gone from
  `IdentitySwitcher` (the backend resolves its own bootstrap user —
  `core/identity.py`) and `AccountMenu` renders nothing until an API key is
  actually held, instead of a "Log in" link opening an email/password form for
  credentials that don't exist locally. The active-team dropdown stays. Nothing
  changes for a real deployment: `LoginGate` still blocks the app until login,
  and the signed-in account strip (email / show key / log out) is unchanged —
  both paths verified live against a running backend.

## [0.6.0] - 2026-08-09

### Added

- **Positioning & Messaging + real staleness detection** — Phase 3 of the
  architecture plan: a third, explicitly-triggered ADK pipeline
  (`backend/open_aeo/agent/positioning_agent.py`, 1 stage) that synthesizes a
  property's Grounding Loop data (ICPs/personas, competitive signals, Voice of
  Customer) into a value proposition and evidence-grounded differentiation
  points/messaging pillars. The trigger 400s (not a 202 that quietly produces
  nothing) if the property has no Grounding Loop data yet. Verified live: every
  differentiation point and messaging pillar cited real, specific seeded
  evidence — no fabricated claims.
  - **The actual mechanism this phase was about**: a new general-purpose
    `CoreChangeLog` table records every write to an ICP/Persona/
    CompetitiveSignal/VoiceOfCustomerSummary (same DB transaction as the write
    itself). A `Positioning` doc stores the change-log high-water mark it was
    generated at, and computes `is_stale` at read time by comparing that
    against the property's current mark — never a persisted status column
    that could drift out of sync. Verified live against a running server:
    adding one new `Icp` flipped an existing Positioning's `is_stale` to
    `true` with zero new writes.
  - New Core entities, all additive: `PositioningRun`, `Positioning`,
    `CoreChangeLog`.
  - New API surface: `/api/properties/{public_id}/positioning` (trigger +
    reads, including `/history` for prior versions).
  - New **Positioning** tab, gated behind Audience having real data.
  - Deliberately out of scope: cascading staleness beyond Positioning itself
    (nothing downstream — Content Production — exists yet to cascade to; the
    `CoreChangeLog` primitive is built to be reused there later, not
    reinvented). Full rationale in
    [`docs/positioning-and-staleness.md`](docs/positioning-and-staleness.md).

### Documentation

- New `docs/positioning-and-staleness.md` — the Positioning pipeline's full
  spec, the `CoreChangeLog`/staleness design, and an explicit note that it's a
  different mechanism from `core/drift.py`'s pre-existing scan-drift panel
  (unrelated, easy-to-confuse names).
- `docs/plan/architecture-plan.md` — Phase 3 marked built in the TBD section.
- `docs/overview/README.md` — scope table, architecture diagram,
  functional-requirements summary, and "Where to go next" table updated for
  three agent domains.
- Root `README.md` — "What's built" table, workflow lifecycle line +
  paragraph, architecture diagram, repo layout, and documentation map all
  updated for the Positioning tab.

### Migration note

No `backend/data/open-aeo.db` reset required — all three new tables
(`positioning_runs`, `positionings`, `core_change_log`) are pure additions (no
existing table's columns changed), so `Base.metadata.create_all()` picks them
up on next backend startup without touching existing data. Same as `0.5.0`.

### Test coverage

355 backend tests passing (32 new this release), 0 failing — no regressions.
Manual verification: a real pipeline run against seeded Grounding Loop data
confirmed every generated differentiation point and messaging pillar cited
real, specific evidence with no fabrication, and confirmed `is_stale` flips
correctly against a live, running server with zero mocking.

## [0.5.0] - 2026-08-08

### Added

- **The Grounding Loop** — Phase 2 of the architecture plan: a second,
  explicitly-triggered agent pipeline (`backend/open_aeo/agent/research_agent.py`,
  4 ADK stages) alongside the AEO Agent, populating the Core with real,
  evidence-backed market/audience data instead of LLM speculation:
  - `target_audience_agent` infers ICP segments and personas from the audited
    domain's own crawled content plus this property's past recommendation
    history — writes via direct Core tool calls (`write_icp`/`write_persona`),
    same contract as the AEO Agent's recommendation writer.
  - `competitive_signal_agent` gathers a named competitor's own self-positioning
    (real homepage fetch) and existing head-to-head comparison content (Google
    Custom Search), plus a deterministic rollup of how often that competitor
    already shows up in this property's own citation-check history. Writes
    nothing when the evidence doesn't support a signal — confirmed live: no
    fabricated competitive signals get written when a search turns up empty.
  - `voice_of_customer_agent` synthesizes the AEO Agent's own already-collected
    Reddit mentions into a sentiment/theme rollup — no new external data source.
  - New Core entities, all additive: `ResearchRun`, `Icp`, `Persona`,
    `CompetitiveSignal`, `VoiceOfCustomerSummary`.
  - New API surface: `/api/properties/{public_id}/research` (trigger + reads).
  - New **Audience** tab in the property workspace.
  - Deliberately out of scope: **Win/Loss** (no CRM/sales-tool integration
    exists to source it honestly) and a **dedicated Voice-of-Customer ingestion
    pipeline** (no review-platform credential exists; VoC reuses the AEO Agent's
    existing Reddit data instead). Full rationale in
    [`docs/grounding-loop.md`](docs/grounding-loop.md).
  - `_site_fetch.py` extracted from `technical_scan.py` as a shared, domain-
    agnostic site-fetch helper, reused by both `technical_scan.py` (the audited
    domain) and the new `competitor_research.py` (a competitor's domain) — one
    implementation instead of a copy.

### Fixed

- Audience tab wasn't refreshing once a triggered research run actually
  finished — `useResearchRuns` polled the run to completion, but nothing told
  the audience/competitive-signal/voice-of-customer queries to refetch, so the
  tab kept showing its pre-run empty state even though the pipeline had
  written real data. Now invalidates those queries on the same
  running-to-completed transition `PropertyWorkspacePage.tsx` already handles
  for the Scan tab.

### Documentation

- New `docs/grounding-loop.md` — the Grounding Loop's full specification:
  pipeline stages, data model (ERD), API surface, and the explicit scope cuts
  above.
- `docs/plan/architecture-plan.md` — Phase 2 marked built in the TBD section,
  with the same scope-cut caveats.
- `docs/overview/README.md` — scope table, architecture diagram, and
  functional-requirements summary updated for two agent domains instead of one.
- Root `README.md` — "What's built" table, workflow description, architecture
  diagram, and documentation map all updated for the Audience tab and the
  Grounding Loop.

### Migration note

No `backend/data/open-aeo.db` reset required this time — all five new tables
are pure additions (no existing table's columns changed), so
`Base.metadata.create_all()` picks them up on next backend startup without
touching existing data.

## [0.4.0] - 2026-08-01

### Added

- **The Audit Framework is 80/80 real now** — every remaining stubbed check
  (was 48/80 real at `0.3.0`) has a genuine implementation:
  - `knowledge_graph_client.py` — Wikidata/Wikipedia entity-presence checks via
    their free, keyless public APIs, preferring a site-declared `sameAs` link
    over a name-based guess (a bare name match alone isn't trustworthy — too
    many companies share a name with something unrelated).
  - `github_client.py` — developer-community-presence via GitHub's REST API,
    works keyless (`GITHUB_TOKEN` optional, just raises the rate limit).
  - `performance_analyzer.py` — Core Web Vitals and render-blocking-resources
    via Google PageSpeed Insights (`GOOGLE_PAGESPEED_API_KEY` required in
    practice — its anonymous quota turned out to be 0 requests/day, not just
    low).
  - `embedding_similarity.py` — answer-conciseness and content-originality via
    Gemini embeddings (`gemini-embedding-001`).
  - `entity_extractor.py` — brand-name consistency, topical-coverage breadth,
    and contextual cross-linking via a local spaCy NER model, no API key.
  - `search_api.py` — the last 7 checks (knowledge panel presence, directory
    presence, backlinks, citation diversity, forums, reviews, press) via
    Google Custom Search + Knowledge Graph Search — turned out to need only
    free-tier credentials (`GOOGLE_CSE_API_KEY`/`GOOGLE_CSE_CX`), not a paid
    SERP subscription.
  - `llm_classifier.py`'s 7 remaining Full-tier checks — 6 batched into one
    Gemini call, plus a separate `reddit_sentiment` check fed real Reddit
    mention text (dispatched after `reddit_client` runs, since it depends on
    that data).
  - A real multi-page crawler (`crawler.py`'s `crawl_site_graph`/
    `run_multipage_checks`) — URL frontier, sitemap parsing (including
    sitemap-index files), redirect-chain tracking, an actual internal link
    graph — replacing 8 checks that used to be flatly stubbed.
  - `js_renderer.py` — `js_render_content_parity` and `mobile_responsiveness`
    via a real headless Chromium browser (Playwright), run inside a
    `ThreadPoolExecutor` worker thread so its sync API doesn't collide with
    the asyncio event loop the agent pipeline sometimes runs on.
- Registration-only onboarding: `POST /api/properties` now genuinely just
  registers a property and fetches its site metadata (title, description,
  favicon) — no scan triggered, no scan options on Project Setup. Triggering
  a scan is now exclusively a Scans-tab action.
- New optional env vars: `GITHUB_TOKEN`, `GOOGLE_PAGESPEED_API_KEY`,
  `GOOGLE_CSE_API_KEY`, `GOOGLE_CSE_CX`.

### Changed

- AEO-metric stat tiles (Discoverability/Citation rate/Authority) now show a
  sparkline and delta, not just a raw value. Analysis no longer duplicates
  needs-attention (now Recommendations-only, at the top of the backlog) or
  recent-runs/timeline content (redundant with Scans' own run history) — it's
  current-run state plus trends, nothing else.
- Theme toggle: three text buttons ("Light"/"Dark"/"Auto") replaced with a
  compact sun/moon/system-monitor icon control — same `useTheme` hook, same
  three states.
- Terminology cleanup: `DomainSwitcher` → `PropertySwitcher`, and every nav/
  tooltip/doc reference to the selected entity now consistently says
  "property" rather than mixing in "domain" for the same concept. "Domain" is
  kept only where it correctly means the literal field/action (Project
  Setup's registration form).

### Fixed

- **Stale cached identity no longer causes a perpetual 403.** A 403 in this
  app is never a legitimate permission boundary being enforced (there's no
  real auth to enforce one), so the frontend now clears a stale cached
  identity and retries once automatically, instead of requiring a manual
  `localStorage` clear after a dev database reset.
- PageSpeed Insights integration: Lighthouse renamed its
  `render-blocking-resources` audit to `render-blocking-insight` mid-flight —
  `performance_analyzer.py` now checks both names. Also raised the request
  timeout from 25s to 60s after observing PSI's server-side Lighthouse run
  take as long as 90s on a real site.
- Multi-page crawler's orphan-page detection was flagging pages as "orphaned"
  purely because a page-budget-limited crawl hadn't reached them yet, not
  because they were genuinely unreachable — fixed to only count a page as
  orphaned if it was never discovered via *any* link the crawl found, visited
  or not.

### Documentation

- New `docs/blog/README.md` — a narrative account of what's implemented,
  including the real engineering problems solved along the way (the orphan-
  detection false positives, the Playwright/asyncio threading fix).
- `docs/feature/README.md`, `docs/faq/README.md`, `backend/README.md`, root
  `README.md` all updated to reflect 80/80 real checks.
- `docs/implementation/README.md`, `frontend/README.md` updated for the
  `PropertySwitcher` rename.

### Migration note

Same as `0.2.0`/`0.3.0`: no migration tooling exists. This release adds
`spacy`/`en_core_web_sm` and `playwright` (plus a Chromium browser binary,
~250MB) as new backend dependencies — a plain `pip install -e ".[dev]"` won't
pull the browser binary, run `playwright install --with-deps chromium`
separately (the Docker image does this automatically). No database schema
changes.

## [0.3.0] - 2026-07-30

### Changed

- **Left nav restructured again, into a 7-item lifecycle**: Home → Project
  Setup → Scans → Settings → Analysis → Recommendations → Teams, replacing
  `0.2.0`'s two-tab-plus-internal-tab-bar shape. The four domain-scoped items
  (Scans/Settings/Analysis/Recommendations) are now real sidebar links —
  disabled until a domain is selected — rather than a horizontal tab bar
  inside the property workspace. A new header-level domain switcher moves
  between already-registered domains without returning to Home.
- **Scan and Settings split into two separate sidebar items and files**
  (`ScanTab.tsx`/`SettingsTab.tsx`, from the combined `ScanSettingsTab.tsx`):
  Scans is the operational surface (trigger, live status, run history);
  Settings is the persistent-configuration surface (schedule frequency,
  category weight overrides), saved independently.
- **Onboarding promoted to its own always-reachable surface**, Project Setup —
  moved out of Home entirely, which is now a pure cross-property dashboard.
  Project Setup also shows a read-only settings summary for the currently
  selected domain.
- Triggering a scan from Scans **no longer auto-navigates to Analysis** — it
  shows progress inline, right where you clicked. Onboarding a brand-new
  domain still jumps to Analysis, a deliberate first-run exception.
- Discoverability/Citation rate/Authority (the AEO Agent's own metrics) moved
  off the Scans tab's run-history table and into Analysis, as a stat row
  sourced from the latest completed run.
- The Audit Framework's per-scan findings (root cause, business impact,
  how-to-fix, effort, expected score gain) are now shown as a read-only
  section in Recommendations — this UI existed before but had been
  unintentionally orphaned by `0.2.0`'s restructuring; it's wired back in,
  clearly labeled as distinct from the actionable backlog below it.

### Fixed

- **Running-scan progress is now reliable regardless of navigation.** It used
  to be tracked as local component state (`activeRunId`), lost whenever the
  property workspace unmounted — navigate to Settings and back, or even just
  to Home and back, and a running scan's progress bar would silently
  disappear. It's now derived from the same already-polling runs list the run
  history table already used, so it survives navigation and shows up
  regardless of which tab or flow triggered the scan.
- `RunProgress` gained an actual percentage fill bar (`Stage N of 9: ...`)
  above the existing step-by-step list, rather than only the step list.
- A bug caught during this cycle's own `/test` pass, before it shipped: the
  new header domain switcher initially reset the active tab to Analysis on
  every switch, even when already on Recommendations or another scoped tab —
  fixed to preserve context.

### Removed

- Dead code with no remaining caller after the above: the singular
  `useAuditRun` hook, `fetchRun`, and the `AgentRunDetail`/`AuditResult`
  frontend types.

### Documentation

- New `docs/implementation/README.md` — the frontend navigation architecture:
  the lifecycle ordering, the always-two-vs-scoped-four sidebar split, the
  domain-switcher tab-preservation behavior, and the derived-run-state pattern
  that fixed the reliability bug above.
- `frontend/README.md` restructured to match; root `README.md`'s UI summary
  and documentation map updated; `docs/faq/README.md`'s UI section and two
  scenario walkthroughs (which still referenced a "Core State tab" and an
  "Audit Framework tab" that haven't existed since `0.2.0`) corrected.

### Migration note

Same as `0.2.0`: no migration tooling exists. This release has no data-model
changes, so no `backend/data/open-aeo.db` reset is required this time.

## [0.2.0] - 2026-07-30

### Changed

- **Left nav refined into a property-centric workflow.** The six overlapping
  top-level tabs (Home, Recommendations, Properties, AEO Agent, Metrics, Teams —
  five of which were different views onto the same three facts: a property's score
  history, its backlog, its run history) are now two: **Home** (a cross-property
  rollup, onboarding, and the properties list) and **Teams**. Every domain is
  instead worked through its own **property workspace**, opened from Home, with
  three tabs matching the actual workflow: **Scan & Settings** → **Analysis** →
  **Recommendations**.
- Backlog-composition charts (by status/surface/priority), previously on a
  standalone Metrics tab, moved into each property's Recommendations tab, scoped to
  that property instead of duplicated globally.
- The Analysis tab's per-category trend view upgraded from single-point sparklines
  to a small-multiples grid of trend line charts, plus a new overall-score trend
  line derived from real run timestamps (previously only shown, globally, on the
  now-removed Metrics tab).

### Added

- **Onboarding**: a domain is now onboarded via an inline form on Home that
  creates the property, saves its initial settings, and immediately triggers the
  first scan in one action — landing directly in that property's Analysis tab to
  watch it run.
- **Configurable scan settings**, per property: a `schedule_frequency` preference
  (`manual`/`daily`/`weekly`/`monthly` — stored and shown in the UI; no scheduler
  reads it yet, an explicitly flagged follow-up, not this release) and
  **per-category weight overrides**, editable from the Scan & Settings tab and
  genuinely applied server-side at scan time (`apply_category_weight_overrides`),
  not just cosmetic.
- Backend: `PATCH /api/properties/{id}/settings`, validated against the real audit
  category ids before anything is stored.
- Home's team-wide "needs attention" items and its insight banner now deep-link
  into the specific property they belong to, rather than a now-removed global
  Recommendations list.

### Removed

- Standalone **AEO Agent**, **Metrics**, **Properties**, and **Recommendations**
  top-level tabs (`CoreStatePage.tsx`, `MetricsPage.tsx`, `PropertiesPage.tsx`,
  `RecommendationsPage.tsx`) — logic redistributed into the property workspace, not
  discarded. No global cross-property Recommendations view survives; every
  recommendation is reached through its owning property.
- Dead frontend code with no remaining caller after the above:
  `useAuditHistory`/`fetchAuditHistory`/`AuditRunHistoryEntry`.

### Fixed

- Nothing user-facing; see the full backend/frontend test suites for regression
  coverage added alongside this release (173 backend tests, `tsc`/`build`/`lint`
  clean).

### Migration note

No migration tooling exists yet (`Base.metadata.create_all()` only creates missing
tables). Upgrading a local dev environment past this point requires deleting
`backend/data/open-aeo.db` and restarting the backend so the schema is recreated
from scratch — this discards any existing local data. Fine for this project's
current local/dev-only stage; flagged here so it isn't a surprise.
