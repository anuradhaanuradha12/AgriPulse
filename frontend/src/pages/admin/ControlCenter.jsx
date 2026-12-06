import { useEffect, useState } from "react";
import { api } from "../../api";
import { getSocket, subscribeAdmin } from "../../socket";

const TEXTURE_COLORS = ["var(--leaf)", "var(--water)", "var(--sun)", "var(--soil)", "var(--danger)", "#a78bfa", "#f472b6"];

export default function ControlCenter() {
  const [stats, setStats] = useState(null);
  const [feed, setFeed] = useState([]);
  const [err, setErr] = useState("");
  const [seedMsg, setSeedMsg] = useState("");
  const [seedBusy, setSeedBusy] = useState(false);

  useEffect(() => {
    const load = () => api("/admin/stats").then(setStats).catch((e) => setErr(e.message));
    load();
    const id = setInterval(load, 15000);
    subscribeAdmin();
    const s = getSocket();
    const on = (f) => setFeed((l) => [f, ...l].slice(0, 12));
    s.on("soil_admin", on);
    return () => { clearInterval(id); s.off("soil_admin", on); };
  }, []);

  const seedDemo = () => {
    setSeedBusy(true); setSeedMsg("");
    api("/admin/seed-demo", { method: "POST", body: "{}" })
      .then((r) => setSeedMsg(`Loaded demo data: ${r.seeded} farmer(s) with full example records.`))
      .catch((e) => setSeedMsg(e.message))
      .finally(() => setSeedBusy(false));
  };

  if (err) return <div className="glass p-6 text-danger">{err}</div>;
  if (!stats) return <div className="muted">Loading cooperative data…</div>;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div className="flex flex-col">
            <h1 className="display text-3xl font-semibold">Control center</h1>
            <p className="muted">Everything happening across the cooperative's farms right now.</p>
          </div>
          {stats && (
            <button onClick={seedDemo} disabled={seedBusy} className="glass px-4 py-2 text-sm rounded-lg cursor-pointer transition">
              {seedBusy ? "Loading…" : seedMsg ? seedMsg : "Load demo data for presentation"}
            </button>
          )}
        </div>
      </div>

      <section className="grid gap-4 grid-cols-2 lg:grid-cols-4">
        <Metric label="Active farmers" value={stats.total_farmers} sub={`${stats.total_farms} farms`} />
        <Metric label="Soil entries" value={stats.soil_entries} sub={`${stats.activities_logged} activities · ${stats.water_logs} water logs`} />
        <Metric label="Farms with low nutrients" value={stats.farms_with_low_nutrients} sub={`${stats.unread_alerts} unread alerts`} danger={stats.farms_with_low_nutrients > 0} />
        <Metric label="Health analyses" value={stats.health_checks} sub={`${stats.farms_with_location} farms geolocated`} />
      </section>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold">Farm locations and soil texture</h2>
          <CoordinateGrid points={stats.farm_locations} />
        </div>
        <div className="flex flex-col gap-6">
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Crop distribution</h2>
            {Object.keys(stats.crop_distribution || {}).length === 0 && <p className="muted text-sm">No crops set yet.</p>}
            <div className="flex flex-col gap-2">
              {Object.entries(stats.crop_distribution || {}).map(([crop, count]) => (
                <div key={crop} className="flex items-center gap-3 text-sm">
                  <span className="w-28 capitalize">{crop}</span>
                  <div className="flex-1 h-2 rounded-full" style={{ background: "var(--border)" }}>
                    <div className="h-2 rounded-full" style={{ width: `${(count / Math.max(1, stats.total_farms)) * 100}%`, background: "var(--leaf)" }} />
                  </div>
                  <span className="w-6 text-right">{count}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Live soil-entry feed</h2>
            {feed.length === 0 && <p className="muted text-sm">Waiting for farmer entries…</p>}
            <ul className="flex flex-col gap-2 text-sm">
              {feed.map((f) => (
                <li key={f.id} className="flex justify-between gap-3 border-b pb-2" style={{ borderColor: "var(--border)" }}>
                  <span className="truncate">pH {f.soil_ph ?? "–"} <span className="muted text-xs">{new Date(f.timestamp).toLocaleTimeString()}</span></span>
                  <span className="whitespace-nowrap"><span className="text-water">{f.soil_moisture}%</span> <span className="muted">N{f.nitrogen?.toFixed?.(0)}</span></span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}

function Metric({ label, value, sub, danger }) {
  return (
    <div className="glass p-5">
      <div className="text-sm muted">{label}</div>
      <div className="display text-3xl font-semibold mt-1" style={danger ? { color: "var(--danger)" } : undefined}>{value}</div>
      <div className="text-xs muted mt-1">{sub}</div>
    </div>
  );
}

function CoordinateGrid({ points }) {
  if (!points.length) return <p className="muted mt-4 text-sm">No farms have set a location yet. Farmers do this from their soil profile page.</p>;
  const lats = points.map((p) => p.latitude), lons = points.map((p) => p.longitude);
  const pad = 0.5;
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats) - pad, Math.max(...lats) + pad, Math.min(...lons) - pad, Math.max(...lons) + pad];
  const W = 640, H = 360, m = 40;
  const x = (lon) => m + ((lon - minLon) / (maxLon - minLon)) * (W - 2 * m);
  const y = (lat) => H - m - ((lat - minLat) / (maxLat - minLat)) * (H - 2 * m);
  const textures = [...new Set(points.map((p) => p.texture || p.soil_type || "Unknown"))];
  const color = (t) => TEXTURE_COLORS[textures.indexOf(t || "Unknown") % TEXTURE_COLORS.length];
  const gridLines = 5;

  return (
    <div>
      <div className="scroll-x">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[480px]" role="img" aria-label="Farm coordinate grid">
          {Array.from({ length: gridLines + 1 }).map((_, i) => {
            const lat = minLat + (i / gridLines) * (maxLat - minLat);
            const lon = minLon + (i / gridLines) * (maxLon - minLon);
            return (
              <g key={i}>
                <line x1={m} x2={W - m} y1={y(lat)} y2={y(lat)} stroke="var(--border)" />
                <line y1={m} y2={H - m} x1={x(lon)} x2={x(lon)} stroke="var(--border)" />
                <text x={m - 6} y={y(lat) + 3} fontSize="10" textAnchor="end" fill="var(--muted)">{lat.toFixed(1)}°</text>
                <text x={x(lon)} y={H - m + 14} fontSize="10" textAnchor="middle" fill="var(--muted)">{lon.toFixed(1)}°</text>
              </g>
            );
          })}
          {points.map((p) => (
            <g key={p.farm_id}>
              <circle cx={x(p.longitude)} cy={y(p.latitude)} r="14" fill={color(p.texture)} opacity="0.18" />
              <circle cx={x(p.longitude)} cy={y(p.latitude)} r="6" fill={color(p.texture)} style={{ filter: `drop-shadow(0 0 5px ${color(p.texture)})` }}>
                <title>{`${p.farm_name} (${p.farmer})\n${p.address}\n${p.latitude.toFixed(4)}, ${p.longitude.toFixed(4)}\n${p.texture || p.soil_type}`}</title>
              </circle>
              <text x={x(p.longitude) + 10} y={y(p.latitude) - 9} fontSize="11" fill="var(--text)">{p.farmer}</text>
            </g>
          ))}
        </svg>
      </div>
      <div className="flex flex-wrap gap-4 text-sm mt-2">
        {textures.map((t) => <span key={t}><span className="dot mr-1.5" style={{ color: color(t) }} />{t}</span>)}
      </div>
    </div>
  );
}
