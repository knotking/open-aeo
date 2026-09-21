from open_aeo import evidence_log


def test_record_is_a_noop_without_start():
    # A unit test calling an engine function directly (no run driver wrapping it in
    # start()/snapshot()) shouldn't crash just because nothing is capturing.
    evidence_log.record("https://example.com", "some purpose")
    assert evidence_log.snapshot() == []


def test_start_then_record_then_snapshot():
    evidence_log.start()
    evidence_log.record("https://example.com/robots.txt", "checked robots.txt", "HTTP 200")
    evidence_log.record("https://example.com/sitemap.xml", "checked sitemap.xml", "HTTP 404")

    snap = evidence_log.snapshot()
    assert len(snap) == 2
    assert snap[0]["url"] == "https://example.com/robots.txt"
    assert snap[0]["purpose"] == "checked robots.txt"
    assert snap[0]["outcome"] == "HTTP 200"
    assert "at" in snap[0]


def test_start_resets_the_log():
    evidence_log.start()
    evidence_log.record("https://a.com", "first run")
    assert len(evidence_log.snapshot()) == 1

    evidence_log.start()
    assert evidence_log.snapshot() == []


def test_snapshot_does_not_clear():
    evidence_log.start()
    evidence_log.record("https://a.com", "purpose")
    first = evidence_log.snapshot()
    second = evidence_log.snapshot()
    assert first == second == [{"url": "https://a.com", "purpose": "purpose", "outcome": "", "at": first[0]["at"]}]
