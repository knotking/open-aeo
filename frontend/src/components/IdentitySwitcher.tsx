import { useEffect } from "react";
import { fetchIdentity } from "../api/client";
import { useIdentity, useMyTeams } from "../hooks/useIdentity";

/** Active-team picker. Only ever rendered when the backend isn't requiring auth
 * (local dev — see AccountMenu.tsx / LoginGate.tsx for why), where there is no
 * login and therefore nothing to pick a *user* with: the backend resolves its own
 * bootstrap user and this just changes which X-Open-Aeo-Team-Id header every
 * subsequent API call sends (see identityStore.ts / open_aeo.core.identity on the
 * backend). Bootstraps from GET /api/identity on first load so the dropdown shows
 * the server's own fallback-resolved user/team rather than sitting blank. */
export function IdentitySwitcher() {
  const { userId, teamId, setIdentity } = useIdentity();
  const { data: teams } = useMyTeams();

  useEffect(() => {
    if (userId !== null) return;
    fetchIdentity().then((identity) => {
      setIdentity(identity.user.id, identity.active_team_id);
    });
    // Only on mount / while no identity has been chosen yet — setIdentity itself
    // triggers a re-render with userId set, which would otherwise loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId]);

  return (
    <div className="identity-switcher">
      <label htmlFor="identity-team">Team</label>
      <select
        id="identity-team"
        value={teamId ?? ""}
        onChange={(e) => setIdentity(userId, Number(e.target.value))}
      >
        {teams?.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
          </option>
        ))}
      </select>
    </div>
  );
}
