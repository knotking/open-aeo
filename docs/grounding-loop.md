# The Grounding Loop — Research & Intelligence + Target Audience

Phase 2 of the [six-phase architecture plan](plan/architecture-plan.md): a second,
explicitly-triggered agent pipeline that populates the Core with real,
evidence-backed market and audience data, informed in part by the recommendation/
citation backlog the AEO Agent (Phase 1) already produces. This document describes
what's actually built, not the original pitch's full six-entity vision — where the
two diverge, it says so explicitly, same convention as
[`overview/README.md`](overview/README.md).

## 1. Why a second pipeline, not a 9th AEO stage

The AEO Agent's 8-stage pipeline runs on every scan — question generation, citation
checks, and scoring all need to be fresh each time. ICP segments, personas, and
competitive signals don't: they change slowly relative to a citation check, and
researching them costs real LLM/search-API calls that shouldn't ride along on every
routine AEO scan. So the Grounding Loop is a separate `SequentialAgent`
(`backend/open_aeo/agent/research_agent.py`), triggered independently
(`POST /api/properties/{public_id}/research`), that reads the AEO Agent's
already-collected data as input rather than re-deriving it.

## 2. Pipeline stages

Four sub-agents, run in order:

1. **`audience_site_scan_agent`** — crawls the audited domain (robots.txt,
   sitemap.xml, JSON-LD, homepage content signals) via the same `fetch_site_signals`
   helper the AEO Agent's `technical_scan_agent` uses
   (`backend/open_aeo/agent/tools/_site_fetch.py`). A fresh crawl, not a reuse of the
   AEO run's — this is a separate trigger, with no shared in-memory session.
2. **`target_audience_agent`** — infers 1-3 ICP segments and 1-2 personas per
   segment, grounded in that crawled content plus this property's own past
   `Recommendation` titles (real gaps the AEO Agent already found, injected as
   `recommendation_titles` in the pipeline's initial session state). Writes via
   `write_icp`/`write_persona` — direct Core writes, the same tool-calling contract
   `recommendation_writer_agent` uses in the AEO pipeline, not a speculative
   output schema.
3. **`competitive_signal_agent`** — for each competitor named at trigger time,
   calls `research_competitor` (`backend/open_aeo/agent/tools/competitor_research.py`):
   a best-effort domain resolution + homepage fetch for the competitor's own
   self-positioning, plus a Google Custom Search query for existing "X vs Y"
   comparison content. Also has access to `competitor_mention_summary` — a
   deterministic rollup of how often that competitor already appears in this
   property's `AuditFinding.competitor_mentioned` history, precomputed before the
   pipeline runs, not re-derived by an LLM. **Writes nothing when the evidence is
   empty** — confirmed in a live run against a real test domain: the agent
   explicitly reported finding no self-positioning, no comparison content, and no
   citation history, and wrote zero fabricated signals rather than guessing.
4. **`voice_of_customer_agent`** — synthesizes the AEO Agent's own accumulated
   `RedditMention` rows for this property (via `load_reddit_history`, which computes
   `sentiment_breakdown`/`top_alternatives` deterministically — no LLM judgment on
   the countable parts) into a short set of real-mention-grounded recurring themes.
   Writes nothing when `mention_count` is 0, and says so plainly instead.

Every stage follows the same honesty rule the Audit Framework already established:
score or write for real, or explicitly state why not — never fabricate.

## 3. Data model

```mermaid
erDiagram
    Property ||--o{ ResearchRun : "triggers"
    ResearchRun ||--o{ Icp : "writes"
    Icp ||--o{ Persona : "has"
    ResearchRun ||--o{ CompetitiveSignal : "writes"
    ResearchRun ||--o{ VoiceOfCustomerSummary : "writes"

    ResearchRun {
        int id
        int property_id
        string status "running|completed|failed"
        json competitors
        string current_stage
    }
    Icp {
        int id
        int property_id
        string segment_name
        text description
        json pain_points
    }
    Persona {
        int id
        int icp_id
        string name
        string role_title
        json goals
        json pain_points
    }
    CompetitiveSignal {
        int id
        int property_id
        string competitor_name
        string signal_type "self_positioning|comparison_presence|citation_share"
        text summary
        string source_url
    }
    VoiceOfCustomerSummary {
        int id
        int property_id
        int mention_count
        json sentiment_breakdown
        json top_alternatives
        json recurring_themes
    }
```

All five tables are new, additive-only — no existing table changed. `ResearchRun`
mirrors `AgentRun`'s running/completed/failed lifecycle but is kept as its own
table rather than overloading `AgentRun`, since fields like `question_count`/
`engines` don't apply to this pipeline. Every write is append-only (no versioning
yet) — same starting point `Recommendation` had before `RecommendationEvent`
existed.

## 4. API surface

All nested under `/api/properties/{public_id}/research`:

| Method & path | What it does |
|---|---|
| `POST ""` | Triggers a run (`{"competitors": [...]}`); 202, runs in a background thread |
| `GET "/runs"` | This property's research run history |
| `GET "/runs/{id}"` | One run's status/summary |
| `GET "/audience"` | ICPs with nested personas |
| `GET "/competitive-signals"` | All competitive signals |
| `GET "/voice-of-customer"` | The latest VoC summary, or `null` |

Frontend: a new **Audience** tab in the property workspace
(`frontend/src/pages/property-workspace/AudienceTab.tsx`) — a trigger form, a live
current-stage status line while a run is in flight, and the three result sections
above.

## 5. What this deliberately does not do

The original architecture plan's Core vision named six entity types across the
Grounding Loop domain: ICP, Personas, competitive signals, Voice of Customer, and
Win/Loss. Two of those are cut here, both because no honest data source exists for
them in this project — not an oversight:

- **Win/Loss** isn't modeled at all. It would need a real CRM/sales-tool
  integration; without one, any Win/Loss data would be fabricated or placeholder,
  which violates the "never a fabricated number" principle every other check in
  this system already follows.
- **Voice of Customer has no dedicated ingestion pipeline** (no G2/Trustpilot
  reviews, no support-ticket source). What exists instead is a synthesis of Reddit
  mentions the AEO Agent's `reddit_mention_agent` already collects — real data
  already in the Core, reused rather than duplicated. If a review-platform API key
  is added later, this can grow a real ingestion stage.

Also out of scope for now:

- **No feedback into the AEO Agent's recommendation prompt.** `recommendation_writer_agent`
  doesn't yet weight gaps against ICP pain points or competitive signals — real
  value once this data has been reviewed for quality, but a clean follow-up, not
  bundled into this phase.
- **No scheduling.** Manual trigger only, same as the AEO Agent.
- **No change/version log on these entities.** Phase 3 (Positioning & Drift
  Detection) is what needs a real per-entity change log; it doesn't exist yet for
  Grounding Loop data any more than it did for the recommendation backlog before
  `RecommendationEvent` was added.

## 6. Where this fits in the six-phase plan

Per the [priority ordering](plan/architecture-plan.md#priorities) worked out before
Phase 1 was built: the Grounding Loop was deliberately sequenced *after* AI Search
Visibility, not before, so it could be informed by AEO's real gap backlog instead of
starting from nothing. It now unblocks **Phase 3 — Positioning & Messaging**, which
depends on this data existing, and is where real drift detection (the architecture
plan's stated actual differentiator) first becomes possible.
