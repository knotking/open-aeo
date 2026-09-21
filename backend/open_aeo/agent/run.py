"""Entrypoint for running the AEO audit pipeline — usable both as a CLI and from the
API's POST /api/runs handler. No continuous/real-time monitoring in the MVP: every
run is an explicit, manual trigger.
"""

import argparse
import asyncio

from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

from open_aeo import evidence_log
from open_aeo.agent.aeo_agent import aeo_pipeline
from open_aeo.config import ENABLED_ENGINES
from open_aeo.core import service
from open_aeo.core.db import init_db

APP_NAME = "open_aeo"
USER_ID = "system"


async def _run_aeo_audit_async(
    run_id: int,
    company_name: str,
    company_domain: str,
    competitors: list[str],
    question_count: int,
    team_id: int,
    property_id: int,
    audit_mode: str,
) -> None:
    evidence_log.start()
    runner = InMemoryRunner(agent=aeo_pipeline, app_name=APP_NAME)
    initial_state = {
        "run_id": run_id,
        "company_name": company_name,
        "company_domain": company_domain,
        "competitors": competitors,
        "question_count": question_count,
    }
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, state=initial_state
    )

    stage_names = {sub_agent.name for sub_agent in aeo_pipeline.sub_agents}
    current_stage: str | None = None

    # Using run_async (not the sync `run()` wrapper) deliberately: `run()` bridges to
    # an internal asyncio thread whose exceptions are only logged, never raised back
    # into the caller — a failed pipeline stage would otherwise look identical to a
    # real, empty result. Awaiting run_async directly in our own event loop lets
    # exceptions propagate normally.
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=genai_types.Content(
            role="user",
            parts=[genai_types.Part(text="Run the AEO audit for this company.")],
        ),
    ):
        if event.error_code or event.error_message:
            raise RuntimeError(f"{event.author}: [{event.error_code}] {event.error_message}")
        # SequentialAgent runs its sub-agents strictly in order, so the first event
        # authored by a new sub-agent name marks that stage becoming active — enough
        # to drive a progress indicator without any dedicated ADK callback machinery.
        if event.author in stage_names and event.author != current_stage:
            current_stage = event.author
            service.update_run_stage(run_id, current_stage)
        if event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    print(f"[{event.author}] {part.text.strip()}")

    # Snapshotted now, before the synthetic Audit Framework stage below starts its
    # own capture window (run_audit_framework calls evidence_log.start() itself,
    # which would otherwise wipe this pipeline's own fetches from the shared
    # context-local log).
    agent_visited_urls = evidence_log.snapshot()

    final_session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session.id
    )
    scores = (final_session.state.get("audit_scores") if final_session else None) or {}

    run_detail = service.get_agent_run(run_id)
    summary = {
        **scores,
        "recommendations_written": len(run_detail["recommendations"]) if run_detail else 0,
    }

    # Synthetic final stage — the Audit Framework's deterministic checklist, run as
    # part of this same trigger rather than a separate user action (see
    # open_aeo/main.py::pipeline_stages, which appends this to the progress list even
    # though it isn't a real ADK sub-agent). A failure here propagates like any other
    # stage failure — the whole run is marked failed, same as an ADK stage raising.
    service.update_run_stage(run_id, "audit_framework_checks")
    from open_aeo.audit.runner import run_audit_framework

    prop = service.get_property_by_id(property_id)
    weight_overrides = prop["category_weight_overrides"] if prop else None
    audit_result = run_audit_framework(
        company_name, company_domain, competitors, audit_mode, team_id, property_id, weight_overrides
    )
    service.link_audit_run_to_agent_run(run_id, audit_result.run_id)

    # The flagship executive report — generated last, since it synthesizes both
    # the AEO findings above and the Audit Framework result just linked. Never
    # raises (see aeo_analyst.py's docstring): a run whose analysis generation
    # failed still completes successfully with real findings/scores, just without
    # a generated report (the template falls back to an "unavailable" state).
    from open_aeo.agent.tools.aeo_analyst import generate_analyst_report

    analyst_report = generate_analyst_report(run_id)
    if analyst_report is not None:
        service.save_analyst_report(run_id, analyst_report)
        # Archival snapshot to object storage — additive, not
        # load-bearing: a no-op if SPACES_BUCKET isn't configured, and never
        # fails the run if the upload itself fails (see spaces_client.py).
        from open_aeo.core.spaces_client import upload_report_snapshot

        object_key = upload_report_snapshot(run_id, "analyst_report", analyst_report)
        if object_key is not None:
            service.save_report_object_key(run_id, object_key)

    service.complete_agent_run(
        run_id, status="completed", summary=summary, engines=ENABLED_ENGINES, visited_urls=agent_visited_urls
    )


def run_aeo_audit(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    question_count: int = 5,
    trigger: str = "cli",
    existing_run_id: int | None = None,
    audit_mode: str = "quick",
) -> int:
    # Idempotent (create_all is a no-op for existing tables) — needed here because,
    # unlike the API server's startup lifespan and scripts/seed.py, the CLI path has
    # no other guarantee the schema exists before a run touches the Core.
    init_db()

    if existing_run_id is not None:
        run_id = existing_run_id
    else:
        # CLI path: there's no request/identity headers here, so fall back to the
        # same "first seeded user/team" resolution the API uses when headers are
        # absent (open_aeo.core.identity) — this is a single-user-in-practice demo,
        # not a real multi-user CLI.
        from open_aeo.core.identity import resolve_team, resolve_user

        user = resolve_user(None)
        team = resolve_team(None, user)
        prop = service.get_or_create_property(
            team_id=team.id, company_name=company_name, company_domain=company_domain, actor_user_id=user.id
        )
        run_id = service.create_agent_run(
            trigger=trigger,
            company_name=company_name,
            company_domain=company_domain,
            competitors=competitors,
            question_count=question_count,
            team_id=team.id,
            property_id=prop["id"],
            triggered_by_user_id=user.id,
        )

    # Needed for the audit-framework stage regardless of which branch created the
    # run above — the API path (existing_run_id given) already resolved team/property
    # before this function was ever called, so read them back off the run itself
    # rather than threading two more params through create_run's call site.
    run_row = service.get_agent_run(run_id)
    team_id = run_row["team_id"]
    property_id = run_row["property_id"]

    try:
        asyncio.run(
            _run_aeo_audit_async(
                run_id, company_name, company_domain, competitors, question_count,
                team_id, property_id, audit_mode,
            )
        )
    except Exception as exc:  # noqa: BLE001 - surface failures on the run record, don't crash silently
        service.complete_agent_run(run_id, status="failed", error=str(exc))
        raise

    return run_id


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run an Open AEO audit.")
    parser.add_argument("--company", required=True, dest="company_name")
    parser.add_argument("--domain", required=True, dest="company_domain")
    parser.add_argument("--competitors", default="", help="Comma-separated competitor names")
    parser.add_argument("--question-count", type=int, default=5)
    parser.add_argument(
        "--audit-mode",
        default="quick",
        choices=["quick", "fast", "standard", "deep"],
        help="Audit Framework mode to run as this run's final stage (default: quick)",
    )
    args = parser.parse_args()

    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()]

    if not ENABLED_ENGINES:
        print(
            "WARNING: no engine API keys configured (GOOGLE_API_KEY / "
            "ANTHROPIC_API_KEY / PERPLEXITY_API_KEY). The citation-check stage will "
            "record zero findings."
        )

    run_id = run_aeo_audit(
        company_name=args.company_name,
        company_domain=args.company_domain,
        competitors=competitors,
        question_count=args.question_count,
        trigger="cli",
        audit_mode=args.audit_mode,
    )
    print(f"\nRun {run_id} complete.")


if __name__ == "__main__":
    _cli()
