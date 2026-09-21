"""Actually running the Audit Framework checklist and persisting the result — the
shared entrypoint behind both the low-level `POST /api/audits` route (still real,
still standalone-usable for scripting/CI) and, more importantly, the synthetic final
stage `open_aeo/agent/run.py` runs as part of a normal AEO agent trigger. One place
computes categories/check_results/recommendations and calls
`service.record_audit_run`, so those two callers can't drift.
"""

from open_aeo import evidence_log
from open_aeo.audit.schemas import AuditResultOut, CategoryScoreOut, CheckResultOut, RecommendationOut


def _group_citation_findings(check_results: dict) -> list[dict]:
    """llm_grounding_client.py stores one flat evidence.findings list (per
    question/engine pair) on the citation_rate check — regroup it by question so a
    report can show, per question, how every engine answered it (mirrors the shape
    AgentRun's AuditFinding rows already produce for build_agent_run_report)."""
    result = check_results.get("citation_rate")
    if result is None or result.skipped or not result.evidence:
        return []

    by_question: dict[str, dict] = {}
    for finding in result.evidence.get("findings", []):
        question = finding["question"]
        entry = by_question.setdefault(question, {"question": question, "engines": {}})
        entry["engines"][finding["engine"]] = {
            "mentioned": finding["mentioned"],
            "cited": finding["cited"],
            "cited_urls": finding.get("cited_urls", []),
            "competitor_mentioned": finding.get("competitor_mentioned", []),
        }
    return list(by_question.values())


def run_audit_framework(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    mode: str,
    team_id: int,
    property_id: int,
    weight_overrides: dict[str, float] | None = None,
) -> AuditResultOut:
    from open_aeo.audit.config_loader import apply_category_weight_overrides, load_audit_config
    from open_aeo.audit.orchestrator.executor import execute_audit
    from open_aeo.audit.recommendations.generator import generate_recommendations
    from open_aeo.audit.scoring.aggregator import score_audit
    from open_aeo.audit.scoring.normalizer import compute_raw_score
    from open_aeo.core import service

    cfg = load_audit_config()
    if mode not in cfg.modes:
        raise ValueError(f"unknown mode {mode!r}; known: {sorted(cfg.modes)}")
    if weight_overrides:
        cfg = apply_category_weight_overrides(cfg, weight_overrides)

    evidence_log.start()
    check_results = execute_audit(cfg, mode, company_name, company_domain, competitors)
    visited_urls = evidence_log.snapshot()
    citation_findings = _group_citation_findings(check_results)
    audit_score = score_audit(cfg, check_results)
    recommendations = generate_recommendations(cfg, check_results, audit_score.category_scores)

    categories = []
    for category_def in cfg.categories:
        cs = audit_score.category_scores.get(category_def["id"])
        if cs is None:
            continue
        check_outs = []
        for check_def in category_def["checks"]:
            cid = check_def["id"]
            result = check_results.get(cid)
            if result is None:
                continue
            score = None if result.skipped else compute_raw_score(check_def, result.raw_value)
            check_outs.append(
                CheckResultOut(
                    check_id=cid,
                    raw_value=result.raw_value,
                    score=score,
                    skipped=result.skipped,
                    skip_reason=result.skip_reason,
                    evidence=result.evidence,
                    confidence=result.confidence,
                )
            )
        categories.append(
            CategoryScoreOut(
                category_id=cs.category_id,
                category_name=cs.category_name,
                weight=cs.category_weight,
                score=cs.score,
                verdict=cs.verdict,
                not_assessed=cs.not_assessed,
                check_results=check_outs,
            )
        )

    recommendation_outs = [RecommendationOut(**vars(r)) for r in recommendations]

    run_id = service.record_audit_run(
        company_name=company_name,
        company_domain=company_domain,
        competitors=competitors,
        mode=mode,
        overall_score=audit_score.overall_score,
        overall_verdict=audit_score.overall_verdict,
        category_scores=[
            {"id": c.category_id, "name": c.category_name, "score": c.score, "verdict": c.verdict, "weight": c.weight}
            for c in categories
        ],
        check_results=[cr.model_dump() for c in categories for cr in c.check_results],
        recommendations=[r.model_dump() for r in recommendation_outs],
        visited_urls=visited_urls,
        citation_findings=citation_findings,
        team_id=team_id,
        property_id=property_id,
    )

    return AuditResultOut(
        run_id=run_id,
        company_name=company_name,
        company_domain=company_domain,
        mode=mode,
        overall_score=audit_score.overall_score,
        overall_verdict=audit_score.overall_verdict,
        categories=categories,
        recommendations=recommendation_outs,
    )
