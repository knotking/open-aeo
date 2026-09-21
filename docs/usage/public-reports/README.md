# Sharing a report publicly

Any completed scan's report can be turned into a link that opens with **no
login and no API key** — safe to drop in an email, a deck, or a Slack
message. This page covers both ways to do it (UI and API) and what the
feature does and doesn't do.

## From the UI

1. Open a property's **Scans** tab.
2. Find the completed run you want to share, in the run history table.
3. Click **Share** next to that run's **Report** button.
4. A link appears with a **Copy** button — copy it and send it to whoever
   needs it.
5. To shut the link off later, click **Revoke** in the same spot. The link
   stops working immediately.

Clicking **Share** again for a run that's already shared doesn't generate a
new link — it re-shows the same one. So it's safe to click any time you want
to grab the link again; it never rotates a link you've already sent out from
under you.

## From the API

```bash
export BASE=http://localhost:8000          # or your deployment's public URL
export API_KEY=tk_...   # yours, from logging in

# Mint (or re-fetch) the link for one scan
curl -X POST $BASE/api/scans/<RUN_ID>/share -H "X-Api-Key: $API_KEY"
# → {"token": "...", "url": "https://.../api/public/reports/<TOKEN>"}

# Anyone can open it — genuinely no auth
curl "$BASE/api/public/reports/<TOKEN>"                 # HTML
curl "$BASE/api/public/reports/<TOKEN>?format=json"      # raw JSON

# Revoke
curl -X DELETE $BASE/api/scans/<RUN_ID>/share -H "X-Api-Key: $API_KEY"
```

Full endpoint reference: [`../api/README.md`](../api/README.md#public-report-links-share-a-scans-report-with-no-login).

## What actually gets shared

The same report a logged-in team member sees on the **Report** button: the
AEO Analyst's executive summary (overall score, AI visibility breakdown,
biggest gaps, top opportunities, the questions you're losing, and a 30-day
plan), plus the underlying findings. Nothing about your Open AEO account,
team, or other properties is exposed — the link only ever resolves to that
one scan's report.

## What this doesn't do

Worth knowing before you rely on it:

- **No expiry.** A link stays live until someone with access explicitly
  revokes it. There's no "expires in 7 days" option today.
- **No view tracking.** Open AEO doesn't log who opened a shared link, how
  many times, or when.
- **Anyone with the link can view it, indefinitely, until revoked.** The
  token itself is the only check — there's no per-recipient access list, and
  a link already sent to someone keeps working even after your own password
  or API key changes.
- **One link per scan, not per property.** Sharing shows a single point-in-
  time report. If you re-scan and want to share the new results, share that
  new run separately — the old link still points at the old report.

If you need finer control (expiring links, view logs, revoking access for
one specific recipient), that isn't built yet — worth raising if it becomes
a real need.
