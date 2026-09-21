# Open AEO — Design Overview

The single starting point for understanding why this exists, what it assumes, what it
actually does, and how the pieces fit — before diving into any of the deeper specs
linked throughout. Everything here describes what's *built and running today*, not
the original pitch; where the two diverge, this doc says so explicitly.

## What this is

Open AEO audits how AI answer engines (ChatGPT, Perplexity, Gemini, and friends) see a
company — discoverability, citation rate, authority — and turns every gap it finds
into a prioritized, evidence-backed recommendation a team can act on. It's three
agent domains — AI Search Visibility (AEO), the Grounding Loop (Research &
Intelligence + Target Audience), and Positioning & Messaging — plus the shared
system of record underneath them (**the Core**), out of an originally-pitched
six-domain "agentic product marketing platform." See
[`../plan/architecture-plan.md`](../plan/architecture-plan.md) for the full original
vision and phasing; this doc covers the slice that's real.

## Motivation

The market case: 83% of searches now end without a click. An LLM asked "what's the best tool for X" is
quietly becoming a discovery layer most B2B companies have no visibility into, let
alone control over. Do you know if ChatGPT or Perplexity even mentions your product
when someone asks? Does it cite you, or your competitor?

The deeper thesis behind it is that the underlying pain isn't *slow content* —
it's **GTM truth fragmentation**: positioning changes that leave battlecards, blogs,
and decks silently outdated, with no mechanism to catch the drift. The stated
differentiator was never meant to be any single agent — it's **the Core plus a
cascade/drift mechanism that keeps everything downstream honest**. That mechanism
doesn't exist yet (see [Out of scope](#out-of-scope--non-goals)); AI Search Visibility
was chosen as the first domain to build and prove because it's the one with the
clearest, most measurable "gap → fix → re-measure" loop, and because building it
forced the Core's real shape (a recommendation backlog, a change log, evidence
storage) to exist before any drift-detection logic could sit on top of it.

## Competitive landscape

*As of August 2026 — this is a point-in-time market snapshot, not a maintained
comparison; pricing and feature sets in this space move fast.*

A crowded field of AEO/GEO tools already does prompt-simulation citation tracking
— Profound, Scrunch, Peec AI, Otterly AI, Athena, Goodie, Rankscale, among others —
as SaaS products with subscription/prompt-credit pricing ($20–$989/mo entry
tiers, $265–$495+/mo for serious usage, enterprise custom for Profound). Open AEO's
core citation-check mechanism (content-grounded buyer questions that never name the
brand, testing organic mention/citation across LLM engines) is **not** differentiated
against this market — it's the same idea most of these tools are built around, and
several (Peec, Rankscale) cover more LLM engines out of the box than Open AEO does
without operator-supplied keys.

Where Open AEO actually differs:

- **Owned infrastructure, not a subscription.** Self-hosted via Docker Compose,
  operator's own LLM API keys, own SQLite database — no vendor sees the prompts or
  results, no per-prompt billing.
- **A real technical/structured-data audit layer.** The 80-check, config-driven
  Audit Framework (schema markup, robots/sitemap, structured data) is closer to
  classic technical SEO tooling than what most GEO-native competitors ship; several
  bolt this on lightly or not at all.
- **Honesty as an explicit design principle.** Every check either scores for real or
  states why it was skipped — never a fabricated number. This isn't something the
  vendor tools in this category advertise; most citation/visibility scores in the
  market are opaque.
- **The differentiator is now partly real, not just the AEO checks.** Per the
  [architecture plan](../plan/architecture-plan.md), none of the tools above are
  trying to be "the Core" — a shared system of record with a mechanism keeping
  positioning, content, and battlecards from silently going stale. They're all point
  solutions for one slice (AI visibility). As of Phase 3, a real version of that
  mechanism exists — a Positioning doc genuinely flags itself stale when the
  Grounding Loop data it was generated from changes (see
  [`positioning-and-staleness.md`](../positioning-and-staleness.md)) — proven on one
  honest dependency pairing, not yet cascading further because nothing downstream
  of Positioning (Content) exists yet to cascade to (see
  [Out of scope](#out-of-scope--non-goals)).

The honest read: Open AEO's AEO Agent is a credible, ownership-focused alternative to
the visibility-tracking layer these tools sell, but it has zero market presence and
narrower default engine coverage. The strategic bet is the Core underneath it, which
none of them are building.

## Scope

Phase 0 (the Core) + Phase 1 (AI Search Visibility) + Phase 2 (Grounding Loop) +
Phase 3 (Positioning & Staleness Detection) of a six-phase plan. Concretely:

| Built | Not built |
|---|---|
| The Core (backlog, change log, evidence storage, multi-tenancy) | Content Production |
| The AEO Agent (8-stage pipeline) | Launch & Orchestration |
| The Audit Framework (80/80 checks real) | Cascade propagation beyond Positioning (nothing downstream of it exists yet) |
| The lifecycle-oriented UI | Win/Loss and dedicated Voice-of-Customer ingestion (no honest data source for either yet) |
| The Grounding Loop (Research & Intelligence + Target Audience, [`grounding-loop.md`](../grounding-loop.md)) | |
| Positioning & Messaging + real staleness detection ([`positioning-and-staleness.md`](../positioning-and-staleness.md)) | |

Every "not built" item is a full remaining phase, not a missing feature — see the
["TBD" section](../plan/architecture-plan.md#tbd--what-still-needs-to-be-built) of the architecture plan for exactly
what each would need.

## Assumptions

Stated explicitly because each one shapes a real design decision elsewhere in the
system:

- **Trusted-party access, not public multi-tenant SaaS.** Anyone who can reach the
  app is assumed to already be a legitimate user of it — team boundaries segment
  *data* (who sees which company's audits), not *access* (there's no login). This is
  a dev/internal-tool trust model, not a public product's. See
  [`../multi-tenancy.md`](../multi-tenancy.md) for exactly what this does and
  doesn't protect against.
- **The operator provides LLM credentials; the system degrades, never fails, without
  them.** `GOOGLE_API_KEY` is the one hard requirement (Gemini backs the majority of
  LLM-driven checks); every other credential (Anthropic, Perplexity, OpenRouter/Hermes,
  Reddit, GitHub, PageSpeed, Google Custom Search) is additive — its absence means
  specific checks skip with a stated reason, not that anything breaks. (OpenAI was removed
  from the supported engines after its API key repeatedly failed with
  insufficient_quota — see `open_aeo/config.py`.)
- **The audited site is publicly, unauthenticated-ly crawlable.** Checks that fetch a
  target site assume no login wall, no aggressive bot-blocking, and a reasonably
  standard HTML/robots.txt/sitemap.xml setup. A site that blocks the crawler produces
  honest skips on the affected checks, not a failed run.
- **Third-party free/keyless APIs stay free and keyless.** Wikidata, Wikipedia,
  Reddit's public endpoint, GitHub's unauthenticated tier, and PageSpeed Insights'
  free tier are all load-bearing for specific checks. A pricing/ToS change on any one
  of them degrades that check to a skip; it doesn't require a rewrite.
- **SQLite is sufficient at current scale.** Single-team-to-small-team usage, not
  designed for high-concurrency or large data volumes. No migration tooling exists
  by design at this stage — a schema change means deleting the local `.db` file and
  letting it recreate, an accepted tradeoff for pre-1.0 velocity over data-durability
  guarantees.
- **Polling is an acceptable progress-tracking UX.** Scan durations run
  seconds-to-minutes; the UI polls every 2 seconds while a run is active rather than
  using websockets/server-sent events — simpler, and fast enough for this duration
  range.

## Functional requirements

The full, numbered list (`FR-<AREA>-<n>`, one per subsystem) lives in
[`../functional_requirements/README.md`](../functional_requirements/README.md) — it's
generated from the real, verified implementation, not aspirational. Condensed:

- **Core**: persist a prioritized recommendation backlog with full change history and
  the raw evidence behind every finding; enforce that only agent code writes new
  findings/recommendations and only the human-facing API path changes their
  status/priority.
- **AEO Agent**: generate representative buyer questions grounded in the target's own
  crawled content (and, where resolvable, an independent Wikipedia summary) without
  ever naming the company in the question itself; check mention/citation status
  across every enabled LLM engine; scan technical SEO/structured-data signals; find
  organic Reddit mentions; compute scores deterministically from findings (no LLM
  judgment in scoring); write evidence-backed recommendations.
- **Audit Framework**: a config-driven, 80-check deterministic checklist (12
  categories, defined entirely as JSON) scored by formula, with confidence-weighted
  checks, critical-gate caps, and bonus points; every check either scores for real or
  comes back explicitly skipped with a stated reason — never a fabricated number.
- **Multi-tenancy**: one `Property` per analyzed domain, owned by a team, with a
  merged run timeline, explicit cross-team sharing, and every list/read endpoint
  scoped to only what the requesting identity can see.
- **Grounding Loop**: a second, explicitly-triggered agent pipeline (separate from
  the AEO run) that writes real, evidence-backed ICP segments, personas, and
  competitive signals to the Core, plus a Voice-of-Customer rollup synthesized from
  the AEO agent's own Reddit-mention history — never fabricates a signal when the
  underlying evidence is missing. Full spec:
  [`../grounding-loop.md`](../grounding-loop.md).
- **Positioning & Messaging + staleness detection**: a third, explicitly-triggered
  pipeline that synthesizes Grounding Loop data into a value proposition and
  evidence-grounded differentiation/messaging; gated behind a real 400 if no
  Grounding Loop data exists yet. Alongside it, a general-purpose `CoreChangeLog`
  table gives the Core a genuine "an entity changed, a downstream consumer may now
  be stale" signal — computed at read time, verified to flip correctly against a
  live server. Full spec: [`../positioning-and-staleness.md`](../positioning-and-staleness.md).
- **UI**: a lifecycle-ordered flow (Home → Project Setup → Scans → Settings →
  Analysis → Recommendations → Audience → Positioning → Teams) rather than a
  feature-list tab bar, reflecting data from any trigger path (CLI, API, UI)
  consistently.

> **Note on drift, current as of this doc**: `docs/functional_requirements/README.md`
> itself has drifted in a few places (it still references a "Core State tab"/"Audit
> Framework tab" that were replaced by the lifecycle nav, and its recommendation-filter
> list predates the priority/effort filters). Flagged here rather than silently
> fixed — a docs-hygiene pass on that file is separate work from this overview.

## Non-functional requirements & design principles

The properties that shape *how* the functional requirements above got built, not just
*that* they exist:

- **Honesty over fabrication, everywhere.** The single most-enforced principle in this
  codebase: an unmeasured check is skipped with a stated reason, never scored as a
  failing zero or a guessed value. This applies at every layer — engine, scoring,
  report rendering — and is the reason `docs/feature/README.md`'s real-vs-stubbed
  matrix can claim to "never drift": it's generated from config, not hand-maintained.
- **Confidence-weighted, not binary, evidence.** `effective_weight = check_weight *
  confidence` — a shakier measurement (an LLM guess, a name-based entity match)
  contributes less to its category's score than a deterministic one (schema parsing),
  without being excluded outright.
- **Derived state over locally-remembered state.** UI state that can be recomputed
  from a live query (which run is currently active, what stage it's on) is derived
  from that query on every render, not cached in local component state — the
  difference between a progress indicator that survives navigating away and one that
  silently disappears. Documented in depth in
  [`../implementation/README.md`](../implementation/README.md).
- **One trigger, one linked result.** Triggering the AEO Agent also runs the Audit
  Framework's checklist as a synthetic final stage of the same action — two distinct
  database rows (`AgentRun`, `AuditRun`, cross-referenced), presented as one report,
  not two separate systems a user has to reconcile themselves.
- **Reuse over reimplementation.** New engines (e.g. `llm_grounding_client.py`) reuse
  existing query/search primitives (`citation_check.py`, `reddit_search.py`) rather
  than duplicating them, so behavior can't silently drift between two copies of the
  same logic.
- **Config-driven over code-driven, where the domain allows it.** The Audit
  Framework's 80 checks, 12 categories, and 4 modes are JSON data validated against a
  JSON Schema — adding a check is authoring config, not writing orchestration code.

## Architecture at a glance

```mermaid
flowchart LR
    subgraph Frontend["Frontend — React/Vite"]
        UI["Home / Project Setup / Property workspace<br/>(Scans, Settings, Analysis, Recommendations, Audience, Positioning)"]
    end
    subgraph Backend["Backend — FastAPI"]
        API["API layer"]
        Core[("Core — SQLite<br/>+ CoreChangeLog (staleness)")]
        Agent["AEO Agent (ADK pipeline)<br/>+ Audit Framework (synthetic final stage)"]
        Research["Grounding Loop (ADK pipeline)<br/>separate, explicitly-triggered"]
        Positioning["Positioning Agent (ADK pipeline)<br/>separate, explicitly-triggered"]
    end
    subgraph External["External services"]
        LLMs["Gemini / Anthropic / Perplexity"]
        Data["Reddit / Wikidata / Wikipedia / GitHub /<br/>PageSpeed / Google Custom Search"]
        Site["Target company website"]
    end
    UI <-->|fetch + polling while active| API
    API <--> Core
    API -->|background thread| Agent
    API -->|background thread| Research
    API -->|background thread| Positioning
    Agent <--> Core
    Research <--> Core
    Positioning <--> Core
    Agent --> LLMs
    Agent --> Data
    Agent --> Site
    Research --> LLMs
    Research --> Data
    Research --> Site
    Positioning --> LLMs
```

Full diagrams (including a sequence diagram for a complete "run scan" flow) live in
the root [`README.md`](../../README.md#architecture); `backend/README.md` has the
pipeline's own stage-by-stage breakdown.

## Out of scope / non-goals

Explicitly not attempted by the current system, not just "not yet built" —
**two items below were true when this doc was first written and no longer
are**, flagged inline rather than silently removed, per this doc's own
opening promise to say where reality has moved:

- ~~Production deployment~~ **No longer accurate.** A real instance runs on a
  managed container platform today — managed PostgreSQL, S3-compatible object
  storage, real API-key auth enforced (no local-dev header fallback), secrets
  as encrypted platform env vars. Still pending: the admin console,
  notifications, the queue/worker split, and the webapp are all local-only.
  See [`../usage/api/README.md`](../usage/api/README.md) for how to actually
  call a deployed instance.
- ~~Password authentication~~ **No longer accurate.** Real bcrypt-hashed
  password login exists, layered on top of invite-only user creation and
  SHA-256-hashed API keys — see `backend/open_aeo/core/auth.py` and
  [`../usage/api/README.md`](../usage/api/README.md). The *local-dev* trust
  model described in [Assumptions](#assumptions) above is still accurate for
  local dev specifically (no auth by default, data segmentation only) — it's
  the "this system can never be deployed with real auth" framing that's now
  wrong, not the local-dev description itself.
- **Perfect citation-tracking ground truth.** No official API exists for "does an AI
  engine cite my site" — the system queries LLMs directly and infers citation from
  grounding metadata, an explicitly-labeled proxy, not a claimed source of truth.
- **The cascade/drift mechanism** from the original pitch — the actual differentiator
  the whole architecture plan is designed around doesn't exist yet. Every other
  "not built" item in [Scope](#scope) is a prerequisite domain for this to eventually
  sit on top of.

## Where to go next

| Doc | What's in it |
|---|---|
| [`../functional_requirements/README.md`](../functional_requirements/README.md) | The full numbered requirements list |
| [`../aeo-audit-framework.md`](../aeo-audit-framework.md) | Audit Framework's complete spec — taxonomy, scoring formulas, JSON Schema |
| [`../grounding-loop.md`](../grounding-loop.md) | The Grounding Loop's complete spec — pipeline stages, entities, and explicit scope cuts |
| [`../positioning-and-staleness.md`](../positioning-and-staleness.md) | Positioning & Messaging's complete spec — the `CoreChangeLog`/staleness mechanism, and how it differs from `core/drift.py` |
| [`../feature/README.md`](../feature/README.md) | All 80 checks, real vs. stubbed, generated from config |
| [`../multi-tenancy.md`](../multi-tenancy.md) | Teams/users/properties/sharing, and its honest limits |
| [`../implementation/README.md`](../implementation/README.md) | The frontend's navigation architecture and its reliability patterns |
| [`../blog/README.md`](../blog/README.md) | A narrative account of what's implemented, including the engineering problems solved along the way |
| [`../faq/README.md`](../faq/README.md) | A readable walkthrough — the idea, usage scenarios, what's covered vs. honestly not |
| [`../plan/architecture-plan.md`](../plan/architecture-plan.md) | The full six-phase vision this is Phase 0+1+2+3 of |
| [`../plan/strategic-roadmap.md`](../plan/strategic-roadmap.md) | An external-facing positioning narrative, corrected against what's actually built after an earlier draft overstated the mechanism (claimed vector-alignment scoring where citation checking is what's real) |
| [`../usage/api/README.md`](../usage/api/README.md) | `curl` reference for every real endpoint — local dev and a real deployment, side by side |
