from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.agent import research_run as research_run_module
from open_aeo.core import service


def test_run_research_pipeline_initializes_db_before_use():
    """Regression test mirroring test_agent_run.py's equivalent: the CLI path has no
    other guarantee the schema exists before a run touches the Core. Dropping the
    research-run tables reproduces that exact failure mode if init_db() were ever
    removed from run_research_pipeline.
    """
    from open_aeo.core.db import get_engine
    from open_aeo.core.models import CompetitiveSignal, Icp, Persona, ResearchRun, VoiceOfCustomerSummary

    engine = get_engine()
    for table in (Persona, Icp, CompetitiveSignal, VoiceOfCustomerSummary, ResearchRun):
        table.__table__.drop(engine, checkfirst=True)

    with patch.object(research_run_module, "_run_research_pipeline_async", new=AsyncMock()):
        run_id = research_run_module.run_research_pipeline(
            company_name="Acme Inc", company_domain="acme.com", competitors=[],
        )

    assert service.get_research_run(run_id) is not None


def _empty_async_iter():
    async def gen():
        return
        yield  # pragma: no cover - makes this an async generator with zero events

    return gen()


def _mock_runner(final_state=None):
    mock_session = MagicMock(id="fake-session-id")
    mock_final_session = MagicMock(state=final_state or {})

    mock_runner = MagicMock()
    mock_runner.session_service.create_session = AsyncMock(return_value=mock_session)
    mock_runner.session_service.get_session = AsyncMock(return_value=mock_final_session)
    mock_runner.run_async = MagicMock(return_value=_empty_async_iter())
    return mock_runner


def test_run_research_pipeline_runs_and_completes():
    """Mocks only the ADK internals (InMemoryRunner), same as
    test_agent_run.py's equivalent test — the pipeline "runs" with zero real LLM
    calls, and the real completion/summary code after it executes for real."""
    mock_runner = _mock_runner(final_state={"voice_of_customer_summary": "No mentions yet."})

    with patch.object(research_run_module, "InMemoryRunner", return_value=mock_runner):
        run_id = research_run_module.run_research_pipeline(
            company_name="Acme Inc", company_domain="acme.com", competitors=["CompetitorA"],
        )

    run = service.get_research_run(run_id)
    assert run["status"] == "completed"
    assert run["completed_at"] is not None
    assert run["summary"]["icps_written"] == 0
    assert run["summary"]["competitive_signals_written"] == 0
    assert run["summary"]["voc_summary_written"] is False
    assert run["summary"]["voice_of_customer_note"] == "No mentions yet."


def test_run_research_pipeline_reflects_writes_made_during_the_run_in_its_summary():
    """The mocked ADK run itself never calls a tool, so simulate what a completed
    pipeline would have left behind (Core writes) before the summary is computed,
    the same way test_agent_run.py's audit-framework test pre-mocks execute_audit's
    result rather than a full agent turn."""
    mock_runner = _mock_runner()

    prop = seed_default_property()
    _, team = seed_default_team()

    def fake_run_async(*args, **kwargs):
        # Simulate the pipeline's tools having already written to the Core by the
        # time this "run" completes — same run_id the real flow would use.
        run_id = service.list_research_runs([prop["id"]])[0]["id"]
        icp_id = service.create_icp(
            source_run_id=run_id, segment_name="Growth-stage B2B SaaS", description="d", pain_points=[],
        )
        service.create_persona(
            icp_id=icp_id, name="VP Marketing", role_title="VP Marketing", goals=[], pain_points=[],
            source_run_id=run_id,
        )
        service.create_competitive_signal(
            source_run_id=run_id, competitor_name="CompetitorA", signal_type="self_positioning", summary="s",
        )
        return _empty_async_iter()

    mock_runner.run_async = MagicMock(side_effect=fake_run_async)

    with patch.object(research_run_module, "InMemoryRunner", return_value=mock_runner):
        run_id = research_run_module.run_research_pipeline(
            company_name="Acme Inc", company_domain="acme.com", competitors=["CompetitorA"],
        )

    run = service.get_research_run(run_id)
    assert run["status"] == "completed"
    assert run["summary"]["icps_written"] == 1
    assert run["summary"]["competitive_signals_written"] == 1


def test_run_research_pipeline_marks_failed_on_pipeline_error():
    mock_runner = _mock_runner()

    async def _raise(*args, **kwargs):
        raise RuntimeError("boom")
        yield  # pragma: no cover

    mock_runner.run_async = MagicMock(return_value=_raise())

    with (
        patch.object(research_run_module, "InMemoryRunner", return_value=mock_runner),
        pytest.raises(RuntimeError, match="boom"),
    ):
        research_run_module.run_research_pipeline(
            company_name="Acme Inc", company_domain="acme.com", competitors=[],
        )

    prop = seed_default_property()
    runs = service.list_research_runs([prop["id"]])
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert runs[0]["error"] == "boom"


def test_run_research_pipeline_precomputes_competitor_mentions_and_recommendation_titles_into_initial_state():
    prop = seed_default_property()
    _, team = seed_default_team()
    agent_run_id = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=["CompetitorA"],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    service.record_audit_finding(
        run_id=agent_run_id, question="best tool for X?", engine="gemini", brand_mentioned=False,
        brand_cited=False, competitor_mentioned=["CompetitorA"], raw_excerpt="...", signal_type="citation_rate",
    )
    service.create_recommendation(
        run_id=agent_run_id, company_domain="acme.com", surface="content", signal_type="citation_rate",
        title="Publish a comparison page", description="d", rationale="r", priority="high",
    )

    mock_runner = _mock_runner()

    with patch.object(research_run_module, "InMemoryRunner", return_value=mock_runner):
        research_run_module.run_research_pipeline(
            company_name="Acme Inc", company_domain="acme.com", competitors=["CompetitorA"],
        )

    create_session_kwargs = mock_runner.session_service.create_session.call_args.kwargs
    initial_state = create_session_kwargs["state"]
    assert initial_state["competitor_mention_summary"] == {"CompetitorA": 1}
    assert initial_state["recommendation_titles"] == ["Publish a comparison page"]
    assert initial_state["property_id"] == prop["id"]
    assert initial_state["competitors"] == ["CompetitorA"]
