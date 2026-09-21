# Open-AEO

**An agentic AI Search Visibility (AEO) engine** — audits how AI answer engines see a
company, turns the gaps into a prioritized backlog, and organizes that work across
teams.

![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/typescript-6.0-3178C6?logo=typescript&logoColor=white)
![React 19](https://img.shields.io/badge/react-19-61DAFB?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![Docker Compose](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![224 tests passing](https://img.shields.io/badge/tests-224%20passing-brightgreen)
![v0.4.0](https://img.shields.io/badge/version-0.4.0-blue)

> **What this actually is, up front:** Open AEO started life as a pitch for a
> six-agent-domain "agentic product marketing platform". What's *built* is a
> deliberately narrow slice of that: the shared Core, and the one agent domain — AI
> Search Visibility — worth proving first. Every claim below describes what's real and
> running today, not the pitch. Where something is stubbed rather than implemented,
> it says so.

## Why

The market case is simple: 83% of searches now end without a
click. The AI answer engine — an LLM asked "what's the best tool for X" — is quietly
becoming a discovery layer most B2B companies have no visibility into, let alone
control over. Do you know if ChatGPT or Perplexity even mentions your product when
someone asks? Does it cite you, or your competitor?

Open AEO answers that directly: it audits a company's **discoverability**, **citation
rate**, and **authority** across AI search engines and organic community discussion
(Reddit today), then turns every gap it finds into a prioritized, evidence-backed
recommendation a team can actually act on — worked through a UI organized around that
whole lifecycle, not a scattered feature list.

## Contents

- [What's built](#whats-built)
- [The workflow](#the-workflow)
- [Architecture](#architecture)
- [Repo layout](#repo-layout)
- [Quick start (Docker)](#quick-start-docker)
- [Documentation map](#documentation-map)
- [License](#license)

## What's built

| Component | What it does | Where |
|---|---|---|
| **The Core** | System of record: a prioritized recommendation backlog, a full change/version log, and the raw evidence behind it (citation findings, Reddit mentions) — SQLite via SQLAlchemy. | `backend/open_aeo/core/` |
| **AEO Agent** | An 8-stage Google ADK pipeline that audits discoverability, citation rate, and authority against live sites and organic Reddit discussion, writes prioritized recommendations, then runs the Audit Framework's checklist as a synthetic final stage of the same trigger — one action, one linked result, not two separate systems to pick between. | `backend/open_aeo/agent/` |
| **Audit Framework** | The config-driven, deterministic checklist engine the AEO Agent embeds — 12 categories, **all 80 checks now genuinely implemented** (headless-browser rendering via Playwright, a real multi-page crawl, spaCy NER, Gemini embeddings, and free-tier Google Custom Search/Knowledge Graph APIs closed out what used to be stubbed), scored by formula rather than LLM judgment. Category weights are overridable per property, not just static config. Every check still honestly skips per-run when its actual precondition isn't met (missing credential, no sitemap found, not enough evidence) — never a fabricated score. Also runnable standalone (`POST /api/audits`, the audit CLI) for scripting/CI. See [`docs/blog/README.md`](docs/blog/README.md) for the story of how the last 17 checks got built. | `backend/open_aeo/audit/` — [full spec](docs/aeo-audit-framework.md) |
| **Multi-tenancy** | Teams, users, and `Property` — one uniquely-identified record per analyzed domain, owned by a team, with a merged run timeline and explicit cross-team sharing. | `backend/open_aeo/core/identity.py` — [full spec](docs/multi-tenancy.md) |
| **Grounding Loop** | A second, explicitly-triggered ADK pipeline (Research & Intelligence + Target Audience) — real, evidence-backed ICP segments, personas, and competitive signals, plus a Voice-of-Customer rollup synthesized from the AEO Agent's own Reddit-mention history. Writes nothing when the evidence doesn't support it — never a fabricated signal. Win/Loss and dedicated VoC ingestion are deliberately out of scope (no honest data source for either yet). | `backend/open_aeo/agent/research_agent.py` — [full spec](docs/grounding-loop.md) |
| **Positioning & Messaging** | A third, explicitly-triggered ADK pipeline that synthesizes Grounding Loop data into a value proposition and evidence-grounded differentiation/messaging — 400s if no Grounding Loop data exists yet rather than inventing one. Alongside it, a real `CoreChangeLog` mechanism: a Positioning doc computes, at read time, whether it's stale relative to the Grounding Loop data it depends on — verified live to flip correctly with zero manual re-check. | `backend/open_aeo/agent/positioning_agent.py` — [full spec](docs/positioning-and-staleness.md) |
| **UI** | A left sidebar that never changes shape, ordered around the AEO lifecycle rather than a feature list — see [below](#the-workflow). | `frontend/` — [nav architecture](docs/implementation/README.md) |

**Not built:** three of the original six agent domains (Content Production, Cascade
Propagation, Launch & Orchestration) — see the
["TBD" section](docs/plan/architecture-plan.md) of the architecture plan for exactly
what each would need. Within what *is* built, `docs/faq` gives the honest, detailed
accounting of what's real vs. stubbed rather than papering over the gaps.

This is a **local/dev-only demo**: data is genuinely segmented by team (see
[`docs/multi-tenancy.md`](docs/multi-tenancy.md)), but there's no password
authentication — "current user/team" comes from request headers the frontend sets,
not a login. No hosting or production deployment configuration beyond Docker Compose.

## The workflow

The left nav is one lifecycle, not a menu of pages:

```
Home → Project Setup → Scans → Settings → Analysis → Recommendations → Audience → Positioning → (Teams)
```

**Home** and **Project Setup** are always reachable. Home is a cross-property
dashboard — aggregate score, verdict distribution, a rule-based insight, team-wide
needs-attention, recent activity. Project Setup is where a domain gets registered
(one action: creates the property, saves its initial settings, triggers the first
scan) and, once one's selected, shows a read-only summary of it.

**Scans, Settings, Analysis, and Recommendations** are scoped to whichever property is
currently selected — via a header property switcher, not a per-property sidebar entry —
and stay disabled until one is. Scans is purely operational: trigger a run, watch it
live, see history. Settings is purely configuration: schedule-frequency preference
and per-category weight overrides, saved independently of triggering anything.
Analysis is the current run's score plus historical trend lines, both overall and
per-dimension. Recommendations shows the Audit Framework's read-only findings from
the latest scan alongside the AEO Agent's actionable, human-editable backlog.
**Audience** is the Grounding Loop's own surface — a separate "Run research" trigger
(not tied to a Scan), showing ICP segments with their personas, competitive signals
grouped by competitor, and a Voice-of-Customer summary once a research run
completes. See [`docs/grounding-loop.md`](docs/grounding-loop.md).
**Positioning** is a separate "Run positioning" trigger — disabled with an
explanatory message until Audience has real data to synthesize from — showing the
generated value proposition, differentiation points, and messaging pillars, with a
staleness banner if the Grounding Loop data it was built from has since changed.
See [`docs/positioning-and-staleness.md`](docs/positioning-and-staleness.md).

**Teams** sits apart — membership and cross-team sharing aren't scoped to any one
domain. Full rationale for every one of these decisions (why Scan and Settings are
separate, why Project Setup isn't gated, how a running scan's progress survives
navigating away and back) is in
[`docs/implementation/README.md`](docs/implementation/README.md).

## Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend — React/Vite, :5173"]
        UI["Home / Project Setup / Property workspace<br/>(Scans, Settings, Analysis, Recommendations, Audience, Positioning)"]
    end

    subgraph Backend["Backend — FastAPI, :8000"]
        API["API layer<br/>api/recommendations.py, api/runs.py, api/properties.py, api/research.py, api/positioning.py"]
        Core[("Core<br/>SQLite via SQLAlchemy<br/>+ CoreChangeLog (staleness)")]
        Agent["AEO Agent<br/>ADK SequentialAgent, 8 stages + Audit Framework"]
        Research["Grounding Loop<br/>ADK SequentialAgent, 4 stages — separate trigger"]
        Positioning["Positioning Agent<br/>ADK SequentialAgent, 1 stage — separate trigger"]
    end

    subgraph External["External services"]
        LLMs["Gemini / Anthropic / Perplexity"]
        Reddit["Reddit OAuth API"]
        Site["Target company website"]
    end

    UI <-->|fetch + react-query, polling while a run is active| API
    API <--> Core
    API -->|background thread| Agent
    API -->|background thread| Research
    API -->|background thread| Positioning
    Agent <--> Core
    Research <--> Core
    Positioning <--> Core
    Agent --> LLMs
    Agent --> Reddit
    Agent --> Site
    Research --> LLMs
    Research --> Site
    Positioning --> LLMs
```

`backend/README.md` has the pipeline's own stage-by-stage diagram; this is the
system-level view around it. Not shown here: every write into Core now carries a
team/property scope — see [`docs/multi-tenancy.md`](docs/multi-tenancy.md) for that
layer's own diagram.

<details>
<summary><strong>A full "Run scan" — sequence diagram</strong></summary>

```mermaid
sequenceDiagram
    actor User
    participant UI as Frontend
    participant API as FastAPI
    participant Core as Core (SQLite)
    participant Agent as AEO Agent

    User->>UI: "Onboard & scan" (Project Setup) or "Run scan now" (Scans)
    UI->>API: POST /api/runs
    API->>Core: create_agent_run (status=running)
    API-->>UI: 202 {id, status: "running"}
    API->>Agent: run_aeo_audit() on background thread

    loop 8 pipeline stages + Audit Framework
        Agent->>Core: update_run_stage(current stage)
        Agent->>Agent: LLM / HTTP calls (Gemini, Reddit, site crawl, ...)
        Agent->>Core: persist findings / recommendations / linked AuditRun
    end
    Agent->>Core: complete_agent_run (status=completed|failed)

    loop every 2s while any run is "running"
        UI->>API: GET /api/runs
        API->>Core: read every visible run's current_stage / status
        Core-->>API: run list
        API-->>UI: runs
        UI->>UI: derive this property's latest run, render RunProgress
    end

    UI->>API: GET /api/recommendations
    API-->>UI: backlog including the new recommendations

    User->>UI: Approve / Dismiss / Reprioritize
    UI->>API: PATCH /api/recommendations/{id}
    API->>Core: update + write recommendation_event (actor=human)
    Core-->>UI: updated recommendation
```

Progress is derived from the polling list query, not a locally-remembered run id —
see [`docs/implementation/README.md`](docs/implementation/README.md)'s §5 for why
that distinction is the difference between a progress bar that survives navigating
away and one that silently disappears.

</details>

## Repo layout

```
backend/    Python — FastAPI + Core (SQLite) + AEO agent (Google ADK) + audit framework
frontend/   TypeScript — React/Vite UI

docs/overview/                  Design overview: motivation, assumptions, scope,
                                 functional/non-functional requirements — start here
docs/plan/                      Architecture plan + strategic roadmap (including a TBD
                                 section for what Phases 4-6 still need)
docs/aeo-audit-framework.md     The audit framework's full specification
docs/grounding-loop.md          The Grounding Loop's full specification — pipeline
                                 stages, entities, and explicit scope cuts
docs/positioning-and-staleness.md  Positioning & Messaging's full specification —
                                 the CoreChangeLog/staleness mechanism
docs/multi-tenancy.md           Teams, users, properties, sharing — the
                                 data-segmentation spec
docs/implementation/            The frontend nav/workspace architecture — the
                                 lifecycle-ordered sidebar, the property switcher,
                                 how scan progress is tracked reliably
docs/feature/                   Feature matrix — all 80 audit checks, real vs.
                                 stubbed, generated from the config
docs/faq/                       A readable walkthrough: the idea, usage scenarios,
                                 what's covered vs. honestly not
docs/blog/                      A narrative account of what's implemented, told
                                 as a story rather than a reference table
docs/functional_requirements/   What the system does, as numbered requirements
docs/prompts/                   The verbatim prompts that drove this repo's
                                 development

CHANGELOG.md                    Notable changes by version
docker-compose.yml, backend/Dockerfile, frontend/Dockerfile — see "Quick start" below
```

See `backend/README.md` and `frontend/README.md` for language/framework-specific detail.

## Quick start (Docker)

The supported way to run Open AEO — one command starts both services, no local
Python/Node install needed. Requires [Docker](https://www.docker.com/) (Desktop or
equivalent) running.

```bash
cp backend/.env.example backend/.env   # fill in GOOGLE_API_KEY at minimum — required,
                                        # docker compose fails fast if this file is missing
docker compose up --build
```

| Service | URL |
|---|---|
| Backend | [http://localhost:8000](http://localhost:8000) (`GET /api/health`) |
| Frontend | [http://localhost:5173](http://localhost:5173) |

That's the whole setup — no separate seed/init step required. The Core bootstraps a
default local identity — user "local", team "local" — the first time anything needs
one, so the backlog starts empty rather than the app failing to resolve who "you"
are. `python scripts/seed.py` (see below) is only for populating optional example
data.

Both services bind-mount their source directory (`./backend:/app`,
`./frontend:/app`) and run in watch/reload mode — `uvicorn --reload` and
`vite --host 0.0.0.0` — so editing code on the host takes effect immediately, the
same as running locally. The frontend's `node_modules` is an anonymous Docker
volume (not the host's), since it's installed for Linux inside the container and a
host bind mount would shadow it with a possibly incompatible native build. The
SQLite file at `backend/data/open-aeo.db` lives on the host via the bind mount, so
data persists across `docker compose down`/`up` the same way it does locally — there's
no migration tooling yet, so a schema change occasionally means deleting that file
and letting it get recreated fresh (`CHANGELOG.md` calls it out explicitly whenever
a release needs it).

Common commands:

```bash
docker compose up --build     # (re)build images and start both services in the foreground
docker compose up -d          # same, detached
docker compose logs -f backend    # tail one service's logs
docker compose exec backend pytest      # run the backend test suite inside the container
docker compose down           # stop and remove the containers (data/open-aeo.db is untouched — it's a host file)
```

If hot-reload doesn't pick up file changes on your platform (some Docker Desktop +
host filesystem combinations don't propagate change events reliably), set
`CHOKIDAR_USEPOLLING=true` in the `frontend` service's environment in
`docker-compose.yml` as a fallback — it costs some CPU, so it's off by default.

<details>
<summary>Quick start (local, without Docker)</summary>

```bash
# Terminal 1 — backend
cd backend
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env   # fill in GOOGLE_API_KEY at minimum
python scripts/seed.py # optional — seeds 2 users/teams + example recommendations so
                        # there's something to look at; the app works without this too
uvicorn open_aeo.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev             # http://localhost:5173
```

</details>

## Documentation map

| Doc | What's in it |
|---|---|
| [`docs/overview/README.md`](docs/overview/README.md) | Design overview — motivation, assumptions, scope, functional/non-functional requirements. Start here if you're new. |
| [`docs/plan/architecture-plan.md`](docs/plan/architecture-plan.md) | The full six-agent-domain architecture, phasing, priorities, and a TBD section for what's not built |
| [`docs/aeo-audit-framework.md`](docs/aeo-audit-framework.md) | The audit framework's complete specification — taxonomy, scoring formulas, dependency graph, JSON Schema |
| [`docs/grounding-loop.md`](docs/grounding-loop.md) | The Grounding Loop's complete specification — pipeline stages, entities, and explicit scope cuts (Win/Loss, VoC ingestion) |
| [`docs/positioning-and-staleness.md`](docs/positioning-and-staleness.md) | Positioning & Messaging's complete specification — the `CoreChangeLog`/staleness mechanism, and how it differs from `core/drift.py`'s scan-drift panel |
| [`docs/feature/README.md`](docs/feature/README.md) | Feature matrix — all 80 audit checks, real vs. stubbed, generated straight from the config so it can't drift |
| [`docs/multi-tenancy.md`](docs/multi-tenancy.md) | Teams, users, properties, sharing — the data-segmentation model and its honest limits |
| [`docs/implementation/README.md`](docs/implementation/README.md) | The frontend's navigation architecture — the lifecycle-ordered sidebar, the property switcher, how running-scan progress is tracked reliably |
| [`docs/faq/README.md`](docs/faq/README.md) | A readable walkthrough: the idea, usage scenarios, what's covered vs. honestly not |
| [`docs/functional_requirements/README.md`](docs/functional_requirements/README.md) | What the system does, as numbered, verified requirements |
| [`docs/prompts/README.md`](docs/prompts/README.md) | Every prompt that drove this repo's development, verbatim |
| [`docs/blog/README.md`](docs/blog/README.md) | A narrative account of what's implemented — the same facts as the reference docs, told as a story, including the engineering problems along the way |
| [`backend/README.md`](backend/README.md) | Backend setup, structure, and the AEO agent pipeline in detail |
| [`frontend/README.md`](frontend/README.md) | Frontend setup and structure |
| [`CHANGELOG.md`](CHANGELOG.md) | Notable changes by version |

## License

[Apache License 2.0](LICENSE) — © 2026 Parag Agarwal.
