"""Classifies brand sentiment for citation-check findings — the one place this
codebase's AEO analysis uses LLM judgment for citation_check.py's findings rather
than deterministic aggregation (contrast audit_scoring.py, which is explicitly
"no LLM involved"). Only called for findings where brand_mentioned is true; a
finding that never mentions the brand has no sentiment to classify.

Added inspired by comparing Open AEO's report against a competitor's public AEO
report, which scores "Brand Sentiment" alongside visibility/citations — a real
gap, since nothing in this codebase classified sentiment before this.
"""

from google.genai import types

from open_aeo.config import GOOGLE_API_KEY

SENTIMENT_VALUES = ("positive", "neutral", "negative")
SENTIMENT_MODEL = "gemini-flash-latest"

_PROMPT_TEMPLATE = """You are classifying the sentiment of a mention of "{company_name}" \
in the AI-generated text below. Read the excerpt and decide whether it characterizes \
{company_name} positively, neutrally (purely factual, no evaluative framing), or \
negatively.

Excerpt:
{excerpt}

Respond with exactly two lines:
sentiment: <positive|neutral|negative>
rationale: <one short sentence explaining why>"""


def _parse_response(text: str) -> tuple[str | None, str | None]:
    sentiment = None
    rationale = None
    for line in text.strip().splitlines():
        lowered = line.strip().lower()
        if lowered.startswith("sentiment:"):
            value = line.split(":", 1)[1].strip().lower()
            if value in SENTIMENT_VALUES:
                sentiment = value
        elif lowered.startswith("rationale:"):
            rationale = line.split(":", 1)[1].strip()
    return sentiment, rationale


def classify_sentiment(
    excerpt: str, company_name: str, run_id: int | None = None
) -> tuple[str | None, str | None]:
    """Returns (sentiment, rationale) — both None if classification didn't happen
    or the model's response couldn't be parsed into one of SENTIMENT_VALUES.
    Deliberately never guesses "neutral" as a fallback: per this codebase's honesty
    convention (an unmeasured signal is skipped with a stated reason, never scored
    as a fabricated value), a failed classification is recorded as unknown, not as
    a false-confident "neutral" reading. A classification failure also never fails
    the citation-check finding it's attached to — same "one engine failing
    shouldn't kill the run" reasoning citation_check.py already applies.

    run_id is optional (and unused for the classification itself) purely so token
    usage can be recorded against the run that triggered this call — see
    core/service.py's record_llm_usage. Callers outside a run (e.g. ad-hoc
    testing) can omit it and usage simply won't be tracked."""
    if not excerpt or not excerpt.strip():
        return None, None

    from open_aeo.gemini_client import get_gemini_client

    try:
        client = get_gemini_client(GOOGLE_API_KEY)
        response = client.models.generate_content(
            model=SENTIMENT_MODEL,
            contents=_PROMPT_TEMPLATE.format(company_name=company_name, excerpt=excerpt[:2000]),
            config=types.GenerateContentConfig(temperature=0.0),
        )
        if run_id is not None:
            _record_usage(run_id, response)
        return _parse_response(response.text or "")
    except Exception:  # noqa: BLE001 - see docstring: never fail the finding over this
        return None, None


def _record_usage(run_id: int, response) -> None:
    try:
        from open_aeo.core import service

        meta = getattr(response, "usage_metadata", None)
        input_tokens = getattr(meta, "prompt_token_count", 0) or 0 if meta else 0
        output_tokens = getattr(meta, "candidates_token_count", 0) or 0 if meta else 0
        service.record_llm_usage(
            run_id=run_id, provider="gemini", model=SENTIMENT_MODEL, purpose="sentiment_scoring",
            input_tokens=input_tokens, output_tokens=output_tokens,
        )
    except Exception:  # noqa: BLE001 - never fail the classification over this
        pass
