from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from open_aeo.api import (
    audits,
    auth_routes,
    domains,
    home,
    positioning,
    properties,
    public,
    recommendations,
    research,
    runs,
    teams,
)
from open_aeo.config import FRONTEND_ORIGIN
from open_aeo.core.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Open AEO MVP API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(recommendations.router)
app.include_router(runs.router)
app.include_router(audits.router)
app.include_router(teams.router)
app.include_router(properties.router)
app.include_router(home.router)
app.include_router(research.router)
app.include_router(positioning.router)
app.include_router(domains.router)
app.include_router(auth_routes.router)
app.include_router(public.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/pipeline-stages")
def pipeline_stages():
    # Deferred import: keeps the ADK/agent dependency out of the API layer's
    # import-time surface, same reasoning as the deferred import in api/runs.py.
    from open_aeo.agent.aeo_agent import aeo_pipeline

    stages = [{"key": a.name, "label": a.description} for a in aeo_pipeline.sub_agents]
    # Not a real ADK sub-agent — open_aeo/agent/run.py runs the Audit Framework's
    # checklist as a synthetic final stage of the same trigger (see that module),
    # so it belongs in the progress list even though it isn't part of aeo_pipeline.
    stages.append(
        {
            "key": "audit_framework_checks",
            "label": "Running Audit Framework checks (technical/structured-data/content checklist)",
        }
    )
    return stages
