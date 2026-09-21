"""Citation-tracking tool — the plan's flagged technical approximation.

There is no official citation-tracking API for AI answer engines (ChatGPT, Perplexity,
Google AI Overviews, etc). This tool approximates it by querying LLMs directly with
representative buyer questions and checking whether the company is mentioned/cited:

- Gemini + Google Search grounding is the closest real proxy to Google AI Overviews:
  it can return actual citation URLs via groundingMetadata.
- Perplexity natively returns citations for its answers — a second independent
  citation-bearing signal.
- Plain Anthropic chat completions have no browsing, so only brand_mentioned is
  meaningful there; brand_cited is always False. (OpenAI was removed from this list —
  see config.py — after its API key repeatedly failed with insufficient_quota.)
- Hermes (Nous Research's open-weight, tool-calling-tuned model family), accessed via
  OpenRouter's OpenAI-compatible chat completions endpoint, is the same shape as plain
  Anthropic: no browsing, so brand_mentioned only — brand_cited is always False. An
  independently-trained, non-proprietary model's mention rate is still a useful
  discoverability signal distinct from the vendor-model engines above.

Each finding is persisted immediately via core.service.record_audit_finding so partial
progress survives even if a later engine call fails.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo import evidence_log
from open_aeo.agent.tools.sentiment_scoring import classify_sentiment
from open_aeo.config import (
    ANTHROPIC_API_KEY,
    ENABLED_ENGINES,
    GOOGLE_API_KEY,
    OPENROUTER_API_KEY,
    OPENROUTER_HERMES_MODEL,
    PERPLEXITY_API_KEY,
)
from open_aeo.core import service


def _mentions(text: str, name: str) -> bool:
    return name.lower() in (text or "").lower()


def _competitor_mentions(text: str, competitors: list[str]) -> list[str]:
    return [c for c in competitors if _mentions(text, c)]


def _with_sentiment(finding: dict, company_name: str, run_id: int) -> dict:
    """Classifies sentiment in place — only for findings that actually mention the
    brand; a response that never mentions the company has no sentiment toward it to
    classify. See sentiment_scoring.py for why a failed classification stays None
    rather than defaulting to "neutral"."""
    if finding.get("brand_mentioned"):
        sentiment, rationale = classify_sentiment(finding.get("raw_excerpt", ""), company_name, run_id=run_id)
        finding["sentiment"] = sentiment
        finding["sentiment_rationale"] = rationale
    else:
        finding["sentiment"] = None
        finding["sentiment_rationale"] = None
    return finding


GEMINI_MODEL = "gemini-flash-latest"
ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"
PERPLEXITY_MODEL = "sonar"

_ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0}


def _gemini_usage(response) -> dict:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return dict(_ZERO_USAGE)
    return {
        "input_tokens": getattr(meta, "prompt_token_count", 0) or 0,
        "output_tokens": getattr(meta, "candidates_token_count", 0) or 0,
    }


def _anthropic_usage(resp) -> dict:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return dict(_ZERO_USAGE)
    return {
        "input_tokens": getattr(usage, "input_tokens", 0) or 0,
        "output_tokens": getattr(usage, "output_tokens", 0) or 0,
    }


def _openai_compatible_usage(data: dict) -> dict:
    """Perplexity and OpenRouter both mirror OpenAI's chat/completions response
    shape, including the usage block."""
    usage = data.get("usage") or {}
    return {
        "input_tokens": usage.get("prompt_tokens", 0) or 0,
        "output_tokens": usage.get("completion_tokens", 0) or 0,
    }


def _query_gemini(question: str) -> tuple[str, list[str], dict]:
    """Returns (response_text, cited_urls, usage). brand_cited is determined by the
    caller by checking cited_urls against the company domain."""
    from google.genai import types

    from open_aeo.gemini_client import get_gemini_client

    client = get_gemini_client(GOOGLE_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=question,
        config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
    )
    text = response.text or ""
    cited_urls: list[str] = []
    candidates = response.candidates or []
    if candidates and candidates[0].grounding_metadata:
        for chunk in candidates[0].grounding_metadata.grounding_chunks or []:
            if chunk.web and chunk.web.uri:
                cited_urls.append(chunk.web.uri)
    return text, cited_urls, _gemini_usage(response)


def _query_perplexity(question: str) -> tuple[str, list[str], dict]:
    import requests

    resp = requests.post(
        "https://api.perplexity.ai/chat/completions",
        headers={"Authorization": f"Bearer {PERPLEXITY_API_KEY}"},
        json={"model": PERPLEXITY_MODEL, "messages": [{"role": "user", "content": question}]},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["choices"][0]["message"]["content"]
    citations = data.get("citations", [])
    return text, citations, _openai_compatible_usage(data)


def _query_anthropic(question: str) -> tuple[str, dict]:
    import anthropic

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    resp = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": question}],
    )
    text = "".join(block.text for block in resp.content if hasattr(block, "text"))
    return text, _anthropic_usage(resp)


def _query_hermes(question: str) -> tuple[str, dict]:
    import requests

    resp = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
        json={
            "model": OPENROUTER_HERMES_MODEL,
            "messages": [{"role": "user", "content": question}],
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"], _openai_compatible_usage(data)


def _record_usage(run_id: int, provider: str, model: str, usage: dict) -> None:
    """Never lets a token-tracking write break the citation check it's attached
    to — same "one engine failing shouldn't kill the run" reasoning check_citations
    already applies to the calls themselves."""
    try:
        service.record_llm_usage(
            run_id=run_id, provider=provider, model=model, purpose="citation_check",
            input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
        )
    except Exception:  # noqa: BLE001
        pass


def check_citations(tool_context: ToolContext) -> list[dict]:
    """Queries each enabled engine with every discovered buyer question, records a
    finding per (question, engine) pair, and returns the list of findings."""
    run_id = tool_context.state["run_id"]
    company_name = tool_context.state["company_name"]
    company_domain = tool_context.state["company_domain"]
    competitors = tool_context.state.get("competitors", [])
    questions = tool_context.state["buyer_questions"]["questions"]

    findings: list[dict] = []

    for question in questions:
        if "gemini" in ENABLED_ENGINES:
            try:
                text, cited_urls, usage = _query_gemini(question)
                _record_usage(run_id, "gemini", GEMINI_MODEL, usage)
                for url in cited_urls:
                    evidence_log.record(url, f"cited by gemini (Google Search grounding) for: {question[:100]}", "cited in grounded response")
                finding = {
                    "question": question,
                    "engine": "gemini",
                    "brand_mentioned": _mentions(text, company_name),
                    "brand_cited": any(company_domain in url for url in cited_urls),
                    "competitor_mentioned": _competitor_mentions(text, competitors),
                    "raw_excerpt": text[:500],
                    "signal_type": "discoverability",
                    "cited_urls": cited_urls,
                }
            except Exception as exc:  # noqa: BLE001 - one engine failing shouldn't kill the run
                finding = _error_finding(question, "gemini", exc)
            finding = _with_sentiment(finding, company_name, run_id)
            service.record_audit_finding(run_id=run_id, **finding)
            findings.append(finding)

        if "perplexity" in ENABLED_ENGINES:
            try:
                text, citations, usage = _query_perplexity(question)
                _record_usage(run_id, "perplexity", PERPLEXITY_MODEL, usage)
                for url in citations:
                    evidence_log.record(url, f"cited by perplexity for: {question[:100]}", "cited in response")
                finding = {
                    "question": question,
                    "engine": "perplexity",
                    "brand_mentioned": _mentions(text, company_name),
                    "brand_cited": any(company_domain in url for url in citations),
                    "competitor_mentioned": _competitor_mentions(text, competitors),
                    "raw_excerpt": text[:500],
                    "signal_type": "citation_rate",
                    "cited_urls": citations,
                }
            except Exception as exc:  # noqa: BLE001
                finding = _error_finding(question, "perplexity", exc)
            finding = _with_sentiment(finding, company_name, run_id)
            service.record_audit_finding(run_id=run_id, **finding)
            findings.append(finding)

        if "anthropic" in ENABLED_ENGINES:
            try:
                text, usage = _query_anthropic(question)
                _record_usage(run_id, "anthropic", ANTHROPIC_MODEL, usage)
                finding = {
                    "question": question,
                    "engine": "anthropic",
                    "brand_mentioned": _mentions(text, company_name),
                    "brand_cited": False,  # no browsing: mention-only baseline
                    "competitor_mentioned": _competitor_mentions(text, competitors),
                    "raw_excerpt": text[:500],
                    "signal_type": "authority",
                }
            except Exception as exc:  # noqa: BLE001
                finding = _error_finding(question, "anthropic", exc)
            finding = _with_sentiment(finding, company_name, run_id)
            service.record_audit_finding(run_id=run_id, **finding)
            findings.append(finding)

        if "hermes" in ENABLED_ENGINES:
            try:
                text, usage = _query_hermes(question)
                _record_usage(run_id, "openrouter", OPENROUTER_HERMES_MODEL, usage)
                finding = {
                    "question": question,
                    "engine": "hermes",
                    "brand_mentioned": _mentions(text, company_name),
                    "brand_cited": False,  # no browsing: mention-only baseline
                    "competitor_mentioned": _competitor_mentions(text, competitors),
                    "raw_excerpt": text[:500],
                    "signal_type": "authority",
                }
            except Exception as exc:  # noqa: BLE001
                finding = _error_finding(question, "hermes", exc)
            finding = _with_sentiment(finding, company_name, run_id)
            service.record_audit_finding(run_id=run_id, **finding)
            findings.append(finding)

    tool_context.state["audit_findings"] = findings
    return findings


def _error_finding(question: str, engine: str, exc: Exception) -> dict:
    return {
        "question": question,
        "engine": engine,
        "brand_mentioned": False,
        "brand_cited": False,
        "competitor_mentioned": [],
        "raw_excerpt": f"error: {exc}",
        "signal_type": "discoverability",
    }
