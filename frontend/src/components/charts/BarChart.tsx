import "./chartTokens.css";
import "./charts.css";

export interface BarDatum {
  key: string;
  label: string;
  value: number;
  color: string; // a CSS custom property reference, e.g. "var(--series-1)"
}

interface BarChartProps {
  title: string;
  data: BarDatum[];
  maxValue?: number; // defaults to the data max
  valueFormat?: (v: number) => string;
}

export function BarChart({ title, data, maxValue, valueFormat = (v) => String(v) }: BarChartProps) {
  const hasData = data.length > 0 && data.some((d) => d.value > 0);

  if (!hasData) {
    return (
      <div className="chart-card">
        <h3>{title}</h3>
        <p className="chart-empty">No data yet.</p>
      </div>
    );
  }

  const max = maxValue ?? Math.max(...data.map((d) => d.value), 1);

  return (
    <div className="chart-card">
      <h3>{title}</h3>
      <div>
        {data.map((d) => {
          const pct = Math.max((d.value / max) * 100, d.value > 0 ? 2 : 0); // floor so nonzero values stay visible
          return (
            <div
              className="bar-chart-row"
              key={d.key}
              tabIndex={0}
              aria-label={`${d.label}: ${valueFormat(d.value)}`}
            >
              <span className="bar-chart-label">{d.label.replace(/_/g, " ")}</span>
              <div className="bar-chart-track">
                <div
                  className="bar-chart-fill"
                  style={{ width: `${pct}%`, background: d.color }}
                />
              </div>
              <span className="bar-chart-value">{valueFormat(d.value)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
