"""Per-provider, per-model $/token rates for estimating LLM spend (see
core/models.py's LlmUsage, core/service.py's record_llm_usage).

These are ESTIMATES, not verified against current provider invoices — pricing
changes, and this table isn't wired to any provider's live pricing API. Kept as
a plain config dict — worth keeping in application config rather than
hard-coded, since provider pricing changes — specifically so it's one place to
update, not
scattered across call sites — update the rates here when a provider's pricing
changes or you actually need billing-accurate numbers, not per-call-site.

Rates are USD per 1,000,000 tokens, as (input_rate, output_rate) — matches how
every provider here (Gemini, Anthropic, Perplexity) publishes list pricing.
Hermes-via-OpenRouter has no entry: OpenRouter's per-model pricing varies and
isn't hardcoded here — an unknown (provider, model) pair estimates as $0, not a
guessed number, per this codebase's honesty-over-fabrication convention (an
unpriced call should read as "$0.00 estimated, price unknown," not a
plausible-looking but made-up figure).
"""

# (input $/1M tokens, output $/1M tokens) — list pricing as of when each engine
# was added to citation_check.py; not re-verified since.
_RATES_USD_PER_MILLION: dict[tuple[str, str], tuple[float, float]] = {
    ("gemini", "gemini-flash-latest"): (0.30, 2.50),
    ("anthropic", "claude-haiku-4-5-20251001"): (1.00, 5.00),
    ("perplexity", "sonar"): (1.00, 1.00),
}


def estimate_cost_usd(provider: str, model: str, input_tokens: int, output_tokens: int) -> float:
    rate = _RATES_USD_PER_MILLION.get((provider, model))
    if rate is None:
        return 0.0
    input_rate, output_rate = rate
    cost = (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000
    return round(cost, 6)
