import { useEffect, useRef, useState } from "react";

// Scrolling real-time SVG line chart (spec 2.3). Each new WebSocket frame shifts the chart left.
export default function LineChart({ data, series, height = 220, unit = "" }) {
  const wrap = useRef(null);
  const [width, setWidth] = useState(600);

  useEffect(() => {
    if (!wrap.current) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(260, e.contentRect.width)));
    ro.observe(wrap.current);
    return () => ro.disconnect();
  }, []);

  const pad = { l: 40, r: 14, t: 14, b: 26 };
  const w = width - pad.l - pad.r;
  const h = height - pad.t - pad.b;
  const values = data.flatMap((d) => series.map((s) => d[s.key])).filter((v) => typeof v === "number");

  if (data.length < 2 || values.length === 0) {
    return <div ref={wrap} style={{ height }} className="flex items-center justify-center muted text-sm">Waiting for sensor readings…</div>;
  }

  let min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  min -= span * 0.15; max += span * 0.15;
  const x = (i) => pad.l + (i / (data.length - 1)) * w;
  const y = (v) => pad.t + h - ((v - min) / (max - min)) * h;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => min + f * (max - min));
  const timeLabel = (d) => d?.timestamp ? new Date(d.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";

  return (
    <div ref={wrap} className="w-full">
      <svg width={width} height={height} role="img" aria-label={`Live chart of ${series.map((s) => s.label).join(", ")}`}>
        {ticks.map((tv, i) => (
          <g key={i}>
            <line x1={pad.l} x2={width - pad.r} y1={y(tv)} y2={y(tv)} stroke="var(--border)" strokeDasharray="3 5" />
            <text x={pad.l - 6} y={y(tv) + 4} textAnchor="end" fontSize="10" fill="var(--muted)">{tv.toFixed(max - min < 8 ? 1 : 0)}</text>
          </g>
        ))}
        {series.map((s) => {
          const pts = data.map((d, i) => (typeof d[s.key] === "number" ? [x(i), y(d[s.key])] : null)).filter(Boolean);
          const path = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
          const area = `${path} L${pts[pts.length - 1][0]},${pad.t + h} L${pts[0][0]},${pad.t + h} Z`;
          const last = pts[pts.length - 1];
          return (
            <g key={s.key}>
              {series.length === 1 && <path d={area} fill={s.color} opacity="0.1" />}
              <path d={path} fill="none" stroke={s.color} strokeWidth="2.2" strokeLinejoin="round"
                style={{ filter: `drop-shadow(0 0 4px ${s.color})` }} />
              <circle cx={last[0]} cy={last[1]} r="4" fill={s.color} />
            </g>
          );
        })}
        <text x={pad.l} y={height - 6} fontSize="10" fill="var(--muted)">{timeLabel(data[0])}</text>
        <text x={width - pad.r} y={height - 6} fontSize="10" fill="var(--muted)" textAnchor="end">{timeLabel(data[data.length - 1])}</text>
      </svg>
      <div className="flex flex-wrap gap-4 text-xs mt-1 pl-10">
        {series.map((s) => {
          const lastVal = data[data.length - 1]?.[s.key];
          return (
            <span key={s.key} className="flex items-center gap-1.5">
              <span className="dot" style={{ color: s.color }} />
              <span className="muted">{s.label}</span>
              <strong>{typeof lastVal === "number" ? lastVal.toFixed(1) : "–"}{unit}</strong>
            </span>
          );
        })}
      </div>
    </div>
  );
}
