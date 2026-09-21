import "./chartTokens.css";
import "./charts.css";

interface ScoreGaugeProps {
  score: number; // 0-100
  verdict: string; // "pass_excellent" | "pass_good" | "warning" | "fail" | "critical" | "not_assessed"
  label?: string; // human verdict text, e.g. "Warning" — defaults to a title-cased verdict
}

// 270deg sweep starting at the 7:30 position (135deg) going clockwise to 4:30
// (45deg), leaving a 90deg gap at the bottom — same footprint as Lighthouse's own
// circular score gauge, which this framework has been modeled on from the start.
const START_ANGLE = 135;
const SWEEP = 270;
const RADIUS = 80;
const CENTER = 100;
const STROKE = 14;

function polarToCartesian(angleDeg: number): [number, number] {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return [CENTER + RADIUS * Math.cos(rad), CENTER + RADIUS * Math.sin(rad)];
}

function describeArc(startAngle: number, endAngle: number): string {
  const [startX, startY] = polarToCartesian(startAngle);
  const [endX, endY] = polarToCartesian(endAngle);
  const largeArc = endAngle - startAngle <= 180 ? 0 : 1;
  return `M ${startX.toFixed(2)} ${startY.toFixed(2)} A ${RADIUS} ${RADIUS} 0 ${largeArc} 1 ${endX.toFixed(2)} ${endY.toFixed(2)}`;
}

function defaultLabel(verdict: string): string {
  return verdict
    .replace(/^pass_/, "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ScoreGauge({ score, verdict, label }: ScoreGaugeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const filledSweep = (clamped / 100) * SWEEP;

  return (
    <div className={`score-gauge verdict-${verdict}`}>
      <svg viewBox="0 0 200 200" className="score-gauge-svg" role="img" aria-label={`Score ${clamped.toFixed(0)} out of 100, ${label ?? defaultLabel(verdict)}`}>
        <path
          d={describeArc(START_ANGLE, START_ANGLE + SWEEP)}
          fill="none"
          stroke="var(--border)"
          strokeWidth={STROKE}
          strokeLinecap="round"
        />
        {filledSweep > 0 && (
          <path
            d={describeArc(START_ANGLE, START_ANGLE + filledSweep)}
            fill="none"
            stroke="var(--verdict-color)"
            strokeWidth={STROKE}
            strokeLinecap="round"
          />
        )}
        <text x={CENTER} y={CENTER - 4} textAnchor="middle" className="score-gauge-value">
          {clamped.toFixed(0)}
        </text>
        <text x={CENTER} y={CENTER + 20} textAnchor="middle" className="score-gauge-max">
          / 100
        </text>
      </svg>
      <span className="score-gauge-label">{label ?? defaultLabel(verdict)}</span>
    </div>
  );
}
