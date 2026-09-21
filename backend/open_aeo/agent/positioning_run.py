"""Entrypoint for running the Positioning & Messaging pipeline — usable both as a
CLI and from the API's POST /api/properties/{public_id}/positioning handler.
Mirrors research_run.py's structure.

Unlike run_aeo_audit/run_research_pipeline, this always targets an *existing*
property (identified by property_id, not company_name/company_domain) — Positioning
can never bootstrap a new property the way AEO/Research can, since it strictly
requires Grounding Loop data that only an existing property with a completed
research run could have (enforced at the API layer, see api/positioning.py).
"""

import argparse
import asyncio

from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

from open_aeo.agent.positioning_agent import positioning_pipeline
from open_aeo.core import service
from open_aeo.core.db import init_db

APP_NAME = "open_aeo"
USER_ID = "system"


async def _run_positioning_pipeline_async(positioning_run_id: int, property_id: int) -> None:
    runner = InMemoryRunner(agent=positioning_pipeline, app_name=APP_NAME)

    # The staleness anchor — a Core read computed now, before any tool call, so
    # it reflects exactly what this run is grounded in (see
    # agent/tools/positioning_writer.py's docstring for why this never reaches
    # the LLM as a parameter).
    generated_at_change_log_id = service.get_latest_change_log_id(property_id)

    initial_state = {
        "positioning_run_id": positioning_run_id,
        "property_id": property_id,
        "generated_at_change_log_id": generated_at_change_log_id,
    }
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, state=initial_state
    )

    stage_names = {sub_agent.name for sub_agent in positioning_pipeline.sub_agents}
    current_stage: str | None = None

    # Awaiting run_async directly (not the sync run() wrapper) so a failed stage's
    # exception propagates into this coroutine instead of only being logged — same
    # reasoning as agent/run.py's identical choice.
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=genai_types.Content(
            role="user",
            parts=[genai_types.Part(text="Run the Positioning & Messaging pipeline for this property.")],
        ),
    ):
        if event.error_code or event.error_message:
            raise RuntimeError(f"{event.author}: [{event.error_code}] {event.error_message}")
        if event.author in stage_names and event.author != current_stage:
            current_stage = event.author
            service.update_positioning_run_stage(positioning_run_id, current_stage)
        if event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    print(f"[{event.author}] {part.text.strip()}")

    current = service.get_current_positioning(property_id)
    summary = {
        "positioning_written": current is not None and current["source_run_id"] == positioning_run_id,
    }

    service.complete_positioning_run(positioning_run_id, status="completed", summary=summary)


def run_positioning_pipeline(
    property_id: int,
    trigger: str = "cli",
    existing_run_id: int | None = None,
) -> int:
    init_db()

    prop = service.get_property_by_id(property_id)
    if prop is None:
        raise ValueError(f"property {property_id} not found")

    if existing_run_id is not None:
        run_id = existing_run_id
    else:
        run_id = service.create_positioning_run(
            trigger=trigger, team_id=prop["team_id"], property_id=property_id
        )

    try:
        asyncio.run(_run_positioning_pipeline_async(run_id, property_id))
    except Exception as exc:  # noqa: BLE001 - surface failures on the run record, don't crash silently
        service.complete_positioning_run(run_id, status="failed", error=str(exc))
        raise

    return run_id


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run an Open AEO Positioning & Messaging pass.")
    parser.add_argument("--public-id", required=True, dest="public_id", help="Property's public_id")
    args = parser.parse_args()

    init_db()
    from open_aeo.core.identity import resolve_team, resolve_user

    user = resolve_user(None)
    resolve_team(None, user)  # bootstraps a default team if this is a fresh DB, same as other CLI entrypoints
    prop = service.get_property(args.public_id, user.id)
    if prop is None:
        raise SystemExit(f"property {args.public_id} not found or not visible to the default identity")

    run_id = run_positioning_pipeline(property_id=prop["id"], trigger="cli")
    print(f"\nPositioning run {run_id} complete.")


if __name__ == "__main__":
    _cli()
