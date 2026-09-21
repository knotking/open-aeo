import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchIdentity } from "../api/client";
import { useAuth } from "../hooks/useIdentity";

/** Full-page gate in front of the whole app. A single GET /api/identity probe
 * tells us which world we're in: it succeeds with no auth at all on local dev
 * (OPEN_AEO_REQUIRE_API_KEY=false, core/identity.py's header/bootstrap
 * fallback), and 401s on a real deployment with no key. So the same probe
 * handles both "let local dev straight through, no login screen" and "block
 * everything on a real deployment until a real key exists" without the
 * frontend needing to know which backend it's talking to.
 *
 * loginWithPassword/logout both call queryClient.invalidateQueries(), which
 * re-runs this probe automatically — no extra wiring needed to re-open or
 * re-close the gate around a login/logout. */
export function LoginGate({ children }: { children: React.ReactNode }) {
  const { loginWithPassword, loginWithApiKey } = useAuth();
  const { isLoading, isError } = useQuery({
    queryKey: ["identity-probe"],
    queryFn: fetchIdentity,
    retry: false,
  });

  if (isLoading) return null;
  if (isError) return <LoginScreen onSubmitPassword={loginWithPassword} onSubmitApiKey={loginWithApiKey} />;
  return <>{children}</>;
}

const PITCH_POINTS = [
  {
    title: "Full-funnel AI visibility scans",
    body: "An 8-stage pipeline plus a technical, structured-data, and content audit — one trigger, one report.",
  },
  {
    title: "Real citations, not vanity mentions",
    body: "Queries Gemini, Anthropic, and OpenAI-compatible models directly and shows exactly when — and how — they cite you.",
  },
  {
    title: "Sentiment and competitor scoring",
    body: "Every AI mention is scored positive, negative, or neutral, and ranked against the competitors also being cited.",
  },
  {
    title: "A 30-day plan, not just a score",
    body: "Every scan ends in an AI-written report: your biggest gaps, top opportunities, and the questions you're losing.",
  },
];

function LoginScreen({
  onSubmitPassword,
  onSubmitApiKey,
}: {
  onSubmitPassword: (email: string, password: string) => Promise<void>;
  onSubmitApiKey: (key: string) => Promise<void>;
}) {
  const [useKey, setUseKey] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [apiKey, setApiKeyInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  return (
    <div className="login-gate">
      <div className="login-hero" aria-hidden="true">
        <div className="login-hero-glow" />
        <div className="login-hero-content">
          <div className="login-hero-eyebrow">Open AEO — AI Search Visibility</div>
          <h1 className="login-hero-headline">
            AI is already answering your customers' questions.
            <br />
            Make sure it's answering with <em>you</em>.
          </h1>
          <p className="login-hero-sub">
            Open AEO scans how ChatGPT, Gemini, and other AI answer engines talk about your brand — where you're
            cited, how you're described, and who's winning the citations you're not.
          </p>
          <ul className="login-hero-points">
            {PITCH_POINTS.map((point) => (
              <li key={point.title}>
                <span className="login-hero-point-title">{point.title}</span>
                <span className="login-hero-point-body">{point.body}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="login-panel">
        <form
          className="login-gate-card"
          onSubmit={async (e) => {
            e.preventDefault();
            setError(null);
            setIsSubmitting(true);
            try {
              if (useKey) await onSubmitApiKey(apiKey.trim());
              else await onSubmitPassword(email.trim(), password);
            } catch {
              setError(useKey ? "Invalid or revoked API key." : "Invalid email or password.");
            } finally {
              setIsSubmitting(false);
            }
          }}
        >
          <div className="login-gate-brand">Open AEO</div>
          <p className="muted">Log in to continue.</p>
          {useKey ? (
            <>
              <label htmlFor="login-gate-key">API key</label>
              <input
                id="login-gate-key"
                type="text"
                value={apiKey}
                onChange={(e) => setApiKeyInput(e.target.value)}
                autoFocus
                required
              />
            </>
          ) : (
            <>
              <label htmlFor="login-gate-email">Email</label>
              <input
                id="login-gate-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoFocus
                required
              />
              <label htmlFor="login-gate-password">Password</label>
              <input
                id="login-gate-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </>
          )}
          <button type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Logging in…" : "Log in"}
          </button>
          <button
            className="link login-gate-toggle"
            type="button"
            onClick={() => {
              setUseKey((k) => !k);
              setError(null);
            }}
          >
            {useKey ? "Log in with email and password instead" : "Log in with an API key instead"}
          </button>
          {error && <span className="error login-gate-error">{error}</span>}
        </form>
      </div>
    </div>
  );
}
