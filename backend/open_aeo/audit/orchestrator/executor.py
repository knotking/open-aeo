"""Runs an execution plan: fetches the site once, dispatches each engine in order,
and returns raw CheckResults for every check the mode calls for — real evidence where
an engine is implemented, an honest skip where it isn't.
"""

from open_aeo.audit.config_loader import AuditConfig
from open_aeo.audit.engines import (
    crawler,
    dom_parser,
    embedding_similarity,
    entity_extractor,
    github_client,
    heuristic,
    html_parser,
    js_renderer,
    knowledge_graph_client,
    llm_classifier,
    llm_grounding_client,
    performance_analyzer,
    reddit_client,
    schema_parser,
    search_api,
    stub,
)
from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.stub import MULTI_PAGE_CRAWL_CHECK_IDS, STUBBED_ENGINES
from open_aeo.audit.orchestrator.plan_builder import ExecutionPlan, build_plan

FAST_TIER_LLM_CLASSIFIER_IDS = {"direct_answer_opening", "definition_clarity"}


def _check_ids_for_engine(config: AuditConfig, plan: ExecutionPlan, engine: str) -> set[str]:
    return {cid for cid in plan.check_ids if config.checks_by_id[cid]["engine"] == engine}


def execute_audit(
    config: AuditConfig,
    mode_id: str,
    company_name: str,
    company_domain: str,
    competitors: list[str] | None = None,
) -> dict[str, CheckResult]:
    plan = build_plan(config, mode_id)
    competitors = competitors or []
    external_apis_allowed = (plan.mode.get("external_api_call_budget") is None) or (
        plan.mode.get("external_api_call_budget", 0) > 0
    )

    all_results: dict[str, CheckResult] = {}

    include_extra_pages = (plan.mode.get("max_pages") or 1) > 1
    site = crawler.fetch_site_data(company_domain, include_extra_pages=include_extra_pages)

    same_as: list[str] = []
    if "schema_parser" in plan.engines_in_order:
        schema_results, same_as = schema_parser.run_checks(site)
        all_results.update(schema_results)

    if "crawler" in plan.engines_in_order:
        crawler_ids = _check_ids_for_engine(config, plan, "crawler")
        multipage_ids = crawler_ids & MULTI_PAGE_CRAWL_CHECK_IDS
        needs_sameas = "sameas_cross_verification" in crawler_ids
        crawler_results = crawler.run_checks(site, sameas_urls=same_as if needs_sameas else None)
        all_results.update(crawler_results)

        if multipage_ids:
            max_pages = plan.mode.get("max_pages") or 1
            if max_pages > 1:
                graph = crawler.crawl_site_graph(company_domain, max_pages)
                all_results.update(crawler.run_multipage_checks(graph))
            else:
                all_results.update(
                    {cid: CheckResult.skip(cid, "mode's max_pages is 1 — nothing to crawl beyond the homepage") for cid in multipage_ids}
                )

    if "html_parser" in plan.engines_in_order:
        all_results.update(html_parser.run_checks(site))

    if "dom_parser" in plan.engines_in_order:
        all_results.update(dom_parser.run_checks(site))

    if "heuristic" in plan.engines_in_order:
        all_results.update(heuristic.run_checks(site))

    if "llm_classifier" in plan.engines_in_order:
        llm_ids = _check_ids_for_engine(config, plan, "llm_classifier")
        if llm_ids & FAST_TIER_LLM_CLASSIFIER_IDS:
            all_results.update(llm_classifier.run_checks(site))
        if llm_ids & set(llm_classifier.FULL_TIER_CONTENT_CHECK_IDS):
            all_results.update(llm_classifier.run_full_tier_content_checks(site))

    if "llm_grounding_client" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "llm_grounding_client")
        if external_apis_allowed:
            all_results.update(
                llm_grounding_client.run_checks(company_name, company_domain, competitors, site, same_as)
            )
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    if "reddit_client" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "reddit_client")
        if external_apis_allowed:
            reddit_results = reddit_client.run_checks(company_name, company_domain, competitors)
        else:
            reddit_results = {cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids}
        all_results.update(reddit_results)

        # reddit_sentiment's engine is llm_classifier, but it depends_on
        # reddit_organic_mention_rate's actual mention text — dispatched here,
        # right after that data becomes available, rather than in the llm_classifier
        # block above which runs before reddit_client in engine order.
        if "reddit_sentiment" in plan.check_ids:
            mention_result = reddit_results.get("reddit_organic_mention_rate")
            mentions = (
                mention_result.evidence.get("mentions")
                if mention_result and not mention_result.skipped and mention_result.evidence
                else None
            )
            all_results["reddit_sentiment"] = llm_classifier.run_reddit_sentiment_check(mentions)

    if "knowledge_graph_client" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "knowledge_graph_client")
        if external_apis_allowed:
            all_results.update(knowledge_graph_client.run_checks(company_name, company_domain, same_as))
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    if "github_api" in plan.engines_in_order:
        # config's engine id for this check is "github_api" (see stub.py's former
        # entry); github_client.py is the module that now implements it for real.
        ids = _check_ids_for_engine(config, plan, "github_api")
        if external_apis_allowed:
            all_results.update(github_client.run_checks(company_name, company_domain))
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    if "performance_analyzer" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "performance_analyzer")
        if external_apis_allowed:
            all_results.update(performance_analyzer.run_checks(company_domain))
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    if "embedding_similarity" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "embedding_similarity")
        if external_apis_allowed:
            all_results.update(embedding_similarity.run_checks(site))
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    if "entity_extractor" in plan.engines_in_order:
        # Local model, no network call — not subject to the external-API budget gate
        # above (mirrors html_parser/heuristic/dom_parser, not reddit_client/knowledge_graph_client).
        all_results.update(entity_extractor.run_checks(site, company_name))

    if "js_renderer" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "js_renderer")
        if plan.mode.get("js_rendering"):
            all_results.update(js_renderer.run_checks(site))
        else:
            all_results.update({cid: CheckResult.skip(cid, "this mode has js_rendering disabled") for cid in ids})

    if "search_api" in plan.engines_in_order:
        ids = _check_ids_for_engine(config, plan, "search_api")
        if external_apis_allowed:
            all_results.update(search_api.run_checks(company_name, company_domain))
        else:
            all_results.update({cid: CheckResult.skip(cid, "external API budget is 0 for this mode") for cid in ids})

    for engine in plan.engines_in_order:
        if engine in STUBBED_ENGINES:
            ids = _check_ids_for_engine(config, plan, engine)
            all_results.update(stub.run_checks(engine, list(ids)))

    # Only return what this mode's plan actually asked for — engines that batch-return
    # extra checks (e.g. schema_parser always computes all schema checks) shouldn't
    # leak checks a Quick-mode caller didn't ask for.
    return {cid: result for cid, result in all_results.items() if cid in plan.check_ids}
