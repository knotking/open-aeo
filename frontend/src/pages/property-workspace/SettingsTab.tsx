import { useState } from "react";
import { useAuditCategories } from "../../hooks/useAudit";
import { useUpdatePropertySettings } from "../../hooks/useProperties";
import type { PropertyDetail, ScheduleFrequency } from "../../types";

const SCHEDULE_OPTIONS: { value: ScheduleFrequency; label: string }[] = [
  { value: "manual", label: "Manual only" },
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
];

export function SettingsTab({ property }: { property: PropertyDetail }) {
  const { data: categories } = useAuditCategories();
  const updateSettings = useUpdatePropertySettings(property.public_id);

  const [scheduleFrequency, setScheduleFrequency] = useState<ScheduleFrequency>(property.schedule_frequency);
  const [weightOverrides, setWeightOverrides] = useState<Record<string, number>>(
    property.category_weight_overrides ?? {},
  );

  function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    updateSettings.mutate({ schedule_frequency: scheduleFrequency, category_weight_overrides: weightOverrides });
  }

  function handleResetWeights() {
    setWeightOverrides({});
  }

  return (
    <div>
      <h3>Scan settings</h3>
      <p className="muted">
        Persistent configuration that controls how future scans for this property behave — separate from
        actually running one (see Scans).
      </p>
      <form className="settings-form" onSubmit={handleSaveSettings}>
        <label className="settings-field">
          Schedule frequency
          <select
            value={scheduleFrequency}
            onChange={(e) => setScheduleFrequency(e.target.value as ScheduleFrequency)}
          >
            {SCHEDULE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>
        <p className="muted">
          A stored preference only — scans still run on manual/onboarding trigger, not yet on a timer.
        </p>

        <h4>Dimension weights</h4>
        <p className="muted">
          Overrides the Audit Framework's default category weights for this property's scans. Leave a
          category at its default unless you have a reason to weight it differently.
        </p>
        <div className="weight-editor">
          {categories?.map((cat) => (
            <label className="weight-row" key={cat.id}>
              <span className="weight-row-name">
                {cat.name} <span className="muted">({cat.check_count} checks)</span>
              </span>
              <input
                type="number"
                min={0}
                step={0.5}
                value={weightOverrides[cat.id] ?? cat.weight}
                onChange={(e) =>
                  setWeightOverrides({ ...weightOverrides, [cat.id]: Number(e.target.value) })
                }
              />
            </label>
          ))}
        </div>
        <div className="settings-actions">
          <button type="button" className="link" onClick={handleResetWeights}>
            Reset weights to defaults
          </button>
          <button type="submit" disabled={updateSettings.isPending}>
            {updateSettings.isPending ? "Saving…" : "Save settings"}
          </button>
        </div>
        {updateSettings.isError && <p className="error">{(updateSettings.error as Error).message}</p>}
        {updateSettings.isSuccess && <p className="muted">Saved.</p>}
      </form>
    </div>
  );
}
