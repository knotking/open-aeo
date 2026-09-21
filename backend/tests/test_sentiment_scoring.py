from unittest.mock import MagicMock, patch

from open_aeo.agent.tools import sentiment_scoring


def _fake_response(text: str):
    resp = MagicMock()
    resp.text = text
    return resp


def test_classify_sentiment_parses_positive():
    with patch("open_aeo.gemini_client.get_gemini_client") as mock_get_client:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = _fake_response(
            "sentiment: positive\nrationale: Praises the product's reliability."
        )
        mock_get_client.return_value = mock_client

        sentiment, rationale = sentiment_scoring.classify_sentiment("Acme is great and reliable.", "Acme")

    assert sentiment == "positive"
    assert "reliability" in rationale


def test_classify_sentiment_empty_excerpt_returns_none():
    sentiment, rationale = sentiment_scoring.classify_sentiment("", "Acme")

    assert sentiment is None
    assert rationale is None


def test_classify_sentiment_unparseable_response_returns_none():
    with patch("open_aeo.gemini_client.get_gemini_client") as mock_get_client:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = _fake_response("not the expected format at all")
        mock_get_client.return_value = mock_client

        sentiment, rationale = sentiment_scoring.classify_sentiment("Acme is fine.", "Acme")

    assert sentiment is None
    assert rationale is None


def test_classify_sentiment_api_failure_returns_none_not_neutral():
    with patch("open_aeo.gemini_client.get_gemini_client") as mock_get_client:
        mock_get_client.side_effect = Exception("api down")

        sentiment, rationale = sentiment_scoring.classify_sentiment("Acme is great.", "Acme")

    assert sentiment is None
    assert rationale is None
