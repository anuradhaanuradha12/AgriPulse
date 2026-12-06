import { useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

export default function Weather() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [w, setW] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!farmId) return;
    api(`/weather/${farmId}`).then(setW).catch((e) => setErr(e.message));
  }, [farmId]);

  if (err) return <div className="glass p-6 text-danger">{err}</div>;
  if (!w) return <div className="muted p-6">Loading weather…</div>;
  const cur = w.current;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Weather</h1>
        <p className="muted">{w.address} · {cur.source}</p>
      </div>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="glass p-6">
          <div className="flex items-center gap-6">
            <div className="display text-6xl font-semibold">{cur.temperature}°</div>
            <div>
              <div className="text-lg font-semibold">{cur.description}</div>
              <div className="muted text-sm">Feels like {cur.feels_like}°C · {cur.temp_min}° / {cur.temp_max}°</div>
              <div className="muted text-sm">💨 {cur.wind_speed_kmh} km/h · ☁️ {cur.clouds}% · {cur.pressure_hpa} hPa</div>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-4 mt-6 text-center">
            <Metric label="Humidity" value={`${cur.humidity}%`} />
            <Metric label="Rain status" value={cur.rain_status} />
            <Metric label="Cloud cover" value={`${cur.clouds}%`} />
          </div>
        </div>

        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">5-day forecast</h2>
          <div className="flex flex-col gap-2">
            {(w.forecast || []).map((f, i) => (
              <div key={i} className="flex items-center justify-between border-b pb-2 text-sm" style={{ borderColor: "var(--border)" }}>
                <span className="font-semibold w-14">{f.day || f.date}</span>
                <span className="flex-1">{f.description}</span>
                <span className="text-water w-16 text-right">🌧 {f.rain_prob}%</span>
                <span className="w-20 text-right">{f.temp_min}° / {f.temp_max}°</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Agricultural advisories</h2>
        {(w.advisories || []).length === 0 && <p className="muted">No special advisories right now.</p>}
        <div className="flex flex-col gap-3">
          {(w.advisories || []).map((a, i) => (
            <div key={i} className="border-l-4 pl-4 py-1" style={{ borderColor: a.level === "warning" ? "var(--danger)" : a.level === "good" ? "var(--leaf)" : "var(--sun)" }}>
              <div className="font-semibold text-sm">{a.title}</div>
              <div className="text-sm muted">{a.message}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function Metric({ label, value }) {
  return (
    <div className="glass p-3">
      <div className="text-xs muted">{label}</div>
      <div className="font-semibold mt-1">{value}</div>
    </div>
  );
}
