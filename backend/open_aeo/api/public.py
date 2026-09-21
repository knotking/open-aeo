"""GET /api/public/reports/{token} — the one report route in the whole API
with no auth dependency at all, same category as /api/health and POST
/api/auth/login. A member opts a specific run into this via POST
/api/scans/{id}/share (domains.py, which does require auth); token
possession here is the entire access check, by design.
"""

from fastapi import APIRouter, HTTPException

from open_aeo.core import service
from open_aeo.reporting.data import build_agent_run_report
from open_aeo.reporting.html import render_agent_run
from open_aeo.reporting.response import report_response

router = APIRouter(tags=["public"])


@router.get("/api/public/reports/{token}")
def get_public_report(token: str, format: str = "html", level: str = "deep"):
    run_id = service.get_agent_run_id_by_share_token(token)
    if run_id is None:
        raise HTTPException(status_code=404, detail="report not found")
    # property_ids=None: the token itself is the authorization, not team
    # membership — a run visible via its share token is visible in full,
    # same as get_agent_run's own docstring describes for trusted callers.
    data = build_agent_run_report(run_id, property_ids=None)
    return report_response(data, render_agent_run, format, level)
