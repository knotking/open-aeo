"""Backs Technical Performance's core_web_vitals and render_blocking_resources checks
via Google's PageSpeed Insights API (also the delivery mechanism for Lighthouse and
CrUX field data). Confirmed live: the anonymous/keyless quota is actually 0 requests/
day on a shared default project (a 429 RESOURCE_EXHAUSTED, not a generous "low" limit)
— GOOGLE_PAGESPEED_API_KEY (free, from console.cloud.google.com) is required in
practice, not just an optional ceiling-raiser. No new infra to stand up either way,
unlike a self-hosted Lighthouse/CrUX pipeline.

core_web_vitals prefers real-user field data (CrUX, via `loadingExperience`) over lab
data — that's what "Good"/"Needs improvement"/"Poor" thresholds are actually defined
against. Falls back to Lighthouse's own lab-data audit scores only when a domain has
no CrUX field data at all (common for lower-traffic sites), which is noted in the
evidence so a reader can tell which data source produced the score.
"""

import requests

from open_aeo import evidence_log
from open_aeo.audit.engines.base import CheckResult
from open_aeo.config import GOOGLE_PAGESPEED_API_KEY

TIMEOUT_SECONDS = 60  # PSI runs a real server-side Lighthouse pass; 25s wasn't enough for heavier sites
API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
STRATEGY = "mobile"

CHECK_IDS = ["core_web_vitals", "render_blocking_resources"]

FIELD_DATA_METRICS = [
    "LARGEST_CONTENTFUL_PAINT_MS",
    "INTERACTION_TO_NEXT_PAINT",
    "FIRST_INPUT_DELAY_MS",
    "CUMULATIVE_LAYOUT_SHIFT_SCORE",
]
LAB_DATA_AUDITS = ["largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time"]


def _fetch(domain: str) -> dict | None:
    params = {"url": f"https://{domain}", "category": "performance", "strategy": STRATEGY, "key": GOOGLE_PAGESPEED_API_KEY}
    purpose = f"PageSpeed Insights performance check ({STRATEGY})"
    try:
        resp = requests.get(API_URL, params=params, timeout=TIMEOUT_SECONDS)
        evidence_log.record(f"{API_URL}?url=https://{domain}", purpose, f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            return None
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        evidence_log.record(f"{API_URL}?url=https://{domain}", purpose, f"error: {exc}")
        return None


def _field_data_ratio(experience: dict) -> tuple[float, dict] | None:
    metrics = experience.get("metrics", {})
    present = {name: metrics[name] for name in FIELD_DATA_METRICS if name in metrics}
    if not present:
        return None
    good_count = sum(1 for m in present.values() if str(m.get("category", "")).upper() in ("FAST", "GOOD"))
    return good_count / len(present), {k: v.get("category") for k, v in present.items()}


def _score_core_web_vitals(data: dict) -> CheckResult:
    for source_key, source_label in (("loadingExperience", "page_field_data"), ("originLoadingExperience", "origin_field_data")):
        experience = data.get(source_key)
        if experience:
            result = _field_data_ratio(experience)
            if result:
                ratio, breakdown = result
                return CheckResult(
                    check_id="core_web_vitals",
                    raw_value=ratio,
                    evidence={"source": source_label, "metrics": breakdown},
                    confidence=0.9 if source_label == "page_field_data" else 0.75,
                )

    audits = data.get("lighthouseResult", {}).get("audits", {})
    lab_scores = [audits[a]["score"] for a in LAB_DATA_AUDITS if audits.get(a, {}).get("score") is not None]
    if not lab_scores:
        return CheckResult.skip("core_web_vitals", "no field or lab Core Web Vitals data returned")
    return CheckResult(
        check_id="core_web_vitals",
        raw_value=sum(lab_scores) / len(lab_scores),
        evidence={"source": "lab_data_fallback", "audits_used": LAB_DATA_AUDITS},
        confidence=0.6,  # lab data on a single synthetic run is a weaker signal than real-user field data
    )


def _score_render_blocking(data: dict) -> CheckResult:
    audits = data.get("lighthouseResult", {}).get("audits", {})
    # Lighthouse renamed this audit from "render-blocking-resources" to
    # "render-blocking-insight" as part of its "Insights" migration (confirmed live
    # against a current PSI response) — check both so this doesn't silently regress
    # to always-skipped if Google renames it again.
    audit = audits.get("render-blocking-insight") or audits.get("render-blocking-resources")
    if not audit or audit.get("score") is None:
        return CheckResult.skip("render_blocking_resources", "no render-blocking audit returned")
    items = audit.get("details", {}).get("items", [])
    return CheckResult(
        check_id="render_blocking_resources",
        raw_value=audit["score"],
        evidence={"blocking_resource_count": len(items), "lighthouse_score": audit["score"]},
        confidence=0.85,
    )


def run_checks(company_domain: str) -> dict[str, CheckResult]:
    if not GOOGLE_PAGESPEED_API_KEY:
        return {cid: CheckResult.skip(cid, "no GOOGLE_PAGESPEED_API_KEY configured") for cid in CHECK_IDS}

    data = _fetch(company_domain)
    if not data:
        return {cid: CheckResult.skip(cid, "PageSpeed Insights request failed") for cid in CHECK_IDS}

    return {
        "core_web_vitals": _score_core_web_vitals(data),
        "render_blocking_resources": _score_render_blocking(data),
    }
