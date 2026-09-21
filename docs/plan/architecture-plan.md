# Open AEO — High-Level Architecture & Phased Plan

## Context

Open AEO is pitched as an "agentic product marketing platform." Two pieces define the
product itself:

- **The Solution** — a 4-stage loop: **Intelligence → Positioning → Content →
  AI Visibility**, all kept in sync by **one shared source of truth**.
- **Product Architecture** — names that shared source of truth **"The Core"**
  (a knowledge substrate holding ICP, Personas, Battlecards, Win/Loss, Positioning,
  Messaging, Content Inventory, Trends) surrounded by **six agent domains** that each
  read from and write to it: Research & Intelligence, Target Audience, Positioning &
  Messaging, Content Production, AI Search Visibility (AEO), and Launch & Orchestration.
  The stated mechanic: "updates cascade automatically across all dependent assets."

Read together with the stated problem — *"The pain is not slow content, the pain
is GTM truth fragmentation"* and its call-out of silent **drift** (positioning changes
that leave battlecards/blogs/decks outdated) — the product's real differentiator isn't
any single agent, it's **The Core plus the cascade/drift mechanism that keeps everything
else honest**. This plan treats that as the architectural center of gravity, not an
add-on.

This is a high-level architecture and phasing plan only — no tech stack, framework, or
implementation detail. Those are deferred to a follow-up discussion.

## High-Level Architecture

```mermaid
flowchart TB
    Core[("THE CORE<br/>shared knowledge substrate<br/>ICP · Personas · Positioning · Messaging<br/>Battlecards · Win/Loss · Content Inventory<br/>Trends · (change/version log)")]

    RI["Research & Intelligence<br/>(competitive/market/VoC/win-loss)"]
    PM["Positioning & Messaging<br/>(framework, drift detection, diff.)"]
    CP["Content Production<br/>(long-form, battlecards, case studies)"]
    TA["Target Audience<br/>(ICP, personas, messaging fit)"]
    AEO["AI Search Visibility (AEO)<br/>citations, share of voice, gaps"]
    LO["Launch & Orchestration<br/>(launch briefs, campaign readiness)"]

    Core <-->|reads/writes| RI
    Core <-->|reads/writes| PM
    Core <-->|reads/writes| CP
    Core <-->|reads/writes| TA
    Core <-->|reads/writes| AEO
    Core <-->|reads/writes| LO

    RI --> PM --> CP
    RI --> TA
    CP --> AEO
    AEO --> LO
```

*(All six agent domains read/write the Core directly — the diagram also keeps the
product-flow arrows from the original design: Research & Intelligence feeds Positioning
& Messaging and Target Audience; Positioning feeds Content Production; Content feeds AI
Search Visibility; AI Search Visibility feeds Launch & Orchestration.)*

Two structural layers, not one:

1. **The Core** — system of record + change propagation. Every agent domain's output is
   a write to the Core, not a standalone artifact. The Core needs a change/version log
   so that a write (e.g., a positioning update) can be detected as **drift** by anything
   downstream that consumed the old value (a battlecard, a blog). This propagation
   mechanism is the product's actual moat per the problem statement — it should be designed
   as a first-class subsystem, not bolted on after the agents exist.
2. **Agent domains** — six specialized read/write clients of the Core. Each has a narrow
   scope of Core entities it owns (writes) versus consumes (reads only). Ownership
   boundaries matter architecturally: two agents writing the same Core entity is exactly
   the "no shared truth" failure mode the product exists to solve.

## Priorities

The Core is still the non-negotiable first build. Among the six agent domains, priority
is no longer pure dependency order — **AI Search Visibility (AEO) is prioritized first**,
ahead of the grounding agents:

1. **The Core's data model and change-tracking mechanism** — nothing else can exist
   without a shared substrate, and the cascade/drift behavior is the hard, differentiated
   part. Under-investing here early just reproduces the fragmentation problem this plan
   diagnoses.
2. **AI Search Visibility (AEO)** — built first among the agents. It continuously audits,
   optimizes, and monitors discoverability, citation rate, and authority across AI search
   engines, and automatically generates prioritized recommendations spanning content,
   technical SEO, structured data, and entity optimization. None of that requires
   Positioning or Content to exist yet: auditing/monitoring runs against the external
   answer-engine landscape, and citation rate can baseline against a company's existing
   published content rather than waiting for new content. Building
   it first also lines up with the market-urgency case (83% zero-click rate) —
   it's the most demoable proof of the category's timing. Its prioritized-recommendation
   output writes directly into the Core as a backlog of "what's missing," which then
   *drives* what the grounding and content agents (and technical/structured-data work)
   should prioritize, rather than the other way around.
3. **Grounding agents (Research & Intelligence, Target Audience)** — populate the Core
   with competitive signals, ICP, personas, VoC, and win/loss, now informed in part by the
   gaps AEO already surfaced.
4. **Positioning & Messaging** — the synthesis layer, and the one named as the
   source of drift. This is where "drift detection" as a concrete, demoable
   capability should first appear.
5. **Content Production** — the highest-legacy-leverage domain (a company's existing
   content corpus can seed/train it) and the most visible output to a
   buyer. With AEO already running, this agent has a ready-made backlog (AEO's gaps) to
   close from day one instead of producing content speculatively.
6. **Launch & Orchestration** — a capstone consumer that pulls current state from every
   other domain to assemble launch briefs and campaign readiness. It's the best
   end-to-end proof of "one shared source of truth," so it still comes last, after the
   domains it orchestrates are real.

## Phases

**Phase 0 — Core Foundation.** Define the Core's entity model (ICP, Personas,
Positioning, Messaging, Battlecards, Win/Loss, Content Inventory, Trends) and its
change/version log. Because Phase 1 is now AEO, the entity model needs to accommodate a
**prioritized recommendation backlog** from day one — spanning content, technical SEO,
structured data, and entity optimization — not just content-shaped entities; treat this
as a first-class Core entity type, not a Content Production sub-type, since technical
SEO/structured data/entity work doesn't obviously belong to any one downstream agent.
Define read/write ownership per future agent domain up front, even before those agents
exist, so entity boundaries aren't renegotiated later. No agents yet.

**Phase 1 — AI Search Visibility (AEO).** Build this agent first, ahead of the grounding
agents. It continuously audits, optimizes, and monitors the company's discoverability,
citation rate, and authority across AI search engines, and automatically generates
prioritized recommendations across four surfaces: content, technical SEO, structured
data, and entity optimization. None of this requires Positioning or Content to exist
yet — auditing/monitoring runs against the external answer-engine landscape. The
prioritized recommendations are what write into the Core as an explicit backlog.
Success looks like: the Core holds a real,
externally-sourced, prioritized list of discoverability/citation/authority gaps —
spanning content, technical SEO, structured data, and entity optimization — before any
other agent has run.

**Phase 2 — Grounding Loop.** Build Research & Intelligence and Target Audience, writing
competitive/market/VoC/win-loss data and ICP/personas into the Core — partly steered by
the gap backlog Phase 1 already produced. Success looks like: the Core holds data that
came from an external source, not a placeholder.

**Phase 3 — Positioning & Drift Detection.** Build Positioning & Messaging, consuming
Phase 2 data to produce a messaging framework and differentiation. Implement drift
detection against the Phase 0 change log: a Core update should be able to flag itself as
"downstream consumers may now be stale." This is the first point the product's central
claim becomes real and demoable.

**Phase 4 — Content Production.** Build the agent that turns Positioning output (plus
the existing content corpus) into long-form assets, battlecards, and case studies,
with a QA step, prioritized against the gap backlog AEO already surfaced in Phase 1.

**Phase 5 — Cascade Propagation (cross-cutting).** Once Content exists and consumes
Positioning, close the loop the problem statement promises: a positioning change should
be able to mark specific dependent content assets as stale/outdated, not just log an
abstract change. This is where "updates cascade automatically across all dependent
assets" becomes a real, testable behavior rather than an architectural aspiration.

**Phase 6 — Launch & Orchestration.** Build the top-level agent that assembles launch
briefs and campaign readiness by reading current state across all five other domains.
This is the end-to-end proof point: a launch brief that is provably current because
everything under it is.

## MVP Scope

The MVP is **Phase 0 + Phase 1 only**, plus a UI. The other four agent domains
(Grounding Loop, Positioning, Content Production, Launch & Orchestration) are out of
scope until this MVP validates the Core + AEO loop on its own.

MVP components:

1. **The Core** (Phase 0) — entity model + change/version log, including the
   prioritized recommendation backlog as a first-class entity.
2. **AI Search Visibility (AEO) agent** (Phase 1) — audits, monitors, and generates
   prioritized recommendations (content, technical SEO, structured data, entity
   optimization), writing them into the Core's backlog.
3. **UI** — the human-facing layer that makes 1 and 2 tangible on their own, since no
   other agent exists yet to consume the Core automatically:
   - **Core state view** — read-only visibility into what's currently in the Core
     (the recommendation backlog and its audit history), so the Core isn't a database
     nobody can see.
   - **AEO recommendations view** — the agent's prioritized output, filterable by
     surface (content / technical SEO / structured data / entity optimization) and by
     signal (discoverability / citation rate / authority).
   - **Human-in-the-loop actions** — approve, dismiss, or reprioritize a
     recommendation. This stands in for the automated downstream agents that don't
     exist yet: in the MVP, a human closes the loop that Phase 4 (Content Production)
     and later phases would otherwise close automatically.

   Architecturally, the UI is a **consumer of the Core** (read access) with narrow,
   scoped write access limited to the recommendation backlog's status/priority
   fields — it is not a seventh agent domain, and it does not get general write
   access to Core entities.

**MVP done-criteria:** a user can see a real, externally-sourced, prioritized
discoverability/citation/authority backlog generated by the AEO agent, and act on it
(approve/dismiss/reprioritize) through the UI — with none of the other five agent
domains built yet.

## Multi-Tenancy — a structural layer, not a phase

Every agent domain's writes were originally described as going straight to "the
Core" as if it were one flat, global store. As of the multi-tenancy addition (see
[`../multi-tenancy.md`](../multi-tenancy.md) for the full spec), that's no longer
true: the Core is now partitioned by **team**, and every analyzed domain is a
first-class `Property` entity — owned by a team, uniquely identified, carrying a
merged timeline of every agent/audit run against it, and explicitly shareable with
another team read-only. This applies uniformly to whatever's built for Phases 2–6
too, not just Phase 1 — a future Positioning agent's writes would be team/property
scoped exactly like the AEO agent's are today. Identity is header-based, not
password-authenticated (a deliberate scope decision, not an oversight — see the
linked doc's §3), so this is real data segmentation without being real
authentication.

## TBD — What Still Needs to Be Built

**Phase 0 (Core Foundation)**, **Phase 1 (AI Search Visibility)**, **Phase 2
(Grounding Loop)**, and now **Phase 3 (Positioning & Staleness Detection)**, plus
the UI, are built — see [`../faq/README.md`](../faq/README.md) for the full, current
account of what's real vs. stubbed within that scope. Everything below Phase 3 is
not started.

**Phase 2 — Grounding Loop (built, narrower than originally scoped).** The
Research & Intelligence and Target Audience agents both exist, as a second,
explicitly-triggered pipeline alongside the AEO agent (see
[`../grounding-loop.md`](../grounding-loop.md) for the full spec). ICP, Personas,
and competitive signals are now real Core entity types, populated with real,
evidence-backed findings — not LLM speculation — and partly informed by the
recommendation/citation backlog Phase 1 already produces. Two deliberate cuts from
the original six-entity vision, both because no honest data source exists for them
in this project yet: **Win/Loss** isn't modeled at all (would need a CRM/sales-tool
integration), and **Voice of Customer** has no dedicated ingestion — it's synthesized
entirely from Reddit mentions the AEO agent's `reddit_mention_agent` already
collects, not a new external source.

**Phase 3 — Positioning & Staleness Detection (built, narrower than originally
scoped).** The Positioning & Messaging agent exists — a third, explicitly-triggered
pipeline that synthesizes Phase 2's Grounding Loop data (ICPs/personas, competitive
signals, Voice of Customer) into a value proposition and evidence-grounded
differentiation/messaging (see [`../positioning-and-staleness.md`](../positioning-and-staleness.md)
for the full spec). More significantly, **a real version of the change/version-log
mechanism this plan calls "the product's real differentiator" now exists**: a
general-purpose `CoreChangeLog` table records every write to a Grounding Loop entity,
and a Positioning doc computes, at read time, whether it was generated before or
after the data it depends on last changed — a genuine "a Core entity changed, so a
downstream consumer may now be stale" signal, not just a narrower same-purpose
category-score/citation diff (that's `core/drift.py`'s separate, pre-existing "Since
last scan" panel — the two are unrelated mechanisms, see the linked doc for why they
don't overlap). The honest limit: this is proven on exactly one dependency pair
(Positioning ← Grounding Loop). It doesn't yet cascade to anything else, because
nothing else (Content) exists to cascade to — that's Phase 5's job once Phase 4
exists.

**Phase 4 — Content Production.** Not started. Needs a Content Inventory Core entity
type (doesn't exist) and the generation/QA pipeline itself. Depends on Phase 3's
Positioning output to avoid producing content speculatively, per the priorities above.

**Phase 5 — Cascade Propagation.** Not started. Phase 3 proved the staleness
*primitive* (`CoreChangeLog` + a read-time comparison) works on one pairing; this
phase is extending the same primitive so a Content asset can register itself as a
dependent of Positioning changes the same way Positioning already depends on
Grounding Loop changes — infrastructure, not a new mechanism to invent.

**Phase 6 — Launch & Orchestration.** Not started. Depends on Phases 2–4 existing to
read from; there's nothing for it to orchestrate yet.

**Within Phase 1 (built, but not complete).** The AEO agent and audit framework are
real and run against live sites, but neither is exhaustive:

- The audit framework: 34 of its 80 checks are explicitly stubbed (skipped with a
  stated reason, not faked) pending infrastructure this repo doesn't have yet — a
  headless browser, a real NER model, a Knowledge Graph client, a paid SERP API
  subscription, a GitHub API integration, performance/Lighthouse tooling, an
  embedding model, and general multi-page crawl orchestration (URL frontier, link
  graph). Full breakdown: [`../aeo-audit-framework.md`](../aeo-audit-framework.md).
- Deep mode's `competitive_benchmarking` and `llm_answer_simulation` flags are
  declared in config but not wired into any executor logic — running Deep mode today
  is "Standard mode with a bigger budget," not a distinct competitive-analysis
  capability.

**Also still open, from "Deferred to the implementation discussion" below.** Phase
0+1's implementation choices (Python/FastAPI, Google ADK for the agent, SQLite for
the Core, React for the UI, Docker Compose for local dev) were made *for that scope*
— whether Phases 2–6 reuse them as-is hasn't been decided or tested. Hosting/
deployment beyond local dev, and team/sequencing estimates for the remaining phases,
are both still genuinely open.

## Deferred to the implementation discussion

Tech stack, agent runtime/orchestration framework, storage choice for the Core, hosting,
and team/sequencing estimates are intentionally out of scope here and will be decided
once this phase structure is agreed.
