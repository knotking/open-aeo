import { useState } from "react";
import { openReport } from "../api/client";

type ReportLevel = "simple" | "deep";

/** Opens a standalone HTML report in a new tab (see api/client.ts's openReport —
 * fetched with identity headers rather than a plain <a href>, then shown via a blob
 * URL). Print-styled; the report itself tells the user to use browser print-to-PDF.
 * Two levels, both hitting the same `path` with `?level=simple`/`?level=deep`
 * appended — none of the report path builders ever include a query string
 * already, so a plain append is safe. */
export function ReportButton({ path, label = "Report" }: { path: string; label?: string }) {
  const [loading, setLoading] = useState<ReportLevel | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleClick(level: ReportLevel) {
    setLoading(level);
    setError(null);
    try {
      await openReport(`${path}?level=${level}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(null);
    }
  }

  return (
    <span className="report-button">
      {label}:{" "}
      <button className="link" onClick={() => handleClick("simple")} disabled={loading !== null} type="button">
        {loading === "simple" ? "Opening…" : "Summary"}
      </button>{" · "}
      <button className="link" onClick={() => handleClick("deep")} disabled={loading !== null} type="button">
        {loading === "deep" ? "Opening…" : "Full"}
      </button>
      {error && <span className="error report-button-error">{error}</span>}
    </span>
  );
}
