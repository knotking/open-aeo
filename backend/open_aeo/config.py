import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BACKEND_ROOT = Path(__file__).resolve().parent.parent

# Local single-user/in-memory mode: set OPEN_AEO_DB_PATH=:memory: to run against a
# genuine in-memory SQLite database (see core/db.py) — nothing written to disk, every
# row gone on process restart. Deliberate for a quick local demo of the AEO-only DO
# plan's API shape without standing up a real Postgres instance; not for anything
# meant to survive a restart.
_RAW_DB_PATH = os.environ.get("OPEN_AEO_DB_PATH", "data/open-aeo.db")
IN_MEMORY_DB = _RAW_DB_PATH.strip().lower() == ":memory:"
DB_PATH = BACKEND_ROOT / _RAW_DB_PATH if not IN_MEMORY_DB else None

# A real managed PostgreSQL instance — takes precedence over
# OPEN_AEO_DB_PATH/IN_MEMORY_DB in core/db.py's
# get_engine() when set. Deliberately opt-in, not a default: this app still runs
# on local SQLite unless a caller explicitly points it at Postgres, so nothing
# about the existing local-dev setup changes just because this exists.
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# S3-compatible object storage for archived report snapshots (any provider —
# the client is plain boto3, see core/spaces_client.py). All empty by default; anything
# that writes to it (core/spaces_client.py) treats an empty SPACES_BUCKET as
# "not configured" and skips the upload rather than erroring, same "don't fail
# the run over optional infra" pattern as every other integration this session.
SPACES_ACCESS_KEY = os.environ.get("SPACES_ACCESS_KEY", "")
SPACES_SECRET_KEY = os.environ.get("SPACES_SECRET_KEY", "")
SPACES_REGION = os.environ.get("SPACES_REGION", "")
SPACES_BUCKET = os.environ.get("SPACES_BUCKET", "")
SPACES_ENDPOINT = os.environ.get("SPACES_ENDPOINT", "")

# Real API-key auth (see core/identity.py, core/auth.py) — when false (the
# local-dev default), an unheadered/keyless request still falls back to the
# spoofable X-Open-Aeo-User-Id/X-Open-Aeo-Team-Id header bootstrap it always
# has. A real deployment sets this true so that fallback is impossible and
# every request must present a valid X-API-Key — this is the actual switch
# that makes a public deploy safe to expose; it does not exist as a
# OPEN_AEO_ env var default anywhere local, on purpose, so local dev never
# breaks by accident.
REQUIRE_API_KEY = os.environ.get("OPEN_AEO_REQUIRE_API_KEY", "").strip().lower() in ("1", "true", "yes")

GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
PERPLEXITY_API_KEY = os.environ.get("PERPLEXITY_API_KEY", "")

# Routes the "hermes" engine through OpenRouter's OpenAI-compatible API rather than a
# dedicated Hermes/Nous Research SDK — no self-hosting, one key, same request shape as
# every other chat-completions provider. Get a key at openrouter.ai/keys.
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_HERMES_MODEL = os.environ.get(
    "OPENROUTER_HERMES_MODEL", "nousresearch/hermes-3-llama-3.1-405b"
)

# Engines enabled based on which API keys are actually configured. OpenAI was
# removed from this list (not the API surface's engine vocabulary — see
# citation_check.py) after repeated insufficient_quota failures made it
# unreliable in practice; re-add if that changes.
ENABLED_ENGINES = [
    name
    for name, key in [
        ("gemini", GOOGLE_API_KEY),
        ("anthropic", ANTHROPIC_API_KEY),
        ("perplexity", PERPLEXITY_API_KEY),
        ("hermes", OPENROUTER_API_KEY),
    ]
    if key
]

FRONTEND_ORIGIN = os.environ.get("OPEN_AEO_FRONTEND_ORIGIN", "http://localhost:5173")

# Reddit requires a descriptive User-Agent on every request or it 403s aggressively.
REDDIT_USER_AGENT = os.environ.get(
    "REDDIT_USER_AGENT", "OpenAeoAEOBot/0.1 (organic mention research)"
)

# OAuth app credentials (script app, client_credentials grant — read-only, no Reddit
# user login needed). Register a free app at https://www.reddit.com/prefs/apps.
# If unset, reddit_search.py falls back to Reddit's public search.json endpoint,
# which Reddit blocks for unauthenticated/datacenter traffic more often than not.
REDDIT_CLIENT_ID = os.environ.get("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.environ.get("REDDIT_CLIENT_SECRET", "")

# Optional — GitHub's API works unauthenticated (60 req/hour) but a token raises that
# to 5000/hour. Needs no scopes, just a classic or fine-grained PAT.
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

# Required — PageSpeed Insights' anonymous quota is 0 req/day on a shared default
# project (confirmed live, not just "low"). A free API key (console.cloud.google.com,
# enable "PageSpeed Insights API") gets 25,000 req/day. Deliberately separate from
# GOOGLE_API_KEY (a Gemini key, different product) even though both come from the
# same Google Cloud console.
GOOGLE_PAGESPEED_API_KEY = os.environ.get("GOOGLE_PAGESPEED_API_KEY", "")

# search_api's two credentials — both free tiers, both from Google, but two separate
# setup steps:
#   GOOGLE_CSE_API_KEY: a Cloud Console API key with "Custom Search API" and
#     "Knowledge Graph Search API" both enabled (100 free CSE queries/day, 10,000 free
#     Knowledge Graph queries/day).
#   GOOGLE_CSE_CX: a Programmable Search Engine ID from
#     programmablesearchengine.google.com, configured to "Search the entire web" —
#     this is a separate console from Cloud Console and isn't created by just
#     enabling the API.
GOOGLE_CSE_API_KEY = os.environ.get("GOOGLE_CSE_API_KEY", "")
GOOGLE_CSE_CX = os.environ.get("GOOGLE_CSE_CX", "")
