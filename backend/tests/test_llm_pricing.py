from open_aeo.llm_pricing import estimate_cost_usd


def test_estimate_cost_usd_known_model():
    cost = estimate_cost_usd("gemini", "gemini-flash-latest", input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost == 0.30 + 2.50


def test_estimate_cost_usd_unknown_provider_or_model_is_zero_not_guessed():
    """An unpriced (provider, model) pair estimates as $0, not a fabricated
    plausible-looking number — see llm_pricing.py's own docstring."""
    assert estimate_cost_usd("openrouter", "some-hermes-variant", 1000, 1000) == 0.0
    assert estimate_cost_usd("made-up-provider", "made-up-model", 1000, 1000) == 0.0


def test_estimate_cost_usd_zero_tokens_is_zero():
    assert estimate_cost_usd("gemini", "gemini-flash-latest", 0, 0) == 0.0
