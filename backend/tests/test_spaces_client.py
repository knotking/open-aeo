from unittest.mock import MagicMock, patch

from open_aeo.core import spaces_client


def test_upload_report_snapshot_returns_none_when_bucket_not_configured():
    with patch.object(spaces_client, "SPACES_BUCKET", ""):
        assert spaces_client.upload_report_snapshot(1, "analyst_report", {"overall_score": 50}) is None


def test_upload_report_snapshot_returns_key_on_success():
    with (
        patch.object(spaces_client, "SPACES_BUCKET", "open-aeo-reports"),
        patch.object(spaces_client, "_get_client") as mock_get_client,
    ):
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        key = spaces_client.upload_report_snapshot(42, "analyst_report", {"overall_score": 50})

    assert key == "reports/42/analyst_report.json"
    mock_client.put_object.assert_called_once()
    call_kwargs = mock_client.put_object.call_args.kwargs
    assert call_kwargs["Bucket"] == "open-aeo-reports"
    assert call_kwargs["Key"] == "reports/42/analyst_report.json"
    assert b'"overall_score": 50' in call_kwargs["Body"]


def test_upload_report_snapshot_returns_none_on_client_error():
    with (
        patch.object(spaces_client, "SPACES_BUCKET", "open-aeo-reports"),
        patch.object(spaces_client, "_get_client", side_effect=RuntimeError("boom")),
    ):
        assert spaces_client.upload_report_snapshot(1, "analyst_report", {}) is None


def test_fetch_report_snapshot_returns_none_when_bucket_not_configured():
    with patch.object(spaces_client, "SPACES_BUCKET", ""):
        assert spaces_client.fetch_report_snapshot("reports/1/analyst_report.json") is None


def test_fetch_report_snapshot_round_trips_uploaded_data():
    import io
    import json

    with (
        patch.object(spaces_client, "SPACES_BUCKET", "open-aeo-reports"),
        patch.object(spaces_client, "_get_client") as mock_get_client,
    ):
        mock_client = MagicMock()
        mock_client.get_object.return_value = {"Body": io.BytesIO(json.dumps({"overall_score": 50}).encode())}
        mock_get_client.return_value = mock_client

        data = spaces_client.fetch_report_snapshot("reports/42/analyst_report.json")

    assert data == {"overall_score": 50}


def test_fetch_report_snapshot_returns_none_on_missing_key():
    with (
        patch.object(spaces_client, "SPACES_BUCKET", "open-aeo-reports"),
        patch.object(spaces_client, "_get_client") as mock_get_client,
    ):
        mock_client = MagicMock()
        mock_client.get_object.side_effect = RuntimeError("NoSuchKey")
        mock_get_client.return_value = mock_client

        assert spaces_client.fetch_report_snapshot("reports/999/analyst_report.json") is None
