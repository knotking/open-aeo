# AEO Audit Framework — Specification

A production-grade specification for an AI Search / Answer Engine Optimization (AEO)
audit platform: the category taxonomy, per-check definitions, scoring model,
dependency graph, execution modes, and extensibility contract. This document is the
**framework** — data-driven category/check definitions that a scoring engine consumes,
not a fixed list of checks hardcoded into scoring logic. New categories or checks are
added by writing a new JSON definition (§13), never by touching the scoring engine.

This is a fresh design, not an analysis of any existing report. Where it's useful to
note, a "Open AEO mapping" line under a category shows how it relates to what's already
built in this repo's AEO agent (`backend/open_aeo/agent/`) — informational only, not a
constraint on this design.

For which of these 80 checks are genuinely implemented today vs. explicitly stubbed
pending infrastructure this repo doesn't have, see
[`feature/README.md`](feature/README.md) — generated straight from the config, not
hand-maintained, so it can't drift from what actually runs.

---

## 1. Audit Taxonomy & Weights

| # | Category | Weight | One-line purpose |
|---|---|---|---|
| 1 | Answerability | 16% | Does content directly, extractably answer real queries? |
| 2 | Evidence & Citations | 14% | Do AI engines actually cite this domain? |
| 3 | Structured Semantics | 13% | Is the site machine-readable via schema.org/JSON-LD? |
| 4 | Entity Authority | 11% | Does the brand exist as a recognized entity in knowledge graphs? |
| 5 | Crawlability & Indexability | 10% | Can crawlers and AI agents even reach the content? |
| 6 | AI Readiness | 8% | Is the site deliberately accessible to AI crawlers/agents? |
| 7 | Content Quality & Depth | 8% | Is the content substantive, original, well-organized? |
| 8 | Trust & Credibility (E-E-A-T) | 6% | Are there verifiable signals of expertise and trustworthiness? |
| 9 | External / Community Signals | 5% | Does the brand come up organically off-site (Reddit, forums, reviews)? |
| 10 | Freshness & Maintenance | 4% | Is the content kept current and accurate? |
| 11 | Technical Performance | 3% | Does the site load fast enough to be crawled/rendered reliably? |
| 12 | Internal Linking & Architecture | 2% | Is the site structured so both users and crawlers reach key pages? |
| | **Total** | **100%** | |

Weight rationale: this platform is optimized for **AI answer-engine visibility**, not
classic SEO ranking — so Answerability and Evidence & Citations (the two categories
that most directly determine whether an LLM cites the domain) carry the most weight,
followed by the machine-readability categories that make citation *possible*
(Structured Semantics, Entity Authority). Classic ranking factors that matter less to
AI engines specifically (raw Core Web Vitals, internal link depth) are weighted low —
they still gate crawlability but aren't primary AEO differentiators.

These weights are the *defaults* the config ships with, not a fixed constant: a team
can override any category's weight for one specific property from that property's
Scan & Settings tab (`PATCH /api/properties/{id}/settings`). The override is applied
server-side at scan time (`open_aeo.audit.config_loader.apply_category_weight_overrides`)
— every other part of the config (checks, modes, dependencies, everything below) is
unaffected, and unrecognized category ids are rejected before they're ever stored.

---

## 2. Category Definitions & Checks

Each category below covers: why it matters, how LLMs/search engines/answer engines
use it, then its checks. Table columns:

- **Expected value** — what a passing site looks like
- **Severity** — how much a *missing/failing* check matters (Critical/High/Medium/Low), independent of the numeric score outcome
- **Tier** — `F` = Fast Audit (homepage, no JS render, no external APIs), `X` = Full-audit-only
- **Engine** — which execution subsystem runs it (§5 has the full matrix)
- **Evidence** — what gets stored as proof, not just a score

### 2.1 Answerability — 16%

**Why it matters:** whether content is structured as directly extractable answers is
the single largest determinant of whether an AI engine surfaces or cites a page in a
generated response.

- **LLMs** performing retrieval-augmented generation extract short, self-contained
  answer spans; content written as direct Q→A is dramatically more extractable than
  narrative prose.
- **Search engines** use nearly identical extraction logic for featured
  snippets/AI Overviews.
- **Answer engines** (Perplexity, ChatGPT Search) prioritize pages with a clear
  declarative answer near the top of the page, under headers matching query intent.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Direct-answer opening | First ~100 words directly answer the page's primary query | A single-sentence direct answer within the first 100 words | Critical | F | LLM classifier | Extracted opening text + classifier verdict | Binary → 100/0 |
| Question-formatted headers | H2/H3s phrased as real user questions | ≥30% of H2/H3s are question-phrased and query-relevant | High | F | HTML parser + heuristic | List of headers + question-match flags | Ratio → linear 0–100 |
| FAQ block presence | Visible FAQ section matching FAQPage schema | Present, matched to schema entries | High | F | HTML parser + schema parser | FAQ Q/A pairs found | Binary + coverage ratio |
| Definition clarity | Core term defined in one sentence near the top | Clear, unambiguous definition present | Medium | F | LLM classifier | Extracted definition sentence | Binary → 100/0 |
| Answer conciseness | Ratio of extractable single-sentence answers to total content | ≥1 extractable answer per ~150 words | Medium | X | LLM classifier + embedding similarity | Extractable-sentence count, positions | Ratio → bucketed 0/25/50/75/100 |
| Comparison table/list use | Tabular or list format for comparative/stepwise content | Present where content is inherently comparative | Medium | X | DOM parser | Table/list count + content-type match | Binary → 100/0 |
| TL;DR/summary presence | Explicit summary box near top of long-form content | Present on content >800 words | Low | X | HTML parser | Summary text extracted | Binary → 100/0 |
| Query-intent coverage breadth | Page addresses multiple realistic sub-questions in its space | Covers ≥3 distinct sub-intents for its topic | High | X | LLM classifier + entity extractor | Sub-intent list + coverage map | Ratio → linear 0–100 |

**Open AEO mapping:** `question_discovery_agent` generates the query set this category
is measured against; a future `answerability_agent` would classify crawled pages
directly rather than only checking third-party citation of them.

---

### 2.2 Evidence & Citations — 14%

**Why it matters:** the ultimate outcome metric — does the domain actually get cited
or mentioned when AI engines answer real questions in its problem space.

- **LLMs** with web grounding (Gemini grounding, ChatGPT browsing, Perplexity) select
  citable sources by authority + extractability + freshness combined.
- **Search engines** use citation-adjacent signals (backlinks, mentions) as ranking
  inputs, though this category is scoped to AI-citation specifically, not classic link
  equity.
- **Answer engines** are measured directly: does the domain URL appear as a
  footnote/source in a generated answer.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Citation rate | % of sampled, domain-relevant buyer questions where a grounded LLM response cites this domain | ≥30% citation rate | Critical | X | LLM grounding client (Gemini grounding, Perplexity) | Per-question citation URLs | Ratio → linear 0–100 |
| Brand mention rate | % of sampled questions where the brand is mentioned at all (cited or not) | ≥60% mention rate | High | X | LLM grounding client + plain LLM calls | Per-question mention flags | Ratio → linear 0–100 |
| Competitor share-of-voice | Domain's citation/mention share relative to named competitors across the same questions | ≥ proportional share (1/(n competitors+1)) | High | X | LLM grounding client | Per-question competitor mention counts | Ratio → linear 0–100 |
| Organic community mention rate | % of relevant Reddit/forum threads (found via domain-free queries) that organically mention the brand | ≥1 organic mention per 5 relevant threads found | Medium | X | Reddit/forum search client | Mention records (subreddit, permalink, context, sentiment) | Ratio → linear 0–100 |
| Third-party citation diversity | Distinct citation source types (review sites, press, directories, forums) | ≥3 distinct source types | Medium | X | Search/SERP API | Source list + type classification | Count → bucketed 0–100 |
| On-page source attribution | Author/org clearly identifiable as the source of claims made | Byline + org clearly present near claims | Medium | F | HTML parser | Extracted byline/org markup | Binary → 100/0 |

**Open AEO mapping:** directly implemented today by `citation_check_agent` (engine
grounding + mention rate) and `reddit_mention_agent` (organic community mentions);
`audit_scoring_agent`'s `citation_rate`/`discoverability`/`authority` scores are an
earlier, coarser version of this category's scoring model.

---

### 2.3 Structured Semantics — 13%

**Why it matters:** machine-readable structured data removes ambiguity — it's the
difference between an LLM *inferring* facts from prose and *reading* them directly.

- **LLMs** parse JSON-LD as ground truth, reducing hallucination risk on
  entity/attribute facts.
- **Search engines** use it for rich results and knowledge panel eligibility.
- **Answer engines** use it for direct fact extraction (price, rating, author, dates)
  without needing to parse prose.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Organization schema | `Organization` JSON-LD on homepage | Present with name, url, logo, sameAs | Critical | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| Article/BlogPosting schema | On content pages | Present with headline, author, datePublished | High | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| FAQPage schema | Matches visible FAQ content | Present, ≥90% match to visible Q/A | High | F | Schema parser | Schema vs. visible-content diff | Match ratio → 0–100 |
| Product/SoftwareApplication schema | If applicable to the business | Present with name, offers, aggregateRating | High | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| BreadcrumbList schema | Matches actual navigation path | Present and accurate | Medium | F | Schema parser + DOM parser | Schema vs. actual breadcrumb diff | Binary → 100/0 |
| Author/Person schema | Linked from Article schema | Present with name, sameAs | Medium | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| Publisher schema | Linked from Article schema | Present with name, logo | Medium | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| datePublished / dateModified | Present and plausible (not future-dated, not stale placeholder) | Both present, dateModified ≥ datePublished | High | F | Schema parser | Extracted date values | Binary → 100/0 |
| sameAs completeness | Links to verified external profiles | ≥3 verified sameAs links (LinkedIn, Crunchbase, Wikidata, etc.) | High | F | Schema parser | sameAs URL list | Count → bucketed 0–100 |
| LocalBusiness schema | If applicable | Present with address, geo, hours | Medium | F | Schema parser | Extracted schema object | Completeness → 0–100 |
| Structured data validity | No schema.org validator errors | Zero validation errors across sampled pages | Critical | F | Schema parser (validator) | Validator error list | Error count → penalty curve |

**Open AEO mapping:** `technical_scan_agent`'s `scan_site` tool already extracts
JSON-LD `@type` values and checks for Organization/FAQPage; this category is that
check extended to full completeness scoring per schema type rather than binary
presence.

---

### 2.4 Entity Authority — 11%

**Why it matters:** whether the brand exists as a recognized, disambiguated entity
independent of its own website — the strongest signal that reduces an LLM's
uncertainty about "is this a real, citable thing."

- **LLMs** ground entity mentions against training-data and retrieval knowledge; a
  well-established entity gets cited with more confidence than an ungrounded name.
- **Search engines** use entity graphs for Knowledge Panel eligibility.
- **Answer engines** use entity disambiguation to decide whether "Acme" in a query
  means this specific company.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Wikidata entry | Verified Wikidata item exists for the entity | Present, claims populated (industry, founding date, etc.) | High | X | Knowledge graph client | Wikidata QID + claims snapshot | Binary + completeness |
| Wikipedia page | Notable enough for a Wikipedia article | Present, not a stub | Medium | X | Knowledge graph client | Wikipedia URL + article length | Binary → 100/0 |
| Knowledge Panel presence | Google Knowledge Panel appears for brand queries | Present with correct facts | High | X | Search/SERP API | Panel screenshot + extracted facts | Binary → 100/0 |
| sameAs cross-verification | External profiles (LinkedIn, Crunchbase, GitHub, X) are live and consistent | All sameAs links resolve and match brand identity | High | F/X | Schema parser + crawler | Per-link resolution status | Ratio → linear 0–100 |
| NAP/brand-name consistency | Brand name spelled/used consistently across site and profiles | ≥95% consistency across sampled mentions | Medium | X | NER + heuristic | Name-variant list | Consistency ratio → 0–100 |
| Third-party directory presence | Listed on relevant category directories (G2, Capterra, Crunchbase, industry-specific) | Present on ≥2 relevant directories | Medium | X | Search/SERP API | Directory listing URLs | Count → bucketed 0–100 |
| Backlink domain authority (proxy) | Referring-domain diversity/quality as an authority proxy | Above category median (external index) | Low | X | External SEO index API | Referring domain count/quality snapshot | Percentile → 0–100 |

**Open AEO mapping:** this is the natural home for what `recommendation_writer_agent`
currently calls "entity_optimization" recommendations (e.g. "claim/verify Wikidata
entity") — today those are LLM-inferred from absence of evidence; this category
defines the actual checks that should back them.

---

### 2.5 Crawlability & Indexability — 10%

**Why it matters:** foundational gate — nothing else in this framework matters if
crawlers and AI agents can't reach the content at all.

- **LLMs**' web-grounding tools and **answer engines**' crawlers can only cite what
  they can fetch.
- **Search engines** can't index unreachable/blocked content.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| robots.txt validity | Present, parses correctly, doesn't blanket-block | Valid, allows key paths | Critical | F | Crawler + regex | robots.txt contents | Binary → 100/0 |
| sitemap.xml presence & validity | Present, valid XML, reasonable URL count | Valid, non-empty | Critical | F | Crawler + XML parser | sitemap contents | Binary → 100/0 |
| Sitemap coverage | % of actually-crawled pages present in sitemap | ≥95% coverage | High | X | Crawler diff | Sitemap URLs vs. crawled URLs | Ratio → linear 0–100 |
| Canonical tag correctness | Every page has a self-consistent canonical | 100% of sampled pages | High | F | HTML parser | Canonical URL per page | Ratio → linear 0–100 |
| HTTP status health | No 4xx/5xx on key pages | Zero errors on sampled key pages | Critical | X | Crawler | Status code map | Error count → penalty curve |
| Redirect chain length | Minimal redirect hops | ≤1 redirect hop | Medium | X | Crawler | Redirect chain per URL | Hop count → bucketed 0–100 |
| Orphan page detection | No critical pages unreachable via internal links or sitemap | Zero orphaned key pages | Medium | X | Crawler + link graph | Orphan page list | Count → penalty curve |
| JS-render content parity | Content present in raw HTML matches content after JS execution | ≥90% parity | High | X | Headless browser + diff | Raw vs. rendered content diff | Parity ratio → 0–100 |

---

### 2.6 AI Readiness — 8%

**Why it matters:** distinct from generic crawlability — whether the site has
*deliberately* made itself accessible and legible to AI agents/crawlers specifically,
as opposed to just traditional search bots.

- **LLMs**' training/retrieval crawlers (GPTBot, ClaudeBot, Google-Extended,
  PerplexityBot) respect their own robots directives, which many sites block by
  default or by accident.
- **Search/answer engines** increasingly look for `llms.txt`-style machine-readable
  context as a trust/clarity signal.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| llms.txt presence | Machine-readable site summary at `/llms.txt` | Present, well-formed | High | F | Crawler | File contents | Binary → 100/0 |
| AI crawler allowlist | robots.txt doesn't block GPTBot/ClaudeBot/PerplexityBot/Google-Extended | All major AI crawlers explicitly allowed or not blocked | Critical | F | Regex over robots.txt | Per-bot allow/deny status | Ratio → linear 0–100 |
| RSS/JSON feed availability | Machine-readable content feed exists | Present, up to date | Medium | F | Crawler | Feed URL + last-updated | Binary → 100/0 |
| Content licensing clarity | Clear statement on AI use/reuse of content | Present (either direction, just unambiguous) | Low | X | HTML parser + LLM classifier | Extracted licensing text | Binary → 100/0 |
| Structured content export | API or bulk export of structured content available | Present for content-heavy sites | Low | X | Crawler + API probe | Export endpoint found | Binary → 100/0 |
| Machine-readable pricing/plan data | Pricing expressed in schema (Offer/AggregateOffer), not only images/prose | Present for commercial sites | Medium | F | Schema parser | Extracted Offer schema | Binary → 100/0 |

---

### 2.7 Content Quality & Depth — 8%

**Why it matters:** thin, generic, or duplicate content is both a poor citation
candidate and a poor user experience — necessary but not sufficient without
Answerability/Semantics.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Content depth vs. topic complexity | Length/detail appropriate to the topic (not padded, not thin) | Matches category benchmark | Medium | X | LLM classifier | Word count + depth classification | Bucketed 0–100 |
| Originality | Not duplicated/boilerplate across the site or scraped elsewhere | No significant duplication detected | High | X | Embedding similarity | Similarity scores vs. corpus | Ratio → linear 0–100 |
| Original data/examples | Uses original research, data, or concrete examples vs. generic claims | ≥1 original data point per major claim | Medium | X | LLM classifier | Extracted claims + originality flags | Ratio → linear 0–100 |
| Multimedia support | Images have alt text, video has transcripts | ≥90% coverage | Medium | F/X | HTML parser | Alt-text/transcript presence map | Ratio → linear 0–100 |
| Readability | Appropriate reading level for audience | Within target band (not needlessly complex or oversimplified) | Low | F | Heuristic (readability formula) | Readability score | Bucketed 0–100 |
| Topical coverage breadth | Content cluster completeness for the product category | Covers the category's core sub-topics | High | X | Entity extractor + LLM classifier | Sub-topic coverage map | Ratio → linear 0–100 |

---

### 2.8 Trust & Credibility (E-E-A-T) — 6%

**Why it matters:** experience/expertise/authoritativeness/trust signals that both
search and answer engines use as a credibility gate before surfacing content.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Author bio/credentials | Visible author bio with relevant credentials | Present on expertise-sensitive content | High | F | HTML parser | Extracted bio text | Binary → 100/0 |
| About/Team page depth | Real team info, not generic placeholder | Named individuals, real bios | Medium | F | HTML parser + LLM classifier | Extracted team content | Binary → 100/0 |
| Contact info / physical address | Verifiable contact info present | Present, consistent with schema/NAP | Medium | F | HTML parser | Extracted contact block | Binary → 100/0 |
| HTTPS + valid certificate | Site fully served over valid HTTPS | Valid cert, no mixed content | Critical | F | Crawler (TLS check) | Cert details | Binary → 100/0 |
| Privacy policy / terms presence | Linked and accessible | Present, linked from footer | Medium | F | HTML parser | Link presence | Binary → 100/0 |
| Verifiable reviews/testimonials | Reviews traceable to a real source (not fabricated-looking) | Sourced, with platform attribution | Medium | X | LLM classifier | Extracted review + source | Binary → 100/0 |
| Editorial/fact-check disclosure | Clear on how content is reviewed/updated | Present for YMYL-adjacent content | Low | X | HTML parser | Extracted disclosure text | Binary → 100/0 |

---

### 2.9 External / Community Signals — 5%

**Why it matters:** organic, unprompted mentions in independent spaces (Reddit,
forums, review platforms) are a harder-to-game trust signal than anything on the
brand's own site, and increasingly what answer engines surface directly.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Organic Reddit mention rate | Brand mentioned in domain-free, problem-space Reddit searches | ≥1 organic mention across sampled searches | High | X | Reddit search client (OAuth) | Mention records: subreddit, permalink, context, sentiment | Ratio → linear 0–100 |
| Reddit sentiment | Sentiment of organic mentions found | Net positive/neutral | Medium | X | LLM classifier | Sentiment per mention | Bucketed 0–100 |
| Forum/dev-community mentions | Mentions on Stack Overflow, Hacker News, niche forums | Present for relevant categories | Medium | X | Search/SERP API | Mention URLs + context | Count → bucketed 0–100 |
| Review platform ratings | Presence and rating on relevant review platforms (G2, Capterra, Trustpilot) | Present, rating above category median | Medium | X | Search/SERP API | Platform + rating snapshot | Bucketed 0–100 |
| Developer community presence | GitHub stars/activity, if a dev-facing product | Active, maintained | Low | X | GitHub API | Repo stats | Bucketed 0–100 |
| Press/media mentions | Independent press coverage | Present within past 12 months | Low | X | Search/SERP API | Article URLs | Count → bucketed 0–100 |

**Open AEO mapping:** this category is exactly what `reddit_mention_agent` implements
today (deliberately domain-free query generation, organic mention detection with
context/sentiment/competing-alternatives capture).

---

### 2.10 Freshness & Maintenance — 4%

**Why it matters:** stale content erodes trust and citation likelihood; both AI
grounding tools and search engines factor recency, especially for fast-moving topics.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| dateModified accuracy | `dateModified` reflects real content changes, not a fake bump | Matches actual diff history | Medium | X | Schema parser + crawl history diff | dateModified vs. content diff | Binary → 100/0 |
| Publishing cadence | Consistent output over time | Regular cadence, no long dead periods | Low | X | Crawl history / sitemap lastmod | Publication timeline | Bucketed 0–100 |
| Stale content detection | Outdated stats/examples/screenshots flagged | None detected on sampled pages | Medium | X | LLM classifier | Flagged stale claims | Count → penalty curve |
| Changelog/update log | Visible record of what changed and when | Present for product/docs content | Low | F | HTML parser | Changelog presence | Binary → 100/0 |
| Broken-link rate over time | Internal/external links stay valid | <2% broken links | Medium | X | Crawler | Broken link list | Ratio → linear 0–100 |

---

### 2.11 Technical Performance — 3%

**Why it matters:** slow or unreliable pages degrade crawl completeness (crawl
budget) and rendering success for JS-heavy sites — an enabling factor, not a primary
AEO differentiator, hence the low weight here.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Core Web Vitals (LCP/INP/CLS) | Field or lab performance metrics | Within "Good" thresholds | Medium | X | Performance analyzer (Lighthouse/CrUX) | Metric values | Bucketed 0–100 |
| Mobile responsiveness | Renders correctly on mobile viewport | No layout/content issues | Medium | X | Headless browser | Screenshot + layout diff | Binary → 100/0 |
| Page weight / load time | Reasonable payload size and TTFB | Within category benchmark | Low | F | Crawler (timing) | Load time, byte size | Bucketed 0–100 |
| Render-blocking resources | Minimal blocking JS/CSS | Below benchmark count | Low | X | Performance analyzer | Blocking resource list | Count → bucketed 0–100 |
| HTTPS/TLS grade | Modern TLS config | A grade or equivalent | Low | F | Crawler (TLS check) | TLS scan result | Bucketed 0–100 |

---

### 2.12 Internal Linking & Architecture — 2%

**Why it matters:** affects both crawl efficiency and how confidently an LLM can
infer topical relationships between pages — lowest weight because it's an enabling
factor with the least direct effect on citation likelihood.

| Check | Description | Expected value | Severity | Tier | Engine | Evidence | Scoring |
|---|---|---|---|---|---|---|---|
| Click depth to key pages | Key pages reachable within N clicks from homepage | ≤3 clicks | Medium | X | Crawler + link graph | Click-depth map | Bucketed 0–100 |
| Anchor text descriptiveness | Internal links use descriptive, not generic ("click here"), anchor text | ≥90% descriptive | Low | F | HTML parser | Anchor text sample | Ratio → linear 0–100 |
| Contextual cross-linking | Related content links to related content | Present for topically-related pages | Low | X | Entity extractor + link graph | Cross-link map | Ratio → linear 0–100 |
| Navigation clarity | Primary nav reflects actual site structure/content clusters | Matches content taxonomy | Low | F | HTML parser | Nav structure extract | Binary → 100/0 |
| Breadcrumb presence & accuracy | Visible breadcrumbs matching real path | Present and accurate | Low | F | HTML parser + schema parser | Breadcrumb extract | Binary → 100/0 |

---

## 3. Fast Audit Specification

**Target: under 30 seconds.** Homepage only, no JavaScript rendering, no external
API calls (LLM grounding, search APIs, Reddit, knowledge-graph lookups) — everything
must come from a single raw HTML fetch plus `robots.txt`/`sitemap.xml`/`llms.txt`
fetches, parsed with a lightweight HTML/schema parser.

Checks included (all Tier `F` from §2), grouped by category:

- **Crawlability:** robots.txt validity, sitemap.xml presence & validity, canonical
  tag correctness (homepage only)
- **AI Readiness:** llms.txt presence, AI crawler allowlist, RSS/JSON feed
  availability, machine-readable pricing/plan data
- **Structured Semantics:** every schema check (Organization, Article, FAQPage,
  Product, BreadcrumbList, Author, Publisher, dates, sameAs, LocalBusiness, validity)
  — homepage only
- **Answerability:** direct-answer opening, question-formatted headers, FAQ block
  presence, definition clarity
- **Evidence & Citations:** on-page source attribution only (the only Tier-F check in
  this category — everything else needs external calls)
- **Entity Authority:** sameAs cross-verification only (resolving a handful of links
  is fast; KG/Wikidata lookups are not)
- **Content Quality:** multimedia support, readability
- **Trust:** author bio, About/Team depth, contact info, HTTPS validity, privacy
  policy presence
- **Freshness:** changelog presence only
- **Technical Performance:** page weight/load time, HTTPS/TLS grade
- **Internal Linking:** anchor text descriptiveness, navigation clarity, breadcrumb
  presence

**Explicitly excluded from Fast:** multi-page crawl, JS rendering, entity extraction
(NER/KG), LLM grounding/citation analysis, Reddit/forum search, Core Web Vitals field
data, content originality/depth analysis, freshness-over-time analysis. These all
require either multiple pages, a browser, or a network round-trip to a third-party
API slow/unreliable enough to blow the 30-second budget.

## 4. Full Audit Specification

**Scope:** 10 / 25 / 50 / 100+ pages (configurable), JavaScript rendering via headless
browser, and every Tier `F` + Tier `X` check.

What Full adds beyond Fast:

- **Multi-page crawl** — sitemap coverage, orphan detection, click-depth mapping,
  cross-linking analysis, broken-link rate, HTTP status health across the full sample
- **JS rendering** — content parity check, mobile responsiveness, render-blocking
  resources, accurate Core Web Vitals
- **Entity extraction (NER)** — feeds Entity Authority's KG/Wikidata/Knowledge Panel
  lookups and Answerability's topical-coverage-breadth check
- **LLM grounding & citation analysis** — the entire Evidence & Citations category
  beyond on-page attribution: citation rate, mention rate, competitor share-of-voice
- **Reddit/forum/SERP search** — the entire External/Community Signals category
- **Content-quality analysis at scale** — originality (embedding similarity across
  the crawled corpus), depth-vs-complexity, topical coverage breadth
- **Freshness-over-time** — requires either crawl history or a second pass to detect
  drift, so it only runs meaningfully at Full scope

Checks move from Fast → Full when they require **more than one page**, **rendered
DOM**, or **a third-party network call whose latency/cost is incompatible with a
30-second budget**. That's the single dividing line — not category membership; note
several categories (Structured Semantics, Trust, Technical Performance) have checks on
both sides of it.

## 5. Audit Modes

Four modes, each a configuration of {page count, JS rendering, external APIs} layered
on top of the Fast/Full check split:

| Mode | Pages | Target time | JS rendering | External APIs | Checks run |
|---|---|---|---|---|---|
| **Quick** | 1 (homepage) | ~15s | No | No | Critical + High severity Tier-F checks only |
| **Fast** | 5 | ~30s | No | No | All Tier-F checks, across up to 5 pages |
| **Standard** | 25 | ~2 min | Yes | Limited (schema/KG lookups; light grounding sample) | All Tier-F + most Tier-X checks, capped external-API call volume |
| **Deep** | Entire site (or configured cap, e.g. 500) | Minutes (async/background) | Yes | Full (LLM grounding, SERP, Reddit OAuth, KG, GitHub) | Every check, full external analysis, competitive benchmarking against named competitors, LLM answer simulation |

- **Quick** is a strict subset of Fast Audit's checks — only Critical/High severity,
  for an at-a-glance health check.
- **Fast** is the full Fast Audit spec (§3) run across up to 5 pages instead of just
  the homepage.
- **Standard** runs the Full Audit spec (§4) but caps expensive external calls (e.g.
  sample 10 grounded questions instead of 30, skip GitHub/press search) to hit a
  ~2-minute budget.
- **Deep** is the complete Full Audit spec at full scale, plus competitive
  benchmarking (run the same audit against named competitor domains) and LLM answer
  simulation (actually generate answers to sampled queries and check whether/how the
  domain would be cited, not just check historical grounding results).

## 6. Execution Engine Matrix

Consolidated view of which subsystem executes which category (see §2 tables for
per-check assignment):

| Engine | Categories it primarily serves |
|---|---|
| Crawler (HTTP fetch, robots/sitemap parsing) | Crawlability, AI Readiness, Technical Performance |
| HTML parser | Answerability, Structured Semantics (pre-schema), Trust, Content Quality, Internal Linking |
| Schema parser (JSON-LD extraction + validation) | Structured Semantics, Entity Authority (sameAs), Freshness |
| DOM parser | Answerability (tables/lists), Structured Semantics (breadcrumb cross-check) |
| Headless browser (JS renderer) | Crawlability (render parity), Technical Performance (CWV, mobile) |
| NER / entity extractor | Entity Authority, Content Quality (topical coverage), priority-order input to citation analysis |
| Knowledge graph client (Wikidata/Wikipedia API) | Entity Authority |
| LLM classifier | Answerability, Content Quality, Freshness (stale-content detection), Trust (review sourcing) |
| LLM grounding client (Gemini grounding, Perplexity) | Evidence & Citations |
| Search/SERP API | Entity Authority (directories, Knowledge Panel), External Signals (press, forums, reviews) |
| Reddit client (OAuth) | External/Community Signals |
| GitHub API | External/Community Signals (dev-community presence) |
| Performance analyzer (Lighthouse/CrUX) | Technical Performance |
| Embedding similarity | Content Quality (originality), Answerability (conciseness) |
| Heuristic / regex | Crawlability (robots parsing), AI Readiness (bot allowlist), Content Quality (readability) |

## 7. Scoring Model

Every check produces:

- **`raw_value`** — the actual measurement (boolean, count, ratio, or category)
- **`raw_score`** (0–100) — `raw_value` mapped through the check's own scoring
  function (binary, linear, or bucketed — see each check's `scoring_type`, §13)
- **`confidence`** (0.0–1.0) — how reliable the measurement method is. Deterministic
  checks (regex, schema parsing) default to 0.95+; LLM-classified checks default to
  0.6–0.8 depending on task difficulty; single-sample external API results (e.g. one
  grounding call) score lower than aggregated results.

**Category score:**

```
effective_weight(check) = check_weight_within_category × confidence
category_raw_score = Σ(raw_score × effective_weight) / Σ(effective_weight)
```

Renormalizing by the sum of *effective* (confidence-weighted) weights — rather than a
fixed 100% — means a category with several low-confidence checks isn't unfairly
dragged down purely by measurement uncertainty; it's still fully shaped by whatever
was confidently measured.

**Penalties (critical gates):** certain checks are flagged `critical_gate: true`. If
such a check's `raw_score` falls below a hard floor (default 20), the category score
is capped regardless of other checks — e.g. a blocked `robots.txt` caps Crawlability
at 40 even if every other crawlability check passes, because nothing else in that
category matters if the crawler can't get in.

**Bonuses:** checks flagged `bonus: true` don't count toward the weighted-average
denominator; instead, achieving them adds flat points directly to
`category_raw_score` (e.g. +5 for a genuine Wikipedia page in Entity Authority),
capped so the category can never exceed 100.

```
category_score = clamp(category_raw_score − penalty_deduction + bonus_points, 0, 100)
overall_score  = Σ(category_score × category_weight / 100)   across all 12 categories
```

**Thresholds** (applied at check, category, and overall level):

| Range | Verdict |
|---|---|
| 90–100 | Pass — Excellent |
| 70–89 | Pass — Good |
| 50–69 | Warning |
| 25–49 | Fail |
| 0–24 | Critical |

**Severity vs. verdict:** these are deliberately separate concepts. *Severity*
(Critical/High/Medium/Low, §2) is a fixed property of the check itself — how much it
matters if it fails, independent of outcome. *Verdict* (Pass/Warning/Fail/Critical,
above) is the numeric result of a specific run. A Low-severity check can still fail;
a Critical-severity check that passes contributes strongly to the score.

## 8. Recommendations Model

Every check scoring below "Pass — Good" (70) generates a recommendation with:

- **Root cause** — what's actually missing/wrong, in evidence terms
- **Business impact** — what this costs in AI/search visibility, plainly stated
- **How to fix** — concrete steps
- **Estimated effort** — S (<1 day) / M (days) / L (needs a project)
- **Expected score gain** — points, at both check and category level
- **Expected AI-visibility gain** — qualitative (Low/Medium/High), or a rough %
  where the check has a directly measurable proxy (e.g. citation rate)

Worked examples:

> **Check:** Organization schema (Structured Semantics) — scored 0/100
> **Root cause:** No `Organization` JSON-LD block found on the homepage.
> **Business impact:** LLMs and search engines have no unambiguous, structured
> statement of who this company is — they must infer it from prose, increasing
> hallucination risk and reducing Knowledge Panel / entity-graph eligibility.
> **How to fix:** Add an `Organization` JSON-LD block to the homepage `<head>` with
> `name`, `url`, `logo`, and `sameAs` (link to verified LinkedIn/Crunchbase/Wikidata
> profiles).
> **Estimated effort:** S
> **Expected score gain:** +100 on this check → +~9 pts to Structured Semantics
> category score → +~1.2 pts overall
> **Expected AI-visibility gain:** Medium — feeds directly into Entity Authority's
> sameAs/Knowledge Graph checks (see dependency graph, §9)

> **Check:** AI crawler allowlist (AI Readiness) — scored 25/100
> **Root cause:** `robots.txt` blocks `GPTBot` and `Google-Extended`; only
> `PerplexityBot` and `ClaudeBot` are allowed.
> **Business impact:** Two of the four major AI crawlers cannot index this site at
> all — it is structurally invisible to their retrieval/training pipelines regardless
> of content quality.
> **How to fix:** Remove the `Disallow` rules for `GPTBot` and `Google-Extended` in
> `robots.txt` (or scope them to genuinely sensitive paths only).
> **Estimated effort:** S
> **Expected score gain:** +75 on this check → +6 pts to AI Readiness category score
> **Expected AI-visibility gain:** High — this is a hard gate, not a ranking nuance

> **Check:** Citation rate (Evidence & Citations) — scored 10/100
> **Root cause:** Across 20 sampled buyer questions, this domain was cited in only 2
> grounded LLM responses; a named competitor was cited in 14.
> **Business impact:** The domain is effectively invisible in AI-assisted buyer
> research for its own product category.
> **How to fix:** Publish comparison/evaluation content directly answering the
> highest-value uncited questions (see Answerability recommendations for the same
> gap); strengthen Structured Semantics and Entity Authority so grounded engines have
> confident, citable facts to draw from.
> **Estimated effort:** L
> **Expected score gain:** dependent on content published — track citation rate
> longitudinally rather than estimating a single-run gain
> **Expected AI-visibility gain:** High — this check *is* the outcome metric

## 9. Dependencies

Checks and categories are not independent — some checks are inputs to others, and the
execution order (§10) follows this graph.

```mermaid
flowchart LR
    Crawl["Crawl / HTML fetch"] --> Parse["HTML parsing"]
    Parse --> Schema["Schema extraction"]
    Parse --> Answer["Answerability checks"]
    Schema --> Answer
    Schema --> StructSem["Structured Semantics score"]
    Schema --> SameAs["sameAs links"]
    Parse --> NER["Entity extraction (NER)"]
    NER --> Entities["Named entities / brand identity"]
    SameAs --> KG["Knowledge Graph lookup"]
    Entities --> KG
    KG --> EntityAuth["Entity Authority score"]
    Entities --> Queries["Domain-free query generation"]
    Queries --> Grounding["LLM grounding + Reddit search"]
    Grounding --> Evidence["Evidence & Citations score"]
    Grounding --> External["External/Community Signals score"]
    EntityAuth --> Evidence
    Answer --> AnswerScore["Answerability score"]
```

The example the prompt gave — `Organization schema → sameAs → Knowledge Graph
confidence → Entity Authority` — is the `Schema → SameAs → KG → EntityAuth` path
above; it's one strand of this larger graph, not a separate structure.

## 10. Priority Ordering

```mermaid
flowchart TD
    R1["1. robots.txt fetch"]
    R2["2. sitemap.xml fetch"]
    R3["3. llms.txt / AI-bot-allowlist fetch"]
    R4["4. URL discovery / crawl queue build"]
    R5["5. Page crawl<br/>(raw HTML; +JS render in Standard/Deep)"]
    R6["6. HTML parsing<br/>(title, meta, headers, content extraction)"]
    R7["7. Schema/JSON-LD extraction + validation"]
    R8["8. Structured Semantics scoring"]
    R9["9. Entity extraction (NER)"]
    R10["10. Answerability scoring"]

    subgraph P1["11. parallel — independent of each other once crawl+parse is done"]
        direction LR
        R11a["Trust"]
        R11b["Content Quality"]
        R11c["Freshness"]
        R11d["Technical Performance"]
        R11e["Internal Linking"]
    end

    R12["12. Entity Authority checks<br/>(KG/Wikidata/Knowledge Panel)"]
    R13["13. Domain-free Reddit query generation"]

    subgraph P2["14. slowest/most expensive — last, parallelized against each other"]
        direction LR
        R14a["Evidence & Citations<br/>(LLM grounding, SERP)"]
        R14b["External/Community Signals<br/>(Reddit)"]
    end

    R15["15. Score aggregation"]
    R16["16. Recommendation generation"]

    R1 --> R4
    R2 --> R4
    R3 --> R4
    R4 --> R5 --> R6
    R6 --> R7 --> R8
    R6 --> R9
    R6 --> R10
    R6 --> P1
    R9 --> R12
    R9 --> R13
    R12 --> P2
    R13 --> P2
    R8 --> R15
    R10 --> R15
    P1 --> R15
    P2 --> R15
    R15 --> R16
```

**Why this order:** it's dependency-first (you can't extract entities before parsing
HTML, can't generate citation-search queries before inferring what the business does),
and cost/latency-aware (the checks that hit external LLM/search APIs are deferred to
the end and run in parallel with each other, since they dominate total run time and
don't block anything else). Steps 11's five categories are mutually independent and
safe to run concurrently once the crawl/parse foundation (steps 1–7) is in place.

## 11. Extensibility & JSON Schema

The scoring engine (§7) never hardcodes a category or check — it walks a directory of
JSON definitions conforming to the schemas below. Adding a category is authoring one
new JSON file; the engine picks it up automatically.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://open-aeo.dev/schemas/audit-category.json",
  "title": "AuditCategoryDefinition",
  "type": "object",
  "required": ["id", "name", "weight", "rationale", "checks"],
  "properties": {
    "id": { "type": "string", "pattern": "^[a-z0-9_]+$" },
    "name": { "type": "string" },
    "weight": { "type": "number", "minimum": 0, "maximum": 100 },
    "rationale": {
      "type": "object",
      "required": ["why_it_matters", "llm_use", "search_engine_use", "answer_engine_use"],
      "properties": {
        "why_it_matters": { "type": "string" },
        "llm_use": { "type": "string" },
        "search_engine_use": { "type": "string" },
        "answer_engine_use": { "type": "string" }
      }
    },
    "checks": {
      "type": "array",
      "items": { "$ref": "https://open-aeo.dev/schemas/audit-check.json" }
    }
  }
}
```

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://open-aeo.dev/schemas/audit-check.json",
  "title": "AuditCheckDefinition",
  "type": "object",
  "required": [
    "id", "description", "expected_value", "severity", "tier",
    "engine", "evidence_type", "scoring_type"
  ],
  "properties": {
    "id": { "type": "string", "pattern": "^[a-z0-9_]+$" },
    "description": { "type": "string" },
    "expected_value": { "type": "string" },
    "severity": { "enum": ["critical", "high", "medium", "low"] },
    "tier": { "enum": ["fast", "full"] },
    "engine": {
      "enum": [
        "crawler", "html_parser", "dom_parser", "js_renderer", "schema_parser",
        "entity_extractor", "knowledge_graph_client", "llm_classifier",
        "llm_grounding_client", "search_api", "reddit_client", "github_api",
        "performance_analyzer", "embedding_similarity", "heuristic"
      ]
    },
    "evidence_type": {
      "enum": ["boolean", "count", "ratio", "extracted_object", "screenshot", "text_snippet", "url_list"]
    },
    "scoring_type": { "enum": ["binary", "linear", "bucketed", "penalty_curve"] },
    "critical_gate": { "type": "boolean", "default": false },
    "gate_floor": { "type": "number", "default": 20 },
    "gate_cap": { "type": "number", "default": 40 },
    "bonus": { "type": "boolean", "default": false },
    "bonus_points": { "type": "number", "default": 0 },
    "check_weight_within_category": { "type": "number", "minimum": 0, "maximum": 1 },
    "confidence_default": { "type": "number", "minimum": 0, "maximum": 1 },
    "depends_on": { "type": "array", "items": { "type": "string" } },
    "modes": {
      "type": "array",
      "items": { "enum": ["quick", "fast", "standard", "deep"] }
    },
    "recommendation_template": {
      "type": "object",
      "properties": {
        "root_cause": { "type": "string" },
        "business_impact": { "type": "string" },
        "how_to_fix": { "type": "string" },
        "estimated_effort": { "enum": ["S", "M", "L"] }
      }
    }
  }
}
```

`depends_on` (a list of other check `id`s) is what the orchestrator's plan-builder
reads to derive the execution graph in §9/§10 — dependencies are declared data, not
logic embedded in the orchestrator.

## 12. Architecture

```mermaid
flowchart TB
    Config["Config loader<br/>category/check JSON defs"] --> Orchestrator
    Orchestrator["Orchestrator<br/>plan_builder + executor"]

    subgraph Engines["Execution engines"]
        Crawler["Crawler"]
        HTMLParser["HTML/DOM parser"]
        JSRenderer["Headless browser"]
        SchemaParser["Schema parser"]
        NER["Entity extractor"]
        KGClient["Knowledge graph client"]
        LLMClassifier["LLM classifier"]
        GroundingClient["LLM grounding client"]
        SearchAPI["Search/SERP API"]
        RedditClient["Reddit client"]
        PerfAnalyzer["Performance analyzer"]
    end

    Orchestrator --> Engines
    Engines --> EvidenceStore[("Evidence store")]
    EvidenceStore --> ScoringEngine["Scoring engine<br/>normalize + weight + penalty/bonus + aggregate"]
    Config --> ScoringEngine
    ScoringEngine --> RecEngine["Recommendation engine"]
    ScoringEngine --> ReportGen["Report generator"]
    RecEngine --> ReportGen
    ReportGen --> API["API / CLI output"]
```

## 13. Suggested Folder Structure

```
audit-engine/
  config/
    categories/
      answerability.json
      evidence_citations.json
      structured_semantics.json
      entity_authority.json
      crawlability.json
      ai_readiness.json
      content_quality.json
      trust_eeat.json
      external_signals.json
      freshness.json
      performance.json
      internal_linking.json
    modes/
      quick.json
      fast.json
      standard.json
      deep.json
    schema/
      audit-category.schema.json
      audit-check.schema.json
      audit-mode.schema.json
  engines/
    crawler/
    html_parser/
    js_renderer/
    schema_parser/
    entity_extractor/
    knowledge_graph_client/
    llm_grounding_client/
    search_client/
    reddit_client/
    github_client/
    performance_analyzer/
  orchestrator/
    plan_builder.py        # resolves depends_on into an execution graph per mode
    executor.py              # runs engines, respecting parallelism from the graph
  scoring/
    normalizer.py
    weighting.py
    penalty_bonus.py
    aggregator.py
    thresholds.py
  recommendations/
    generator.py
    templates/
  reporting/
    json_report.py
    html_report.py
  tests/
    config/                  # schema-validate every category/check JSON
    scoring/
    engines/
  cli.py
  server.py
```

## 14. Deliverables Index

| # | Deliverable | Location in this document |
|---|---|---|
| 1 | Complete audit taxonomy | §1, §2 |
| 2 | Recommended weights | §1 |
| 3 | Fast audit specification | §3 |
| 4 | Full audit specification | §4 |
| 5 | Execution matrix | §6 |
| 6 | Scoring model | §7 |
| 7 | JSON schema | §11 |
| 8 | Mermaid architecture diagram | §12 |
| 9 | Mermaid dependency graph | §9 |
| 10 | Suggested folder structure | §13 |
