import { useState } from "react";
import { createScanShareLink, revokeScanShareLink } from "../api/client";

/** Public report link for one scan (backend/open_aeo/api/public.py — the one
 * route with no auth dependency at all). Minting is idempotent, so this
 * doesn't track "already shared" state across reloads — clicking Share again
 * later just re-fetches the same token rather than creating a new one. */
export function ShareButton({ runId }: { runId: number }) {
  const [url, setUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleShare() {
    setLoading(true);
    setError(null);
    try {
      const result = await createScanShareLink(runId);
      setUrl(result.url);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function handleRevoke() {
    setLoading(true);
    setError(null);
    try {
      await revokeScanShareLink(runId);
      setUrl(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  if (url) {
    return (
      <span className="share-button">
        <code className="share-button-url" title={url}>
          {url}
        </code>
        <button
          className="link"
          type="button"
          onClick={async () => {
            await navigator.clipboard.writeText(url);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {copied ? "Copied" : "Copy"}
        </button>
        <button className="link" type="button" onClick={handleRevoke} disabled={loading}>
          {loading ? "Revoking…" : "Revoke"}
        </button>
        {error && <span className="error">{error}</span>}
      </span>
    );
  }

  return (
    <span className="share-button">
      <button className="link" type="button" onClick={handleShare} disabled={loading}>
        {loading ? "Generating…" : "Share"}
      </button>
      {error && <span className="error">{error}</span>}
    </span>
  );
}
