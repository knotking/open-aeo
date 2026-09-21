import pytest

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service


def _make_run(company_domain="acme.com", company_name="Acme Inc"):
    prop = seed_default_property(company_domain, company_name)
    _, team = seed_default_team()
    return service.create_agent_run(
        trigger="cli",
        company_name=company_name,
        company_domain=company_domain,
        competitors=["CompetitorA"],
        question_count=5,
        team_id=team["id"],
        property_id=prop["id"],
    )


def _visible():
    """Property ids visible to the default seeded user — the filter every list_*/
    get_* read now requires."""
    user, _ = seed_default_team()
    return service.list_visible_property_ids(user["id"])


def test_create_recommendation_writes_created_event():
    run_id = _make_run()

    rec_id = service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="technical_seo",
        signal_type="discoverability",
        title="Add JSON-LD Organization schema",
        description="Homepage has no structured data.",
        rationale="0/5 questions returned a citation; no Organization schema found.",
        priority="high",
    )

    rec = service.get_recommendation(rec_id, _visible())
    assert rec["status"] == "pending"
    assert rec["surface"] == "technical_seo"
    assert rec["source_run_id"] == run_id

    events = service.list_recommendation_events(rec_id)
    assert len(events) == 1
    assert events[0]["event_type"] == "created"
    assert events[0]["actor"] == "agent"


def test_update_status_writes_before_after_event():
    run_id = _make_run()
    rec_id = service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="content",
        signal_type="citation_rate",
        title="Publish comparison page",
        description="No content answers 'Acme vs CompetitorA'.",
        rationale="Gap found across 3/5 questions.",
        priority="medium",
    )

    updated = service.update_recommendation_status(rec_id, "approved")
    assert updated["status"] == "approved"

    events = service.list_recommendation_events(rec_id)
    assert [e["event_type"] for e in events] == ["created", "status_changed"]
    status_event = events[1]
    assert status_event["actor"] == "human"
    assert status_event["previous_value"] == {"status": "pending"}
    assert status_event["new_value"] == {"status": "approved"}


def test_update_priority_writes_before_after_event():
    run_id = _make_run()
    rec_id = service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="entity_optimization",
        signal_type="authority",
        title="Claim Wikidata entity",
        description="No Wikidata entry found for Acme Inc.",
        rationale="Entity graph lookup returned no match.",
        priority="low",
    )

    updated = service.update_recommendation_priority(rec_id, "critical")
    assert updated["priority"] == "critical"

    events = service.list_recommendation_events(rec_id)
    assert events[-1]["event_type"] == "priority_changed"
    assert events[-1]["previous_value"] == {"priority": "low"}
    assert events[-1]["new_value"] == {"priority": "critical"}


def test_list_recommendations_filters():
    run_id = _make_run()
    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="content",
        signal_type="discoverability",
        title="A",
        description="d",
        rationale="r",
        priority="high",
    )
    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="technical_seo",
        signal_type="authority",
        title="B",
        description="d",
        rationale="r",
        priority="low",
    )

    ids = _visible()
    assert len(service.list_recommendations(ids)) == 2
    assert len(service.list_recommendations(ids, surface="content")) == 1
    assert len(service.list_recommendations(ids, signal_type="authority")) == 1
    assert len(service.list_recommendations(ids, status="pending")) == 2
    assert len(service.list_recommendations(ids, status="approved")) == 0
    assert len(service.list_recommendations(ids, domain="acme.com")) == 2
    assert len(service.list_recommendations(ids, domain="other.com")) == 0


def test_list_recommendation_domains_is_distinct():
    acme_run = _make_run()
    other_run = _make_run(company_domain="other.com", company_name="Other Inc")
    service.create_recommendation(
        run_id=acme_run,
        company_domain="acme.com",
        surface="content",
        signal_type="discoverability",
        title="A",
        description="d",
        rationale="r",
        priority="high",
    )
    service.create_recommendation(
        run_id=acme_run,
        company_domain="acme.com",
        surface="technical_seo",
        signal_type="authority",
        title="B",
        description="d",
        rationale="r",
        priority="low",
    )
    service.create_recommendation(
        run_id=other_run,
        company_domain="other.com",
        surface="content",
        signal_type="discoverability",
        title="C",
        description="d",
        rationale="r",
        priority="high",
    )

    assert service.list_recommendation_domains(_visible()) == ["acme.com", "other.com"]


def test_update_run_stage():
    run_id = _make_run()
    assert service.get_agent_run(run_id)["current_stage"] is None

    service.update_run_stage(run_id, "citation_check_agent")

    assert service.get_agent_run(run_id)["current_stage"] == "citation_check_agent"


def test_agent_run_lifecycle_and_findings():
    run_id = _make_run()
    service.record_audit_finding(
        run_id=run_id,
        question="What is the best tool for X?",
        engine="gemini",
        brand_mentioned=True,
        brand_cited=False,
        competitor_mentioned=["CompetitorA"],
        raw_excerpt="...",
        signal_type="discoverability",
    )
    service.complete_agent_run(
        run_id,
        status="completed",
        summary={"discoverability": 1.0},
        engines=["gemini"],
    )

    run = service.get_agent_run(run_id)
    assert run["status"] == "completed"
    assert run["summary"] == {"discoverability": 1.0}
    assert len(run["findings"]) == 1
    assert run["findings"][0]["engine"] == "gemini"

    runs = service.list_agent_runs(_visible())
    assert len(runs) == 1


def test_record_and_list_audit_runs():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.record_audit_run(
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=["CompetitorA"],
        mode="quick",
        overall_score=55.5,
        overall_verdict="warning",
        category_scores=[{"id": "answerability", "name": "Answerability", "score": 12.0, "verdict": "critical", "weight": 16}],
        team_id=team["id"],
        property_id=prop["id"],
    )

    runs = service.list_audit_runs(_visible())
    assert len(runs) == 1
    assert runs[0]["id"] == run_id
    assert runs[0]["company_domain"] == "acme.com"
    assert runs[0]["mode"] == "quick"
    assert runs[0]["overall_score"] == 55.5
    assert runs[0]["overall_verdict"] == "warning"
    assert runs[0]["category_scores"][0]["id"] == "answerability"


def test_list_audit_runs_orders_newest_first_and_respects_limit():
    _, team = seed_default_team()
    for i in range(3):
        prop = seed_default_property(f"company{i}.com", f"Company{i}")
        service.record_audit_run(
            company_name=f"Company{i}",
            company_domain=f"company{i}.com",
            competitors=[],
            mode="quick",
            overall_score=float(i),
            overall_verdict="warning",
            category_scores=[],
            team_id=team["id"],
            property_id=prop["id"],
        )

    runs = service.list_audit_runs(_visible(), limit=2)
    assert len(runs) == 2
    assert runs[0]["company_domain"] == "company2.com"
    assert runs[1]["company_domain"] == "company1.com"


# --- Teams, users, properties, sharing ------------------------------------------


def test_create_team_makes_creator_owner_and_dedupes_slug():
    user = service.create_user_if_missing("carol@example.com", "Carol")
    team_a = service.create_team("Widgets Inc", owner_user_id=user["id"])
    team_b = service.create_team("Widgets Inc", owner_user_id=user["id"])  # same name -> slug collision

    assert team_a["slug"] == "widgets-inc"
    assert team_b["slug"] == "widgets-inc-2"

    members = service.list_team_members(team_a["id"])
    assert len(members) == 1
    assert members[0]["role"] == "owner"
    assert members[0]["email"] == "carol@example.com"


def test_add_team_member_requires_owner_or_admin_role():
    owner = service.create_user_if_missing("owner@example.com", "Owner")
    member = service.create_user_if_missing("member@example.com", "Member")
    team = service.create_team("Acme", owner_user_id=owner["id"])
    service.add_team_member(team["id"], email=member["email"], role="member", actor_user_id=owner["id"])

    import pytest

    with pytest.raises(ValueError):
        service.add_team_member(team["id"], email="new@example.com", role="member", actor_user_id=member["id"])

    members = service.list_team_members(team["id"])
    assert {m["email"] for m in members} == {"owner@example.com", "member@example.com"}


def test_remove_team_member():
    owner = service.create_user_if_missing("owner2@example.com", "Owner")
    member = service.create_user_if_missing("member2@example.com", "Member")
    team = service.create_team("Acme2", owner_user_id=owner["id"])
    service.add_team_member(team["id"], email=member["email"], role="member", actor_user_id=owner["id"])
    assert len(service.list_team_members(team["id"])) == 2

    service.remove_team_member(team["id"], member["id"], actor_user_id=owner["id"])
    assert len(service.list_team_members(team["id"])) == 1


def test_get_or_create_property_is_idempotent_and_lowercases_domain():
    owner = service.create_user_if_missing("prop-owner@example.com", "Owner")
    team = service.create_team("Prop Team", owner_user_id=owner["id"])

    first = service.get_or_create_property(team["id"], "Acme Inc", "Acme.COM", actor_user_id=owner["id"])
    second = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    assert first["id"] == second["id"]
    assert first["company_domain"] == "acme.com"


def test_property_defaults_to_manual_schedule_and_no_weight_overrides():
    owner = service.create_user_if_missing("prop-defaults@example.com", "Owner")
    team = service.create_team("Defaults Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    assert prop["schedule_frequency"] == "manual"
    assert prop["category_weight_overrides"] is None


def test_update_property_settings_updates_fields():
    owner = service.create_user_if_missing("settings-owner@example.com", "Owner")
    team = service.create_team("Settings Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    updated = service.update_property_settings(
        prop["public_id"],
        owner["id"],
        schedule_frequency="weekly",
        category_weight_overrides={"crawlability": 25.0},
    )

    assert updated["schedule_frequency"] == "weekly"
    assert updated["category_weight_overrides"] == {"crawlability": 25.0}

    # Persisted, not just returned — a fresh read reflects it too.
    reread = service.get_property(prop["public_id"], owner["id"])
    assert reread["schedule_frequency"] == "weekly"
    assert reread["category_weight_overrides"] == {"crawlability": 25.0}


def test_update_property_settings_partial_update_leaves_other_field_untouched():
    owner = service.create_user_if_missing("settings-partial@example.com", "Owner")
    team = service.create_team("Settings Partial Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])
    service.update_property_settings(prop["public_id"], owner["id"], schedule_frequency="daily")

    updated = service.update_property_settings(
        prop["public_id"], owner["id"], category_weight_overrides={"crawlability": 40.0}
    )

    assert updated["schedule_frequency"] == "daily"  # untouched by the second call
    assert updated["category_weight_overrides"] == {"crawlability": 40.0}


def test_update_property_settings_404_when_not_visible():
    alice = service.create_user_if_missing("settings-alice@example.com", "Alice")
    bob = service.create_user_if_missing("settings-bob@example.com", "Bob")
    team_a = service.create_team("Settings Team A", owner_user_id=alice["id"])
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    assert service.update_property_settings(prop["public_id"], bob["id"], schedule_frequency="daily") is None


def test_get_property_by_id_skips_visibility_check():
    owner = service.create_user_if_missing("by-id-owner@example.com", "Owner")
    team = service.create_team("By Id Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    found = service.get_property_by_id(prop["id"])
    assert found["public_id"] == prop["public_id"]
    assert service.get_property_by_id(999999) is None


def test_property_sharing_grants_visibility_without_ownership():
    alice = service.create_user_if_missing("alice3@example.com", "Alice")
    bob = service.create_user_if_missing("bob3@example.com", "Bob")
    team_a = service.create_team("Team A", owner_user_id=alice["id"])
    team_b = service.create_team("Team B", owner_user_id=bob["id"])

    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    # Not shared yet: Bob's team can't see it.
    assert prop["id"] not in service.list_visible_property_ids(bob["id"])
    assert service.get_property(prop["public_id"], bob["id"]) is None

    service.share_property(prop["public_id"], target_team_id=team_b["id"], actor_user_id=alice["id"])

    assert prop["id"] in service.list_visible_property_ids(bob["id"])
    shared_view = service.get_property(prop["public_id"], bob["id"])
    assert shared_view["access"] == "shared"

    owned_list = service.list_properties_for_user(alice["id"])
    shared_list = service.list_properties_for_user(bob["id"])
    assert owned_list[0]["access"] == "owned"
    assert shared_list[0]["access"] == "shared"

    service.unshare_property(prop["public_id"], target_team_id=team_b["id"], actor_user_id=alice["id"])
    assert prop["id"] not in service.list_visible_property_ids(bob["id"])


def test_agent_runs_and_recommendations_are_team_isolated():
    alice = service.create_user_if_missing("alice4@example.com", "Alice")
    bob = service.create_user_if_missing("bob4@example.com", "Bob")
    team_a = service.create_team("Team A4", owner_user_id=alice["id"])
    team_b = service.create_team("Team B4", owner_user_id=bob["id"])

    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])
    run_id = service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team_a["id"],
        property_id=prop["id"],
    )
    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="content",
        signal_type="discoverability",
        title="A",
        description="d",
        rationale="r",
        priority="high",
    )

    alice_ids = service.list_visible_property_ids(alice["id"])
    bob_ids = service.list_visible_property_ids(bob["id"])

    assert len(service.list_agent_runs(alice_ids)) == 1
    assert len(service.list_agent_runs(bob_ids)) == 0
    assert len(service.list_recommendations(alice_ids)) == 1
    assert len(service.list_recommendations(bob_ids)) == 0

    service.share_property(prop["public_id"], target_team_id=team_b["id"], actor_user_id=alice["id"])
    bob_ids_after_share = service.list_visible_property_ids(bob["id"])
    assert len(service.list_agent_runs(bob_ids_after_share)) == 1
    assert len(service.list_recommendations(bob_ids_after_share)) == 1


def test_get_property_timeline_merges_aeo_and_audit_runs():
    owner = service.create_user_if_missing("timeline@example.com", "Owner")
    team = service.create_team("Timeline Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team["id"],
        property_id=prop["id"],
    )
    service.record_audit_run(
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        mode="quick",
        overall_score=42.0,
        overall_verdict="fail",
        category_scores=[],
        team_id=team["id"],
        property_id=prop["id"],
    )

    timeline = service.get_property_timeline(prop["public_id"])
    assert {e["kind"] for e in timeline} == {"aeo_run", "audit_run"}
    assert len(timeline) == 2


def test_link_audit_run_to_agent_run():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    audit_run_id = service.record_audit_run(
        company_name="Acme Inc", company_domain="acme.com", competitors=[], mode="quick",
        overall_score=42.0, overall_verdict="fail", category_scores=[],
        team_id=team["id"], property_id=prop["id"],
    )

    service.link_audit_run_to_agent_run(run_id, audit_run_id)

    run = service.get_agent_run(run_id)
    assert run["audit_run_id"] == audit_run_id
    assert run["audit_run"]["id"] == audit_run_id
    assert run["audit_run"]["overall_score"] == 42.0


def test_summarize_signal_findings_counts_gaps_and_examples():
    run_id = _make_run()
    service.record_audit_finding(
        run_id=run_id, question="best tool for X?", engine="gemini",
        brand_mentioned=True, brand_cited=False, competitor_mentioned=["CompetitorA"],
        raw_excerpt="...", signal_type="citation_rate",
    )
    service.record_audit_finding(
        run_id=run_id, question="alternatives to CompetitorA?", engine="perplexity",
        brand_mentioned=True, brand_cited=True, competitor_mentioned=[],
        raw_excerpt="...", signal_type="citation_rate",
    )
    service.record_audit_finding(
        run_id=run_id, question="what is X used for?", engine="gemini",
        brand_mentioned=False, brand_cited=False, competitor_mentioned=[],
        raw_excerpt="...", signal_type="discoverability",
    )

    citation_summary = service.summarize_signal_findings(run_id, "citation_rate")
    assert citation_summary["total_count"] == 2
    assert citation_summary["gap_count"] == 1  # only the not-cited finding
    assert citation_summary["example_questions"] == ["best tool for X?"]

    discoverability_summary = service.summarize_signal_findings(run_id, "discoverability")
    assert discoverability_summary["total_count"] == 1
    assert discoverability_summary["gap_count"] == 1  # not mentioned
    assert discoverability_summary["example_questions"] == ["what is X used for?"]


def test_summarize_signal_findings_caps_example_questions_at_three():
    run_id = _make_run()
    for i in range(5):
        service.record_audit_finding(
            run_id=run_id, question=f"question {i}", engine="gemini",
            brand_mentioned=False, brand_cited=False, competitor_mentioned=[],
            raw_excerpt="...", signal_type="authority",
        )

    summary = service.summarize_signal_findings(run_id, "authority")

    assert summary["gap_count"] == 5
    assert summary["total_count"] == 5
    assert len(summary["example_questions"]) == 3


def test_summarize_signal_findings_no_gaps_returns_zero_count_and_no_examples():
    run_id = _make_run()
    service.record_audit_finding(
        run_id=run_id, question="best tool for X?", engine="gemini",
        brand_mentioned=True, brand_cited=True, competitor_mentioned=[],
        raw_excerpt="...", signal_type="citation_rate",
    )

    summary = service.summarize_signal_findings(run_id, "citation_rate")

    assert summary == {"gap_count": 0, "total_count": 1, "example_questions": []}


def test_summarize_signal_findings_no_findings_at_all():
    run_id = _make_run()

    summary = service.summarize_signal_findings(run_id, "authority")

    assert summary == {"gap_count": 0, "total_count": 0, "example_questions": []}


def test_get_property_timeline_dedupes_a_linked_pair_into_one_entry():
    owner = service.create_user_if_missing("timeline-linked@example.com", "Owner")
    team = service.create_team("Timeline Linked Team", owner_user_id=owner["id"])
    prop = service.get_or_create_property(team["id"], "Acme Inc", "acme.com", actor_user_id=owner["id"])

    run_id = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    audit_run_id = service.record_audit_run(
        company_name="Acme Inc", company_domain="acme.com", competitors=[], mode="quick",
        overall_score=77.0, overall_verdict="pass_good", category_scores=[],
        team_id=team["id"], property_id=prop["id"],
    )
    service.link_audit_run_to_agent_run(run_id, audit_run_id)

    timeline = service.get_property_timeline(prop["public_id"])

    assert len(timeline) == 1
    assert timeline[0]["kind"] == "aeo_run"
    assert timeline[0]["audit_run_id"] == audit_run_id
    assert timeline[0]["audit_overall_score"] == 77.0
    assert timeline[0]["audit_overall_verdict"] == "pass_good"


# --- Grounding Loop (Research & Intelligence / Target Audience) ----------------


def _make_research_run(company_domain="acme.com", company_name="Acme Inc", competitors=None):
    prop = seed_default_property(company_domain, company_name)
    _, team = seed_default_team()
    return service.create_research_run(
        trigger="cli",
        competitors=competitors or ["CompetitorA"],
        team_id=team["id"],
        property_id=prop["id"],
    )


def test_summarize_competitor_mentions_counts_across_runs():
    prop = seed_default_property()
    run_a = _make_run()
    run_b = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=["CompetitorA"],
        question_count=5, team_id=seed_default_team()[1]["id"], property_id=prop["id"],
    )
    service.record_audit_finding(
        run_id=run_a, question="q1", engine="gemini", brand_mentioned=False, brand_cited=False,
        competitor_mentioned=["CompetitorA", "CompetitorB"], raw_excerpt="...", signal_type="citation_rate",
    )
    service.record_audit_finding(
        run_id=run_b, question="q2", engine="gemini", brand_mentioned=False, brand_cited=False,
        competitor_mentioned=["CompetitorA"], raw_excerpt="...", signal_type="discoverability",
    )

    counts = service.summarize_competitor_mentions(prop["id"])

    assert counts == {"CompetitorA": 2, "CompetitorB": 1}


def test_summarize_competitor_mentions_empty_when_no_runs():
    prop = seed_default_property("empty.com", "Empty Co")

    assert service.summarize_competitor_mentions(prop["id"]) == {}


def test_list_reddit_mentions_for_property_spans_runs_and_orders_newest_first():
    prop = seed_default_property()
    run_id = _make_run()
    service.record_reddit_mention(
        run_id=run_id, subreddit="r/saas", permalink="https://reddit.com/1", post_title="older",
        context_quote="q", sentiment="neutral", mention_trigger="t", competing_alternatives=["Alt1"],
    )
    service.record_reddit_mention(
        run_id=run_id, subreddit="r/saas", permalink="https://reddit.com/2", post_title="newer",
        context_quote="q", sentiment="positive", mention_trigger="t", competing_alternatives=["Alt1", "Alt2"],
    )

    mentions = service.list_reddit_mentions_for_property(prop["id"])

    assert [m["post_title"] for m in mentions] == ["newer", "older"]


def test_list_reddit_mentions_for_property_empty_when_no_mentions():
    prop = seed_default_property("noreddit.com", "No Reddit Co")

    assert service.list_reddit_mentions_for_property(prop["id"]) == []


def test_create_icp_and_persona_round_trip_via_list_icps_for_property():
    research_run_id = _make_research_run()
    prop = seed_default_property()

    icp_id = service.create_icp(
        source_run_id=research_run_id,
        segment_name="Growth-stage B2B SaaS",
        description="Series A-B companies scaling GTM.",
        pain_points=["fragmented tooling", "no shared source of truth"],
        evidence={"grounded_in": "technical_findings"},
    )
    persona_id = service.create_persona(
        icp_id=icp_id,
        name="Growth-stage VP of Marketing",
        role_title="VP Marketing",
        goals=["prove pipeline impact"],
        pain_points=["can't tell if content is working"],
        source_run_id=research_run_id,
    )

    icps = service.list_icps_for_property(prop["id"])

    assert len(icps) == 1
    assert icps[0]["id"] == icp_id
    assert icps[0]["segment_name"] == "Growth-stage B2B SaaS"
    assert icps[0]["source_run_id"] == research_run_id
    assert len(icps[0]["personas"]) == 1
    assert icps[0]["personas"][0]["id"] == persona_id
    assert icps[0]["personas"][0]["icp_id"] == icp_id
    assert icps[0]["personas"][0]["property_id"] == prop["id"]


def test_create_icp_unknown_research_run_raises():
    with pytest.raises(ValueError, match="research_run"):
        service.create_icp(
            source_run_id=999999, segment_name="x", description="x", pain_points=[],
        )


def test_create_persona_unknown_icp_raises():
    research_run_id = _make_research_run()
    with pytest.raises(ValueError, match="icp"):
        service.create_persona(
            icp_id=999999, name="x", role_title="x", goals=[], pain_points=[], source_run_id=research_run_id,
        )


def test_create_competitive_signal_round_trip():
    research_run_id = _make_research_run()
    prop = seed_default_property()

    signal_id = service.create_competitive_signal(
        source_run_id=research_run_id,
        competitor_name="CompetitorA",
        signal_type="self_positioning",
        summary="Positions itself as the all-in-one alternative.",
        source_url="https://competitora.com",
        evidence={"page_title": "CompetitorA — All in one"},
    )

    signals = service.list_competitive_signals_for_property(prop["id"])

    assert len(signals) == 1
    assert signals[0]["id"] == signal_id
    assert signals[0]["competitor_name"] == "CompetitorA"
    assert signals[0]["signal_type"] == "self_positioning"
    assert signals[0]["source_url"] == "https://competitora.com"


def test_create_competitive_signal_rejects_invalid_signal_type():
    research_run_id = _make_research_run()
    with pytest.raises(ValueError, match="invalid signal_type"):
        service.create_competitive_signal(
            source_run_id=research_run_id, competitor_name="CompetitorA", signal_type="made_up", summary="x",
        )


def test_create_voc_summary_round_trip_and_get_latest_returns_most_recent():
    research_run_id = _make_research_run()
    prop = seed_default_property()

    first_id = service.create_voc_summary(
        source_run_id=research_run_id, mention_count=1,
        sentiment_breakdown={"positive": 1, "neutral": 0, "negative": 0},
        top_alternatives=[{"name": "Alt1", "count": 1}], recurring_themes=["early theme"],
    )
    second_research_run_id = _make_research_run()
    second_id = service.create_voc_summary(
        source_run_id=second_research_run_id, mention_count=3,
        sentiment_breakdown={"positive": 2, "neutral": 1, "negative": 0},
        top_alternatives=[{"name": "Alt1", "count": 2}], recurring_themes=["newer theme"],
    )

    latest = service.get_latest_voc_summary(prop["id"])

    assert latest["id"] == second_id
    assert latest["id"] != first_id
    assert latest["mention_count"] == 3
    assert latest["recurring_themes"] == ["newer theme"]


def test_get_latest_voc_summary_returns_none_when_no_summaries_exist():
    prop = seed_default_property("novoc.com", "No VoC Co")

    assert service.get_latest_voc_summary(prop["id"]) is None


def test_research_run_lifecycle_stage_and_completion():
    research_run_id = _make_research_run(competitors=["CompetitorA", "CompetitorB"])

    service.update_research_run_stage(research_run_id, "competitive_signal_agent")
    mid = service.get_research_run(research_run_id)
    assert mid["status"] == "running"
    assert mid["current_stage"] == "competitive_signal_agent"
    assert mid["competitors"] == ["CompetitorA", "CompetitorB"]

    service.complete_research_run(research_run_id, status="completed", summary={"icps_written": 1})
    done = service.get_research_run(research_run_id)
    assert done["status"] == "completed"
    assert done["summary"] == {"icps_written": 1}
    assert done["completed_at"] is not None


def test_research_run_visibility_filtering():
    owner = service.create_user_if_missing("research-owner@example.com", "Owner")
    owner_team = service.create_team("Research Owner Team", owner_user_id=owner["id"])
    owner_prop = service.get_or_create_property(
        owner_team["id"], "Acme Inc", "acme-research.com", actor_user_id=owner["id"]
    )
    run_id = service.create_research_run(
        trigger="cli", competitors=[], team_id=owner_team["id"], property_id=owner_prop["id"]
    )

    outsider = service.create_user_if_missing("research-outsider@example.com", "Outsider")
    outsider_team = service.create_team("Research Outsider Team", owner_user_id=outsider["id"])

    assert service.get_research_run(run_id, [owner_prop["id"]]) is not None
    assert service.get_research_run(run_id, service.list_visible_property_ids(outsider["id"])) is None
    assert run_id in [r["id"] for r in service.list_research_runs([owner_prop["id"]])]
    assert run_id not in [r["id"] for r in service.list_research_runs(service.list_visible_property_ids(outsider["id"]))]


# --- Positioning & Messaging (staleness) ---------------------------------------


def _make_positioning_run():
    prop = seed_default_property()
    _, team = seed_default_team()
    return service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])


def test_get_latest_change_log_id_zero_when_no_grounding_data():
    prop = seed_default_property()
    assert service.get_latest_change_log_id(prop["id"]) == 0


def test_get_latest_change_log_id_increments_across_writer_types():
    research_run_id = _make_research_run()
    prop = seed_default_property()

    icp_id = service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    mark_after_icp = service.get_latest_change_log_id(prop["id"])
    assert mark_after_icp > 0

    service.create_persona(
        icp_id=icp_id, name="P1", role_title="R", goals=[], pain_points=[], source_run_id=research_run_id
    )
    mark_after_persona = service.get_latest_change_log_id(prop["id"])
    assert mark_after_persona > mark_after_icp

    service.create_competitive_signal(
        source_run_id=research_run_id, competitor_name="CompetitorA", signal_type="self_positioning", summary="s"
    )
    mark_after_signal = service.get_latest_change_log_id(prop["id"])
    assert mark_after_signal > mark_after_persona

    service.create_voc_summary(
        source_run_id=research_run_id, mention_count=1,
        sentiment_breakdown={"positive": 1, "neutral": 0, "negative": 0},
        top_alternatives=[], recurring_themes=["theme"],
    )
    mark_after_voc = service.get_latest_change_log_id(prop["id"])
    assert mark_after_voc > mark_after_signal


def test_get_latest_change_log_id_is_scoped_per_property():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])

    other_prop = seed_default_property("other.com", "Other Co")
    assert service.get_latest_change_log_id(other_prop["id"]) == 0
    assert service.get_latest_change_log_id(prop["id"]) > 0


def test_create_positioning_round_trip_and_not_stale_immediately():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    mark = service.get_latest_change_log_id(prop["id"])

    positioning_run_id = _make_positioning_run()
    positioning_id = service.create_positioning(
        source_run_id=positioning_run_id,
        value_proposition="We help teams do X.",
        differentiation_points=[{"point": "Only we do Y", "evidence": "CompetitorA has no Y"}],
        messaging_pillars=[{"pillar": "Speed", "description": "Fast", "evidence": "ICP pain point: slow tools"}],
        generated_at_change_log_id=mark,
    )

    current = service.get_current_positioning(prop["id"])
    assert current["id"] == positioning_id
    assert current["value_proposition"] == "We help teams do X."
    assert current["is_stale"] is False
    assert current["generated_at_change_log_id"] == mark


def test_create_positioning_unknown_run_raises():
    with pytest.raises(ValueError, match="positioning_run"):
        service.create_positioning(
            source_run_id=999999, value_proposition="x", differentiation_points=[], messaging_pillars=[],
            generated_at_change_log_id=0,
        )


def test_positioning_flips_stale_after_new_grounding_data_and_history_tracks_both():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    mark1 = service.get_latest_change_log_id(prop["id"])

    positioning_run_id = _make_positioning_run()
    first_id = service.create_positioning(
        source_run_id=positioning_run_id, value_proposition="v1", differentiation_points=[], messaging_pillars=[],
        generated_at_change_log_id=mark1,
    )
    assert service.get_current_positioning(prop["id"])["is_stale"] is False

    # New Grounding Loop data written -> existing positioning should now be stale.
    service.create_icp(source_run_id=research_run_id, segment_name="Seg2", description="d2", pain_points=[])
    assert service.get_current_positioning(prop["id"])["is_stale"] is True

    # Regenerating at the new mark produces a fresh row; the old one stays stale.
    mark2 = service.get_latest_change_log_id(prop["id"])
    second_id = service.create_positioning(
        source_run_id=positioning_run_id, value_proposition="v2", differentiation_points=[], messaging_pillars=[],
        generated_at_change_log_id=mark2,
    )
    current = service.get_current_positioning(prop["id"])
    assert current["id"] == second_id
    assert current["is_stale"] is False

    history = {p["id"]: p for p in service.list_positioning_history(prop["id"])}
    assert history[first_id]["is_stale"] is True
    assert history[second_id]["is_stale"] is False
    # Newest first.
    assert [p["id"] for p in service.list_positioning_history(prop["id"])] == [second_id, first_id]


def test_get_current_positioning_none_when_never_generated():
    prop = seed_default_property()
    assert service.get_current_positioning(prop["id"]) is None
    assert service.list_positioning_history(prop["id"]) == []


def test_positioning_run_lifecycle_stage_and_completion():
    positioning_run_id = _make_positioning_run()

    service.update_positioning_run_stage(positioning_run_id, "positioning_writer_agent")
    mid = service.get_positioning_run(positioning_run_id)
    assert mid["status"] == "running"
    assert mid["current_stage"] == "positioning_writer_agent"

    service.complete_positioning_run(positioning_run_id, status="completed", summary={"positioning_written": True})
    done = service.get_positioning_run(positioning_run_id)
    assert done["status"] == "completed"
    assert done["summary"] == {"positioning_written": True}
    assert done["completed_at"] is not None


def test_positioning_run_visibility_filtering():
    owner = service.create_user_if_missing("positioning-owner@example.com", "Owner")
    owner_team = service.create_team("Positioning Owner Team", owner_user_id=owner["id"])
    owner_prop = service.get_or_create_property(
        owner_team["id"], "Acme Inc", "acme-positioning.com", actor_user_id=owner["id"]
    )
    run_id = service.create_positioning_run(trigger="cli", team_id=owner_team["id"], property_id=owner_prop["id"])

    outsider = service.create_user_if_missing("positioning-outsider@example.com", "Outsider")
    outsider_team = service.create_team("Positioning Outsider Team", owner_user_id=outsider["id"])

    assert service.get_positioning_run(run_id, [owner_prop["id"]]) is not None
    assert service.get_positioning_run(run_id, service.list_visible_property_ids(outsider["id"])) is None
    assert run_id in [r["id"] for r in service.list_positioning_runs([owner_prop["id"]])]
    assert run_id not in [
        r["id"] for r in service.list_positioning_runs(service.list_visible_property_ids(outsider["id"]))
    ]


# --- LLM usage tracking ----------------------------------------------------


def test_create_agent_run_records_triggered_by_user_id():
    prop = seed_default_property()
    owner, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"], triggered_by_user_id=owner["id"],
    )

    run = service.get_agent_run(run_id)
    assert run["triggered_by_user_id"] == owner["id"]


def test_create_agent_run_triggered_by_user_id_defaults_to_none():
    run_id = _make_run()
    assert service.get_agent_run(run_id)["triggered_by_user_id"] is None


def test_record_llm_usage_denormalizes_team_and_user_from_the_run():
    prop = seed_default_property()
    owner, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"], triggered_by_user_id=owner["id"],
    )

    service.record_llm_usage(
        run_id=run_id, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=1000, output_tokens=500,
    )

    rows = service.list_llm_usage_for_run(run_id)
    assert len(rows) == 1
    assert rows[0]["team_id"] == team["id"]
    assert rows[0]["user_id"] == owner["id"]
    assert rows[0]["input_tokens"] == 1000
    assert rows[0]["output_tokens"] == 500
    assert rows[0]["estimated_cost_usd"] > 0


def test_record_llm_usage_unknown_run_raises():
    with pytest.raises(ValueError):
        service.record_llm_usage(
            run_id=999999, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
            input_tokens=1, output_tokens=1,
        )


def test_summarize_llm_usage_totals_and_groups_by_purpose_and_provider():
    run_id = _make_run()
    team_id = service.get_agent_run(run_id)["team_id"]

    service.record_llm_usage(
        run_id=run_id, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=1000, output_tokens=500,
    )
    service.record_llm_usage(
        run_id=run_id, provider="anthropic", model="claude-haiku-4-5-20251001", purpose="citation_check",
        input_tokens=2000, output_tokens=1000,
    )
    service.record_llm_usage(
        run_id=run_id, provider="gemini", model="gemini-flash-latest", purpose="aeo_analyst",
        input_tokens=5000, output_tokens=2000,
    )

    summary = service.summarize_llm_usage([team_id])

    assert summary["total_calls"] == 3
    assert summary["total_input_tokens"] == 8000
    assert summary["total_output_tokens"] == 3500
    assert summary["total_estimated_cost_usd"] > 0
    assert summary["by_purpose"]["citation_check"]["calls"] == 2
    assert summary["by_purpose"]["citation_check"]["input_tokens"] == 3000
    assert summary["by_purpose"]["aeo_analyst"]["calls"] == 1
    # Provider grouping cuts across purposes — gemini appears in both
    # citation_check and aeo_analyst above, so its bucket sums both calls.
    assert summary["by_provider"]["gemini"]["calls"] == 2
    assert summary["by_provider"]["gemini"]["input_tokens"] == 6000
    assert summary["by_provider"]["anthropic"]["calls"] == 1
    assert summary["by_provider"]["anthropic"]["input_tokens"] == 2000


def test_summarize_llm_usage_filters_by_user_id():
    prop = seed_default_property()
    owner, team = seed_default_team()
    other_user = service.create_user_if_missing("other@example.com", "Other")

    owner_run = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"], triggered_by_user_id=owner["id"],
    )
    other_run = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"], triggered_by_user_id=other_user["id"],
    )
    service.record_llm_usage(
        run_id=owner_run, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=100, output_tokens=100,
    )
    service.record_llm_usage(
        run_id=other_run, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=999, output_tokens=999,
    )

    owner_summary = service.summarize_llm_usage([team["id"]], user_id=owner["id"])
    assert owner_summary["total_calls"] == 1
    assert owner_summary["total_input_tokens"] == 100

    everyone_summary = service.summarize_llm_usage([team["id"]])
    assert everyone_summary["total_calls"] == 2


# --- Invite / API key / password auth --------------------------------------


def test_create_user_if_missing_respects_role_only_on_actual_creation():
    first = service.create_user_if_missing("role-test@example.com", "Role Test", role="admin")
    assert first["role"] == "admin"

    # Same email, different role requested — the existing row's role is not
    # overwritten (see the function's own docstring).
    second = service.create_user_if_missing("role-test@example.com", "Role Test", role="member")
    assert second["role"] == "admin"


def test_create_and_lookup_api_key():
    user = service.create_user_if_missing("keyholder@example.com", "Key Holder")
    raw_key = service.create_api_key_for_user(user["id"])

    from open_aeo.core.identity import resolve_user_from_api_key

    resolved = resolve_user_from_api_key(raw_key)
    assert resolved is not None
    assert resolved.id == user["id"]


def test_revoke_api_keys_for_user_invalidates_lookup():
    user = service.create_user_if_missing("revoke-me@example.com", "Revoke Me")
    raw_key = service.create_api_key_for_user(user["id"])
    service.revoke_api_keys_for_user(user["id"])

    from open_aeo.core.identity import resolve_user_from_api_key

    assert resolve_user_from_api_key(raw_key) is None


def test_create_invite_and_get_by_token():
    owner = service.create_user_if_missing("inviter@example.com", "Inviter")
    team = service.create_team("Invite Team", owner_user_id=owner["id"])

    invite, raw_token = service.create_invite(team["id"], "invitee@example.com", role="member")

    assert invite["team_id"] == team["id"]
    assert invite["email"] == "invitee@example.com"
    assert invite["accepted_at"] is None

    looked_up = service.get_invite_by_token(raw_token)
    assert looked_up["id"] == invite["id"]


def test_get_invite_by_token_returns_none_for_bad_token():
    assert service.get_invite_by_token("not-a-real-token") is None


def test_accept_invite_creates_user_membership_and_api_key():
    owner = service.create_user_if_missing("inviter2@example.com", "Inviter")
    team = service.create_team("Invite Team 2", owner_user_id=owner["id"])
    _invite, raw_token = service.create_invite(team["id"], "newmember@example.com", role="member")

    result = service.accept_invite(raw_token, "New Member", "a-real-password")

    assert result is not None
    assert result["user"]["email"] == "newmember@example.com"
    assert result["user"]["role"] == "member"
    assert result["api_key"].startswith("tk_")

    # The invite is now accepted and can't be accepted again.
    assert service.accept_invite(raw_token, "New Member", "a-real-password") is None

    # Login works with the password just set.
    login_key = service.authenticate_user("newmember@example.com", "a-real-password")
    assert login_key is not None
    assert login_key != result["api_key"]  # login issues a fresh key, see its own docstring


def test_accept_invite_returns_none_for_unknown_token():
    assert service.accept_invite("bogus-token", "Someone", "password") is None


def test_authenticate_user_returns_none_for_wrong_password():
    owner = service.create_user_if_missing("pwtest@example.com", "PW Test")
    team = service.create_team("PW Team", owner_user_id=owner["id"])
    _invite, raw_token = service.create_invite(team["id"], "pwuser@example.com")
    service.accept_invite(raw_token, "PW User", "correct-password")

    assert service.authenticate_user("pwuser@example.com", "wrong-password") is None
    assert service.authenticate_user("nonexistent@example.com", "anything") is None


def test_authenticate_user_login_revokes_previous_key():
    owner = service.create_user_if_missing("relogin@example.com", "Relogin")
    team = service.create_team("Relogin Team", owner_user_id=owner["id"])
    _invite, raw_token = service.create_invite(team["id"], "relogin-user@example.com")
    accept_result = service.accept_invite(raw_token, "Relogin User", "pw123456")
    first_key = accept_result["api_key"]

    from open_aeo.core.identity import resolve_user_from_api_key

    assert resolve_user_from_api_key(first_key) is not None

    second_key = service.authenticate_user("relogin-user@example.com", "pw123456")

    assert resolve_user_from_api_key(first_key) is None  # revoked by the login above
    assert resolve_user_from_api_key(second_key) is not None
