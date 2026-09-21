"""Shared HTML-vs-JSON dispatch for the three `.../report` routes (runs.py,
audits.py, properties.py) — each just builds its data dict and calls this rather
than repeating the format-negotiation/404 logic three times.
"""

from typing import Callable

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse

from open_aeo.reporting.data import simplify_report


def report_response(
    data: dict | None,
    render: Callable[[dict], str],
    format: str,
    level: str = "deep",
    base_url: str = "",
) -> HTMLResponse | JSONResponse:
    if data is None:
        raise HTTPException(status_code=404, detail="not found")
    if format == "json":
        payload = simplify_report(data) if level == "simple" else data
        return JSONResponse(content=jsonable_encoder(payload))
    # base_url is HTML-only context (for absolute cross-report links, see
    # api/properties.py's own comment) — never merged into the JSON payload.
    return HTMLResponse(content=render({**data, "level": level, "base_url": base_url}))
