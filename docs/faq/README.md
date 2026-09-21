# Open AEO, explained: what it is, what it does today, and what's still a plan

*A walkthrough of the idea behind Open AEO and what actually exists in this repo right
now — written for someone deciding whether to try it, not for someone already reading
the source.*

---

## The problem, in one breath

If you're a product marketer today, three things are true at once. Generative AI can
draft a technically competent blog post in seconds, so "we need more content" stopped
being the bottleneck. Buyers increasingly ask ChatGPT, Perplexity, and Google's AI
Overviews instead of clicking through ten blue links — and a huge share of those
answers cite nothing at all, so your carefully-ranked page might not even be in the
running. And most product marketing teams are one person doing the job of five,
quietly falling further behind on sales enablement while nobody notices their
battlecards went stale six months ago.

None of that is "we need to write faster." It's "we don't know what's true anymore,
and neither does anyone downstream of us." That's the problem Open AEO is built
around, and the reason its answer isn't "a
better content generator" — it's a shared source of truth (**the Core**) that a set of
specialized agents read from and write to, so that when positioning changes, everything
built on top of it can find out.

## What's actually here vs. what's on the roadmap

That full vision — six agent domains built around the Core (Research & Intelligence,
Target Audience, Positioning & Messaging, Content Production, AI Search Visibility,
Launch & Orchestration) — is documented in
[`docs/plan/architecture-plan.md`](../plan/architecture-plan.md). It is **not** what's
built. What's built is the deliberately narrow slice that was worth proving first: the
Core itself, and the one agent domain — AI Search Visibility — that answers the most
concrete, checkable question a product marketer actually has: *does anyone find us when
they ask an AI assistant about this?*

Everything below describes what exists in this repo today, not the eventual platform.

## One trigger, two engines, one Core

There are two different ways to reason about "how visible are we to AI search," and
this repo builds both — not as two things you choose between, but as one combined
run, because they trade off differently and the combination is stronger than either
alone.

**The AEO agent** (`backend/open_aeo/agent/`) is a Google ADK pipeline — eight stages
that *reason* through an audit the way an analyst would: generate the questions a real
buyer might ask, actually ask them to Gemini/Perplexity/Anthropic and see who
gets cited, crawl the site for technical/schema signals, infer what the business even
does from that crawl, search Reddit for organic mentions without ever naming the brand
in the search (so the results aren't self-fulfilling), and write prioritized,
evidence-backed recommendations. It's slower and it costs LLM calls at every stage, but
it's genuinely *investigative* — it can notice things a fixed checklist can't.

**The audit framework** (`backend/open_aeo/audit/`) is the opposite instinct: a
Lighthouse-style deterministic checklist — 12 categories, 80 checks, each one a plain
JSON definition with a severity, a scoring rule, and a recommendation template. No LLM
reasoning decides whether `robots.txt` blocks GPTBot; a regex does, the same way every
time. It's fast, cheap, and reproducible in a way the agent isn't — the tradeoff is
that it only knows what someone thought to define a check for.

As of the "embed the audit framework in the AEO agent" change, the agent runs the
checklist as its own **ninth, synthetic stage** — one "Run Audit" click produces one
`AgentRun` with a linked `AuditRun`, shown together on one page, one report. The
checklist is still real, standalone code (`open_aeo.audit.runner.run_audit_framework`)
callable on its own via the low-level `POST /api/audits` route or the audit CLI — for
scripting, CI, or a fast/no-LLM check — but that's no longer the primary, top-level
way anyone uses this day to day. The full specification for the checklist side — every
category's rationale, every check's scoring rule, the dependency graph, the JSON Schema
— is in [`docs/aeo-audit-framework.md`](../aeo-audit-framework.md) if you want the
exhaustive version; this document is the readable one.

## Scenarios: what you'd actually use this for

### "Does ChatGPT even know we exist?"

This is the AEO agent's core job. Point it at a domain and a couple of competitors,
and it generates realistic buyer questions ("best workflow automation tool for
mid-market teams," "X vs Y for enterprise security"), asks them to real models, and
tells you three numbers: **discoverability** (were you mentioned at all), **citation
rate** (did the engine actually link to you as a source), and a rough **authority**
signal (your mentions vs. your named competitors' in the same answers). Trigger it from
Project Setup (a new domain) or the Scans tab (re-running one already onboarded), watch
the live progress bar move through all 8 stages wherever you are — Scans or Analysis —
and you get a backlog of recommendations like "0/5 sampled questions cited you —
publish a comparison page that directly answers X" — each one traceable back to the
actual model output that motivated it.

### "Are people talking about us on Reddit, and are we losing to a competitor there?"

This is the part of the AEO agent that's easy to get backwards, so it's worth being
precise about how it avoids that: the agent first crawls your site to infer *what
problem you solve*, then generates Reddit search queries about that problem space —
**without ever mentioning your company or domain name**. Only after collecting real
discussion threads does it check whether you show up in them organically, and if you
don't, what got recommended instead. That ordering is the entire point: a query that
already contains your brand name will find self-referential noise, not organic
sentiment.

(Reddit tightened API access in 2023, so this needs a free OAuth app —
`REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` in `backend/.env` — to reliably return
results; without it, the agent falls back to a public endpoint that Reddit blocks for
unauthenticated traffic more often than not, and the run just completes with zero
Reddit findings rather than failing.)

### "I want a quick, repeatable health check — like running Lighthouse, but for AI visibility"

This is the audit framework's whole reason for existing. From the Scans tab, pick
**Quick** mode (homepage only, ~15 seconds, no external API calls) and you get a
scored breakdown, viewable in Analysis: is there an `llms.txt`, does `robots.txt`
accidentally block GPTBot, is there `Organization` schema with `sameAs` links, does the
page open with a direct answer or three paragraphs of marketing copy first. Every check
comes back with a `0–100` score, a severity, and — if it failed — a concrete fix.
Unlike the agent, this is deterministic: run it twice against an unchanged site and
you'll get the same numbers, which makes it the right tool for "did our last deploy
regress anything," not just a one-time snapshot.

### "I want the deepest possible audit before a board meeting"

Here's an honest one: **Deep mode exists in the config, and it does run every
implemented check with no external-API budget cap, but two of the things its name
implies — competitive benchmarking and LLM answer-simulation — are declared flags in
`deep.json` that nothing in the code reads yet.** Today, "deep" mode means "standard
mode with a bigger budget," not "runs a fundamentally different competitive analysis."
If you need real competitive comparison right now, that's what the AEO agent's
`competitors` field already does (see the first scenario) — the audit framework just
doesn't duplicate that yet.

## What's covered, concretely

**The Core** — a SQLite-backed system of record: the prioritized recommendation
backlog, a full change/version log (every recommendation's history — created by the
agent, approved/dismissed/reprioritized by a human — is queryable), raw evidence
tables for citation findings and Reddit mentions, and per-run audit history.

**The AEO agent** — all 8 pipeline stages are real and run against live sites: question
generation, multi-engine citation checking (Gemini with Google Search grounding,
Perplexity, Anthropic — each engine's actual citation-vs-mention-only
capability is modeled honestly, not assumed uniform), technical/schema crawling,
Reddit query planning and search (OAuth or graceful public-endpoint fallback), organic
mention analysis with sentiment and competing-alternatives capture, deterministic
scoring, and LLM-written recommendations. A live progress bar in the UI reflects which
of the 8 stages is actually running, because it's derived from the same pipeline
definition the backend executes — there's no separate "what stage are we on" guess to
keep in sync.

**The audit framework** — the full 12-category, 80-check taxonomy is defined as data
and schema-validated. **37 checks (every Fast-tier check) are genuinely implemented**
against live HTTP/schema/LLM calls, verified against real production sites, not just
unit tests with mocked responses. The scoring engine implements confidence-weighted
averaging, critical-gate penalties (a blocked `robots.txt` caps the whole Crawlability
category regardless of what else passes), bonus points, and a recommendation generator
that computes real expected-score-gain numbers from actual measured results — nothing
templated beyond the root-cause/fix text itself.

**Multi-tenancy** — every analyzed domain is a `Property`, owned by a team,
uniquely identified (a UUID, not just the domain string), with a merged timeline of
every AEO/audit run against it. A team can explicitly share a Property read-only with
another team, revocable at any time. "Current user/team" comes from request headers
the frontend's identity switcher sets — real data segmentation, not password
authentication. Full spec: [`../multi-tenancy.md`](../multi-tenancy.md).

**The UI** — organized around the lifecycle, not a feature list: Home (a
cross-property rollup) and Project Setup (domain registration — one trigger with
company, domain, competitors, and an audit mode that runs both the 8-stage
pipeline and the Audit Framework checklist as one linked result) are always
reachable; Scans, Settings, Analysis, and Recommendations are scoped to whichever
property is selected via a header property switcher, and stay disabled until one is.
Analysis shows progress, category breakdown, and trend lines in one place, not
two separate systems to pick between; Recommendations shows both the Audit
Framework's read-only findings from the latest scan and the AEO Agent's
actionable, HITL-editable backlog. Teams handles membership, and a header team
switcher picks which team every request is scoped to — locally there's no login
and no user to pick, so the UI asks for neither. Full
architecture: [`../implementation/README.md`](../implementation/README.md).

**Running it** — a single `docker compose up --build` starts both services with
hot-reload, verified end-to-end (build, a real audit run through the container, the
full test suite executing inside it, and data surviving a `down`/`up` cycle).

## What's honestly not covered

This list matters more than the one above, because a project that only tells you what
works isn't trustworthy about the part that doesn't.

- **Five of the six planned agent domains** (Research & Intelligence beyond citation
  checking, Target Audience, Positioning & Messaging, Content Production, Launch &
  Orchestration) aren't built. This repo is Phase 0 (the Core) + Phase 1 (AI Search
  Visibility) of a six-phase plan — see the architecture doc for the rest.
- **All 80 of the audit framework's checks are genuinely implemented now** — the last
  three gaps (multi-page crawl orchestration, the remaining Full-tier LLM
  classifications, and a real headless-browser integration) closed out over this
  project's later sessions. None of that means every check *always* scores on every
  run, though: a check still comes back honestly skipped with a stated reason whenever
  its actual precondition isn't met on a given run — no `GOOGLE_CSE_API_KEY` configured,
  no sitemap found for the audited domain, fewer than 3 dated pages discovered within
  the crawl budget, no organic Reddit mentions to judge sentiment on, and so on. A
  category with zero real checks for a given run is marked `not_assessed` and excluded
  from the overall score — it does not silently count as a failing zero. See
  `docs/feature/README.md`'s "What still legitimately skips at runtime" table for the
  complete, current list of what triggers a skip and why.
- **Competitive benchmarking and LLM answer-simulation** are declared as Deep-mode
  config flags but not wired into any executor logic yet (see the scenario above).
- **Citation tracking itself is an approximation**, not a solved problem: there's no
  official API for "does an AI engine cite my site," so this queries models directly
  and infers citation from grounding metadata. It's the closest available proxy, not
  ground truth.
- **There's still no password authentication.** Data is genuinely segmented by team
  (a team can't see another team's unshared properties), but "current user/team" comes
  from a request header the frontend sets, not a login — anyone who can set an HTTP
  header can claim to be anyone. See [`../multi-tenancy.md`](../multi-tenancy.md)'s §3
  for exactly what this does and doesn't protect against.
- **This is a local/dev demo.** No hosting, no production deployment configuration —
  Docker Compose gets you a reproducible dev environment, not a production one.

## FAQ

**Is any of this faked to look more finished than it is?**
No — and that's been a deliberate, repeated choice throughout, not just a claim.
Wherever something wasn't implemented, the code returned an explicit "skipped, here's
why" result rather than a plausible-looking number, and the scoring engine treats
skipped checks as excluded from scoring, not as failures. `engines/stub.py`'s
`STUBBED_ENGINES` dict is empty now (every engine is real), but the mechanism itself is
kept as live infrastructure — the same honest-skip path is what any check still falls
back to at runtime whenever its actual precondition isn't met (missing credential, no
sitemap found, not enough evidence to judge), not just during development.

**Why build two overlapping systems instead of picking one?**
They're not actually overlapping so much as answering different questions at different
costs. The agent is worth its latency and API cost when you want investigative
judgment (is this really a citation, or just a coincidental brand mention?). The
checklist is worth its rigidity when you want the same test to mean the same thing
every time you run it, cheaply, so you can run it often. A CI-style regression check
wants the second; a one-time deep-dive wants the first.

**Do I need API keys to try this?**
A `GOOGLE_API_KEY` (free tier available via Google AI Studio) is required for
essentially everything — both systems' LLM stages run on Gemini regardless of which
other engines are enabled, and it also covers the embedding-based checks
(`answer_conciseness`, `content_originality`). Everything else (`ANTHROPIC_API_KEY`,
`PERPLEXITY_API_KEY`, `REDDIT_CLIENT_ID`/`SECRET`, `GITHUB_TOKEN`,
`GOOGLE_PAGESPEED_API_KEY`, `GOOGLE_CSE_API_KEY`/`GOOGLE_CSE_CX`) is optional and
additive — without them you get a narrower but still real result, not an error.
`GOOGLE_PAGESPEED_API_KEY` is worth flagging specifically: PageSpeed Insights'
anonymous quota turned out to be 0 requests/day on a shared default project, not just
"low," so `core_web_vitals`/`render_blocking_resources` will skip until that key is
set — a free key from console.cloud.google.com is enough. `GOOGLE_CSE_API_KEY` +
`GOOGLE_CSE_CX` back all 7 of `search_api.py`'s checks (knowledge panel, directory
presence, backlinks, citation diversity, forums, reviews, press) — both free tiers,
but two separate setup steps (a Cloud Console API key, plus a Programmable Search
Engine ID from a different console) — see `backend/README.md` for the walkthrough.
The NER-based checks (`topical_coverage_breadth`, `brand_name_consistency`,
`contextual_cross_linking`) need no key at all — spaCy's `en_core_web_sm` model runs
locally.

**What happens if Reddit or an LLM provider blocks/rate-limits a request mid-run?**
Each engine call is wrapped so one failure doesn't take down the whole run — a blocked
Reddit query, a failed grounding call, or a missing credential all degrade to "zero
results for this part" with the reason recorded, and the rest of the pipeline keeps
going. This was tested directly against this exact deployment, not assumed.

**What would "done" look like?**
Per the architecture doc: the other five agent domains built out (the audit framework
itself is fully implemented now — all 80 checks are real code), and the cascade/drift
mechanism that's the actual differentiator in the original pitch: when positioning
changes, everything downstream that consumed the old version should be flagged stale
automatically. That doesn't exist yet — it's the reason the architecture doc calls the
Core's change log "the product's real moat," not any single agent.

## Try it

```bash
cp backend/.env.example backend/.env   # fill in GOOGLE_API_KEY
docker compose up --build
```

Backend at `localhost:8000`, UI at `localhost:5173`. Full details in the root
[`README.md`](../../README.md).
