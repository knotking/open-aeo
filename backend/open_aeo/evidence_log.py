"""Records every external URL an audit or agent run actually fetches, and what it was
for — so a report can show what the scan *did*, not just the scores it produced.

Uses a ContextVar (not a plain module-level list) so two runs executing concurrently
in different threads, or interleaved asyncio tasks within the ADK pipeline's event
loop, never see each other's entries. `start()` is called once at the top of each
top-level run driver (open_aeo/agent/run.py, open_aeo/audit/runner.py); every engine
that makes an external call records into whatever run is currently active via
`record()`, which is a no-op if nothing started a capture (e.g. a unit test calling
an engine function directly).
"""

import contextvars
import datetime as dt

_log: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar("_evidence_log", default=None)


def start() -> None:
    """Begins a fresh capture for the calling context. Always resets to empty, even
    if a capture was already in progress — each run driver owns one capture window."""
    _log.set([])


def record(url: str, purpose: str, outcome: str = "") -> None:
    log = _log.get()
    if log is None:
        return
    log.append(
        {
            "url": url,
            "purpose": purpose,
            "outcome": outcome,
            "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
    )


def reset() -> None:
    """Clears any in-progress capture entirely (back to the "nothing started"
    no-op state) — distinct from start(), which begins a fresh *empty* capture.
    Mainly for test isolation: pytest reuses one OS thread across tests, so a
    ContextVar set by one test would otherwise leak into the next."""
    _log.set(None)


def snapshot() -> list[dict]:
    """Returns a copy of everything recorded so far in the calling context, without
    clearing it — the caller decides when a capture window ends (by calling start()
    again, or simply letting the context end)."""
    return list(_log.get() or [])
