from open_aeo.audit.engines import dom_parser, stub
from open_aeo.audit.engines.crawler import FetchResult, SiteData


def _fetch_result(text=""):
    return FetchResult(url="https://acme.com", status_code=200, text=text, headers={}, elapsed_seconds=0.1)


def _empty_fetch():
    return FetchResult(url="https://acme.com/x", status_code=404, text=None, headers={}, elapsed_seconds=0.1)


def _site(html):
    return SiteData(
        domain="acme.com",
        homepage=_fetch_result(html),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )


def test_dom_parser_comparison_content_with_table_passes():
    html = "<html><body><h1>Pricing plans</h1><table><tr><td>Free</td></tr></table></body></html>"
    results = dom_parser.run_checks(_site(html))
    assert results["comparison_table_list_use"].raw_value is True


def test_dom_parser_comparison_content_without_table_or_list_fails():
    html = "<html><body><h1>Pricing plans and tiers</h1><p>We have several options described in prose.</p></body></html>"
    results = dom_parser.run_checks(_site(html))
    assert results["comparison_table_list_use"].raw_value is False


def test_dom_parser_non_comparative_content_passes_trivially():
    html = "<html><body><h1>Welcome</h1><p>Just a normal page.</p></body></html>"
    results = dom_parser.run_checks(_site(html))
    assert results["comparison_table_list_use"].raw_value is True


def test_dom_parser_skips_on_failed_fetch():
    site = _site("")
    site.homepage = _empty_fetch()
    results = dom_parser.run_checks(site)
    assert results["comparison_table_list_use"].skipped is True


# --- stub ----------------------------------------------------------------------


def test_stub_engines_registry_is_empty():
    # Every engine that used to be stubbed (including js_renderer, now backed by a
    # real Playwright integration) is real as of this pass.
    assert stub.STUBBED_ENGINES == {}


def test_stub_returns_skip_for_every_check_of_an_unknown_engine():
    results = stub.run_checks("some_future_stubbed_engine", ["made_up_check_a", "made_up_check_b"])
    assert len(results) == 2
    assert all(r.skipped for r in results.values())
    assert "not implemented" in results["made_up_check_a"].skip_reason


def test_stub_unknown_engine_still_produces_generic_reason():
    results = stub.run_checks("some_future_engine", ["made_up_check"])
    assert results["made_up_check"].skipped is True
    assert "not implemented" in results["made_up_check"].skip_reason
