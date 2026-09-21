# Open AEO frontend

React + TypeScript + Vite UI organized around the AEO lifecycle, not a feature
list — **Home → Project Setup → Scans → Settings → Analysis → Recommendations
→ Teams**. See [`../docs/implementation/README.md`](../docs/implementation/README.md)
for the full navigation architecture and why it's shaped this way; the short
version:

The left sidebar never changes shape. **Home** (a cross-property rollup) and
**Project Setup** (domain registration + a read-only settings summary for the
selected one) are always reachable. **Scans**, **Settings**, **Analysis**, and
**Recommendations** are scoped to whichever property is selected via the header's
`PropertySwitcher`, and stay disabled until one is. **Teams** (org management)
sits apart, since it isn't property-scoped. See the repo root
[`README.md`](../README.md) for the full quick start.

## Setup

The supported way to run this is `docker compose up --build` from the repo root —
see the root [`README.md`](../README.md#quick-start-docker) for the full Docker
quick start. What follows here is for running the dev server directly on the host
without Docker.

```bash
npm install
npm run dev   # http://localhost:5173 — expects the backend on http://localhost:8000
```

The API base URL is `http://localhost:8000` by default; override with
`VITE_API_BASE_URL` if the backend runs elsewhere (see `src/api/client.ts`).

Other scripts: `npm run build` (typecheck + production build), `npm run lint`
(oxlint), `npm run preview`.

## Structure

```
src/
  api/client.ts        fetch wrapper for every backend endpoint — attaches
                        X-Open-Aeo-User-Id/Team-Id headers from identityStore.ts
                        to every request
  identityStore.ts       plain (non-React) module holding the "acting as"
                          user/team, persisted to localStorage
  types.ts               shared TS types mirroring the backend's pydantic schemas
  timelineFormat.ts       timelineSummary() — one shared timeline-entry-to-string
                          formatter, used by both HomePage and AnalysisTab
  hooks/
    useIdentity.ts          the active identity (via useSyncExternalStore) + the
                             all-users/my-teams lookups behind the switcher
    useTeams.ts               team creation + membership CRUD
    useProperties.ts          list/get/timeline/overview/settings + share/unshare
                               a Property
    useHome.ts                the Home tab's cross-property rollup
    useRecommendations.ts  list/filter + patch (approve/dismiss/reprioritize), via react-query
    useAuditRuns.ts          list AEO agent runs (polls while anything is
                              "running" — this is what makes scan progress
                              reliable, see the implementation doc §5) + trigger
                              a new one + the pipeline-stage list
    useAudit.ts               the audit-mode list (trigger form) and the audit
                               category list (Settings' weight editor)
  pages/
    HomePage.tsx                the default landing tab: aggregate score gauge +
                                 verdict distribution, a rule-based insight,
                                 team-wide needs-attention (each item deep-links
                                 into its own property's Recommendations tab),
                                 recent activity, and the properties list
    ProjectSetupPage.tsx        always-reachable: the domain-registration form
                                 (creates the property, saves initial settings,
                                 triggers the first scan) and, once a domain is
                                 selected, a read-only project-settings summary
    PropertyWorkspacePage.tsx   opened by selecting/onboarding a property —
                                 derives the property's latest run from the
                                 already-polling runs list (not local state, see
                                 the implementation doc §5) and renders whichever
                                 of the four tabs below the sidebar has selected
    property-workspace/
      ScanTab.tsx                 trigger form (mode selector included), the
                                   live progress bar/step-list while a scan is
                                   running, and this property's run history
      SettingsTab.tsx              schedule-frequency select and the
                                   per-category weight-override editor, saved
                                   independently of triggering a scan
      AnalysisTab.tsx              current run header (ScoreGauge), a
                                   Discoverability/Citation rate/Authority stat
                                   row (the AEO Agent's own metrics, from the
                                   latest completed run), an overall-score trend
                                   line (real timestamps, derived from the
                                   timeline), a small-multiples grid of
                                   per-category trend lines, the insight
                                   banner, a needs-attention preview, recent
                                   runs, and the full timeline
      RecommendationsTab.tsx        the latest scan's Audit Framework findings
                                   (read-only, via AuditRecommendationCard),
                                   backlog-composition bar charts, and this
                                   property's filtered RecommendationsBoard
    TeamsPage.tsx                 your teams, members, add-member-by-email, create-team
  components/
    IdentitySwitcher.tsx      "Acting as" user/team dropdown in the header
    PropertySwitcher.tsx       header-level "which property am I looking at"
                                dropdown — moves between already-registered
                                properties; registering a new one is Project Setup's job
    RecommendationsBoard.tsx  filters + cards + HITL actions — takes an optional
                               fixedDomain (used by RecommendationsTab; omitted for
                               a team-wide list)
    RecommendationCard.tsx, RecommendationFilters.tsx (hideDomain prop), AuditRunHistory.tsx,
    RecommendationHistory.tsx (per-recommendation change log, expandable per card)
    AuditRecommendationCard.tsx — audit-framework finding display, used by
    RecommendationsTab.tsx for the latest scan's read-only findings section
    OverviewInsight.tsx — one-line rule-based insight banner, shared by Home and
    AnalysisTab (accepts either insight shape — both are just `{ message }`)
    NeedsAttentionList.tsx — priority-bucketed backlog preview; accepts an
    optional onSelectPreview so Home's cross-property items can each deep-link
    into their own property's Recommendations tab
    charts/  (StatTile, LineChart, BarChart, ScoreGauge — hand-rolled SVG/CSS, no
    chart library; ScoreGauge is a 270deg arc gauge colored via the same
    --verdict-color tokens the Audit Framework's category cards already use)
```

State/data fetching goes through `@tanstack/react-query` throughout — mutations
(`usePatchRecommendation`, `useCreateRun`, `useUpdatePropertySettings`) invalidate
the relevant queries on success rather than updating local state directly, so a
hard refresh always reflects what's actually persisted in the Core. Switching
identity (`useIdentity().setIdentity`) invalidates every query, since which team's
data is visible depends on it. The `QueryClient` uses the library's own defaults
(no custom `staleTime`) — see the implementation doc §6 for why that matters more
than it looks like it should.
