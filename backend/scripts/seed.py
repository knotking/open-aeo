"""Optional example content — not required for the app to work. Seeds two users, two
teams, one Property (acme.com, owned by Acme Team, shared read-only with Beta Team),
an AEO agent run, and a few recommendations: enough for the frontend to render
something real on first look, and enough to demonstrate tenancy isolation and sharing
(Beta Team sees acme.com via the share; a third team would see nothing).

Skipping this script is fine — open_aeo.core.identity bootstraps its own default local
identity ("Local User" / "My Team") the first time anything needs one, so
`docker compose up --build` alone already produces a working app with an empty
backlog. Run this only if you want example data to look at.

Run with: python scripts/seed.py
"""

from open_aeo.core import service
from open_aeo.core.db import init_db


def main():
    init_db()

    alice = service.create_user_if_missing("alice@acme.dev", "Alice (Acme)")
    bob = service.create_user_if_missing("bob@beta.dev", "Bob (Beta)")

    acme_team = service.create_team("Acme Team", owner_user_id=alice["id"])
    beta_team = service.create_team("Beta Team", owner_user_id=bob["id"])

    prop = service.get_or_create_property(
        team_id=acme_team["id"],
        company_name="Acme Inc",
        company_domain="acme.com",
        actor_user_id=alice["id"],
    )
    service.share_property(prop["public_id"], target_team_id=beta_team["id"], actor_user_id=alice["id"])

    run_id = service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=["CompetitorA", "CompetitorB"],
        question_count=5,
        team_id=acme_team["id"],
        property_id=prop["id"],
    )
    service.record_audit_finding(
        run_id=run_id,
        question="What's the best tool for X?",
        engine="gemini",
        brand_mentioned=False,
        brand_cited=False,
        competitor_mentioned=["CompetitorA"],
        raw_excerpt="CompetitorA is a popular choice for X...",
        signal_type="discoverability",
    )
    service.complete_agent_run(
        run_id,
        status="completed",
        summary={"discoverability": 0.2, "citation_rate": 0.0, "authority": 0.3},
        engines=["gemini"],
    )

    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="technical_seo",
        signal_type="discoverability",
        title="Add JSON-LD Organization schema",
        description="acme.com's homepage has no structured data markup.",
        rationale="Technical scan found no application/ld+json blocks on the homepage.",
        priority="high",
        evidence={"finding": "no_structured_data"},
    )
    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="content",
        signal_type="citation_rate",
        title="Publish an Acme vs CompetitorA comparison page",
        description="No existing content answers head-to-head comparison questions.",
        rationale="0/5 sampled buyer questions returned a citation to acme.com.",
        priority="critical",
        evidence={"questions_with_no_citation": 5},
    )
    service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="entity_optimization",
        signal_type="authority",
        title="Claim/verify the Wikidata entity for Acme Inc",
        description="No Wikidata entry found; competitors have verified entries.",
        rationale="Entity lookup returned no match for 'Acme Inc'.",
        priority="medium",
    )

    print(f"Seeded Acme Team (id={acme_team['id']}) / Beta Team (id={beta_team['id']}).")
    print(f"Property acme.com public_id={prop['public_id']}, shared with Beta Team.")
    print(f"agent_run id={run_id} with 3 recommendations.")


if __name__ == "__main__":
    main()
