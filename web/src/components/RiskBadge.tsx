import { riskColor } from "../utils";

export function RiskBadge({ label, score }: { label?: string; score?: number }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${riskColor(label)}`}
    >
      {label || "—"}
      {score != null && <span className="opacity-70">· {Math.round(score)}</span>}
    </span>
  );
}
