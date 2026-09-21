import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useAuditRuns } from "../hooks/useAuditRuns";
import { useProperty } from "../hooks/useProperties";
import { AnalysisTab } from "./property-workspace/AnalysisTab";
import { AudienceTab } from "./property-workspace/AudienceTab";
import { PositioningTab } from "./property-workspace/PositioningTab";
import { RecommendationsTab } from "./property-workspace/RecommendationsTab";
import { ScanTab } from "./property-workspace/ScanTab";
import { SettingsTab } from "./property-workspace/SettingsTab";

export type WorkspaceTab = "scan" | "settings" | "analysis" | "recommendations" | "audience" | "positioning";

interface Props {
  publicId: string;
  tab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
}

export function PropertyWorkspacePage({ publicId, tab, onSelectTab }: Props) {
  const queryClient = useQueryClient();
  const { data: property } = useProperty(publicId);
  // Derived from the already-polling runs list, not local "did this instance
  // witness a trigger" state — survives navigating away and back, and picks up
  // runs triggered from anywhere (onboarding, another tab, a previous session).
  const { data: runs } = useAuditRuns();
  const propertyRuns = property ? (runs ?? []).filter((r) => r.company_domain === property.company_domain) : [];
  const latestRun = propertyRuns[0] ?? null;
  const previousStatus = useRef<string | null>(null);

  // Once the most recent run leaves "running", everything it wrote (overview,
  // timeline, recommendations, Home's rollup) is already persisted — refresh
  // those queries so the workspace reflects them without waiting for an
  // unrelated refetch.
  useEffect(() => {
    if (previousStatus.current === "running" && latestRun && latestRun.status !== "running") {
      queryClient.invalidateQueries({ queryKey: ["property-overview", publicId] });
      queryClient.invalidateQueries({ queryKey: ["property-timeline", publicId] });
      queryClient.invalidateQueries({ queryKey: ["properties"] });
      queryClient.invalidateQueries({ queryKey: ["home-overview"] });
      queryClient.invalidateQueries({ queryKey: ["recommendations"] });
      queryClient.invalidateQueries({ queryKey: ["domains"] });
    }
    previousStatus.current = latestRun?.status ?? null;
  }, [latestRun, queryClient, publicId]);

  if (!property) {
    return <p className="muted">Loading property…</p>;
  }

  return (
    <section>
      <div className="property-detail-header">
        <div>
          <h2>{property.company_domain}</h2>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span className={`access-badge access-${property.access}`}>{property.access}</span>
        </div>
      </div>

      {tab === "scan" && (
        <ScanTab
          property={property}
          latestRun={latestRun}
          runs={propertyRuns}
          onNavigateToRecommendations={() => onSelectTab("recommendations")}
        />
      )}
      {tab === "settings" && <SettingsTab property={property} />}
      {tab === "analysis" && (
        <AnalysisTab
          property={property}
          latestRun={latestRun}
          runs={propertyRuns}
          onNavigateToRecommendations={() => onSelectTab("recommendations")}
        />
      )}
      {tab === "recommendations" && <RecommendationsTab property={property} />}
      {tab === "audience" && <AudienceTab property={property} />}
      {tab === "positioning" && <PositioningTab property={property} />}
    </section>
  );
}
