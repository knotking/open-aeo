import { useState } from "react";
import { useCreateProperty, useProperty } from "../hooks/useProperties";
import type { WorkspaceTab } from "./PropertyWorkspacePage";
import type { PropertyCreate } from "../types";

const DEFAULT_FORM: PropertyCreate = {
  company_name: "",
  company_domain: "",
};

interface Props {
  selectedPropertyId: string | null;
  onSelectProperty?: (publicId: string, tab?: WorkspaceTab) => void;
}

export function ProjectSetupPage({ selectedPropertyId, onSelectProperty }: Props) {
  const createProperty = useCreateProperty();
  const { data: selectedProperty } = useProperty(selectedPropertyId);

  const [form, setForm] = useState<PropertyCreate>(DEFAULT_FORM);

  function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    createProperty.mutate(form, {
      onSuccess: (property) => {
        setForm(DEFAULT_FORM);
        onSelectProperty?.(property.public_id, "scan");
      },
    });
  }

  return (
    <section>
      <h2>Project Setup</h2>
      <p className="muted">
        Register a new domain, or review the currently selected one below. Registering only creates
        the property and fetches its site metadata — no scan runs yet; trigger one from Scans when
        you're ready. Domain verification and third-party integrations aren't available yet.
      </p>

      <h3>Register a domain</h3>
      <form className="run-form" onSubmit={handleRegister}>
        <input
          placeholder="Company name"
          value={form.company_name}
          onChange={(e) => setForm({ ...form, company_name: e.target.value })}
          required
        />
        <input
          placeholder="Company domain (e.g. acme.com)"
          value={form.company_domain}
          onChange={(e) => setForm({ ...form, company_domain: e.target.value })}
          required
        />
        <button type="submit" disabled={createProperty.isPending}>
          {createProperty.isPending ? "Registering…" : "Register domain"}
        </button>
      </form>
      {createProperty.error && <p className="error">{(createProperty.error as Error).message}</p>}

      {selectedProperty && (
        <>
          <h3>Project settings</h3>
          <div className="project-settings-site">
            {selectedProperty.favicon_url && (
              <img
                className="project-settings-favicon"
                src={selectedProperty.favicon_url}
                alt=""
                onError={(e) => {
                  e.currentTarget.style.display = "none";
                }}
              />
            )}
            <div>
              <div className="project-settings-site-title">
                {selectedProperty.site_title || selectedProperty.company_domain}
              </div>
              {selectedProperty.site_description && (
                <p className="muted project-settings-site-description">{selectedProperty.site_description}</p>
              )}
            </div>
          </div>
          <dl className="project-settings-summary">
            <div>
              <dt>Domain</dt>
              <dd>{selectedProperty.company_domain}</dd>
            </div>
            <div>
              <dt>Company name</dt>
              <dd>{selectedProperty.company_name}</dd>
            </div>
            <div>
              <dt>Access</dt>
              <dd>
                <span className={`access-badge access-${selectedProperty.access}`}>{selectedProperty.access}</span>
              </dd>
            </div>
            <div>
              <dt>Registered</dt>
              <dd>{new Date(selectedProperty.created_at).toLocaleDateString()}</dd>
            </div>
          </dl>
        </>
      )}
    </section>
  );
}
