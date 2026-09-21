# Open AEO on GCP — MVP Implementation Plan

How to take Open AEO from its current state — a Docker Compose pair (FastAPI +
SQLite + React/Vite) meant for local/dev use, per
[`../plan/architecture-plan.md`](../plan/architecture-plan.md) and
[`../overview/README.md`](../overview/README.md) — to a real, internet-reachable
GCP deployment, without over-building past what the MVP needs. This is an
infrastructure/deployment plan; it does not change product scope (still Phase
0–3: the Core, AEO, Grounding Loop, Positioning & staleness).

## 1. What "MVP on GCP" means here

The overview doc is explicit that today's system assumes **trusted-party
access, not public multi-tenant SaaS** — no login, SQLite, evidence written to
local disk, agent pipelines run as daemon threads inside the API process. Each
of those is a reasonable call for local dev and becomes a real liability the
moment the app is reachable from the internet on someone else's infrastructure
— more so now that it also takes payment.

**In scope:** hosting for the webapp, a proxy/edge layer, the API, the three
agent pipelines, a self-hosted Postgres+pgvector database, secrets,
evidence/artifact storage, CI/CD, LLM selection, OpenTelemetry-based tracing
and token/cost tracking, Stripe billing, and minimal observability.

**Explicitly out of scope for this pass:** multi-region, autoscaling tuned for
real load, SSO/enterprise auth, adopting Supabase's Auth/Storage/Realtime
layers (Postgres + pgvector only — see §3.5), usage-metered pricing (flat
tiers only for MVP — see §3.10), blue/green deploys.

## 2. Target architecture

```mermaid
flowchart TB
    User(("Browser"))

    subgraph Edge["Edge / Proxy layer"]
        LB["HTTPS Load Balancer<br/>+ Cloud Armor (WAF/rate-limit)<br/>host/path-based routing"]
    end

    subgraph Web["Webapp"]
        GCS_Web["Cloud Storage bucket<br/>(React/Vite static build)<br/>+ Cloud CDN"]
    end

    subgraph Compute["API + Agents — Cloud Run"]
        API["open-aeo-api (Cloud Run service)<br/>FastAPI, request/response only<br/>emits OTLP traces + metrics"]
        Queue["Cloud Tasks queue"]
        Worker["open-aeo-agent-worker (Cloud Run service, min-instances=1)<br/>AEO / Grounding Loop / Positioning pipelines (ADK)<br/>emits OTLP traces + metrics"]
    end

    VPC["Serverless VPC Access connector"]

    subgraph GKECluster["Dedicated GKE cluster — Supabase (Postgres only)"]
        PG[("supabase/postgres StatefulSet<br/>Postgres + pgvector, 1 replica<br/>ClusterIP only, no public IP<br/>+ LlmUsage, Subscription, KgNode/KgEdge tables")]
        Backup["CronJob: pg_dump → GCS"]
    end

    subgraph Ingest["Ingestion — Cloud Scheduler + Cloud Run Jobs"]
        Sched["Cloud Scheduler"]
        Conn["open-aeo-connectors (Cloud Run Jobs)<br/>GSC / CRM / GA4, registry pattern"]
        GCS_Raw["Cloud Storage bucket<br/>raw landing zone (per-connector, per-date)"]
    end

    subgraph DataOther["Other data-layer services"]
        GCS_Ev["Cloud Storage bucket<br/>evidence artifacts, crawled HTML"]
        SM["Secret Manager<br/>operator API keys, DB + Stripe credentials"]
        KMS["Cloud KMS<br/>envelope-encrypts per-team connector OAuth tokens"]
    end

    subgraph Obs["Observability"]
        Trace["Cloud Trace"]
        Mon["Cloud Monitoring<br/>token/cost dashboards"]
    end

    subgraph External["External services"]
        LLMs["Vertex AI Gemini (primary)<br/>Anthropic / Perplexity (citation-check targets)"]
        Data2["Reddit / Wikidata / Wikipedia / GitHub /<br/>PageSpeed / Google Custom Search"]
        Site["Target company websites"]
        Stripe["Stripe<br/>Checkout / Billing / Customer Portal"]
        Conn2["Google Search Console / HubSpot / GA4<br/>(per-team OAuth)"]
    end

    User -->|static assets, app.open-aeo.example.com| LB
    User -->|api.open-aeo.example.com| LB
    LB --> GCS_Web
    LB --> API
    API -->|private VPC route| VPC
    Worker -->|private VPC route| VPC
    VPC --> PG
    Backup --> GCS_Ev
    API --> GCS_Ev
    API -->|enqueue run| Queue
    Queue -->|deliver| Worker
    Worker --> GCS_Ev
    API -.->|reads secrets at boot| SM
    Worker -.->|reads secrets at boot| SM
    API -->|OTLP| Trace
    API -->|OTLP| Mon
    Worker -->|OTLP| Trace
    Worker -->|OTLP| Mon
    Worker --> LLMs
    Worker --> Data2
    Worker --> Site
    Worker -->|graph traversal + vector search tools| PG
    API <-->|checkout/portal/webhooks| Stripe
    Sched --> Conn
    Conn --> Conn2
    Conn --> GCS_Raw
    Conn -->|normalize + write| PG
    Conn -.->|per-team OAuth tokens, encrypted| KMS
```

## 3. Component-by-component plan

### 3.1 Webapp

- The built `frontend/dist` bundle goes to a **Cloud Storage bucket**, served
  through the same external HTTPS Load Balancer that fronts the API (a
  backend bucket alongside the API's serverless NEG, split by hostname —
  `app.open-aeo.example.com` vs. `api.open-aeo.example.com`). **Cloud CDN**
  enabled on that backend bucket gives the static assets edge caching.
- `VITE_API_BASE_URL` (build-time env var) points at the API hostname.
- CORS on the API (`OPEN_AEO_FRONTEND_ORIGIN` in `open_aeo/config.py`) is set to
  the webapp's hostname.
- CI issues a Cloud CDN cache invalidation for `index.html` after each deploy
  (hashed JS/CSS assets can cache forever; `index.html` can't).

### 3.2 Proxy / edge layer

- One external HTTPS Load Balancer, URL map with two backends: the Cloud
  Storage bucket (webapp) and a serverless NEG pointing at `open-aeo-api`.
  **Cloud Armor** attached to both for IP allow-listing and basic rate
  limiting.
- Neither Cloud Run's HTTPS endpoint nor the GKE cluster's Postgres service is
  ever exposed publicly — only the LB's IP/domain is.
- TLS terminates at the LB (Google-managed cert covering both hostnames).

### 3.3 API layer (`open-aeo-api`)

The existing FastAPI app, containerized as today (`backend/Dockerfile`),
deployed as a Cloud Run **service**, request/response only — reads/writes
Postgres over the VPC connector, enqueues agent runs (§3.4), and now also
owns the Stripe checkout/webhook/portal endpoints (§3.10). `min-instances: 0`
is fine; cold starts are acceptable for request/response endpoints.

### 3.4 Agent execution layer (`open-aeo-agent-worker`)

Today, `research.py`, `positioning.py`, and `runs.py` each do:

```python
threading.Thread(target=_execute, daemon=True).start()
```

That only survives because the current process never scales to zero
mid-run. On Cloud Run, an instance can be recycled the moment its last HTTP
request completes, silently killing an in-flight daemon thread.

Plan: replace each call site with a **Cloud Tasks** enqueue to a second Cloud
Run service, `open-aeo-agent-worker`, running the same image with a different
entrypoint/route that executes one pipeline run per request, `min-instances:
1` so a run is never killed by scale-to-zero, and Cloud Run's up-to-60-minute
request timeout covers observed run durations. This is also where every LLM
call happens, so it's the service most of §3.9's tracing is about.

### 3.5 Database — self-hosted Supabase (Postgres + pgvector) on its own GKE cluster

Scope, per the decision to run Postgres + pgvector only (not Auth/Storage/
Realtime/Kong/Studio): deploy just the `supabase/postgres` container image —
stock Postgres prebuilt with `pgvector`, `pg_graphql`, and Supabase's other
default extensions — as a single-replica `StatefulSet`, skipping the rest of
the self-hosted Supabase stack entirely.

- **GKE Autopilot**, single cluster, single region (match Cloud Run's region,
  e.g. `us-central1`) — removes node-pool sizing/patching for what is, at
  this scope, a single pod.
- **Private cluster**: no public IP on nodes; control-plane access restricted
  to authorized networks. The Postgres `Service` is `ClusterIP` only, never
  `LoadBalancer`.
- **Serverless VPC Access connector** bridges `open-aeo-api` and
  `open-aeo-agent-worker` into the cluster's VPC so they can reach the
  ClusterIP Postgres service by private address.
- **Persistence**: a `PersistentVolumeClaim` on a `pd-ssd` disk, sized for MVP
  data volume. No multi-replica HA for MVP (risk flagged in §7).
- **Backups**: a Kubernetes `CronJob` runs `pg_dump` on a schedule, writing to
  a Cloud Storage bucket via Workload Identity — minimum viable, not
  point-in-time recovery (§7).
- **Credentials**: superuser/app-user password generated at deploy time,
  stored in Secret Manager, synced into the pod via the Secret Manager CSI
  driver.
- **Migrations**: introduce Alembic (none exists today — the current SQLite
  setup's answer to schema change is "delete the `.db` file").
- **Code change**: SQLAlchemy's connection string (`DB_PATH` in
  `open_aeo/config.py`) swaps from the SQLite file path to a Postgres DSN
  pointed at the GKE service's internal DNS name, read from Secret Manager.
- **New tables this plan adds**: `LlmUsage` (§3.9) and `Subscription`
  (§3.10) — both ordinary Core tables in this same instance, no separate
  datastore.

### 3.6 Vector DB

Folded into §3.5: the `supabase/postgres` image ships `pgvector`
preinstalled, so there's no separate vector database to stand up. Add
embedding columns/tables as that work materializes (semantic dedup of
recommendations, RAG over crawled site content, similarity search across
Grounding Loop signals). **Explicit non-goal for MVP:** Vertex AI Vector
Search or any other standalone ANN service.

### 3.7 LLM strategy — which model, and why

**Decision: Gemini via Vertex AI is the primary model for every agent's own
reasoning/orchestration** across all three ADK pipelines (AEO, Grounding
Loop, Positioning) — question generation, synthesis, scoring-adjacent
judgment calls, report writing. Reasoning:

- `GOOGLE_API_KEY`/Gemini is already the one hard dependency (per the
  overview doc, "Gemini backs the majority of LLM-driven checks") — this
  plan formalizes what's already true rather than introducing a new
  dependency.
- **Google ADK** (the agent runtime already in use) is Google's own
  framework — Vertex AI is its first-class model backend, not a bolted-on
  integration.
- Moving from a bare `GOOGLE_API_KEY` to **Vertex AI** gets IAM/service-account
  auth (no bearer key sitting in an env var), better default quota on a paid
  GCP project, and billing unified with the rest of this stack.
- Cost/latency shape fits the workload: **Gemini 2.5 Flash** as the default
  for high-volume, low-latency steps (per-check execution, buyer-question
  generation, citation-check parsing); **Gemini 2.5 Pro** reserved for the
  synthesis-heavy steps where quality matters more than throughput
  (Positioning's value-proposition/differentiation synthesis, Grounding
  Loop's persona synthesis).

**Not a competing choice — a product requirement that stays as-is:**
Anthropic (Claude), Perplexity, and now **Hermes** (Nous Research's
open-weight, tool-calling-tuned model family, added as a fourth citation-check
engine via OpenRouter's OpenAI-compatible API — `OPENROUTER_API_KEY` in
`open_aeo/config.py`) remain in the stack as **citation-check target
engines**, not agent-reasoning alternatives. The AEO agent's actual job is
measuring whether independent answer engines cite the company — collapsing
that to "just Gemini" would break the core mechanism the product exists to
measure (per the functional requirements: "check mention/citation status
across every enabled LLM engine"). Hermes has no browsing, so like plain
Anthropic it's mention-only (`brand_cited` always `False`) — its value is an
independently-trained, non-vendor-proprietary model's mention rate, a
discoverability signal distinct from the three proprietary engines. All four
engines' keys move to Secret Manager unchanged from today's config shape; no
new infra is needed for Hermes since OpenRouter is a hosted API, not
self-hosted compute. OpenAI stays excluded, per the existing, documented
`insufficient_quota` reason in `open_aeo/config.py`.

### 3.8 Evidence & artifact storage

A **Cloud Storage bucket** for any binary artifacts (screenshots, fetched
HTML snapshots, future Lighthouse reports) — Cloud Run's local filesystem is
ephemeral and not shared across instances. Separate from the bucket used for
Postgres backups (§3.5) — different lifecycle/retention policies, different
consumers.

### 3.9 Observability — OpenTelemetry, tracing, and token/cost tracking

Nothing today correlates an LLM call with its cost or with the pipeline run
it belongs to — `evidence_log.py` captures *fetched URLs*, not *model calls*.
This section closes that gap.

- **Instrument every LLM call site** (`gemini_client.py`, and the
  Anthropic/Perplexity clients used by citation checking) with OpenTelemetry
  spans following the **OTel GenAI semantic conventions**
  (`gen_ai.system`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`,
  `gen_ai.usage.output_tokens`) — every model call becomes a traced,
  attributed unit of work.
- **One trace per pipeline run**: each top-level AEO/Grounding Loop/
  Positioning run becomes a single OTel trace (root span = the run itself,
  matching `AgentRun`/`AuditRun`'s existing lifecycle), with each LLM call
  and each external fetch as a child span — for the first time, a run's full
  latency and cost breakdown is visible end-to-end in one place, not just its
  evidence log.
- **Export directly to Google Cloud's OTLP endpoints** — Cloud Trace and
  Cloud Monitoring both accept OTLP natively now, so the OTel SDK in
  `open-aeo-api`/`open-aeo-agent-worker` exports straight there. No self-hosted
  OTel Collector for MVP; that's only worth adding later if a need arises to
  fan out to a third-party LLM-observability tool (e.g. Langfuse, Arize) on
  top of Cloud Trace.
- **Persist token counts durably, not just as trace data**: a new `LlmUsage`
  Core table — `run_id, team_id, provider, model, purpose, input_tokens,
  output_tokens, estimated_cost_usd, created_at` — written alongside every
  LLM call, mirroring the existing `evidence_log.py` convention of recording
  `(what, purpose, outcome)` per action, just for model calls instead of
  fetches. This is what actually powers a cost dashboard, and it's the same
  usage data Stripe **metered** billing would consume if pricing ever moves
  past flat tiers (§3.10) — tracking this now means that move wouldn't need
  new instrumentation later.
- **Cloud Monitoring dashboard**: tokens and estimated cost per team per day,
  broken out by provider/model/purpose.
- **Alert** on a per-run token spend spike (the concrete failure mode a
  runaway agent retry loop would produce) and on `AgentRun`/`AuditRun` rows
  stuck in `"running"` past a duration threshold (the failure mode a killed
  worker instance would produce, per §3.4).

### 3.10 Payments — Stripe

- **Stripe Checkout** for subscription signup, **Stripe Customer Portal** for
  self-serve plan management, **Stripe webhooks** for lifecycle sync — the
  standard SaaS integration shape, not a custom billing engine.
- **New Core entity, `Subscription`**: `team_id` (unique FK), `stripe_
  customer_id`, `stripe_subscription_id`, `plan`, `status`, `current_period_
  end`, `created_at`, `updated_at` — added via the same Alembic migration
  path as `LlmUsage`. Only the billing webhook handler and checkout-session
  endpoint write it, matching the Core's existing "narrow ownership per
  entity" convention.
- **New endpoints on `open-aeo-api`**:
  - `POST /api/billing/checkout-session` — creates a Stripe Checkout session
    for a team.
  - `POST /api/webhooks/stripe` — verifies the Stripe signature (secret from
    Secret Manager), updates the `Subscription` row on `checkout.session.
    completed`/`invoice.paid`/`customer.subscription.updated`/`.deleted`.
    Idempotent on Stripe's `event.id`, since Stripe retries on any non-2xx
    response and Cloud Run cold starts mean an occasional slow first
    response — retries must not double-apply an update.
  - `GET /api/billing/portal` — creates a Customer Portal session link.
- **Plan gating**: flat monthly tiers for MVP (property count, scan-frequency
  ceiling) — no usage metering yet (§3.9 sets up the data for that later, but
  MVP pricing itself is flat). Enforced as a dependency check before a scan
  is enqueued or a property is created, in the same place per-property
  Settings already lives (`PATCH /api/properties/{id}/settings`).
- **Secrets**: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` added to Secret
  Manager alongside the existing LLM/data API keys.
- **The auth question this elevates, not just repeats**: every prior version
  of this plan flagged "no real authentication" as an open, deferrable
  decision — trusted-party header-based identity was an acceptable MVP
  tradeoff when the worst case was someone seeing another team's audit data.
  It stops being acceptable the moment `/api/billing/*` exists, since
  header-based identity would let anyone who can construct a team header
  view or manage that team's Stripe subscription. This plan does **not**
  adopt full account auth to fix this (out of scope, per §1) — instead,
  `/api/billing/*` specifically is gated behind a signed, short-lived magic
  link (a JWT carrying `team_id` + admin email + expiry, emailed to the
  team's registered admin address, verified server-side on use) rather than
  a session header. This is the minimum fix for the one surface where
  header-based trust is no longer defensible, not a general auth system —
  see §7.

### 3.11 Secrets & config

Every credential in `open_aeo/config.py` (`GOOGLE_API_KEY`/Vertex AI service
account, `ANTHROPIC_API_KEY`, `PERPLEXITY_API_KEY`, `REDDIT_CLIENT_ID/
SECRET`, `GITHUB_TOKEN`, `GOOGLE_PAGESPEED_API_KEY`, `GOOGLE_CSE_API_KEY/CX`),
plus the Postgres DSN/superuser password (§3.5) and `STRIPE_SECRET_KEY`/
`STRIPE_WEBHOOK_SECRET` (§3.10), live in **Secret Manager**. Cloud Run
services read theirs via the native Secret Manager integration at container
start; the GKE Postgres pod and backup `CronJob` read theirs via the Secret
Manager CSI driver + Workload Identity. No new secret is needed for
OpenTelemetry — export goes to Cloud Trace/Cloud Monitoring under the
service's own IAM identity. Local dev keeps using `.env` unchanged.

### 3.12 CI/CD

- **Cloud Build**, triggered on push to `main`:
  1. Build `backend/Dockerfile` → push to **Artifact Registry** → deploy to
     both `open-aeo-api` and `open-aeo-agent-worker`.
  2. Build `frontend` (`npm run build`) with the environment's
     `VITE_API_BASE_URL` → sync `dist/` to the webapp's Cloud Storage bucket
     → invalidate the Cloud CDN cache for `index.html`.
  3. Apply pending Alembic migrations (including the new `LlmUsage` and
     `Subscription` tables) against the GKE-hosted Postgres instance before
     the new API revision takes traffic.
- Kubernetes manifests for the Supabase Postgres `StatefulSet` deploy on
  their own, much lower-frequency pipeline — not on every app push.
- Stripe webhook endpoint and product/price IDs are configured once via the
  Stripe dashboard/CLI per environment, not part of the app deploy pipeline.

## 4. Data connectors, ingestion & knowledge graph

### 4.1 Why this now

Three gaps already documented elsewhere in this repo all have the same root
cause — no pipeline for bringing *external, non-crawlable* data into the
Core:

- **Win/Loss isn't modeled at all** — per the architecture plan, "would need
  a CRM/sales-tool integration."
- **No dedicated Voice-of-Customer ingestion** — VoC today is synthesized
  entirely from Reddit mentions the AEO agent already collects, not a real
  source.
- **"Domain verification" and "integrations (GSC, sitemap ingestion,
  analytics)" don't exist as infrastructure anywhere in this repo**, per
  this same directory's `README.md` (§3) — Project Setup states this
  plainly rather than shipping dead buttons for it.

This section is the plan for closing those gaps: a connector layer that
pulls first-party data (CRM, Search Console, analytics) into the Core, and a
knowledge graph over the Core's entities so agents can traverse relationships
between them (which personas a competitor threatens, which content depends
on which positioning claim) instead of only ever querying flat tables.
Architecturally this sits alongside multi-tenancy as a **cross-cutting
capability, not a numbered product phase** — the architecture plan already
treats multi-tenancy this way ("a structural layer, not a phase"); connectors
and the knowledge graph apply the same way across whichever agent domain
consumes them.

### 4.2 Connector architecture

**Recommendation: a small, bespoke connector interface, not a general ELT
platform (Airbyte/Fivetran), for MVP.** Concretely, a `Connector` protocol —
`fetch(cursor) -> RawBatch`, `normalize(RawBatch) -> list[CoreEntity]`, plus
metadata (`connector_type`, required OAuth scopes) — registered in a small
registry, the same shape as the existing single-purpose client modules
(`agent/tools/reddit_search.py`, `audit/engines/search_api.py`,
`audit/engines/reddit_client.py`) already use for external data. Reasoning:

- The MVP connector list is short and known (§4.7) — three sources, not
  three hundred. Airbyte's value (hundreds of pre-built connectors, schema-
  drift handling) is real but pays off at a connector count this MVP doesn't
  have yet, and it's meaningfully more infrastructure to run (its own
  metadata Postgres, a workflow engine, several pods) on top of what's
  already being self-hosted in §3.5.
- It matches this codebase's existing pattern of small, dedicated client
  modules per external source rather than a generic framework — consistent
  with the "reuse over reimplementation" principle already stated in the
  overview doc, applied here as "don't introduce a second integration
  paradigm alongside the one that already exists."
- **Escape valve, not a permanent constraint**: if the connector count grows
  past a handful, or a source Airbyte already supports well (Salesforce,
  many CRMs) becomes a priority, revisit self-hosted Airbyte on the same GKE
  cluster rather than hand-rolling more bespoke clients. Same pattern as
  pgvector-vs-Vertex-Vector-Search and Autopilot-vs-Standard elsewhere in
  this plan: the simplest thing that fits today's known scope, with a named
  condition for when to reconsider.
- The existing ad hoc external fetches (Reddit, GitHub, PageSpeed, Wikidata/
  Wikipedia, Google CSE) stay as-is — they're operator-keyed, not per-team
  OAuth, and already work. Only the new per-team, OAuth-based sources (§4.7)
  go through the new `Connector` interface; retrofitting the existing ones
  is a cleanup, not a prerequisite.

### 4.3 Storage: raw landing zone, then normalized Core entities

Two layers, not one, so a normalization-logic bug or a schema change never
means re-pulling from the source:

1. **Raw landing zone** — every connector run's raw API response lands in a
   new Cloud Storage bucket (`open-aeo-raw-ingest`, separate from the evidence
   bucket in §3.8 — different retention policy, different consumer),
   partitioned by `connector_type/team_id/date`. Replayable: if normalization
   changes, re-run it against already-fetched raw payloads instead of
   re-hitting the source API.
2. **Normalized Core entities** — the connector's `normalize()` step writes
   typed rows into the same self-hosted Supabase Postgres instance (§3.5),
   following the existing "only the owning agent/pipeline writes this
   entity" convention already used by `agent/tools/*_writer.py` (e.g.
   `competitive_signal_writer.py`, `voc_writer.py`). New entity types this
   unlocks directly: `WinLossRecord` (from the CRM connector — closes the
   gap named in §4.1), `SearchConsoleMetric` (from GSC), and a real
   analytics-backed signal set for whatever Content Production (Phase 4)
   eventually needs.
3. **Sync state**: a new `ConnectorSyncState` table (`team_id,
   connector_type, cursor, last_synced_at, status`) tracks an incremental
   watermark per team per connector so scheduled runs pull deltas, not full
   history, on every invocation.

### 4.4 Tenant credential security

Connector OAuth tokens are a materially different secret shape than anything
in §3.11: they're **per-team, dynamically created** (a customer connects
their own HubSpot/GSC account), not **per-service, operator-managed**
(`GOOGLE_API_KEY`, `STRIPE_SECRET_KEY`). Secret Manager is built for the
latter — one secret per static credential, IAM-scoped per secret — and
becomes awkward and costly at "one secret per team per connector."

**Recommendation**: store per-team OAuth tokens as encrypted columns on a new
`ConnectorConfig` table (`team_id, connector_type, encrypted_credentials,
enabled, schedule`) in the same Postgres instance, envelope-encrypted with
**Cloud KMS** — the API/connector job calls KMS to decrypt at use time; the
plaintext token never sits in a table by itself. This keeps tenant secrets
inside the same backed-up, access-controlled database as the data they
produce, while still getting real encryption-at-rest with centralized key
rotation, without paying Secret Manager's per-secret model for a number of
secrets that scales with customer count.

### 4.5 Knowledge graph

**Recommendation: model the graph as node/edge tables inside the same
Postgres instance for MVP — not a standalone graph database.** Two new
tables:

- `KgNode(id, team_id, entity_type, ref_id, properties jsonb, created_at)` —
  `ref_id` points back at the canonical row (a `Persona`, `Competitor`,
  `PositioningDoc`, `ContentInventory` item, etc.); the graph is a
  **relationship index over existing Core entities, not a second copy of
  their data**. This deliberately avoids the "two representations of the
  same entity can drift apart" failure mode the architecture plan already
  warns about for write-ownership — applied here to node data instead.
- `KgEdge(id, team_id, from_node_id, to_node_id, relation_type, properties
  jsonb, created_at)` — e.g. `persona -[threatened_by]-> competitor`,
  `content_item -[depends_on]-> positioning_claim`.

Traversal uses recursive CTEs against these two tables — no new query
language or database engine for MVP. This is a **direct generalization of a
mechanism that already exists**: `core/drift.py` and the `CoreChangeLog`
table (per `../positioning-and-staleness.md`) already answer "did this
entity change, and does a specific downstream consumer need to know" for one
hard-coded pairing (Positioning ← Grounding Loop). `KgEdge` rows are the same
kind of dependency relationship, made explicit and queryable for *any* pair
of entities instead of one hand-coded case. Concretely, this gives **Phase 5
(Cascade Propagation)** — listed as "not started" in the architecture plan,
needing exactly this kind of dependency graph to mark content stale when
positioning changes — a real substrate to build on when that phase starts,
instead of inventing one from scratch then.

- **Escape valve**: if agents need real multi-hop graph reasoning (find
  everything transitively three hops from a changed entity, graph
  algorithms like community detection) that hand-written recursive CTEs
  make awkward, revisit **Apache AGE** (openCypher on top of Postgres) on
  the same instance before reaching for a separate database — it adds a
  query language, not a new service to operate.
- **Explicit non-goal for MVP**: a standalone graph database (self-hosted
  Neo4j, managed Neo4j Aura, Spanner Graph). Each adds either a second
  stateful service to operate (on top of the Postgres StatefulSet this plan
  already accepts as new operational surface in §3.5/§7) or a cost profile
  disproportionate to an unproven graph workload. Revisit only once actual
  query patterns from agents demonstrably outgrow Postgres-as-graph.

### 4.6 How AI agents use it

Two new ADK tool-calling capabilities, added the same way existing tools
(`agent/tools/competitor_research.py`, `agent/tools/positioning_context.py`)
already give agents structured access to the Core:

- A **graph-traversal tool** — "what depends on entity X," "what threatens
  persona Y" — backed by the recursive-CTE queries in §4.5.
- A **similarity-search tool** over `pgvector` (§3.6) — "find prior evidence
  similar to this new finding," reusing embeddings generated from ingested
  connector data (CRM notes, GSC query data) and existing crawled content.

Both extend the same design principle already central to this codebase
(per the overview doc): **agents ground claims in real, queryable evidence
instead of LLM recall** — this is that principle applied to relationship
data and semantic similarity, not just raw fetched text.

### 4.7 Orchestration and MVP connector priority

- **Cloud Scheduler** triggers each enabled `ConnectorConfig` on its
  schedule → **Cloud Tasks** → a **Cloud Run Job** (`open-aeo-connectors`,
  same container image, a third entrypoint alongside `open-aeo-api`/
  `open-aeo-agent-worker`) runs one connector sync. Kept on a separate queue
  from agent-run tasks (§3.4) — connector syncs are idempotent and
  time-insensitive; agent runs are not, and the two shouldn't compete for
  the same retry/backoff budget.
- **MVP connector priority**, chosen for the ratio of gap-closed to
  integration effort:
  1. **Google Search Console** — real search performance data instead of a
     proxy signal, Google-native (same account family as Vertex AI), and
     the single most-cited "not built" integration in this repo's own docs.
  2. **HubSpot** (over Salesforce) — simpler API, generous free tier,
     directly populates the explicitly-missing `WinLossRecord` entity.
  3. **GA4** — closes the "analytics" gap, feeds Content Production
     prioritization once Phase 4 exists.
  - Deferred: support-tool VoC (Zendesk/Intercom), call-transcript tools
    (Gong), generic CMS connectors — real gaps, but none blocks a
    currently-planned phase the way the three above do.

### 4.8 Multi-tenancy

`ConnectorConfig`, `ConnectorSyncState`, `KgNode`, `KgEdge`, and every new
ingested entity type are `team_id`-scoped exactly like `Property`/`Persona`/
`CompetitiveSignal` today — no new pattern, just consistent application of
the existing one from `../multi-tenancy.md`. Worth stating explicitly because
connector OAuth tokens (§4.4) raise the stakes on getting this right: a
cross-team scoping bug here doesn't just leak audit scores, it leaks access
to a team's actual connected CRM/analytics account.

## 5. What does *not* need to change

- The three agent pipelines' internal logic (AEO, Grounding Loop,
  Positioning) — unchanged; §3.9 adds tracing *around* their LLM calls, not
  new logic inside them.
- The audit framework's 80-check config-driven engine — unchanged.
- The frontend's navigation architecture
  ([`README.md`](README.md) in this same directory) — unchanged beyond a
  billing/upgrade surface it doesn't yet have and a moved API base URL.
- Multi-tenancy's header-based identity model
  ([`../multi-tenancy.md`](../multi-tenancy.md)) — unchanged for every
  surface except `/api/billing/*` (§3.10).
- The existing operator-keyed external fetches (Reddit, GitHub, PageSpeed,
  Wikidata/Wikipedia, Google CSE) — unchanged; §4.2 deliberately doesn't
  retrofit them onto the new `Connector` interface as a prerequisite.

## 6. Migration sequence

1. **GKE cluster + self-hosted Postgres.** Stand up the Autopilot cluster,
   deploy the `supabase/postgres` StatefulSet with its PVC, confirm
   ClusterIP-only reachability. Add Alembic; verify the existing models plus
   the two new tables (`LlmUsage`, `Subscription`) migrate cleanly.
2. **Serverless VPC Access connector + Secret Manager.** Wire the connector
   into the project's VPC; move all credentials into Secret Manager.
3. **`open-aeo-api` on Cloud Run**, using the VPC connector to reach Postgres
   — still using the old in-process `threading.Thread` pattern temporarily,
   to prove the DB migration and container/deploy path independently.
4. **Switch LLM calls to Vertex AI** for Gemini (§3.7); instrument LLM call
   sites with OTel spans and `LlmUsage` writes (§3.9) — do this before the
   worker split so the new tracing is validated against the simpler
   single-service topology first.
5. **Cloud Tasks + `open-aeo-agent-worker` split.** Replace the three
   `threading.Thread(...)` call sites with enqueue calls; verify a full run
   survives a forced worker-instance restart mid-run, and that its trace and
   `LlmUsage` rows are complete despite the extra hop.
6. **Backup CronJob** for the Postgres StatefulSet, verified with an actual
   restore-from-dump test.
7. **Stripe integration.** Add the `Subscription` table, checkout/webhook/
   portal endpoints, and the billing magic-link gate; test the full
   subscribe → webhook → plan-gated-action loop against Stripe's test mode
   before going live.
8. **Load Balancer + Cloud Armor**, both backends wired into one URL map;
   cut the public DNS over.
9. **pgvector** confirmed enabled — no consumer yet.
10. **Knowledge graph tables + first connector.** Add `KgNode`/`KgEdge`,
    `ConnectorConfig`, `ConnectorSyncState` via Alembic; stand up Cloud KMS
    envelope encryption; ship the Google Search Console connector first
    (§4.7) end-to-end (OAuth → raw landing zone → normalized entity → at
    least one `KgNode`/`KgEdge` pair) before adding HubSpot/GA4, to prove
    the full path on the lowest-risk source.
11. **Graph/vector agent tools.** Add the traversal and similarity-search
    tools (§4.6) to the ADK toolset once there's real ingested data for them
    to query against — building these before step 10 would have nothing
    real to point at.

## 7. Open decisions (not resolved by this plan)

- **Real authentication, beyond the billing magic-link.** §3.10's magic link
  fixes the one surface where header-based trust was actively unsafe
  (billing); every other endpoint still trusts the identity header as before.
  Whether that's acceptable long-term, or whether the billing fix should
  become the seed of real account auth everywhere, is not decided here.
- **No HA / automatic failover for Postgres.** A single-replica self-hosted
  `StatefulSet` is a single point of failure by design for MVP — revisit
  (e.g. a Postgres operator like CloudNativePG) once uptime expectations rise
  past "MVP."
- **Backup/restore is DIY.** The `pg_dump`-to-GCS CronJob is a minimum, not
  point-in-time recovery.
- **Pricing model.** This plan assumes flat monthly tiers. `LlmUsage` (§3.9)
  is deliberately built so a future move to usage-based/metered Stripe
  billing has real data to meter against — but that move itself, and what
  the tiers/prices actually are, is a business decision outside this doc.
- **Environments.** One environment described here; staging strategy is a
  team-process decision.
- **Domain/DNS ownership** and who holds the GCP billing account (and the
  Stripe account) are outside this document's scope.
- **Connector scaling point.** §4.2 names "connector count grows past a
  handful" as the trigger to revisit Airbyte; no specific number is fixed
  here since it depends on how much per-connector maintenance burden
  (schema drift, OAuth refresh edge cases) actually shows up in practice.
- **Graph query complexity ceiling.** §4.5 names Apache AGE as the escape
  valve once recursive CTEs get unwieldy; there's no agent-driven graph
  query pattern yet to measure that against, so this is a future judgment
  call, not a pre-set threshold.

## 8. Rough cost shape (MVP traffic, not a quote)

Order-of-magnitude only, us-central1, single environment:

| Component | Approx. monthly cost driver |
|---|---|
| Cloud Run (`open-aeo-api`, scale-to-zero) | Near-$0 at low request volume |
| Cloud Run (`open-aeo-agent-worker`, min-instances=1) | ~$10–25/mo for one always-on small instance |
| GKE Autopilot cluster (single Postgres pod + PVC) | ~$30–60/mo (pod resource requests) + ~$1–3/mo (disk); cluster fee typically waived as the account's first cluster |
| Serverless VPC Access connector | ~$10/mo minimum (smallest connector, always-on) |
| Cloud Storage (webapp + evidence + backups) + Cloud CDN | Low single digits, MVP volume |
| Load Balancer + Cloud Armor | ~$20/mo base LB cost + minimal rule cost |
| Cloud Trace + Cloud Monitoring (OTLP, custom metrics) | Free tier likely covers MVP volume; low single digits beyond it |
| Secret Manager, Cloud Tasks, Cloud Scheduler | Free tier covers MVP volume |
| Cloud Run Jobs (`open-aeo-connectors`, scheduled, not always-on) | Low single digits — runs briefly, on a schedule, not continuously |
| Cloud Storage (raw ingest landing zone) | Low single digits, MVP volume |
| Cloud KMS (tenant OAuth token envelope encryption) | ~$1–3/mo (per-key + per-operation, MVP volume) |
| Vertex AI Gemini usage | Scales with actual run volume — Flash for high-volume steps keeps this down |
| Stripe | No fixed fee; ~2.9% + $0.30 per transaction (standard Checkout pricing) |

Total fixed hosting cost: roughly **$80–130/month** before Vertex AI/
Anthropic/Perplexity token costs and Stripe's per-transaction fee, both of
which scale with actual usage rather than being fixed hosting spend.
