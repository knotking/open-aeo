# Strategic Roadmap: Engineering Brand Visibility in the Age of Generative AI
*(Corrected draft — every section rewritten against what's actually built or
actually planned in this codebase, replacing invented tool names with
Open AEO's real phase roadmap.)*

## 1. The Strategic Shift: From Search Engines to Answer Engines

Startups that treat Large Language Models (LLMs) like traditional search
engines are choosing to be invisible. We have moved past the era of Search
Engine Optimization (SEO) and into the era of Generative Engine Optimization
(GEO). As ChatGPT, Gemini, and Perplexity become the "new front door" of the
internet, your brand's survival depends entirely on whether these systems
mention and cite you when someone asks. If you are not in the citation set,
you do not exist.

The fundamental problem with legacy SEO is that it optimized for a
human-curated index using proxies — keyword density, backlink counts — that
say nothing about whether an AI system will actually mention your brand when
synthesizing an answer. The fix is not a different proxy; it's **measuring
the real thing directly**: does ChatGPT mention you, does Perplexity cite you,
does Gemini's grounded response include your domain. That requires
independently querying each answer engine with realistic buyer questions and
recording, as evidence, whether your brand shows up — not guessing from
correlated signals.

To secure a brand's discovery in an AI-first ecosystem, leadership must stop
chasing search volume and start measuring, directly and per-engine, whether
their brand is actually being surfaced — and closing the gaps that measurement
finds.

## 2. Problem Definition: The Citation Gap and the Fragmented AI Landscape

Startups are currently facing a "zero visibility" crisis that standard
marketing audits cannot detect. In high-stakes sectors like Spend Management
and Neobanking, being excluded from an LLM's citation set is a terminal event
for brand discovery. When an AI synthesis tool omits your brand from a
recommendation, the business impact is absolute: you are erased from the
consumer's decision-making process at the point of intent. This is not a
ranking issue; it is a systemic exclusion caused by a fragmented AI landscape
where no two models think alike.

The following data illustrates the extreme disparity across the primary
"answer engines" *(market-level figures — verify sourcing before external use;
not Open AEO-measured)*:

| Benchmark Metric | Data Point |
|---|---|
| Semantic overlap on brands (ChatGPT vs. Gemini vs. Perplexity) | 21% |
| Source overlap across all models | 4.57% |
| Average brand recommendations per answer (ChatGPT) | ~8 brands |
| Average brand recommendations per answer (Gemini/Perplexity) | ~5 brands |

**The "So What?" Layer: The Multi-Model Mandate.** This fragmentation proves
that a one-size-fits-all content strategy is obsolete. With source overlap
this low, being cited by one engine tells you almost nothing about whether
another engine cites you too. You cannot rely on a single "authoritative"
source or a single engine's result to represent your visibility. **Per-engine
measurement is a requirement, not a nice-to-have** — a report that only checks
one answer engine is measuring a fraction of the actual exposure.

*(Note, corrected from the original: this section's data is presented as
external market research, not an Open AEO capability claim, so it needed no
factual correction — only the framing in §1/§3 around it did.)*

## 3. The Solution: What Open AEO Actually Measures and Audits Today

Open AEO audits, per engine, whether a company is discoverable, cited, and
technically positioned to be surfaced by AI answer engines — and turns every
gap it finds into an evidence-backed, prioritized recommendation.

### What's real and running today

- **Multi-engine citation checking** — Gemini, Anthropic, Perplexity, and
  Hermes (an open-weight model, via OpenRouter) are each queried independently
  with buyer questions generated from the target's own crawled content, never
  naming the company in the question itself. Gemini (via Google Search
  grounding) and Perplexity can return real citation URLs; Anthropic and
  Hermes are mention-only baselines. *(ChatGPT is not currently included —
  removed after repeated API quota failures; ~8 brands/answer per the table
  above means ChatGPT coverage is a real, named gap, not an oversight.)*
- **An 80-check technical audit framework** — schema markup, robots.txt/
  sitemap, structured data, content quality, answerability, across 12
  categories, config-driven and scored by formula. This is closer to classic
  technical SEO tooling than what most tools in this category ship, and is a
  genuine differentiator against citation-only competitors like Peec AI or
  Profound, which have thin-to-no technical audit layer.
- **Real embedding-based checks, narrow and honest about their scope** — two
  of the 80 checks use actual vector embeddings (`gemini-embedding-001`):
  whether a sentence stays meaningful once extracted from its surrounding
  context (RAG-extractability — directly relevant to whether an LLM can lift
  a self-contained answer from your page), and whether content duplicates
  itself across pages on the same site. Small, specific, and real — not
  positioned as more than it is.
- **Deterministic, confidence-weighted scoring** — every score is computed
  from findings by formula, no LLM judgment in the scoring step itself. An
  unmeasured signal is skipped with a stated reason, never guessed or scored
  as a fabricated zero.
- **Self-hosted, not a subscription** — your own LLM API keys, your own
  database, no vendor sees your prompts or results, no per-prompt billing.

### Where Open AEO differs from Peec AI / Profound — stated accurately

Not "mention tracking vs. vector alignment" — that's not a real distinction
between these products; citation/mention checking is what this whole category
does, Open AEO included. The real differences:

- **Ownership**: self-hosted infrastructure vs. a subscription SaaS product —
  no vendor sees your prompts.
- **Technical audit depth**: an 80-check framework vs. citation-tracking-only
  or a thin technical layer.
- **Honesty as an enforced convention**: every check scores for real or comes
  back explicitly skipped with a reason — never a fabricated number standing
  in for a measurement that didn't happen.

### What's on the roadmap, not built yet — named so it isn't confused with the above

- A dedicated pre-publication content-scoring tool (score draft content before
  it goes live) — doesn't exist; today's audit runs against live, already-
  crawled sites only.
- Continuous/real-time monitoring — today's runs are on-demand triggers,
  polled while in progress, not a live feed.
- A sandbox/playground for testing content iterations against AI perception.
- Competitive benchmarking beyond per-finding competitor mentions — declared
  in config for Deep mode but not wired into any scoring logic yet.
- Brand sentiment scoring — in active design as the next real addition, not
  yet built.

This infrastructure — real, verified, and honestly bounded — is the baseline
the phased roadmap below executes against.

## 4. Phased Implementation Roadmap for Startups

The original version of this section instructed readers to use specific
Open AEO tools — "the Semantic Validator," "the Monitoring and Playground
features," "the Competitive Analysis module" — that don't exist. Rather than
invent a second, parallel roadmap to keep that narrative intact, this section
maps the same three-phase logic (diagnose, transform, sustain) onto Open AEO's
**actual** phase roadmap, already defined in `docs/plan/architecture-plan.md`.

### Phase I: Audit and Diagnostic Foundation — *live today*

This phase is the AEO Agent, Open AEO's first and only fully-built product
surface, not a future capability:

- **Crawler Access Validation**: real, part of the 80-check Audit Framework's
  technical SEO category (robots.txt, sitemap.xml presence and correctness).
- **Citation Baseline**: real, across Gemini, Anthropic, Perplexity, and
  Hermes — with the honest gap named in §3: **not** ChatGPT, currently.
  Closing that gap (a working ChatGPT integration) is the single highest-
  leverage change available to make this phase match the "answer engines"
  claimed in §2's market data.
- What this phase does *not* yet do: rank *why* a competitor is winning a
  given vector/topic over you — that's diagnostic work the Grounding Loop
  (Phase 2 below) is built for, not this phase.

### Phase II: Content Transformation & Optimization — *partially built, partially real roadmap*

The original's "Semantic Validator" and "SBERT-based model alignment" don't
exist. What's real and planned instead:

- **Two genuine embedding-based signals ship today**, narrower than a general
  "alignment score": RAG-extractability (`answer_conciseness`) and same-site
  duplicate detection (`content_originality`), both using real vector
  embeddings (§3). These are honest building blocks toward "is this content
  structured the way an answer engine can use it" — not yet a unified
  pre-publication scoring tool.
- **Content Production is Phase 4 of Open AEO's real roadmap — not started.**
  Per `architecture-plan.md`, when built, it's explicitly designed to be
  **prioritized against the AEO Agent's own gap backlog** — i.e., content
  work driven by the citation/technical gaps Phase I already finds, not
  speculative content. That's the real version of "engineer content for
  citation" this section should promise — accurate to name as *planned*, not
  *available*.
- **Positioning & Messaging (Phase 3, real, built)** already exists as a
  separate, explicitly-triggered pipeline that synthesizes Grounding Loop
  data into a value proposition and differentiation — closer to "what should
  this brand's content actually say" than anything in the original section 2,
  and it's real today, unlike the tools that were named instead.

### Phase III: Continuous Monitoring and Competitive Dominance — *mostly real roadmap, one built piece*

- **Grounding Loop (Phase 2, real, built)**: a second, explicitly-triggered
  pipeline that writes real, evidence-backed competitive signals, ICP, and
  personas into the Core — this is the actual mechanism behind "know where
  competitors are winning," not a "Competitive Analysis module." Two honest
  cuts from the original six-entity vision: no Win/Loss data (would need a
  CRM integration, none exists), and Voice-of-Customer is synthesized from
  Reddit mentions only, not a dedicated ingestion pipeline.
- **"Prompt Tracking" as a persistent, trended feature is not built.** Buyer
  questions are generated fresh per scan from the site's own content, not
  maintained as a tracked list with history. Turning this into a real trended
  metric is a reasonable, currently-unplanned addition — flagged here as a
  gap, not promised as done.
- **Deep mode's competitive benchmarking is declared but not wired** —
  the flag exists in config; there's no scoring logic behind it yet. Don't
  reference "competitive benchmarking" as available in Deep mode until this
  changes.
- **Cascade Propagation (Phase 5) and Launch & Orchestration (Phase 6)** —
  both genuinely not started, per `architecture-plan.md`'s own tracking. The
  "semantic flywheel" narrative below is the right long-term shape for what
  these phases eventually deliver; it isn't something to claim is running now.

**The "So What?" Layer: The Compounding-Visibility Case.** The underlying
argument — that early, sustained visibility work compounds, and that
answer engines' own outputs become future context they draw on — is a
reasonable long-term thesis and doesn't depend on any of the corrected claims
above. It's worth keeping as the closing argument for *why* to start now,
precisely because Phase I is real and running today, not a promise.

Securing your brand's place in the future of AI-driven search is not
optional. What's asked of leadership today, accurately: run the AEO Agent
(Phase I, real), close the ChatGPT gap it exposes, and let its output steer
Grounding Loop and Positioning work that already exists — not a wider set of
tools this document used to describe as available.
