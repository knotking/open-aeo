"""Entrypoint for running the Grounding Loop pipeline — usable both as a CLI and
from the API's POST /api/properties/{public_id}/research handler. Mirrors
agent/run.py's structure; kept as a separate module (not folded into run.py) since
this is a separate, explicitly-triggered pipeline — see agent/research_agent.py's
docstring for why.
"""

import argparse
import asyncio

from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

from open_aeo import evidence_log
from open_aeo.agent.research_agent import research_pipeline
from open_aeo.core import service
from open_aeo.core.db import init_db

APP_NAME = "open_aeo"
USER_ID = "system"

RECOMMENDATION_CONTEXT_LIMIT = 20


async def _run_research_pipeline_async(
    research_run_id: int,
    company_name: str,
    company_domain: str,
    competitors: list[str],
    team_id: int,
    property_id: int,
) -> None:
    evidence_log.start()
    runner = InMemoryRunner(agent=research_pipeline, app_name=APP_NAME)

    # Precomputed reads over data the AEO pipeline already wrote — "informed by
    # AEO's output" means reading these existing Core rows, not re-deriving them
    # inside a pipeline stage (see research_agent.py's module docstring).
    competitor_mention_summary = service.summarize_competitor_mentions(property_id)
    recommendation_titles = [
        r["title"] for r in service.list_recommendations([property_id])[:RECOMMENDATION_CONTEXT_LIMIT]
    ]

    initial_state = {
        "research_run_id": research_run_id,
        "company_name": company_name,
        "company_domain": company_domain,
        "competitors": competitors,
        "property_id": property_id,
        "competitor_mention_summary": competitor_mention_summary,
        "recommendation_titles": recommendation_titles,
    }
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, state=initial_state
    )

    stage_names = {sub_agent.name for sub_agent in research_pipeline.sub_agents}
    current_stage: str | None = None

    # Awaiting run_async directly (not the sync run() wrapper) so a failed stage's
    # exception propagates into this coroutine instead of only being logged — same
    # reasoning as agent/run.py's identical choice.
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=genai_types.Content(
            role="user",
            parts=[genai_types.Part(text="Run the Grounding Loop research pipeline for this property.")],
        ),
    ):
        if event.error_code or event.error_message:
            raise RuntimeError(f"{event.author}: [{event.error_code}] {event.error_message}")
        if event.author in stage_names and event.author != current_stage:
            current_stage = event.author
            service.update_research_run_stage(research_run_id, current_stage)
        if event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    print(f"[{event.author}] {part.text.strip()}")

    visited_urls = evidence_log.snapshot()

    final_session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session.id
    )
    state = final_session.state if final_session else {}
    summary = {
        "icps_written": len(service.list_icps_for_property(property_id)),
        "competitive_signals_written": len(service.list_competitive_signals_for_property(property_id)),
        "voc_summary_written": service.get_latest_voc_summary(property_id) is not None,
    }
    # Kept for parity with agent/run.py's summary shape (a quick human-readable
    # narration alongside the counts above) — harmless if a stage's output_key is
    # missing (e.g. competitors list was empty).
    summary["voice_of_customer_note"] = state.get("voice_of_customer_summary")

    service.complete_research_run(research_run_id, status="completed", summary=summary, visited_urls=visited_urls)


def run_research_pipeline(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    trigger: str = "cli",
    existing_run_id: int | None = None,
) -> int:
    init_db()

    if existing_run_id is not None:
        run_id = existing_run_id
    else:
        from open_aeo.core.identity import resolve_team, resolve_user

        user = resolve_user(None)
        team = resolve_team(None, user)
        prop = service.get_or_create_property(
            team_id=team.id, company_name=company_name, company_domain=company_domain, actor_user_id=user.id
        )
        run_id = service.create_research_run(
            trigger=trigger, competitors=competitors, team_id=team.id, property_id=prop["id"]
        )

    run_row = service.get_research_run(run_id)
    team_id = run_row["team_id"]
    property_id = run_row["property_id"]

    try:
        asyncio.run(
            _run_research_pipeline_async(
                run_id, company_name, company_domain, competitors, team_id, property_id
            )
        )
    except Exception as exc:  # noqa: BLE001 - surface failures on the run record, don't crash silently
        service.complete_research_run(run_id, status="failed", error=str(exc))
        raise

    return run_id


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run an Open AEO Grounding Loop research pass.")
    parser.add_argument("--company", required=True, dest="company_name")
    parser.add_argument("--domain", required=True, dest="company_domain")
    parser.add_argument("--competitors", default="", help="Comma-separated competitor names")
    args = parser.parse_args()

    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()]

    run_id = run_research_pipeline(
        company_name=args.company_name,
        company_domain=args.company_domain,
        competitors=competitors,
        trigger="cli",
    )
    print(f"\nResearch run {run_id} complete.")


if __name__ == "__main__":
    _cli()
