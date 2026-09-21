import { useState } from "react";
import { useIdentity, useMyTeams } from "../hooks/useIdentity";
import { useAddTeamMember, useCreateTeam, useRemoveTeamMember, useTeamMembers } from "../hooks/useTeams";
import type { Team } from "../types";

function TeamCard({ team }: { team: Team }) {
  const { data: members, isLoading } = useTeamMembers(team.id);
  const addMember = useAddTeamMember(team.id);
  const removeMember = useRemoveTeamMember(team.id);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("member");

  return (
    <div className="card team-card">
      <h3>{team.name}</h3>
      <p className="team-slug">{team.slug}</p>

      {isLoading && <p className="muted">Loading members…</p>}
      {members && (
        <table className="member-table">
          <thead>
            <tr>
              <th>Member</th>
              <th>Email</th>
              <th>Role</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.user_id}>
                <td>{m.display_name}</td>
                <td>{m.email}</td>
                <td>
                  <span className="role-badge">{m.role}</span>
                </td>
                <td>
                  <button className="link" onClick={() => removeMember.mutate(m.user_id)} disabled={removeMember.isPending}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <form
        className="add-member-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!email.trim()) return;
          addMember.mutate(
            { email: email.trim(), role },
            { onSuccess: () => setEmail("") },
          );
        }}
      >
        <input
          type="email"
          placeholder="teammate@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <select value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="member">member</option>
          <option value="admin">admin</option>
          <option value="owner">owner</option>
        </select>
        <button type="submit" disabled={addMember.isPending}>
          Add member
        </button>
      </form>
      {addMember.isError && <p className="error">{(addMember.error as Error).message}</p>}
    </div>
  );
}

export function TeamsPage() {
  const { data: teams, isLoading, error } = useMyTeams();
  const { userId } = useIdentity();
  const createTeam = useCreateTeam();
  const [newTeamName, setNewTeamName] = useState("");

  return (
    <section>
      <h2>Teams</h2>
      <p className="muted">
        No login here — headers set who "you" are (see the "Acting as" switcher above). Team
        membership is real data segmentation: a team only sees the properties it owns or that
        were explicitly shared with it.
      </p>

      <form
        className="create-team-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!newTeamName.trim() || userId === null) return;
          createTeam.mutate(newTeamName.trim(), { onSuccess: () => setNewTeamName("") });
        }}
      >
        <input
          placeholder="New team name"
          value={newTeamName}
          onChange={(e) => setNewTeamName(e.target.value)}
        />
        <button type="submit" disabled={createTeam.isPending}>
          Create team
        </button>
      </form>

      {isLoading && <p className="muted">Loading teams…</p>}
      {error && <p className="error">Failed to load teams: {(error as Error).message}</p>}

      <div className="team-list">
        {teams?.map((team) => (
          <TeamCard key={team.id} team={team} />
        ))}
      </div>
    </section>
  );
}
