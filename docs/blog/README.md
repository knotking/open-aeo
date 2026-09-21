# What's Actually Implemented in Open AEO

A running account of what's real in this repo today, written the way the rest of
these docs are written: specific, checkable, and honest about the parts that
aren't finished. If you want the dry reference version of any of this, it's
linked throughout — this is the narrative version, including the parts that were
hard.

## The one-sentence version

Open AEO audits how AI answer engines (ChatGPT, Perplexity, Gemini, and friends)
see a company — discoverability, citation rate, authority — and turns every gap
it finds into a prioritized, evidence-backed backlog a team can work from. That's
one of six agent domains from the original
pitch; it's the one that's built.

## The headline: the audit framework is 80/80 real now

The Audit Framework is Open AEO's deterministic checklist engine — 12 categories,
80 checks, defined entirely as JSON config and scored by formula rather than LLM
judgment. For most of this project's life, a meaningful chunk of those 80 checks
were explicitly, honestly stubbed: they'd come back `skipped` with a stated
reason (needs a headless browser, needs a paid SERP API, needs multi-page crawl
orchestration) rather than a fabricated score. That was always the right call —
a category with zero measured checks gets marked `not_assessed` and excluded
from scoring, never silently counted as a failing zero — but it meant roughly
40% of the checklist wasn't actually checking anything.

That's no longer true. Every one of the 80 checks now has real code behind it:

- **The 37 Fast-tier checks** (schema parsing, HTML structure, crawlability,
  heuristics) were real from early on — live HTTP calls against the audited
  site, verified against real domains, not just unit tests.
- **`knowledge_graph_client.py`** queries Wikidata and Wikipedia's free, keyless
  public APIs directly for entity-presence checks — a site-declared `sameAs`
  link is trusted over a name-based guess, and a name match alone is never
  enough (too many companies share a name with something unrelated).
- **`github_client.py`, `performance_analyzer.py`, `embedding_similarity.py`,
  `entity_extractor.py`** closed out GitHub activity, Core Web Vitals, and two
  genuinely different uses of ML — Gemini embeddings for detecting duplicate/
  unoriginal content and self-contained "extractable" sentences, and a local
  spaCy model for named-entity checks (brand consistency, topical breadth,
  internal-linking relevance) that needed zero new credentials.
- **`search_api.py`** turned out to be the pleasant surprise: what sounded like
  it would need a paid SERP subscription actually runs on Google's free-tier
  Custom Search + Knowledge Graph Search APIs. (Whether that credential
  actually authorizes cleanly against a given Google Cloud billing account
  turned out to be its own multi-hour saga — more on that below.)
- **A real multi-page crawler** — URL frontier, sitemap parsing (including
  sitemap-index files), redirect-hop tracking, an actual internal link graph —
  replaced eight checks that used to be flatly stubbed because the crawler only
  ever fetched three opportunistic extra pages. Building this surfaced a subtle
  scoring bug before it ever shipped: naive orphan-page detection flagged
  ~140 pages on a real test site as "orphaned" purely because a 15-page crawl
  budget hadn't reached them yet. Fixed by only counting a page as orphaned if
  it was never discovered via *any* link the crawl found — visited or not —
  rather than only checking against pages actually fetched.
- **`js_renderer.py`**, the last one, needed Playwright — and the interesting
  problem wasn't the browser automation, it was that the audit pipeline
  sometimes runs synchronously from inside an already-active `asyncio` event
  loop (the AEO Agent's own trigger path), and Playwright's synchronous API
  flatly refuses to start in that situation. The fix: run it inside a
  `concurrent.futures.ThreadPoolExecutor` worker thread instead of calling it
  directly, since a fresh thread has no event loop of its own to conflict with
  — verified working both as a plain call and from inside a running
  `asyncio.run(...)`.

See [`docs/feature/README.md`](../feature/README.md) for the exhaustive,
config-generated per-check matrix, and
[`backend/open_aeo/audit/engines/stub.py`](../../backend/open_aeo/audit/engines/stub.py)
— whose `STUBBED_ENGINES` dict is now an empty `{}`, kept as live infrastructure
for whatever gets added next rather than deleted.

**What "80/80 real" doesn't mean:** every check still comes back honestly
`skipped` per-run whenever its actual precondition isn't met — no API key
configured, no sitemap found for that particular domain, not enough dated
content in the crawl budget to judge a publishing cadence. That's not a
regression from "80/80 real"; it's the same honesty convention applied at
runtime instead of at build time. A live deep-mode run against a real site
during this work landed at 68 checks scoring for real and 12 honestly skipped —
all 12 for legitimate, specific reasons, none of them silent failures.

## The Core

The system of record underneath everything: a prioritized recommendation
backlog, a full change/version log, and the raw evidence behind every finding
(citation results, Reddit mentions), persisted via SQLite/SQLAlchemy. Every
write carries a team/property scope — see
[`docs/multi-tenancy.md`](../multi-tenancy.md) for that layer's own diagram.
There's no migration tooling yet; a schema change still means deleting the
local `.db` file and letting it recreate, called out explicitly whenever a
release needs it.

## The AEO Agent

An 8-stage Google ADK pipeline that audits discoverability, citation rate, and
authority against live sites and organic Reddit discussion, writes prioritized
recommendations, then runs the Audit Framework's full checklist as a synthetic
9th stage of the *same* trigger — one action, one linked result, `AgentRun` and
`AuditRun` cross-referenced rather than two systems a user has to reconcile
themselves. Citation checking itself stays an honest approximation: there's no
official API for "does an AI engine cite my site," so it queries models
directly (Gemini, Anthropic, and Perplexity when configured) and infers
citation from grounding metadata — the closest available proxy, stated as a
proxy, not claimed as ground truth.

## Multi-tenancy

Teams, users, and `Property` — one uniquely-identified record per audited
domain, owned by a team, with a merged run timeline and explicit cross-team
sharing. Real data segmentation (a team genuinely can't see another team's
unshared properties), but no password authentication — "current user/team"
comes from a request header the frontend sets. A recent fix made this
self-healing: since a 403 here is never a legitimate permission boundary being
enforced (there's no real auth to enforce one), the frontend now clears a stale
cached identity and retries automatically instead of requiring a manual
`localStorage` clear after a dev database reset.

## The frontend

One lifecycle, not a feature list: **Home → Project Setup → Scans → Settings →
Analysis → Recommendations → (Teams)**, every stage a real sidebar item rather
than a tab bar buried inside a page. Home and Project Setup are always
reachable; the middle four are scoped to whichever property is currently
selected via a header-level `PropertySwitcher` and stay disabled until one is
picked. Full rationale for the shape of this — why Scan and Settings are split,
why Project Setup isn't a wizard, how a running scan's progress survives
navigating away and back instead of silently vanishing — is in
[`docs/implementation/README.md`](../implementation/README.md).

Two small but real fixes landed recently: a terminology cleanup (the nav layer
was calling the selected property a "domain" while the rest of the app already
called it a "property" — now consistent, with "domain" reserved for where it
correctly means the literal field you type in), and the theme toggle went from
three text buttons to a compact sun/moon/system icon control.

## What's honestly not built

Five of the original six agent domains — Grounding Loop, Positioning & Drift
Detection, Content Production, Cascade Propagation, Launch & Orchestration —
don't exist. This repo is Phase 0 (the Core) plus Phase 1 (AI Search
Visibility) of a six-phase plan; see the [architecture
plan](../plan/architecture-plan.md)'s TBD section for exactly what each
remaining phase would need. There's also no password authentication, no
production deployment configuration beyond Docker Compose, and no migration
tooling — all stated plainly rather than glossed over, same as everywhere else
in these docs.

## A live footnote: honesty doesn't stop at the code

Worth including because it's real and current, not resolved yet: the Custom
Search API credential is fully wired up in code and correctly configured
(API enabled, billing linked, key unrestricted, verified across two separate
Google Cloud projects) — and it still returns `403 PERMISSION_DENIED` on every
call, for reasons that traced all the way down to a billing-account-level hold
that only Google Cloud Billing Support can clear. Every other API on the same
key and account (Knowledge Graph Search, Gemini, PageSpeed Insights) works
fine. `search_api.py` doesn't paper over this — those specific checks sit
honestly `skipped` with the real reason attached until the support ticket
resolves, exactly the behavior this whole framework is built around. It's a
small, concrete example of the difference between "the code is honest" and
"the whole system stays honest under a real, messy, external failure" — this
project tries to hold itself to the second, harder bar.

---

*For the reference-doc version of any of this: [feature
matrix](../feature/README.md), [audit framework
spec](../aeo-audit-framework.md), [FAQ](../faq/README.md), [multi-tenancy
spec](../multi-tenancy.md), [frontend nav architecture](../implementation/README.md).*
