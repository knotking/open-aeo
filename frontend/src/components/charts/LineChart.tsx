import { useMemo, useRef, useState } from "react";
import "./chartTokens.css";
import "./charts.css";

export interface LinePoint {
  x: number; // ms timestamp
  y: number;
}

export interface LineSeriesInput {
  key: string;
  label: string;
  color: string; // a CSS custom property reference, e.g. "var(--series-1)"
  points: LinePoint[];
}

interface LineChartProps {
  title: string;
  series: LineSeriesInput[];
  height?: number;
  yMax?: number; // defaults to 100 (every chart here is a 0-100 score)
  yFormat?: (v: number) => string;
  xFormat?: (v: number) => string;
}

const VIEW_WIDTH = 600;
const PAD_LEFT = 36;
const PAD_RIGHT = 12;
const PAD_TOP = 12;
const PAD_BOTTOM = 24;

export function LineChart({
  title,
  series,
  height = 220,
  yMax = 100,
  yFormat = (v) => v.toFixed(0),
  xFormat = (v) => new Date(v).toLocaleDateString(undefined, { month: "short", day: "numeric" }),
}: LineChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const allPoints = series.flatMap((s) => s.points);
  const hasData = allPoints.length > 0;

  const { xMin, xMax, sortedXs } = useMemo(() => {
    if (!hasData) return { xMin: 0, xMax: 1, sortedXs: [] as number[] };
    const xs = Array.from(new Set(allPoints.map((p) => p.x))).sort((a, b) => a - b);
    return { xMin: xs[0], xMax: xs[xs.length - 1] || xs[0] + 1, sortedXs: xs };
  }, [allPoints, hasData]);

  const plotWidth = VIEW_WIDTH - PAD_LEFT - PAD_RIGHT;
  const plotHeight = height - PAD_TOP - PAD_BOTTOM;

  const xScale = (x: number) => PAD_LEFT + (xMax === xMin ? plotWidth / 2 : ((x - xMin) / (xMax - xMin)) * plotWidth);
  const yScale = (y: number) => PAD_TOP + plotHeight - (Math.max(0, Math.min(y, yMax)) / yMax) * plotHeight;

  if (!hasData) {
    return (
      <div className="chart-card">
        <h3>{title}</h3>
        <p className="chart-empty">No data yet — trigger a run to see this trend.</p>
      </div>
    );
  }

  const yTicks = [0, yMax * 0.25, yMax * 0.5, yMax * 0.75, yMax];

  function handleMove(e: React.MouseEvent<SVGSVGElement>) {
    const svg = e.currentTarget;
    const rect = svg.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * VIEW_WIDTH;
    // snap to nearest known x
    let nearest = 0;
    let best = Infinity;
    sortedXs.forEach((x, i) => {
      const d = Math.abs(xScale(x) - relX);
      if (d < best) {
        best = d;
        nearest = i;
      }
    });
    setHoverIndex(nearest);
  }

  const hoverX = hoverIndex !== null ? sortedXs[hoverIndex] : null;

  return (
    <div className="chart-card" ref={containerRef} style={{ position: "relative" }}>
      <h3>{title}</h3>
      <svg
        viewBox={`0 0 ${VIEW_WIDTH} ${height}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        onMouseMove={handleMove}
        onMouseLeave={() => setHoverIndex(null)}
      >
        {yTicks.map((t) => (
          <g key={t}>
            <line
              x1={PAD_LEFT}
              x2={VIEW_WIDTH - PAD_RIGHT}
              y1={yScale(t)}
              y2={yScale(t)}
              stroke="var(--chart-grid)"
              strokeWidth={1}
            />
            <text x={PAD_LEFT - 8} y={yScale(t)} fontSize={10} fill="var(--muted)" textAnchor="end" dy={3}>
              {yFormat(t)}
            </text>
          </g>
        ))}
        <line
          x1={PAD_LEFT}
          x2={VIEW_WIDTH - PAD_RIGHT}
          y1={yScale(0)}
          y2={yScale(0)}
          stroke="var(--chart-baseline)"
          strokeWidth={1}
        />

        {series.map((s) => {
          if (s.points.length === 0) return null;
          const sorted = [...s.points].sort((a, b) => a.x - b.x);
          const path = sorted.map((p, i) => `${i === 0 ? "M" : "L"}${xScale(p.x)},${yScale(p.y)}`).join(" ");
          const last = sorted[sorted.length - 1];
          return (
            <g key={s.key}>
              <path d={path} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
              {sorted.map((p) => (
                <circle key={p.x} cx={xScale(p.x)} cy={yScale(p.y)} r={4} fill={s.color} stroke="var(--bg)" strokeWidth={2} />
              ))}
              {/* direct end-label */}
              <text x={xScale(last.x) + 6} y={yScale(last.y)} fontSize={11} fill="var(--text-h)" dy={4}>
                {yFormat(last.y)}
              </text>
            </g>
          );
        })}

        {hoverX !== null && (
          <line
            x1={xScale(hoverX)}
            x2={xScale(hoverX)}
            y1={PAD_TOP}
            y2={PAD_TOP + plotHeight}
            stroke="var(--chart-baseline)"
            strokeWidth={1}
            strokeDasharray="3,3"
          />
        )}
      </svg>

      {hoverX !== null && (
        <div
          className="chart-tooltip"
          style={{
            left: `${(xScale(hoverX) / VIEW_WIDTH) * 100}%`,
            top: 8,
          }}
        >
          <div className="chart-tooltip-title">{xFormat(hoverX)}</div>
          {series.map((s) => {
            const point = s.points.find((p) => p.x === hoverX);
            if (!point) return null;
            return (
              <div className="chart-tooltip-row" key={s.key}>
                <span className="chart-tooltip-key" style={{ background: s.color }} />
                <span>{s.label}:</span>
                <span className="chart-tooltip-value">{yFormat(point.y)}</span>
              </div>
            );
          })}
        </div>
      )}

      {series.length > 1 && (
        <div className="chart-legend">
          {series.map((s) => (
            <span className="chart-legend-item" key={s.key}>
              <span className="chart-legend-swatch" style={{ background: s.color }} />
              {s.label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
