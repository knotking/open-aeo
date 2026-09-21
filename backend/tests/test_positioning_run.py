from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.agent import positioning_run as positioning_run_module
from open_aeo.core import service


def test_run_positioning_pipeline_initializes_db_before_use():
    """Regression test mirroring test_research_run.py's equivalent: the CLI path
    has no other guarantee the schema exists before a run touches the Core.
    Dropping the positioning tables reproduces that exact failure mode if
    init_db() were ever removed from run_positioning_pipeline.
    """
    from open_aeo.core.db import get_engine
    from open_aeo.core.models import CoreChangeLog, Positioning, PositioningRun

    prop = seed_default_property()

    engine = get_engine()
    for table in (Positioning, PositioningRun, CoreChangeLog):
        table.__table__.drop(engine, checkfirst=True)

    with patch.object(positioning_run_module, "_run_positioning_pipeline_async", new=AsyncMock()):
        run_id = positioning_run_module.run_positioning_pipeline(property_id=prop["id"])

    assert service.get_positioning_run(run_id) is not None


def test_run_positioning_pipeline_raises_for_unknown_property():
    with pytest.raises(ValueError, match="property"):
        positioning_run_module.run_positioning_pipeline(property_id=999999)


def _empty_async_iter():
    async def gen():
        return
        yield  # pragma: no cover - makes this an async generator with zero events

    return gen()


def _mock_runner():
    mock_session = MagicMock(id="fake-session-id")
    mock_runner = MagicMock()
    mock_runner.session_service.create_session = AsyncMock(return_value=mock_session)
    mock_runner.run_async = MagicMock(return_value=_empty_async_iter())
    return mock_runner


def test_run_positioning_pipeline_runs_and_completes_with_nothing_written():
    """Mocks only the ADK internals (InMemoryRunner), same as
    test_research_run.py's equivalent — the pipeline "runs" with zero real LLM
    calls; since no tool actually wrote a Positioning, the summary honestly
    reports positioning_written: False rather than assuming success."""
    prop = seed_default_property()
    mock_runner = _mock_runner()

    with patch.object(positioning_run_module, "InMemoryRunner", return_value=mock_runner):
        run_id = positioning_run_module.run_positioning_pipeline(property_id=prop["id"])

    run = service.get_positioning_run(run_id)
    assert run["status"] == "completed"
    assert run["completed_at"] is not None
    assert run["summary"]["positioning_written"] is False


def test_run_positioning_pipeline_reflects_a_write_made_during_the_run():
    """Simulates what a completed pipeline would have left behind (a real
    Positioning write), the same way test_research_run.py's equivalent
    pre-simulates Core writes rather than a full agent turn."""
    research_run_id = service.create_research_run(
        trigger="cli", competitors=[], team_id=seed_default_team()[1]["id"],
        property_id=seed_default_property()["id"],
    )
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])

    mock_runner = _mock_runner()

    def fake_run_async(*args, **kwargs):
        run_id = service.list_positioning_runs([prop["id"]])[0]["id"]
        mark = service.get_latest_change_log_id(prop["id"])
        service.create_positioning(
            source_run_id=run_id, value_proposition="v1", differentiation_points=[], messaging_pillars=[],
            generated_at_change_log_id=mark,
        )
        return _empty_async_iter()

    mock_runner.run_async = MagicMock(side_effect=fake_run_async)

    with patch.object(positioning_run_module, "InMemoryRunner", return_value=mock_runner):
        run_id = positioning_run_module.run_positioning_pipeline(property_id=prop["id"])

    run = service.get_positioning_run(run_id)
    assert run["status"] == "completed"
    assert run["summary"]["positioning_written"] is True


def test_run_positioning_pipeline_marks_failed_on_pipeline_error():
    prop = seed_default_property()
    mock_runner = _mock_runner()

    async def _raise(*args, **kwargs):
        raise RuntimeError("boom")
        yield  # pragma: no cover

    mock_runner.run_async = MagicMock(return_value=_raise())

    with (
        patch.object(positioning_run_module, "InMemoryRunner", return_value=mock_runner),
        pytest.raises(RuntimeError, match="boom"),
    ):
        positioning_run_module.run_positioning_pipeline(property_id=prop["id"])

    runs = service.list_positioning_runs([prop["id"]])
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert runs[0]["error"] == "boom"


def test_run_positioning_pipeline_precomputes_change_log_id_into_initial_state():
    research_run_id = service.create_research_run(
        trigger="cli", competitors=[], team_id=seed_default_team()[1]["id"],
        property_id=seed_default_property()["id"],
    )
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    expected_mark = service.get_latest_change_log_id(prop["id"])

    mock_runner = _mock_runner()

    with patch.object(positioning_run_module, "InMemoryRunner", return_value=mock_runner):
        run_id = positioning_run_module.run_positioning_pipeline(property_id=prop["id"])

    create_session_kwargs = mock_runner.session_service.create_session.call_args.kwargs
    initial_state = create_session_kwargs["state"]
    assert initial_state["generated_at_change_log_id"] == expected_mark
    assert initial_state["property_id"] == prop["id"]
    assert initial_state["positioning_run_id"] == run_id
