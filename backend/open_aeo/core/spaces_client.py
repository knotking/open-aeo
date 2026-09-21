"""S3-compatible object storage client for archiving report snapshots.

Plain boto3 against whatever `SPACES_ENDPOINT` points at, so any S3-compatible
provider works; the env vars keep their original `SPACES_*` names.

Deliberately additive, not a replacement for the DB-stored report: `AgentRun.
analyst_report`/`summary` stay the source of truth the app actually reads from
(Postgres JSON columns handle this data size fine — there's no performance/cost
reason to move it out yet). What object storage gets here is an archived snapshot at
generation time, recorded via `AgentRun.report_object_key`, for the "outlives
the row, has a stable object key" use case the original design was reaching
for — not a load-bearing read path.

Every function here treats an unconfigured SPACES_BUCKET (empty string, the
default — see config.py) as "storage isn't set up," not an error: skip silently
rather than fail. Same for any client/network error uploading — a report
snapshot failing to archive must never fail the scan that produced it, same
"don't fail the pipeline over optional infra" pattern as every other
integration in this codebase (sentiment scoring, the AEO Analyst call, LLM
usage recording).
"""

import json

from open_aeo.config import SPACES_ACCESS_KEY, SPACES_BUCKET, SPACES_ENDPOINT, SPACES_REGION, SPACES_SECRET_KEY


def _get_client():
    import boto3

    return boto3.client(
        "s3",
        region_name=SPACES_REGION,
        endpoint_url=SPACES_ENDPOINT,
        aws_access_key_id=SPACES_ACCESS_KEY,
        aws_secret_access_key=SPACES_SECRET_KEY,
    )


def upload_report_snapshot(run_id: int, kind: str, data: dict) -> str | None:
    """Uploads `data` as a JSON object under reports/{run_id}/{kind}.json and
    returns the object key on success, or None if storage isn't configured or
    the upload failed — never raises."""
    if not SPACES_BUCKET:
        return None

    key = f"reports/{run_id}/{kind}.json"
    try:
        client = _get_client()
        client.put_object(
            Bucket=SPACES_BUCKET,
            Key=key,
            Body=json.dumps(data, default=str).encode("utf-8"),
            ContentType="application/json",
            ACL="private",
        )
        return key
    except Exception:  # noqa: BLE001 - see module docstring: never fail the run over this
        return None


def fetch_report_snapshot(key: str) -> dict | None:
    """Reads back an object uploaded by upload_report_snapshot. Returns None if
    storage isn't configured, the key doesn't exist, or the fetch failed."""
    if not SPACES_BUCKET:
        return None

    try:
        client = _get_client()
        response = client.get_object(Bucket=SPACES_BUCKET, Key=key)
        return json.loads(response["Body"].read())
    except Exception:  # noqa: BLE001
        return None
