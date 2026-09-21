# Audit Framework — Feature Matrix

Every check the Audit Framework's config defines, and whether it runs against real evidence today. Generated from the actual config — `backend/open_aeo/audit/config/categories/*.json` cross-referenced against `backend/open_aeo/audit/engines/stub.py` — not hand-maintained, so it can't drift from what the code actually does. See [`../aeo-audit-framework.md`](../aeo-audit-framework.md) for the full specification (scoring formulas, dependency graph, JSON Schema) and [`../faq/README.md`](../faq/README.md) for the narrative version of how this got here.

**A skipped check is never a fake score.** Every engine below can still come back skipped at runtime for reasons outside its control — a missing API key, a page that failed to fetch, not enough evidence to judge — and the scoring engine (`scoring/aggregator.py`) excludes a skipped check from its category's weighted average entirely, never counted as a failing 0. A category with zero measured checks is marked `not_assessed` and excluded from the overall score, not silently scored as 0. What changed in this doc is that every check now has *code* behind it — none are permanently, structurally stubbed anymore.

## Summary

| | Count |
|---|---|
| **Total checks** | 80 |
| **Real** (genuinely implemented, verified against live sites) | 80 |
| **Structurally stubbed** (no implementation exists) | 0 |

| Category | Weight | Checks |
|---|---|---|
| AI Readiness | 8% | 6/6 real |
| Answerability | 16% | 8/8 real |
| Content Quality & Depth | 8% | 6/6 real |
| Crawlability & Indexability | 10% | 8/8 real |
| Entity Authority | 11% | 7/7 real |
| Evidence & Citations | 14% | 6/6 real |
| External / Community Signals | 5% | 6/6 real |
| Freshness & Maintenance | 4% | 5/5 real |
| Internal Linking & Architecture | 2% | 5/5 real |
| Technical Performance | 3% | 5/5 real |
| Structured Semantics | 13% | 11/11 real |
| Trust & Credibility (E-E-A-T) | 6% | 7/7 real |

`STUBBED_ENGINES` in `engines/stub.py` is now an empty dict — kept as live infrastructure (executor.py's generic fallback loop still depends on it existing) rather than deleted, since it's the path a newly-added-but-not-yet-implemented engine would use again.

## What still legitimately skips at runtime, and why

Every check below is real code, not a stub — but several depend on credentials or live conditions that won't always be present. This is the honest, current picture of what a run against this repo will actually skip, not a permanent capability gap:

| Reason | Checks affected | Fix |
|---|---|---|
| No `GOOGLE_CSE_API_KEY`/`GOOGLE_CSE_CX` configured | 7 `search_api` checks (knowledge panel, directory presence, backlinks, citation diversity, forums, reviews, press) | Add both — see `backend/README.md` |
| No `GOOGLE_PAGESPEED_API_KEY` configured | `core_web_vitals`, `render_blocking_resources` | Add the key (PSI's anonymous quota is 0/day, confirmed live) |
| No sitemap.xml found for the domain | `sitemap_coverage`, `orphan_page_detection` | Not fixable per-run — depends on the audited site |
| Fewer than 3 dated pages found within the crawl budget | `publishing_cadence` | Depends on the audited site's content and internal linking |
| No organic Reddit mentions found for the brand | `reddit_sentiment` (depends on `reddit_organic_mention_rate`) | Depends on the audited site |
| `mode.max_pages == 1` (Quick mode) | The 8 multi-page-crawl checks, `js_renderer`'s 2 checks | Run Standard/Deep mode instead |
| A single LLM/embedding/render call fails transiently | Any one check for that run | Re-run; each engine call is independently wrapped so one failure doesn't cascade |

## By category

### AI Readiness — 8% weight, 6/6 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `llms_txt_presence` | `crawler` | fast | high |
| `ai_crawler_allowlist` | `heuristic` | fast | critical |
| `rss_json_feed_availability` | `crawler` | fast | medium |
| `content_licensing_clarity` | `llm_classifier` | full | low |
| `structured_content_export` | `crawler` | full | low |
| `machine_readable_pricing` | `schema_parser` | fast | medium |

### Answerability — 16% weight, 8/8 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `direct_answer_opening` | `llm_classifier` | fast | critical |
| `question_formatted_headers` | `html_parser` | fast | high |
| `faq_block_presence` | `html_parser` | fast | high |
| `query_intent_coverage_breadth` | `llm_classifier` | full | high |
| `definition_clarity` | `llm_classifier` | fast | medium |
| `answer_conciseness` | `embedding_similarity` | full | medium |
| `comparison_table_list_use` | `dom_parser` | full | medium |
| `tldr_summary_presence` | `html_parser` | full | low |

### Content Quality & Depth — 8% weight, 6/6 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `content_depth_vs_complexity` | `llm_classifier` | full | medium |
| `content_originality` | `embedding_similarity` | full | high |
| `original_data_examples` | `llm_classifier` | full | medium |
| `multimedia_support` | `html_parser` | fast | medium |
| `readability` | `heuristic` | fast | low |
| `topical_coverage_breadth` | `entity_extractor` | full | high |

### Crawlability & Indexability — 10% weight, 8/8 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `robots_txt_validity` | `crawler` | fast | critical |
| `sitemap_xml_presence_validity` | `crawler` | fast | critical |
| `sitemap_coverage` | `crawler` | full | high |
| `canonical_tag_correctness` | `html_parser` | fast | high |
| `http_status_health` | `crawler` | full | critical |
| `redirect_chain_length` | `crawler` | full | medium |
| `orphan_page_detection` | `crawler` | full | medium |
| `js_render_content_parity` | `js_renderer` | full | high |

### Entity Authority — 11% weight, 7/7 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `wikidata_entry` | `knowledge_graph_client` | full | high |
| `wikipedia_page` | `knowledge_graph_client` | full | medium |
| `knowledge_panel_presence` | `search_api` | full | high |
| `sameas_cross_verification` | `crawler` | fast | high |
| `brand_name_consistency` | `entity_extractor` | full | medium |
| `third_party_directory_presence` | `search_api` | full | medium |
| `backlink_authority_proxy` | `search_api` | full | low |

### Evidence & Citations — 14% weight, 6/6 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `citation_rate` | `llm_grounding_client` | full | critical |
| `brand_mention_rate` | `llm_grounding_client` | full | high |
| `competitor_share_of_voice` | `llm_grounding_client` | full | high |
| `organic_community_mention_rate` | `reddit_client` | full | medium |
| `third_party_citation_diversity` | `search_api` | full | medium |
| `onpage_source_attribution` | `html_parser` | fast | medium |

### External / Community Signals — 5% weight, 6/6 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `reddit_organic_mention_rate` | `reddit_client` | full | high |
| `reddit_sentiment` | `llm_classifier` | full | medium |
| `forum_devcommunity_mentions` | `search_api` | full | medium |
| `review_platform_ratings` | `search_api` | full | medium |
| `developer_community_presence` | `github_api` | full | low |
| `press_media_mentions` | `search_api` | full | low |

### Freshness & Maintenance — 4% weight, 5/5 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `date_modified_accuracy` | `schema_parser` | full | medium |
| `publishing_cadence` | `crawler` | full | low |
| `stale_content_detection` | `llm_classifier` | full | medium |
| `changelog_presence` | `html_parser` | fast | low |
| `broken_link_rate` | `crawler` | full | medium |

### Internal Linking & Architecture — 2% weight, 5/5 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `click_depth_to_key_pages` | `crawler` | full | medium |
| `anchor_text_descriptiveness` | `html_parser` | fast | low |
| `contextual_cross_linking` | `entity_extractor` | full | low |
| `navigation_clarity` | `html_parser` | fast | low |
| `breadcrumb_presence_accuracy` | `html_parser` | fast | low |

### Technical Performance — 3% weight, 5/5 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `core_web_vitals` | `performance_analyzer` | full | medium |
| `mobile_responsiveness` | `js_renderer` | full | medium |
| `page_weight_load_time` | `crawler` | fast | low |
| `render_blocking_resources` | `performance_analyzer` | full | low |
| `https_tls_grade` | `crawler` | fast | low |

### Structured Semantics — 13% weight, 11/11 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `organization_schema` | `schema_parser` | fast | critical |
| `article_schema` | `schema_parser` | fast | high |
| `faqpage_schema` | `schema_parser` | fast | high |
| `product_schema` | `schema_parser` | fast | high |
| `breadcrumblist_schema` | `schema_parser` | fast | medium |
| `author_schema` | `schema_parser` | fast | medium |
| `publisher_schema` | `schema_parser` | fast | medium |
| `date_published_modified` | `schema_parser` | fast | high |
| `sameas_completeness` | `schema_parser` | fast | high |
| `localbusiness_schema` | `schema_parser` | fast | medium |
| `structured_data_validity` | `schema_parser` | fast | critical |

### Trust & Credibility (E-E-A-T) — 6% weight, 7/7 real

| Check | Engine | Tier | Severity |
|---|---|---|---|
| `author_bio_credentials` | `html_parser` | fast | high |
| `about_team_page_depth` | `html_parser` | fast | medium |
| `contact_info_address` | `html_parser` | fast | medium |
| `https_certificate_validity` | `crawler` | fast | critical |
| `privacy_policy_terms_presence` | `html_parser` | fast | medium |
| `verifiable_reviews_testimonials` | `llm_classifier` | full | medium |
| `editorial_fact_check_disclosure` | `html_parser` | full | low |
