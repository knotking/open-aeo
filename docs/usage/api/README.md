# API usage — curl reference

Every example below is a real, verified `curl` call against Open AEO's FastAPI
backend — either a deployed instance (the API only, no webapp yet) or local dev.
Nothing here is hypothetical; every endpoint listed actually exists in
`backend/open_aeo/api/`.

**No real credentials are written into this file, on purpose** — an admin
password or API key belongs in a password manager or your shell environment,
never in a committed doc. Get your own via [Bootstrapping the first
admin](#bootstrapping-the-first-admin) below, or ask whoever administers your
deployment to invite you.

## Two ways to run this

| | Base URL | Auth |
|---|---|---|
| **Local dev** | `http://localhost:8000` | None by default — every request resolves to the same local bootstrap identity (role=`admin`). `X-Open-Aeo-User-Id`/`X-Open-Aeo-Team-Id` headers exist for switching identity in a multi-user local DB (see `frontend/src/hooks/useIdentity.ts`), but are trivially spoofable — not real access control. |
| **A real deployment** (`OPEN_AEO_REQUIRE_API_KEY=true`) | Your app's public URL | Required — every endpoint except `/api/health` returns `401` without a valid `X-Api-Key` header. Every provider/platform credential the app needs is supplied as an encrypted platform env var; none are ever issued to or seen by an Open AEO user. |

Set these once per shell session and every example below just works:

```bash
export BASE=http://localhost:8000          # or your deployment's public URL
export API_KEY=tk_...                       # only needed against a real deployment
```

Every authenticated example passes `-H "X-Api-Key: $API_KEY"`. Omit it entirely
for local dev — the request still resolves to a real identity, just via the
header-bootstrap path instead of a key.

---

## Bootstrapping the first admin

Real, invite-only user creation needs an admin to send the first invite —
classic chicken-and-egg. `scripts/create_admin.py` breaks that cycle by
writing directly to the database (bcrypt-hashed password, SHA-256-hashed API
key — see `backend/open_aeo/core/auth.py`):

```bash
# Run this against whichever database the target environment actually uses —
# set DATABASE_URL first if bootstrapping a real deployment, omit it for local
# SQLite. Prints the raw API key ONCE; it cannot be recovered after this.
python backend/scripts/create_admin.py you@example.com "Your Name" "a-strong-password"
```

Save the printed key somewhere real immediately.

---

## Public — no auth needed

```bash
# Health check — the one endpoint that stays open even with
# OPEN_AEO_REQUIRE_API_KEY=true
curl $BASE/api/health

# Login: email + password → a FRESH API key (revokes any of this user's
# previously-active keys — see service.authenticate_user's docstring for why
# this issues a new key rather than returning "the same" one)
curl -X POST $BASE/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"a-strong-password"}'

# Accept an invite (the token comes from an admin's invite call below) —
# creates the user, their team membership, and issues their first API key
curl -X POST $BASE/api/invites/<TOKEN>/accept \
  -H "Content-Type: application/json" \
  -d '{"display_name":"New Person","password":"a-real-password"}'
```

---

## Identity / teams (any authenticated user)

```bash
# Who am I, which team am I in
curl $BASE/api/identity -H "X-Api-Key: $API_KEY"

# Every user (dev convenience — stands in for a directory endpoint)
curl $BASE/api/users -H "X-Api-Key: $API_KEY"

# Teams I belong to
curl $BASE/api/teams -H "X-Api-Key: $API_KEY"

# Create a new team
curl -X POST $BASE/api/teams -H "X-Api-Key: $API_KEY" \
  -H "Content-Type: application/json" -d '{"name":"My New Team"}'

# Add a member directly to a team (dev/local convenience — a real deployment
# should use the invite flow below instead, so the invitee proves they
# control the email address and sets their own password)
curl -X POST $BASE/api/teams/<TEAM_ID>/members -H "X-Api-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"teammate@example.com","display_name":"Teammate","role":"member"}'
```

---

## Domains / scans — the core AEO workflow (member-facing)

```bash
# 1. Register a domain
curl -X POST $BASE/api/domains -H "X-Api-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"company_name":"Acme Inc","company_domain":"acme.com"}'
# → {"public_id": "...", ...} — save that public_id, every step below needs it

# 2. Trigger a scan
curl -X POST $BASE/api/domains/<PUBLIC_ID>/scans -H "X-Api-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"competitors":["CompetitorA"],"question_count":5,"audit_mode":"quick"}'
# → {"id": <run_id>, "status": "running", ...} — returns immediately,
#   the scan runs in a background thread (takes a few minutes)

# 3. Poll status
curl $BASE/api/scans/<RUN_ID> -H "X-Api-Key: $API_KEY"
# → status: "running" | "completed" | "failed"

# 4. Pull the finished report — the AEO Analyst executive report (five
#    scored dimensions, biggest gaps, top opportunities, losing questions,
#    a 30-day plan — see agent/tools/aeo_analyst.py)
curl "$BASE/api/scans/<RUN_ID>/report?format=html" -H "X-Api-Key: $API_KEY" -o report.html
curl "$BASE/api/scans/<RUN_ID>/report?format=json" -H "X-Api-Key: $API_KEY"

# 5. Token/cost usage for that one scan — per-provider, per-pipeline-stage
curl $BASE/api/scans/<RUN_ID>/usage -H "X-Api-Key: $API_KEY"
```

### Properties (a domain's full history, not just one scan)

```bash
curl $BASE/api/properties -H "X-Api-Key: $API_KEY"
curl $BASE/api/properties/<PUBLIC_ID> -H "X-Api-Key: $API_KEY"
curl $BASE/api/properties/<PUBLIC_ID>/overview -H "X-Api-Key: $API_KEY"
curl $BASE/api/properties/<PUBLIC_ID>/timeline -H "X-Api-Key: $API_KEY"
```

### Public report links (share a scan's report with no login)

```bash
# Mint (or re-fetch — idempotent, doesn't rotate a link already sent out) a
# public link to one scan's report
curl -X POST $BASE/api/scans/<RUN_ID>/share -H "X-Api-Key: $API_KEY"
# → {"token": "...", "url": "https://.../api/public/reports/<TOKEN>"}

# Anyone with the link can open it — genuinely no auth, works even with
# OPEN_AEO_REQUIRE_API_KEY=true (verified live: test_public_report_bypasses_
# require_api_key_entirely in tests/test_api_domains.py)
curl "$BASE/api/public/reports/<TOKEN>"                    # HTML, the default here
curl "$BASE/api/public/reports/<TOKEN>?format=json"

# Revoke — the token 404s immediately after
curl -X DELETE $BASE/api/scans/<RUN_ID>/share -H "X-Api-Key: $API_KEY"
```

No expiry, no view count, no "who opened this" log — a link is either live or
revoked, nothing in between. Anyone who has ever had the token can still use
it after your key changes; only revoking (or wiping the whole scan) actually
closes it off.

There's also a **Share** button in the UI (next to each completed run's
**Report** button) that does this without curl — see
[`../public-reports/README.md`](../public-reports/README.md).

---

## Admin-only (`User.role == "admin"` — system-wide, distinct from a team's
own owner/admin/member role; see `core/models.py`'s `User.role` docstring)

```bash
# Invite someone to a team — returns the raw token directly in the response.
# No email delivery yet —
# send the token to the invitee yourself for now.
curl -X POST $BASE/api/admin/teams/<TEAM_ID>/invites -H "X-Api-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"newperson@example.com","role":"member"}'
# → {"invite": {...}, "token": "..."}

# Every scan, platform-wide
curl $BASE/api/admin/scans -H "X-Api-Key: $API_KEY"

# Token/cost usage — platform-wide, grouped by LLM provider and by pipeline stage
curl $BASE/api/admin/llm-usage -H "X-Api-Key: $API_KEY"

# Token/cost usage — one specific user's spend across every scan they triggered
curl "$BASE/api/admin/llm-usage?user_id=<USER_ID>" -H "X-Api-Key: $API_KEY"

# Wipe ALL data platform-wide (every domain/scan/finding) — genuinely
# destructive, no undo, no confirmation step at the API level. Team/user
# accounts are left intact; a team can register new domains immediately after.
curl -X POST $BASE/api/admin/reset -H "X-Api-Key: $API_KEY"
```

A non-admin key gets `403` on every endpoint in this section — verified live,
not just in tests (`tests/test_api_auth.py::test_admin_reset_still_requires_admin_role`
and friends).

---

## What's not built yet

Named explicitly so this doc doesn't imply more than actually exists:

- **No key/user/team revocation or delete endpoints.** You can create an
  invite, a team, an API key — there's no `DELETE` for any of them yet, and
  no way to revoke a specific key short of that user logging in again (which
  revokes their *other* active keys as a side effect, not a targeted
  revocation).
- **No audit log.** Every reset/delete is meant to write an audit-log entry —
  the table and the read endpoint (`GET
  /api/admin/audit-log`) don't exist yet.
- **No email delivery.** Invite tokens come back in the API response, not an
  inbox.
- **No queue/worker split.** A scan runs in-process, in a background thread —
  a deployment restart mid-scan loses it. Fine for the current traffic level,
  a real gap at higher volume or with autoscaling.
- **No webapp.** Everything above is API-only; the React frontend
  (`frontend/`) still only runs locally and isn't wired to a deployed backend.
