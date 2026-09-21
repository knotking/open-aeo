# Multi-Tenancy — Teams, Users, Properties, Sharing

How Open AEO segments data across teams and users. Added after the MVP (Phase 0 + 1)
was already running single-tenant — every table used to be globally visible. This
document describes what changed, why, and what it deliberately does not do.

## 1. What "content" means here

The request that drove this was: teams, users, their content, and the ability to
share content — where content has a timeline of when it was analyzed and a unique
identifier. In this system, "content" is **the analyzed domain** — one row per
company domain a team runs the AEO agent or Audit Framework against.

That entity is called **`Property`** in the schema, not `Content` — the latter would
collide with "Content Production," the unrelated, unbuilt agent domain named in
[`plan/architecture-plan.md`](plan/architecture-plan.md) (Phase 4: generating
marketing assets). Think Google Search Console's or GA4's "property": the thing
you're monitoring, not something you write.

## 2. Data model

```mermaid
erDiagram
    User ||--o{ TeamMembership : "belongs to"
    Team ||--o{ TeamMembership : "has"
    Team ||--o{ Property : owns
    Property ||--o{ PropertyShare : "shared via"
    Team ||--o{ PropertyShare : "granted to"
    Property ||--o{ AgentRun : "timeline entry"
    Property ||--o{ AuditRun : "timeline entry"
    Property ||--o{ Recommendation : "backlog item"

    User {
        int id
        string email
        string display_name
    }
    Team {
        int id
        string name
        string slug
    }
    TeamMembership {
        int team_id
        int user_id
        string role "owner|admin|member"
    }
    Property {
        int id
        string public_id "UUID, external identifier"
        int team_id "owning team"
        string company_domain
    }
    PropertyShare {
        int property_id
        int shared_with_team_id
    }
```

- **`Property.public_id`** (a UUID4) is the stable, externally-facing identifier —
  used in every API URL (`GET /api/properties/{public_id}`). The internal integer
  `id` is a database-only implementation detail, never exposed over the API.
- **`Property`** is unique per `(team_id, company_domain)` — the same domain can be
  analyzed independently by two different teams (each gets its own Property, its own
  timeline, no cross-team data mixing) but not twice by the same team.
  `company_domain` is lowercased at creation so `Acme.COM` and `acme.com` resolve to
  the same Property.
- **`AgentRun`** and **`AuditRun`** each carry both `team_id` (the creating/owning
  team — always the Property's owning team, since only that team can trigger new
  runs against it) and `property_id` (the timeline they belong to).
- **`Recommendation`** carries `property_id` only, not `team_id` — visibility is
  computed from property, not team, so that a *shared* property's recommendations are
  visible to the team it was shared with too (see §4). Storing both would be
  redundant since `property_id` already determines the owning team via
  `Property.team_id`.
- **`Property.public_id` is get-or-create per `(team, domain)`**: triggering an AEO
  run or an audit against a domain your team hasn't analyzed before creates its
  Property automatically; triggering again against the same domain reuses it and
  extends its timeline. There's no separate "register a property" step.

## 3. Identity: real segmentation, not authentication

There is no login. `X-Open-Aeo-User-Id` and `X-Open-Aeo-Team-Id` request headers
determine "current user" and "current team" (`backend/open_aeo/core/identity.py`).
When absent, the system falls back to the first existing user, and that user's first
team membership — so an unheadered `curl` call or a fresh frontend session doesn't
hard-fail, it just resolves to whichever identity exists.

If *no* user exists at all — a genuinely empty database, nobody has run
`scripts/seed.py` — the system bootstraps a default local identity: user
`local@open-aeo.dev` (display name "local") owning a team named/slugged "local".
Deliberately not friendlier names like "Local User" / "My Team" — a single-user
deployment gets one predictable, easy-to-reference identity instead of something
you'd need to look up first. This isn't an edge case worth hand-waving: it's what
makes `docker compose up --build` alone produce a working app instead of one that
404s until a separate setup step is
remembered. `scripts/seed.py` exists purely to populate optional example content —
it has never been a functional prerequisite since this bootstrap was added. The
bootstrap is race-safe (`service.create_user_if_missing` retries on the unique-email
conflict two near-simultaneous requests can produce, which matters because the
frontend's identity switcher fires several requests in parallel on first mount).

**This is data segmentation, not access control.** The headers are set client-side
(by the frontend's header team switcher — `frontend/src/identityStore.ts`) and are
trivially spoofable by anyone who can set an HTTP header. What it does provide,
honestly:

- Every list/read endpoint filters by which Properties are actually visible to the
  resolved user (`service.list_visible_property_ids`), so the UI genuinely can't
  render another team's unshared data by accident.
- Team-membership writes (add/remove a member) check the actor's role
  (`owner`/`admin` only) and reject with a `ValueError` → `403` otherwise.

What it does not provide: proof of who's making the request. There's no password, no
token that can't be freely rewritten, no rate limiting tied to identity. If this ever
needs to hold up against an untrusted client, the header-resolution layer in
`identity.py` is the one place that would need to become a real authenticated
session — everything downstream (the visibility filtering, the role checks) is
already structured as if it were.

## 4. Sharing

Two ways a Property becomes visible to a team:

1. **Ownership** — the team that created it (via `TeamMembership`, automatic for
   every member).
2. **An explicit `PropertyShare`** — the owning team's `owner`/`admin` grants another
   team read access to *that one Property* (`POST /api/properties/{public_id}/shares`,
   body `{"team_id": <target>}`). This is deliberately narrower than "share my whole
   team's data" — an agency team can hand a client team visibility into exactly the
   client's own property without exposing every other client they manage.

A share is read-only: the receiving team sees the Property's timeline and
recommendations, but cannot trigger new runs against it (only the owning team can —
`get_or_create_property` only ever creates under the *acting* team) and cannot
re-share it further. Revoking (`DELETE /api/properties/{public_id}/shares/{team_id}`)
is immediate and requires the same owner/admin check as granting it.

`service.list_visible_property_ids(user_id)` is the single function every list
endpoint (`GET /api/runs`, `GET /api/recommendations`, `GET /api/audits/history`)
filters through — owned ∪ shared, computed once per request.

## 5. API surface

| Route | Purpose |
|---|---|
| `GET /api/identity` | Resolves the current headers to `{user, teams, active_team_id}` — what the frontend calls on load. |
| `GET /api/users` | Dev-only: every seeded user. Stands in for a login/directory endpoint; no longer surfaced in the UI, which resolves the bootstrap user server-side instead of asking anyone to pick one. |
| `GET/POST /api/teams` | List the current user's teams / create a new one (creator becomes `owner`). |
| `GET/POST /api/teams/{id}/members`, `DELETE .../members/{user_id}` | Team membership, role-gated to `owner`/`admin`. |
| `GET /api/properties` | Every Property visible to the current user (owned + shared). |
| `GET /api/properties/{public_id}` | Detail + its active shares. `404` if not visible — not `403`, so a share's existence isn't leaked to a team it wasn't granted to. |
| `GET /api/properties/{public_id}/timeline` | Merged, timestamp-sorted `AgentRun` + `AuditRun` history. |
| `POST/DELETE /api/properties/{public_id}/shares[/{team_id}]` | Grant/revoke a share. |

## 6. Migration note

There's no Alembic in this repo — `init_db()` is `Base.metadata.create_all()`, which
only creates missing tables, never alters existing ones. Adding required
`team_id`/`property_id` columns to `agent_runs`, `audit_runs`, and `recommendations`
means an existing local SQLite database predating this change won't have those
columns and needs to be wiped and reseeded (`docker compose down -v` or delete
`backend/data/open-aeo.db`, then re-run `python scripts/seed.py`) — the same
constraint noted for every prior schema change in this repo (see
[`plan/architecture-plan.md`](plan/architecture-plan.md)'s TBD section).
