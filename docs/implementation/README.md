# Frontend Implementation — the workflow-oriented navigation

How the UI's left navigation and per-property workspace are actually built, and
why they're shaped the way they are. This is the frontend counterpart to
[`../aeo-audit-framework.md`](../aeo-audit-framework.md) (the audit engine's
spec) and [`../multi-tenancy.md`](../multi-tenancy.md) (the data-segregation
model) — this one covers the navigation architecture and the request flow
around triggering and watching a scan.

## 1. The lifecycle the nav is built around

Open AEO's UI is organized around one lifecycle, not a list of features:

```
Home → Project Setup → Scans → Settings → Analysis → Recommendations → (Teams)
```

Every one of those is a real, separate left-sidebar item — not a tab bar buried
inside a page. **Home** and **Project Setup** are always reachable (Project Setup
is how a property gets selected in the first place); **Scans**, **Settings**,
**Analysis**, and **Recommendations** are scoped to whichever property is
currently selected, and are disabled — dimmed, `cursor: not-allowed`, a
`title="Select a property first"` tooltip — until one is. **Teams** sits apart,
since org membership isn't scoped to any one property.

This replaced an earlier six-tab layout (Home, Recommendations, Properties, AEO
Agent, Metrics, Teams) where five of the six tabs were different views onto the
same three underlying facts — a property's score history, its backlog, its run
history — sliced global-vs-per-property. See `CHANGELOG.md`'s `0.2.0` and
`0.3.0` entries for the full history of how it got here (a cross-property Home
rollup and the first property-workspace split, then promoting Onboarding to
its own surface, splitting Scan from Settings, and making scan progress
reliable).

## 2. The sidebar never changes shape

The pattern is the one Vercel and GitHub both use: the sidebar's item list is
constant regardless of what's selected; a **header-level property switcher**
(`PropertySwitcher.tsx`) changes *which* property the four scoped items are
scoped to, the same way a Vercel project switcher changes which project
"Deployments"/"Analytics"/"Settings" apply to without those tabs themselves
moving around.

Concretely, in `frontend/src/App.tsx`:

```
Tab = "home" | "setup" | "scan" | "settings" | "analysis" | "recommendations" | "teams"
```

`App` owns two pieces of state — `tab: Tab` and `selectedPropertyId: string |
null` — and nothing else does. Selecting a property (from Home's properties
strip, the header switcher, an onboarding success, or a "needs attention" deep
link) always goes through one function, `selectProperty(publicId, tab?)`, so
there's one place that keeps "which property" and "which tab" in sync rather
than several components independently guessing.

Switching properties via the header **preserves the current tab** if you're
already on one of the four scoped ones (stay on Recommendations, just for the
new property) and falls back to Analysis otherwise (e.g. switching properties
while sitting on Home). This was a real bug caught in `/test` during the nav
restructuring — the first implementation always reset to Analysis regardless of
context — worth calling out here since it's exactly the kind of thing that's
easy to regress if this file gets touched again without reading this section.

## 3. Why Project Setup isn't gated, and why it doesn't have more in it

Project Setup is deliberately one of the two *always-enabled* sidebar items,
not a fifth scoped one — it's how a property gets selected in the first place
(the registration form, where you type in a domain), so it can't itself require
a property to already be selected. Once one is selected, it doubles as a
read-only "project settings" summary for it.

It is **not** a full onboarding wizard, on purpose. The only genuinely real
onboarding action is domain registration; "domain verification" and
"integrations" (GSC, sitemap ingestion, analytics) don't exist as
infrastructure anywhere in this repo, so Project Setup states that plainly in
one caption rather than shipping dead buttons for them. Same honesty
convention as `docs/faq/README.md`'s "what's honestly not covered" section —
applied to navigation, not just the audit engine.

## 4. Scan vs. Settings — a deliberate split, not a merge

Earlier in this repo's history these were one combined tab (`ScanSettingsTab`).
They're now two, on purpose:

- **Scans** (`ScanTab.tsx`) — the *operational* surface: trigger a run, watch
  it while it's in flight, see run history. Nothing here persists past the
  next scan.
- **Settings** (`SettingsTab.tsx`) — the *configuration* surface: schedule
  frequency and per-category weight overrides, saved independently via
  `PATCH /api/properties/{id}/settings`. Nothing here triggers anything.

Triggering a scan from Scans does **not** navigate you to Analysis — it shows
progress inline, right where you clicked (see §5). Onboarding a brand-new
property from Project Setup *does* jump straight to Analysis, since watching the
first-ever run complete is a meaningfully different, more useful default for
that specific moment than a returning user re-triggering a scan they already
know how to check on.

## 5. Tracking "is a scan running" without losing it

The naive approach — a `useState<number | null>` holding "the run id I just
triggered," set by whichever component clicked the button — has an obvious
failure mode: it's local to one mounted component, so navigating to a
different sidebar item (even Home and back) throws it away. A scan someone
triggered from Scans, then went to check Settings, would show *no progress
anywhere* by the time they came back.

The actual implementation derives it instead:

```
PropertyWorkspacePage:
  const { data: runs } = useAuditRuns();          // already polls every 2s while anything is running
  const propertyRuns = runs.filter(property match);  // newest-first, from the API
  const latestRun = propertyRuns[0] ?? null;
```

`latestRun` is a query result, not component state — it's correct immediately
on every mount, regardless of who triggered the run or which tab witnessed it.
Both `ScanTab` and `AnalysisTab` render the same `RunProgress` component off
the same `latestRun` prop, so progress shows up consistently in both places
rather than only wherever the trigger happened to be clicked.

The "a run just finished, refresh everything downstream" effect uses the same
derived value — it watches `latestRun.status` transition away from
`"running"` and invalidates the property's overview/timeline/recommendations/
Home-rollup queries when that happens. This still only fires for a component
instance that was mounted while the transition happened; navigating away and
back gets fresh data anyway, for a different reason — see the note in §6.

`RunProgress.tsx` itself renders two things off the same `stages`/
`current_stage` data: a percentage fill bar (`(stageIndex + 1) / stages.length`)
for the at-a-glance read, and the original step-by-step list beneath it for
*which* stage and failure detail a bar alone can't convey.

## 6. A note on React Query defaults

`frontend/src/main.tsx` constructs `new QueryClient()` with no custom
`defaultOptions`, so the library's own defaults apply: `staleTime: 0`,
`refetchOnMount: true`. In practice this means every remount of
`PropertyWorkspacePage` (navigating back to any of the four scoped tabs)
refetches fresh data regardless of any explicit invalidation logic — the
invalidation effect in §5 exists for the *same-session, stayed-on-the-page*
live-update case specifically, not as the only mechanism keeping data correct.
Worth knowing before "fixing" a perceived staleness bug that this default
already handles.

## 7. Where the AEO Agent's own metrics live

Discoverability, citation rate, and authority are the AEO Agent's own computed
numbers (`AgentRun.summary`, 0–1 fractions) — distinct from the Audit
Framework's per-category scores shown via `ScoreGauge`/the trend charts. They
used to sit as extra columns on the Scans tab's run-history table; they now
render as a `StatTile` row in Analysis, sourced from the **latest completed**
run for the property (the in-flight one has no summary yet), since a run's
own metrics are an analysis fact, not a scan-history fact — Scans answers "did
it run and when," Analysis answers "what did it find."
