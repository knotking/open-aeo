import { useState } from "react";
import "./App.css";
import { AccountMenu } from "./components/AccountMenu";
import { LoginGate } from "./components/LoginGate";
import { PropertySwitcher } from "./components/PropertySwitcher";
import { IdentitySwitcher } from "./components/IdentitySwitcher";
import { ThemeToggle } from "./components/ThemeToggle";
import { useAuth } from "./hooks/useIdentity";
import { HomePage } from "./pages/HomePage";
import { ProjectSetupPage } from "./pages/ProjectSetupPage";
import { PropertyWorkspacePage } from "./pages/PropertyWorkspacePage";
import type { WorkspaceTab } from "./pages/PropertyWorkspacePage";
import { TeamsPage } from "./pages/TeamsPage";
import { UsagePage } from "./pages/UsagePage";

type Tab = "home" | "setup" | WorkspaceTab | "teams" | "usage";

const WORKSPACE_TABS: WorkspaceTab[] = [
  "scan",
  "settings",
  "analysis",
  "recommendations",
  "audience",
  "positioning",
];

const NAV_GROUPS: { label: string; items: { tab: Tab; label: string; requiresProperty?: boolean }[] }[] = [
  {
    label: "Overview",
    items: [
      { tab: "home", label: "Home" },
      { tab: "setup", label: "Project Setup" },
    ],
  },
  {
    label: "This property",
    items: [
      { tab: "scan", label: "Scans", requiresProperty: true },
      { tab: "settings", label: "Settings", requiresProperty: true },
      { tab: "analysis", label: "Analysis", requiresProperty: true },
      { tab: "recommendations", label: "Recommendations", requiresProperty: true },
      { tab: "audience", label: "Audience", requiresProperty: true },
      { tab: "positioning", label: "Positioning", requiresProperty: true },
    ],
  },
  {
    label: "Organization",
    items: [
      { tab: "teams", label: "Teams" },
      { tab: "usage", label: "LLM Usage" },
    ],
  },
];

function App() {
  const [tab, setTab] = useState<Tab>("home");
  const [selectedPropertyId, setSelectedPropertyId] = useState<string | null>(null);
  const { isLoggedIn } = useAuth();

  function selectProperty(publicId: string, workspaceTab: WorkspaceTab = "analysis") {
    setSelectedPropertyId(publicId);
    setTab(workspaceTab);
  }

  const isWorkspaceTab = (t: Tab): t is WorkspaceTab => (WORKSPACE_TABS as Tab[]).includes(t);

  return (
    <LoginGate>
      <div className="app-shell">
        <aside className="sidebar">
          <div className="sidebar-brand">Open AEO</div>
          <nav>
            {NAV_GROUPS.map((group) => (
              <div className="nav-group" key={group.label}>
                <div className="nav-group-label">{group.label}</div>
                {group.items.map((item) => {
                  const disabled = item.requiresProperty && !selectedPropertyId;
                  return (
                    <button
                      key={item.tab}
                      className={tab === item.tab ? "active" : ""}
                      disabled={disabled}
                      title={disabled ? "Select a property first" : undefined}
                      onClick={() => setTab(item.tab)}
                    >
                      {item.label}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>
        </aside>
        <main className="app-content">
          <div className="topbar">
            <PropertySwitcher
              selectedPropertyId={selectedPropertyId}
              onSelectProperty={(publicId) => selectProperty(publicId, isWorkspaceTab(tab) ? tab : "analysis")}
            />
            <ThemeToggle />
            {/* Once a real API key exists, X-Api-Key always wins server-side (see
                api/client.ts's identityHeaders) — showing the spoofable
                header-based switcher too would just be a dropdown that does
                nothing, so it's hidden rather than left confusingly inert.
                AccountMenu is the mirror image: it renders only once logged in,
                so local dev (no key, no password) gets neither control. */}
            {!isLoggedIn && <IdentitySwitcher />}
            <AccountMenu />
          </div>
          {tab === "home" && <HomePage onSelectProperty={selectProperty} />}
          {tab === "setup" && (
            <ProjectSetupPage selectedPropertyId={selectedPropertyId} onSelectProperty={selectProperty} />
          )}
          {isWorkspaceTab(tab) &&
            (selectedPropertyId ? (
              <PropertyWorkspacePage publicId={selectedPropertyId} tab={tab} onSelectTab={setTab} />
            ) : (
              <p className="muted">Select a property from Home or Project Setup first.</p>
            ))}
          {tab === "teams" && <TeamsPage />}
          {tab === "usage" && <UsagePage />}
        </main>
      </div>
    </LoginGate>
  );
}

export default App;
