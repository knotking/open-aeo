from unittest.mock import AsyncMock, MagicMock, patch

from open_aeo.agent import run as run_module
from open_aeo.audit.engines.base import CheckResult
from open_aeo.core import service


def test_run_aeo_audit_initializes_db_before_use():
    """Regression test: the CLI path has no other guarantee the schema exists (unlike
    the API server's startup lifespan and scripts/seed.py). Dropping the agent_runs
    table (and its FK-dependent children) reproduces the exact bug hit when init_db()
    wasn't called before a run touched the Core — it surfaced as a late, confusing
    'no such table' failure after the real pipeline work had already completed.

    Only the run-related tables are dropped (not users/teams/properties) so the
    conftest-seeded default identity survives — this test is about schema bootstrap,
    not identity bootstrap, which is exercised separately in test_core_service.py.
    """
    from open_aeo.core.db import get_engine
    from open_aeo.core.models import AgentRun, AuditFinding, Recommendation, RecommendationEvent, RedditMention

    engine = get_engine()
    for table in (RecommendationEvent, Recommendation, RedditMention, AuditFinding, AgentRun):
        table.__table__.drop(engine, checkfirst=True)

    with patch.object(run_module, "_run_aeo_audit_async", new=AsyncMock()):
        run_id = run_module.run_aeo_audit(
            company_name="Acme Inc",
            company_domain="acme.com",
            competitors=[],
            question_count=1,
        )

    assert service.get_agent_run(run_id) is not None


def _empty_async_iter():
    async def gen():
        return
        yield  # pragma: no cover - makes this an async generator with zero events

    return gen()


def test_run_aeo_audit_runs_and_links_audit_framework_as_final_stage():
    """The actual behavior this whole change is about: triggering an AEO run also
    runs the Audit Framework's checklist, as a synthetic final stage of the same
    trigger, not a separate action — see open_aeo/agent/run.py's module docstring.

    Mocks only the ADK internals (InMemoryRunner) so the pipeline "runs" with zero
    LLM calls; the real audit-framework-linking code after it executes for real,
    with execute_audit itself mocked to avoid live network calls (same pattern
    test_api_audits.py already uses for testing the checklist engine's API surface).
    """
    fake_check_results = {
        "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),
    }

    mock_session = MagicMock(id="fake-session-id")
    mock_final_session = MagicMock(state={"audit_scores": {"discoverability": 0.5}})

    mock_runner = MagicMock()
    mock_runner.session_service.create_session = AsyncMock(return_value=mock_session)
    mock_runner.session_service.get_session = AsyncMock(return_value=mock_final_session)
    mock_runner.run_async = MagicMock(return_value=_empty_async_iter())

    fake_analyst_report = {"overall_score": 42}

    with (
        patch.object(run_module, "InMemoryRunner", return_value=mock_runner),
        patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_check_results),
        patch("open_aeo.agent.tools.aeo_analyst.generate_analyst_report", return_value=fake_analyst_report),
    ):
        run_id = run_module.run_aeo_audit(
            company_name="Acme Inc",
            company_domain="acme.com",
            competitors=[],
            question_count=1,
            audit_mode="quick",
        )

    run = service.get_agent_run(run_id)
    assert run["status"] == "completed"
    assert run["current_stage"] == "audit_framework_checks"
    assert run["audit_run_id"] is not None
    assert run["audit_run"]["mode"] == "quick"
    assert run["audit_run"]["id"] == run["audit_run_id"]
    # The new flagship-report stage: generated after the audit framework link,
    # persisted onto the same run row (see agent/run.py + service.save_analyst_report).
    assert run["analyst_report"] == fake_analyst_report

    # Also go through the real API + pydantic response_model validation — the nested
    # category->checks reshape (open_aeo.reporting.data.audit_run_dict_to_result) has
    # enough field-name remapping (id->category_id, name->category_name, checks->
    # check_results, a derived not_assessed) that a unit test against the service
    # layer's flat dict alone wouldn't catch a mismatch; only a real response would.
    from fastapi.testclient import TestClient

    from open_aeo.main import app

    client = TestClient(app)
    resp = client.get(f"/api/runs/{run_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["audit_run"]["mode"] == "quick"
    structured_semantics = next(c for c in body["audit_run"]["categories"] if c["category_id"] == "structured_semantics")
    assert any(c["check_id"] == "organization_schema" for c in structured_semantics["check_results"])


def test_run_completes_even_when_analyst_report_generation_fails():
    """generate_analyst_report never raises (see its own docstring), but it can
    return None — a run must still complete successfully without a generated
    report rather than being marked failed over an LLM judgment-call failure."""
    fake_check_results = {
        "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),
    }
    mock_session = MagicMock(id="fake-session-id")
    mock_final_session = MagicMock(state={"audit_scores": {"discoverability": 0.5}})
    mock_runner = MagicMock()
    mock_runner.session_service.create_session = AsyncMock(return_value=mock_session)
    mock_runner.session_service.get_session = AsyncMock(return_value=mock_final_session)
    mock_runner.run_async = MagicMock(return_value=_empty_async_iter())

    with (
        patch.object(run_module, "InMemoryRunner", return_value=mock_runner),
        patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_check_results),
        patch("open_aeo.agent.tools.aeo_analyst.generate_analyst_report", return_value=None),
    ):
        run_id = run_module.run_aeo_audit(
            company_name="Acme Inc", company_domain="acme.com", competitors=[], question_count=1,
        )

    run = service.get_agent_run(run_id)
    assert run["status"] == "completed"
    assert run["analyst_report"] is None
