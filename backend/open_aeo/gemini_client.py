"""Shared Gemini retry configuration.

The free tier caps requests per minute (as low as 5 on some projects/models), and a
single AEO Agent run legitimately makes more Gemini calls than that in under a
minute (question discovery, several citation checks, audit framework LLM checks,
embeddings). Without generous retry/backoff, that shows up as a hard 429
RESOURCE_EXHAUSTED failure rather than a slower-but-successful run. See
https://google.github.io/adk-docs/agents/models/google-gemini/#error-code-429-resource_exhausted
"""

from google.genai import types

GEMINI_RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=6,
    initial_delay=10.0,
    max_delay=65.0,
    exp_base=2.0,
    jitter=1.0,
    http_status_codes=[408, 429, 500, 502, 503, 504],
)


def get_gemini_client(api_key: str):
    """A `genai.Client` configured to ride out per-minute rate limits instead of
    failing on the first 429."""
    from google import genai

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(retry_options=GEMINI_RETRY_OPTIONS),
    )
