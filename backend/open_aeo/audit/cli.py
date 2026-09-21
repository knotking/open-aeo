"""CLI entrypoint for the audit framework — run with:

  python -m open_aeo.audit.cli --company "Acme Inc" --domain acme.com \\
    --competitors "CompetitorA,CompetitorB" --mode fast
"""

import argparse

from open_aeo.audit.config_loader import load_audit_config
from open_aeo.audit.orchestrator.executor import execute_audit
from open_aeo.audit.recommendations.generator import generate_recommendations
from open_aeo.audit.scoring.aggregator import score_audit


def run_cli_audit(company_name: str, company_domain: str, competitors: list[str], mode: str) -> None:
    cfg = load_audit_config()
    if mode not in cfg.modes:
        raise SystemExit(f"unknown mode {mode!r}; known modes: {sorted(cfg.modes)}")

    print(f"Running {mode!r} audit for {company_name} ({company_domain})...\n")
    check_results = execute_audit(cfg, mode, company_name, company_domain, competitors)
    audit_score = score_audit(cfg, check_results)
    recommendations = generate_recommendations(cfg, check_results, audit_score.category_scores)

    print(f"OVERALL: {audit_score.overall_score:.1f} ({audit_score.overall_verdict})\n")
    for category_def in cfg.categories:
        cs = audit_score.category_scores.get(category_def["id"])
        if cs is None:
            continue
        if cs.not_assessed:
            print(f"  {cs.category_name:35} NOT ASSESSED")
        else:
            print(f"  {cs.category_name:35} {cs.score:6.1f}  ({cs.verdict})")

    if audit_score.not_assessed_categories:
        print(f"\n{len(audit_score.not_assessed_categories)} categories not assessed (engines not yet built).")

    print(f"\n{len(recommendations)} recommendations (most severe first):\n")
    for rec in recommendations:
        print(f"[{rec.severity.upper()}] {rec.title}")
        print(f"    score={rec.score:.0f}  effort={rec.estimated_effort}  gain=+{rec.expected_category_score_gain} to {rec.category_id}")
        print(f"    fix: {rec.how_to_fix}")
        print()


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run an Open AEO audit-framework audit.")
    parser.add_argument("--company", required=True, dest="company_name")
    parser.add_argument("--domain", required=True, dest="company_domain")
    parser.add_argument("--competitors", default="", help="Comma-separated competitor names")
    parser.add_argument("--mode", default="fast", choices=["quick", "fast", "standard", "deep"])
    args = parser.parse_args()

    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()]
    run_cli_audit(args.company_name, args.company_domain, competitors, args.mode)


if __name__ == "__main__":
    _cli()
