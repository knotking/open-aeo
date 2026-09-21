# Positioning & Messaging + Staleness Detection

Phase 3 of the [six-phase architecture plan](plan/architecture-plan.md): a third
agent pipeline that synthesizes [Grounding Loop](grounding-loop.md) data into a
value proposition and evidence-grounded differentiation/messaging, plus the actual
"a Core entity changed, so a downstream consumer may now be stale" mechanism the
plan calls the product's real differentiator — built for real, proven on one honest
dependency pairing. This document describes what's actually built, not the original
pitch's full cascade-everywhere vision — where the two diverge, it says so
explicitly, same convention as [`grounding-loop.md`](grounding-loop.md).

## 1. Why a third pipeline

Positioning depends on Grounding Loop data (ICPs, personas, competitive signals,
Voice of Customer) existing first — it has nothing honest to synthesize from
otherwise. It's triggered independently
(`POST /api/properties/{public_id}/positioning`), separate from both the AEO Agent
and the Grounding Loop, because a positioning doc doesn't need to regenerate every
time either of those runs. The trigger endpoint enforces the dependency directly: it
returns a real `400` — not a 202 that quietly produces nothing — if the property has
no ICPs yet.

Unlike the AEO Agent (8 stages) or the Grounding Loop (4 stages), Positioning is one
LLM stage (`positioning_writer_agent`). Every input is already-collected Core data —
no site crawl, no external search — so there's nothing to split scanning from
writing.

## 2. What gets generated

`positioning_writer_agent` reads a property's ICPs/personas, competitive signals,
and latest Voice-of-Customer summary (via `load_grounding_context`), then writes:

- **A value proposition** — what the company offers and to whom, grounded in the
  loaded ICPs.
- **2-4 differentiation points**, each required (by instruction) to cite a specific
  piece of loaded evidence — a named competitor's actual gap, or a documented ICP
  need the evidence supports. Verified in a live run: every point cited real,
  specific evidence (a competitor's actual self-positioning gap, a real 0-citation
  count, a real Voice-of-Customer theme) — no invented claims.
- **2-3 messaging pillars**, each grounded in a specific ICP/persona pain point.

Written via `write_positioning` — a direct Core write, same tool-calling contract
`recommendation_writer_agent`/`target_audience_agent` already use, not a
speculative output schema.

**Honesty posture, stated plainly:** the evidence-grounding requirement is enforced
by prompt instruction, not a structural check — there's no server-side verification
that a claimed `evidence` string actually traces back to a real `CompetitiveSignal`
or ICP pain point (unlike, say, `write_recommendation`'s `reach`, which is
server-computed and can't be guessed). This is a real, known limit, not an oversight
— it matches the posture most LLM-authored evidence in this codebase already takes.

## 3. Staleness detection — the actual mechanism

A new `CoreChangeLog` table is the general-purpose version of "the Core's
change/version log" the architecture plan calls for. One row is appended — in the
*same transaction* as the entity write itself — every time an `Icp`, `Persona`,
`CompetitiveSignal`, or `VoiceOfCustomerSummary` is created (and, for symmetry, every
time a `Positioning` is created too, so a future Phase 4 Content entity can depend on
Positioning changes the same way Positioning depends on Grounding Loop changes).

```mermaid
erDiagram
    Property ||--o{ PositioningRun : "triggers"
    PositioningRun ||--o{ Positioning : "writes"
    Property ||--o{ CoreChangeLog : "logs writes to"

    PositioningRun {
        int id
        int property_id
        string status "running|completed|failed"
    }
    Positioning {
        int id
        int property_id
        text value_proposition
        json differentiation_points
        json messaging_pillars
        int target_icp_id
        int generated_at_change_log_id "staleness anchor"
    }
    CoreChangeLog {
        int id
        int property_id
        string entity_type "icp|persona|competitive_signal|voc_summary|positioning"
        int entity_id
        string event_type "created"
    }
```

Each `Positioning` row stores `generated_at_change_log_id` — the `CoreChangeLog`
high-water mark at the moment it was generated. A property's current Positioning is
stale iff a `CoreChangeLog` row with a higher id exists for any of its Grounding
Loop dependency types. This is **computed at read time**, not a persisted status
column that could silently fall out of sync — same design decision `core/drift.py`
(see next section) already established in this codebase, for the same reason: no
write that has to be kept correct independent of the event that would invalidate it.

Verified live, against a running server, with zero test mocking: generated a
Positioning from seeded data (`is_stale: false`), added one new `Icp` for the same
property via a completely separate script, then re-fetched the existing Positioning
with no new trigger — `is_stale` had already flipped to `true`.

### Not the same thing as `core/drift.py`

This codebase already has something called "drift" — `core/drift.py`, surfaced as
the Analysis tab's "Since last scan" panel. It's unrelated: a pure diff between two
`AuditRun` rows' category scores and citation findings, answering "did this
property's scores move between two scans?" Staleness answers a different question:
"was this specific artifact generated from Core data that's since changed?" Both
mechanisms coexist deliberately — this document uses "staleness," never "drift," to
keep them distinct.

## 4. Data model

New tables, all additive — no existing table changed, no `open-aeo.db` reset
required:

- `positioning_runs` — mirrors `research_runs`'s running/completed/failed lifecycle.
- `positionings` — append-only, one row per generation (never updated in place), so
  "was this generated before or after X changed" stays a stable question across
  regenerations. `GET .../positioning` returns the most recent row; `GET
  .../positioning/history` returns all of them, each with its own computed
  `is_stale` (a past Positioning is naturally always stale once a newer one exists).
- `core_change_log` — described above.

## 5. API surface

All nested under `/api/properties/{public_id}/positioning`:

| Method & path | What it does |
|---|---|
| `POST ""` | Triggers a run; **400** if no Grounding Loop data exists yet, else 202 |
| `GET ""` | The current Positioning + computed `is_stale`; `200 + null` if none exists yet (not 404 — matches `.../research/voice-of-customer`'s established convention for this shape of "optional current state" read) |
| `GET "/history"` | Every Positioning ever generated, newest first |
| `GET "/runs"` / `GET "/runs/{id}"` | Run history/status |

Frontend: a new **Positioning** tab — a trigger (replaced by an explanatory message
when no Grounding Loop data exists), the current value proposition/differentiation/
messaging, a staleness banner shown only when `is_stale`, and a collapsible version
history.

## 6. What this deliberately does not do

- **No cascade beyond Positioning.** The `CoreChangeLog` primitive is real and
  reusable, but nothing consumes a `Positioning` change yet, because Content
  Production (Phase 4) — the thing that would — doesn't exist. Building speculative
  cascade logic now would mean guessing at a shape Phase 4 hasn't earned.
  `Positioning` writes still append to `CoreChangeLog` (`entity_type="positioning"`)
  specifically so Phase 4 can plug into the same mechanism without a redesign.
- **No auto-regeneration when stale.** A stale flag is a signal for a human to act
  on (or a later phase to automate); this phase doesn't auto-resolve it.
- **No change/version log entries beyond "created."** These entities have no
  update/delete path yet, so `event_type` only ever has one value today.

## 7. Where this fits in the six-phase plan

Per the [priority ordering](plan/architecture-plan.md#priorities): Positioning was
sequenced after the Grounding Loop specifically so it would have real data to
synthesize from. It now unblocks **Phase 4 — Content Production**, which depends on
Positioning's output to avoid generating content speculatively, and **Phase 5 —
Cascade Propagation**, which extends this same `CoreChangeLog` primitive rather than
inventing a new one.
