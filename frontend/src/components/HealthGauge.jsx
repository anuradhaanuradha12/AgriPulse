// Circular crop-health gauge (0-100) with factor list.
export default function HealthGauge({ value, label, factors }) {
  const v = typeof value === "number" ? Math.max(0, Math.min(100, value)) : null;
  const R = 70, C = 2 * Math.PI * R;
  const color = v == null ? "var(--muted)" : v >= 85 ? "var(--leaf)" : v >= 70 ? "#7cb342" :
    v >= 55 ? "var(--sun)" : v >= 35 ? "#ef6c00" : "var(--danger)";
  return (
    <div className="flex flex-col items-center gap-2">
      <svg width={180} height={180} viewBox="0 0 180 180" role="img" aria-label={`Crop health score ${v ?? "-"}`}>
        <circle cx="90" cy="90" r={R} fill="none" stroke="var(--border)" strokeWidth="14" />
        <circle cx="90" cy="90" r={R} fill="none" stroke={color} strokeWidth="14" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C * (1 - (v ?? 0) / 100)}
          transform="rotate(-90 90 90)" style={{ transition: "stroke-dashoffset 1s ease" }} />
        <text x="90" y="86" textAnchor="middle" fontSize="40" fontWeight="700" fill="var(--text)">{v ?? "–"}</text>
        <text x="90" y="112" textAnchor="middle" fontSize="13" fill="var(--muted)">{label || "no data"}</text>
      </svg>
      {factors && factors.length > 0 && (
        <ul className="text-xs muted text-center">
          {factors.slice(0, 3).map((f, i) => <li key={i}>{f}</li>)}
        </ul>
      )}
    </div>
  );
}
