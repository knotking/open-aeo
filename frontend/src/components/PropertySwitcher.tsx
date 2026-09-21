import { useProperties } from "../hooks/useProperties";

interface Props {
  selectedPropertyId: string | null;
  onSelectProperty: (publicId: string) => void;
}

/** Header-level "which property am I looking at" control — how you move between
 * already-registered properties without going back through Home. Registering a new
 * one lives on Project Setup, a different job. Each option is labeled by its
 * domain (the human-readable identifier for a property), but the thing being
 * selected is the property record. */
export function PropertySwitcher({ selectedPropertyId, onSelectProperty }: Props) {
  const { data: properties } = useProperties();

  if (!properties || properties.length === 0) return null;

  return (
    <label className="property-switcher">
      <span className="muted">Property</span>
      <select value={selectedPropertyId ?? ""} onChange={(e) => onSelectProperty(e.target.value)}>
        {!selectedPropertyId && <option value="">Select…</option>}
        {properties.map((p) => (
          <option key={p.public_id} value={p.public_id}>
            {p.company_domain}
          </option>
        ))}
      </select>
    </label>
  );
}
