/**
 * Click-to-draw polygon sketch on a normalised 0-100 grid.
 * Used to outline a plot boundary; the same component renders the saved shape
 * read-only as a table thumbnail.
 */
export default function PlotSketch({ points = [], onChange, height = 240, readOnly = false, label }) {
  const addPoint = (e) => {
    if (readOnly) return;
    const box = e.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(100, ((e.clientX - box.left) / box.width) * 100));
    const y = Math.max(0, Math.min(100, ((e.clientY - box.top) / box.height) * 100));
    onChange([...points, [Math.round(x * 10) / 10, Math.round(y * 10) / 10]]);
  };

  const polygon = points.map((p) => p.join(",")).join(" ");

  return (
    <div className="flex flex-col gap-2">
      {label && <div className="text-xs muted uppercase tracking-wide">{label}</div>}
      <svg
        role={readOnly ? "img" : "application"}
        aria-label={readOnly ? "Plot boundary" : "Click to add boundary corners"}
        viewBox="0 0 100 100"
        onClick={addPoint}
        style={{
          width: "100%",
          maxWidth: height,
          aspectRatio: "1 / 1",
          cursor: readOnly ? "default" : "crosshair",
          background: "rgba(255,255,255,0.03)",
          borderRadius: 12,
          border: "1px solid var(--border, rgba(255,255,255,0.12))",
        }}
      >
        {[20, 40, 60, 80].map((v) => (
          <g key={v} stroke="rgba(255,255,255,0.08)" strokeWidth="0.4">
            <line x1={v} y1="0" x2={v} y2="100" />
            <line x1="0" y1={v} x2="100" y2={v} />
          </g>
        ))}
        {points.length >= 3 && (
          <polygon points={polygon} fill="rgba(74,222,128,0.18)" stroke="var(--leaf, #4ade80)" strokeWidth="0.9" />
        )}
        {points.length === 2 && (
          <polyline points={polygon} fill="none" stroke="var(--leaf, #4ade80)" strokeWidth="0.9" strokeDasharray="2 2" />
        )}
        {points.map((p, i) => (
          <circle key={i} cx={p[0]} cy={p[1]} r={readOnly ? 1.6 : 1.9} fill="var(--leaf, #4ade80)" />
        ))}
      </svg>
      {!readOnly && (
        <div className="flex flex-wrap items-center gap-2 text-xs muted">
          <span>{points.length} corner{points.length === 1 ? "" : "s"}</span>
          <button type="button" className="btn btn-sm" onClick={() => onChange(points.slice(0, -1))} disabled={!points.length}>Undo</button>
          <button type="button" className="btn btn-sm" onClick={() => onChange([])} disabled={!points.length}>Clear</button>
        </div>
      )}
    </div>
  );
}
