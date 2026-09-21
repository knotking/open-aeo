# Open AEO backend

Python/FastAPI backend with two complementary systems:

- **The AEO agent** (`open_aeo/agent/`) — an ADK `SequentialAgent` that *reasons* its
  way through 8 LLM-driven stages per run (see "The AEO agent pipeline" below).
- **The audit framework** (`open_aeo/audit/`) — a config-driven, deterministic checklist
  engine (12 categories, 80 checks) that scores a site against a fixed specification
  (see "The audit framework" below and
  [`../docs/aeo-audit-framework.md`](../docs/aeo-audit-framework.md) for the full spec).

Both write into **the Core** (SQLite; see `open_aeo/core/`), which is now
multi-tenant: every write is scoped to a team and a `Property` (the analyzed
domain) — see [`../docs/multi-tenancy.md`](../docs/multi-tenancy.md). "Current
user/team" is resolved from request headers (`open_aeo/core/identity.py`), not a
login. See the repo root [`README.md`](../README.md) for the full quick start and
[`../docs/plan/architecture-plan.md`](../docs/plan/architecture-plan.md) for the
architecture this implements.

## Setup

The supported way to run this is `docker compose up --build` from the repo root —
see the root [`README.md`](../README.md#quick-start-docker) for the full Docker
quick start. What follows here is for running the backend directly on the host
without Docker (also covered as a collapsed section in the root README).

```bash
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env
```

Fill in `.env`:

- `GOOGLE_API_KEY` — **required**. The AEO agent's LLM stages (question discovery,
  scoring, recommendation writing) run on Gemini via ADK regardless of which citation
  engines are enabled, so this key is needed even for a citation-check-only run.
- `ANTHROPIC_API_KEY` / `PERPLEXITY_API_KEY` / `OPENROUTER_API_KEY` — optional. Each
  configured key enables that engine as an additional citation-check source (see
  "Engines" below). `OPENROUTER_API_KEY` enables "hermes" (Nous Research's Hermes
  model family, via OpenRouter's OpenAI-compatible API — no self-hosting required);
  `OPENROUTER_HERMES_MODEL` overrides which Hermes variant is queried, defaulting to
  `nousresearch/hermes-3-llama-3.1-405b`. `ENABLED_ENGINES` (`open_aeo/config.py`) is
  derived automatically from which of these are set — there's no separate on/off flag.
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` — optional. Enables the Reddit
  integration's OAuth path (a free "script" app registered at
  reddit.com/prefs/apps). Without these, Reddit search falls back to a public
  endpoint Reddit blocks for unauthenticated traffic more often than not.
- `OPEN_AEO_DB_PATH` — defaults to `data/open-aeo.db`.

## Running

```bash
uvicorn open_aeo.main:app --reload --port 8000
```

`GET /api/health` should return `{"status": "ok"}`. The Core's tables are created
automatically on startup (`Base.metadata.create_all` — no migration framework for the
MVP; see `open_aeo/core/db.py`).

Optionally seed a few example recommendations for the frontend to render before running
a real audit:

```bash
python scripts/seed.py
```

### Running an AEO audit

Via the CLI (fastest for iterating — keep `--question-count` small to limit LLM calls):

```bash
python -m open_aeo.agent.run --company "Acme Inc" --domain acme.com \
  --competitors "CompetitorA,CompetitorB" --question-count 5
```

Or via the API: `POST /api/runs` with `{company_name, company_domain, competitors,
question_count}` starts the same pipeline on a background thread and returns
immediately with `{id, status: "running"}` — poll `GET /api/runs/{id}` until `status`
is `completed` or `failed`.

### Running an audit-framework audit

Via the CLI (mode controls scope — `quick` is homepage-only and fastest to iterate on):

```bash
python -m open_aeo.audit.cli --company "Acme Inc" --domain acme.com \
  --competitors "CompetitorA,CompetitorB" --mode quick
```

Or via the API: `POST /api/audits` with `{company_name, company_domain, competitors,
mode}` runs synchronously (unlike `/api/runs`, there's no background-thread/polling
here yet) and returns the full scored result plus recommendations directly. `GET
/api/audits/modes` and `GET /api/audits/categories` introspect what's configured.

### Tests

```bash
pytest
```

173 tests. Core/agent coverage (`tests/test_core_service.py`,
`tests/test_api_recommendations.py`, `tests/test_agent_tools.py`,
`tests/test_agent_run.py`), multi-tenancy coverage (`tests/test_api_teams.py`,
`tests/test_api_properties.py`, `tests/test_identity_bootstrap.py`, plus the
teams/properties/sharing/isolation cases in `test_core_service.py`), the Home and
property overview dashboards (`tests/test_home.py`, `tests/test_overview.py`),
report generation (`tests/test_reporting.py`), and `tests/audit/` for the audit
framework (config validation — including `apply_category_weight_overrides` —, every
real engine, the scoring formulas, `run_audit_framework` itself, and the
recommendation generator) plus `tests/test_api_audits.py`. All mock LLM/HTTP calls —
no API key needed to run the suite. `conftest.py`'s `isolated_db` fixture only sets up a fresh
per-test SQLite file — it deliberately does *not* pre-seed a user/team, since
`open_aeo.core.identity` now bootstraps its own default identity on demand
(`test_identity_bootstrap.py` exercises exactly this); tests that want a specific,
known identity call `seed_default_team()`/`seed_default_property()` themselves.

## Structure

```
open_aeo/
  main.py           FastAPI app, CORS, route registration, /api/pipeline-stages
  config.py          env config, ENABLED_ENGINES
  core/
    models.py        SQLAlchemy models: User, Team, TeamMembership, Property
                      (including schedule_frequency — a stored preference, no
                      scheduler reads it yet — and category_weight_overrides, read
                      by agent/run.py at scan time), PropertyShare, AgentRun,
                      AuditFinding, Recommendation, RecommendationEvent, RedditMention
    identity.py       resolves current user/team from request headers — see
                       ../docs/multi-tenancy.md; no login involved
    db.py             engine/session bootstrap
    service.py        the Core's actual read/write contract (see docstring for the
                       agent-only-writes / UI-only-writes / shared-reads /
                       tenancy-scoping split)
    schemas.py        pydantic models for recommendations/runs
    team_schemas.py    pydantic models for users/teams/properties, including the
                        overview dashboard's response shape
    overview.py         composes several existing Core reads (recent AuditRuns,
                         pending recommendations, the property timeline) into the
                         property overview dashboard's response dict — no new
                         persisted view, no schema change; see GET .../overview below
    home.py              same "compose existing reads" pattern as overview.py, but
                          aggregated across every property a user can see — backs
                          the frontend's Home landing tab (GET /api/home below)
  api/
    recommendations.py  GET/PATCH recommendation routes, GET /domains — team-scoped
    runs.py              GET/POST run routes (POST triggers the agent) — team-scoped
    audits.py             GET /modes, GET /categories, POST / (runs an audit) — team-scoped
    teams.py               GET/POST teams + members, GET /api/identity, GET /api/users
    properties.py           list/get/timeline/overview/settings + share/unshare a
                             Property — GET .../overview backs the frontend's
                             property dashboard (score gauge, category trend,
                             needs-attention buckets, recent runs, a rule-based
                             insight sentence); PATCH .../settings updates
                             schedule_frequency/category_weight_overrides, 400s on
                             an unrecognized category id (validated against
                             load_audit_config() before it ever reaches storage)
    home.py                 GET /api/home — the cross-property rollup behind the
                             frontend's Home landing tab (average score + verdict
                             distribution, team-wide needs-attention with per-item
                             domain attribution, merged recent activity, an insight
                             naming the worst-scoring property)
  agent/
    aeo_agent.py       the SequentialAgent: 8 sub-agents wired together
    run.py              run_aeo_audit() entrypoint, used by both the CLI and the API
    tools/
      question_discovery.py    BuyerQuestions output schema (LLM-only stage, no tool)
      citation_check.py         queries enabled engines, persists findings — see its
                                 module docstring for why this is a flagged approximation
      technical_scan.py         robots.txt / sitemap.xml / JSON-LD / llms.txt checks,
                                 plus page content signals (title/meta/OG/text excerpt)
      reddit_queries.py          RedditQueryPlan output schema (LLM-only stage)
      reddit_search.py           Reddit OAuth (or public-endpoint fallback) search —
                                  see its module docstring for the same kind of
                                  flagged-approximation reasoning as citation_check.py
      reddit_mention_writer.py   writes organic Reddit mentions to the Core
      audit_scoring.py           deterministic scoring, no LLM
      recommendation_writer.py   writes to the Core
  audit/
    schema/            JSON Schema for category/check/mode definitions
    config/
      categories/*.json  12 category definitions, 80 checks total
      modes/*.json        quick/fast/standard/deep
    config_loader.py    loads + validates every category/mode JSON at once;
                         apply_category_weight_overrides(cfg, overrides) returns a
                         shallow-copied AuditConfig with a property's stored
                         category-weight overrides applied — the mechanism behind
                         "Dimension weights" in the frontend's Scan & Settings tab
    engines/             one module per execution engine (see below)
    orchestrator/
      plan_builder.py    mode -> {check_ids, engine execution order}
      executor.py         fetches the site once, dispatches each engine, returns evidence
    scoring/             normalizer, weighting, penalty_bonus, aggregator, thresholds
    recommendations/
      generator.py        turns sub-threshold checks into recommendations
    cli.py               CLI entrypoint
    schemas.py            pydantic models for api/audits.py
```

### The AEO agent pipeline

`agent/aeo_agent.py` assembles a `SequentialAgent` of eight LLM-reasoning stages, and
`agent/run.py` appends a ninth: the Audit Framework's deterministic checklist, run as
a synthetic final stage of the same trigger rather than a separate user action (see
"The audit framework" below) — one "Run Audit" click, one linked result. Run inputs
(`run_id`, `company_name`, `company_domain`, `competitors`, `question_count`) are
passed in via ADK session initial state; each of the eight real stages' `output_key`
writes its result back into that same shared state for later stages to reference
(`{state_key}` templating in each stage's `instruction`). See `agent/run.py` for how
the session is created and consumed — it deliberately uses ADK's `run_async` rather
than the synchronous `run()` wrapper, because `run()` bridges to an internal thread
whose exceptions are only logged, not raised, which would make a failed audit
indistinguishable from an empty one. The same loop tracks `event.author` transitions to
update `AgentRun.current_stage` live, which is what drives the frontend's progress bar.
`/api/pipeline-stages` mirrors the pipeline's own `sub_agents` list for the first
eight (a stage added there shows up everywhere automatically) plus one line manually
appended for the ninth, synthetic stage — see `open_aeo/main.py::pipeline_stages`.

```mermaid
flowchart TD
    Q["question_discovery_agent<br/>Gemini, no tool"] -->|buyer_questions| C["citation_check_agent<br/>check_citations"]
    C -->|audit_findings| T["technical_scan_agent<br/>scan_site"]
    T -->|technical_findings| RQ["reddit_query_agent<br/>infers profile + queries, no tool"]
    RQ -->|reddit_query_plan| RS["reddit_search_agent<br/>search_reddit"]
    RS -->|reddit_results| RM["reddit_mention_agent<br/>record_reddit_mention"]
    RM -->|reddit_mention_summary| S["audit_scoring_agent<br/>compute_scores"]
    S -->|audit_scores| W["recommendation_writer_agent<br/>write_recommendation"]
    W -->|writes| Rec[("Core: recommendations<br/>+ recommendation_events")]
    W --> AF["audit_framework_checks<br/>(synthetic — not a real ADK sub-agent)<br/>run_audit_framework()"]
    AF -->|writes + links to this AgentRun| AR[("Core: audit_runs")]
```

Citation tracking (`tools/citation_check.py`) is a known approximation: there's no
official citation-tracking API for AI answer engines, so this queries LLMs directly and
checks whether the company is mentioned/cited. Gemini (with Google Search grounding)
and Perplexity can return real citation URLs; plain Anthropic and Hermes (via
OpenRouter) calls are mention-only (`brand_cited` is always `False`).

Reddit search (`tools/reddit_search.py`) is the same kind of approximation for a
different reason: Reddit tightened API access in 2023, and its public `search.json`
endpoint now blocks unauthenticated/datacenter traffic more often than not (confirmed
directly against this deployment). With `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET`
configured it uses Reddit's OAuth `client_credentials` grant (read-only, no Reddit user
login needed) instead. Either way, a failed or unconfigured Reddit integration degrades
to zero results rather than failing the run — `reddit_query_agent` never sees or
searches for the company/domain name itself, by design, so results reflect organic
mentions rather than brand-biased searches.

### The audit framework

Embedded in the AEO agent as its ninth stage (above) — `open_aeo.audit.runner.run_audit_framework`
is the shared entrypoint both that stage and the low-level `POST /api/audits` route
call, so there's exactly one place that computes categories/checks/recommendations
and persists an `AuditRun`. The route stays real and standalone-usable (scripting,
CI, `python -m open_aeo.audit.cli`), it's just no longer the primary, top-level
user-facing trigger.

`open_aeo/audit/` itself is data-driven, not hardcoded: the scoring engine, orchestrator, and
recommendation generator never reference a specific category or check by name — they
walk `open_aeo/audit/config/categories/*.json` (validated against
`open_aeo/audit/schema/*.schema.json`) and `config/modes/*.json`. Adding a category is
authoring one new JSON file; nothing else changes. The full specification — every
category's rationale, every check's expected value/severity/scoring rule, the scoring
formulas, dependency graph, and this JSON Schema — is written out in
[`../docs/aeo-audit-framework.md`](../docs/aeo-audit-framework.md).

The category *weights* in that config are defaults, not fixed: a team can override
them per property from the frontend's Scan & Settings tab
(`PATCH /api/properties/{id}/settings`), stored on `Property.category_weight_overrides`
and applied via `apply_category_weight_overrides` right before scoring — every other
part of the config (checks, modes, dependencies) is untouched.

**What's real**, honestly: all 80 checks are now backed by genuine implementations,
verified against real sites, not just unit tests — no engine in `engines/stub.py`'s
`STUBBED_ENGINES` dict anymore (it's an empty dict, kept as live infrastructure for
whatever gets added next, not deleted). The 37 Fast-tier checks (`engines/crawler.py`,
`html_parser.py`, `schema_parser.py`, `heuristic.py`, plus 2 Fast-tier
`llm_classifier.py` checks) run against live HTTP/schema/LLM calls.
`llm_grounding_client.py` and `reddit_client.py` reuse the AEO agent's own
citation-check and Reddit-search helpers; `knowledge_graph_client.py` calls Wikidata's
and Wikipedia's free, keyless public APIs directly. `github_client.py` calls GitHub's
free, keyless (or token-authenticated) REST API. `performance_analyzer.py` calls
Google's PageSpeed Insights API — free with a key, but its anonymous quota turned out
to be 0 requests/day, not just "low," so `GOOGLE_PAGESPEED_API_KEY` is required in
practice. `embedding_similarity.py` reuses the Gemini client (`gemini-embedding-001`)
for `answer_conciseness`/`content_originality`. `entity_extractor.py` runs spaCy's
`en_core_web_sm` model locally (no API key) for `topical_coverage_breadth`/
`brand_name_consistency`/`contextual_cross_linking`. `search_api.py` turned out to
need only free Google Custom Search + Knowledge Graph Search tiers, not a paid
subscription: `knowledge_panel_presence` queries the Knowledge Graph Search API
directly (the actual data source a Knowledge Panel draws from, rather than scraping a
live Google SERP); the other 6 `search_api.py` checks run `site:`-scoped Custom Search
JSON API queries against small curated domain lists (G2/Capterra/Crunchbase for
directories, Stack Overflow/HN for forums, TechCrunch/Forbes-style outlets for press,
etc.) — see each engine's module docstring for exactly what's measured vs.
approximated (e.g. `backlink_authority_proxy` is explicitly labeled a coarse proxy,
not a real backlink index).

The three gaps that took longest to close:

- **`llm_classifier.py`'s 7 remaining Full-tier checks** — 6 of them
  (`content_licensing_clarity`, `query_intent_coverage_breadth`,
  `content_depth_vs_complexity`, `original_data_examples`,
  `verifiable_reviews_testimonials`, `stale_content_detection`) are answerable from the
  site's own crawled content, so they're batched into one Gemini call via
  `run_full_tier_content_checks` — 6 checks for the price of one LLM call. The 7th,
  `reddit_sentiment`, needs `reddit_client`'s actual mention text as input, so
  `executor.py` dispatches it right after the `reddit_client` block runs, not inside
  the `llm_classifier` block (which runs earlier in engine order).
- **Multi-page crawl orchestration** (8 checks: `sitemap_coverage`,
  `http_status_health`, `redirect_chain_length`, `orphan_page_detection`,
  `click_depth_to_key_pages`, `structured_content_export`, `publishing_cadence`,
  `broken_link_rate`) — a real URL-frontier BFS crawl in `crawler.py`
  (`crawl_site_graph`/`run_multipage_checks`), separate from `fetch_site_data`'s
  opportunistic 3-extra-page fetch. A mode's configured `max_pages` (up to 500 for
  Deep) is a budget ceiling, not a promise — `MULTI_PAGE_SAFETY_CAP` (40) additionally
  bounds actual work, since this is a synchronous, one-request-at-a-time crawler and
  500 sequential requests would make a single audit take many minutes. Orphan
  detection is scoped fairly: a sitemap URL only counts as orphaned if it was never
  discovered via *any* link found during the crawl (visited or not, due to budget) —
  comparing only against *visited* pages would flag most of a large sitemap as
  "orphaned" purely because the budget didn't reach it yet.
- **`js_renderer.py`** (Playwright, `js_render_content_parity` +
  `mobile_responsiveness`) — the trickiest wiring, not the browser automation itself.
  `execute_audit` gets called synchronously from `open_aeo.agent.run`'s
  `_run_aeo_audit_async`, which runs inside `asyncio.run(...)` — Playwright's sync API
  refuses to start if the calling thread has an active event loop. `js_renderer.py`
  runs Playwright inside a `concurrent.futures.ThreadPoolExecutor` worker thread
  instead of calling it directly, which sidesteps the conflict entirely (a fresh
  thread has no event loop of its own) — verified live both as a plain sync call and
  from inside `asyncio.run(...)`. `mobile_responsiveness` measures actual horizontal
  overflow at a 375px mobile viewport rather than producing a screenshot image (no
  image storage in this project) — a real structural signal, just not a literal
  picture.

All of the above still come back honestly skipped, per-run, whenever their actual
precondition isn't met — missing credential, no sitemap found for the domain, not
enough dated content to judge cadence, `mode.max_pages == 1`, etc. — never a
fabricated score. The scoring engine (`scoring/aggregator.py`) excludes skipped checks
from their category's weighted average entirely; a category with zero measured checks
is marked `not_assessed` and excluded from the overall score rather than silently
scored as 0.

Getting `search_api.py`'s credentials: `GOOGLE_CSE_API_KEY` is a Cloud Console API key
(console.cloud.google.com) with "Custom Search API" and "Knowledge Graph Search API"
both enabled — 100 free CSE queries/day, 10,000 free Knowledge Graph queries/day.
`GOOGLE_CSE_CX` is a Programmable Search Engine ID from
programmablesearchengine.google.com (a *different* console — not created by just
enabling the API), configured to "Search the entire web" rather than scoped to
specific sites.

```mermaid
flowchart LR
    Config["config/categories/*.json<br/>config/modes/*.json"] --> Loader["config_loader.py<br/>(schema-validates everything)"]
    Loader --> PlanBuilder["orchestrator/plan_builder.py<br/>mode -> check_ids + engine order"]
    PlanBuilder --> Executor["orchestrator/executor.py"]
    Executor --> Engines["engines/*<br/>real: crawler, html_parser, schema_parser,<br/>heuristic, llm_classifier (2 checks),<br/>llm_grounding_client, reddit_client,<br/>knowledge_graph_client, github_client,<br/>performance_analyzer, embedding_similarity,<br/>entity_extractor, search_api<br/>stubbed: js_renderer"]
    Engines --> Executor
    Executor --> Results["dict[check_id, CheckResult]"]
    Results --> Scoring["scoring/aggregator.py<br/>normalize + weight + gate/bonus"]
    Loader --> Scoring
    Results --> Recs["recommendations/generator.py"]
    Scoring --> Recs
    Scoring --> Out["CLI / POST /api/audits"]
    Recs --> Out
```
