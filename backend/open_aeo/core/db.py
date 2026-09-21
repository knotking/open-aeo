from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from open_aeo.config import DATABASE_URL, DB_PATH, IN_MEMORY_DB
from open_aeo.core.models import Base

_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        if DATABASE_URL:
            # A real managed PostgreSQL instance — takes precedence over the
            # SQLite branches below. Explicit +psycopg driver rather than a bare
            # postgresql:// URL: SQLAlchemy would otherwise default to psycopg2,
            # which isn't installed here (this project uses psycopg 3).
            url = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
            _engine = create_engine(url)
        elif IN_MEMORY_DB:
            # StaticPool is required here, not optional: SQLite's :memory: database
            # is connection-local, so without it every new session would open a
            # fresh connection from the pool and see an empty database — data would
            # vanish between requests. StaticPool keeps exactly one connection alive
            # for the engine's lifetime, so every session shares the same in-memory
            # data. Gone entirely on process restart, by design (see config.py).
            _engine = create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
    return _engine


def get_session_factory() -> sessionmaker:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionLocal


def init_db() -> None:
    Base.metadata.create_all(get_engine())


def reset_db() -> None:
    """Drops and recreates every table — the admin reset endpoint's local-dev
    implementation (see api/domains.py). In IN_MEMORY_DB mode this is genuinely
    "wipe everything," the same effect a scope: "all" reset describes, just
    without the team/team_id-scoped granularity that needs real multi-tenancy
    to mean anything — there's one implicit team locally (identity.py's
    bootstrap identity), so team-scoped vs. platform-wide reset aren't yet a
    real distinction to build."""
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def new_session() -> Session:
    return get_session_factory()()
