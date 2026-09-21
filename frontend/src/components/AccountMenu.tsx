import { useState } from "react";
import { useAuth } from "../hooks/useIdentity";

/** Signed-in account strip: who you are, your API key, and log out.
 *
 * Renders nothing when no API key is held. That is never a "you could log in
 * here" state: the only way to be inside the app at all without a key is a
 * backend that isn't requiring one (OPEN_AEO_REQUIRE_API_KEY=false, local dev) —
 * LoginGate.tsx blocks everything else at the front door. Local dev has no user
 * id or password to enter, so offering a login form there would be asking for
 * credentials that don't exist.
 *
 * Deliberately minimal even when signed in: no "forgot password," no signup
 * (invite-only, see backend/open_aeo/api/auth_routes.py) — just enough for a
 * real deployment to be usable at all, not a full admin/webapp console (which
 * doesn't exist yet). */
export function AccountMenu() {
  const { email, apiKey, isLoggedIn, logout } = useAuth();
  const [showKey, setShowKey] = useState(false);
  const [copied, setCopied] = useState(false);

  if (!isLoggedIn) return null;

  return (
    <div className="account-menu">
      <span className="account-email">{email}</span>
      <button className="link" type="button" onClick={() => setShowKey((s) => !s)}>
        {showKey ? "Hide key" : "Show key"}
      </button>
      {showKey && apiKey && (
        <span className="account-api-key">
          <code>{apiKey}</code>
          <button
            className="link"
            type="button"
            onClick={async () => {
              await navigator.clipboard.writeText(apiKey);
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            }}
          >
            {copied ? "Copied" : "Copy"}
          </button>
        </span>
      )}
      <button className="link" type="button" onClick={logout}>
        Log out
      </button>
    </div>
  );
}
