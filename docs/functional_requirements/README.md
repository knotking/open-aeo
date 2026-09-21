# Functional Requirements

What the system in this repo actually does, stated as requirements — derived from the
real, running implementation (verified live throughout development, not just written
and assumed to work), not from the aspirational six-domain architecture. For what's
planned but not built, see
[`../plan/architecture-plan.md`](../plan/architecture-plan.md)'s TBD section; for the
even-more-honest "what's stubbed within what's built" detail, see
[`../faq/README.md`](../faq/README.md).

Requirements are grouped by subsystem and numbered for reference (`FR-<AREA>-<n>`).
"Shall" statements describe implemented, verified behavior.

## The Core (`backend/open_aeo/core/`)

- **FR-CORE-1**: The system shall persist a prioritized recommendation backlog, each
  entry carrying a company domain, surface (`content` / `technical_seo` /
  `structured_data` / `entity_optimization`), signal type (`discoverability` /
  `citation_rate` / `authority`), title, description, rationale, priority, status,
  supporting evidence, and a link back to the run that produced it.
- **FR-CORE-2**: The system shall maintain a complete change/version log for every
  recommendation, distinguishing agent-authored creation from human-authored
  status/priority changes, and recording the before/after value and timestamp of each
  change.
- **FR-CORE-3**: The system shall persist the raw evidence behind recommendations,
  including per-question/per-engine citation findings (which engine, whether the
  company was mentioned, whether it was cited, which competitors were mentioned
  instead) and organic Reddit mentions (subreddit, permalink, context quote,
  sentiment, competing alternatives, and what triggered the mention).
- **FR-CORE-4**: The system shall persist run-level metadata for every AEO agent
  execution: trigger source (CLI or API), status, the company/domain/competitors it
  was run against, the pipeline stage currently executing, a summary of computed
  scores, and any error if the run failed.
- **FR-CORE-5**: The system shall enforce a read/write ownership boundary at the code
  level: only agent code may create runs, findings, or recommendations; only the
  API/UI path may update a recommendation's status or priority, and only those two
  fields.

## The AEO Agent (`backend/open_aeo/agent/`)

- **FR-AEO-1**: The system shall generate representative buyer questions for a given
  company, domain, and competitor set via LLM, varying phrasing and intent
  (comparison, best-of-category, problem-first, feature-specific).
- **FR-AEO-2**: The system shall check whether the company is mentioned or cited in
  response to each generated question across every enabled LLM engine (Gemini with
  Google Search grounding, Perplexity, Anthropic), recording per-engine
  mention and citation status individually — engines without browsing capability
  (Anthropic) shall never be recorded as having cited a source, only mentioned
  one.
- **FR-AEO-3**: The system shall scan the target domain for `robots.txt`,
  `sitemap.xml`, `llms.txt`, and homepage JSON-LD structured data, plus page content
  signals (title, meta description, OG description, a body text excerpt).
- **FR-AEO-4**: The system shall infer the target company's problem space and product
  category from crawled site content, then generate Reddit search queries describing
  that problem space **without referencing the company or domain name**, so results
  reflect organic discovery rather than brand-biased search.
- **FR-AEO-5**: The system shall execute the generated queries against Reddit — using
  OAuth (`client_credentials` grant) when `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET`
  are configured, falling back to a public endpoint otherwise — and collect the
  resulting discussions, with one query's failure not preventing the others from
  running.
- **FR-AEO-6**: The system shall analyze collected Reddit discussions for genuine
  organic mentions of the company, and for each one found, capture where (subreddit,
  permalink), the surrounding context, sentiment, competing alternatives mentioned in
  the same discussion, and what kind of question or ask led to the mention.
- **FR-AEO-7**: The system shall compute discoverability, citation-rate, and authority
  scores deterministically from recorded findings (no LLM judgment in this step).
- **FR-AEO-8**: The system shall generate prioritized recommendations spanning all
  four surfaces (content, technical SEO, structured data, entity optimization), each
  backed by the specific evidence that motivated it, and write them into the Core.
- **FR-AEO-9**: The system shall track and expose which of the pipeline's stages is
  currently executing for a given run, updated live as the run progresses.
- **FR-AEO-10**: The system shall mark a run `failed` (capturing the underlying error)
  if any pipeline stage raises an exception, rather than allowing a partial or failed
  run to silently report as `completed`.
- **FR-AEO-11**: The system shall support triggering a run identically via CLI
  (`python -m open_aeo.agent.run`) and via API (`POST /api/runs`), both converging on
  the same execution path and producing the same kind of result.

## The Audit Framework (`backend/open_aeo/audit/`)

- **FR-AUDIT-1**: The system shall define every audit category and check as JSON data,
  validated against a JSON Schema, such that adding a new category requires authoring
  a new JSON file and no change to the scoring/orchestration code.
- **FR-AUDIT-2**: The system shall support four audit modes (Quick, Fast, Standard,
  Deep) that vary page scope (1 / 5 / 25 / up to 500 pages), whether JavaScript is
  rendered, and the external-API call budget.
- **FR-AUDIT-3**: The system shall execute all Fast-tier checks — crawlability,
  structured semantics, AI readiness, and applicable content/trust signals — via
  deterministic HTTP fetch, HTML parsing, and schema parsing, with no external API
  dependency and no LLM call other than the two checks explicitly defined as
  LLM-judged.
- **FR-AUDIT-4**: The system shall execute LLM-grounding and Reddit-mention checks by
  reusing the AEO agent's existing query/search engines rather than re-implementing
  that logic.
- **FR-AUDIT-5**: The system shall score each check according to its declared scoring
  rule (binary, linear, bucketed, or penalty-curve), weighted within its category by a
  per-check weight combined with a confidence value reflecting how reliable that
  check's measurement method is.
- **FR-AUDIT-6**: The system shall support critical-gate checks, which cap their
  category's score at a configured ceiling when the check fails below a configured
  floor regardless of other checks in that category, and bonus checks, which add flat
  points without being counted in the category's weighted-average denominator.
- **FR-AUDIT-7**: The system shall exclude skipped or unimplemented checks from
  scoring entirely — never counting them as a failing score — and shall mark a
  category `not_assessed` (excluded from the overall score, not counted as zero) when
  none of its checks were actually measured.
- **FR-AUDIT-8**: The system shall generate a recommendation — root cause, business
  impact, fix, estimated effort, and expected score gain — for every check scoring
  below the "Pass — Good" threshold, computing the expected-gain figures from that
  check's actual measured score rather than a fixed template value.
- **FR-AUDIT-9**: The system shall expose the framework via both a synchronous API
  endpoint (`POST /api/audits`) and a CLI (`python -m open_aeo.audit.cli`), each
  returning the same scored result and recommendation set.
- **FR-AUDIT-10**: The system shall report unimplemented checks as explicitly skipped
  with a stated reason (e.g. "needs a headless browser — not a dependency of this
  project yet"), never as a fabricated score standing in for missing infrastructure.

## Multi-Tenancy (`backend/open_aeo/core/identity.py`, `service.py`)

- **FR-TENANT-1**: The system shall organize all analyzed-domain data (AEO agent
  runs, Audit Framework runs, recommendations) under a `Property` — one record per
  company domain a team analyzes — uniquely identified by a stable, externally-facing
  UUID (`public_id`) independent of its internal database id.
- **FR-TENANT-2**: The system shall expose a merged, chronologically-ordered timeline
  for each Property, combining every AEO agent run and Audit Framework run executed
  against it.
- **FR-TENANT-3**: The system shall organize users into teams (`owner`/`admin`/
  `member` roles), where every Property is owned by exactly one team, and every
  team member automatically sees every Property their team owns.
- **FR-TENANT-4**: The system shall let a team explicitly grant another team
  read-only access to a specific Property (a share), independent of team membership,
  revocable at any time by an owner/admin of the owning team.
- **FR-TENANT-5**: The system shall scope every list/read endpoint for runs,
  recommendations, and audit history to only the Properties visible to the requesting
  user — owned by their team(s) or explicitly shared with their team(s) — never
  returning another team's unshared data.
- **FR-TENANT-6**: The system shall resolve "current user" and "current team" from
  request headers (`X-Open-Aeo-User-Id`, `X-Open-Aeo-Team-Id`) rather than a
  password-authenticated session — this is real data segmentation, not access
  control, and is documented as such at every layer that depends on it (see
  [`../multi-tenancy.md`](../multi-tenancy.md)).
- **FR-TENANT-7**: The system shall restrict team-membership changes (adding or
  removing a member) to users holding the `owner` or `admin` role on that team.
- **FR-TENANT-8**: The system shall be fully functional against a genuinely empty
  database with no separate setup step — resolving an unheadered request on a
  database with zero users shall bootstrap a default local identity and team rather
  than failing, race-safely under concurrent requests.

## The UI (`frontend/`)

- **FR-UI-1**: The system shall let a user trigger an AEO agent run (company, domain,
  competitors) from the Core State tab and see a live progress indicator that
  reflects the actual pipeline stage currently executing, not a simulated animation.
- **FR-UI-2**: The system shall let a user browse, filter (by domain, surface, signal
  type, and status), and act on recommendations — approve, dismiss, or reprioritize —
  from the Recommendations tab, with every action persisted and visible in that
  recommendation's change history.
- **FR-UI-3**: The system shall let a user trigger an audit-framework run (company,
  domain, competitors, mode) from the Audit Framework tab and view the resulting
  overall score with verdict, a per-category breakdown expandable to individual check
  results (including skip reasons for unimplemented checks), and the generated
  recommendations.
- **FR-UI-4**: The system shall reflect data written by any trigger path (CLI, API, or
  UI) consistently across all views, since every path writes through the same Core.
- **FR-UI-5**: The system shall let a user switch which identity/team they're "acting
  as" from a header dropdown, and shall let a user browse their team's Properties
  (each with its merged timeline), manage team membership, and share/unshare a
  Property with another team, all from dedicated Properties and Teams tabs.

## Deployment (`docker-compose.yml`)

- **FR-DEPLOY-1**: The system shall be runnable via a single `docker compose up
  --build` command that starts both the backend and frontend with no local
  Python or Node installation required on the host.
- **FR-DEPLOY-2**: The system shall support live code editing during Docker-based
  development — both backend (`uvicorn --reload`) and frontend (Vite HMR) shall pick
  up host file changes without an image rebuild.
- **FR-DEPLOY-3**: The system shall persist Core data (the SQLite database) across
  container restarts and `docker compose down`/`up` cycles.

## Explicitly out of scope

Positioning & Messaging, Content Production, the Grounding Loop agents, Launch &
Orchestration, and cross-Core drift/cascade detection are **not** functional
requirements of the current system — they're the remaining phases of the original
architecture plan and have no implementation yet. See the "TBD" section of
[`../plan/architecture-plan.md`](../plan/architecture-plan.md) for what each of those
would require.
