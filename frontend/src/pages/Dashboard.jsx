import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { getSocket, subscribeFarm } from "../socket";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";
import LineChart from "../components/LineChart";
import HealthGauge from "../components/HealthGauge";

const NPK_LIMITS = { nitrogen: 40, phosphorus: 28, potassium: 100 };

export default function Dashboard() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [entries, setEntries] = useState([]);
  const [latest, setLatest] = useState(null);
  const [insights, setInsights] = useState(null);
  const [crop, setCrop] = useState(null);
  const [irr, setIrr] = useState(null);
  const [score, setScore] = useState(null);
  const [recs, setRecs] = useState([]);
  const [weather, setWeather] = useState(null);
  const [mlErr, setMlErr] = useState("");
  const [missing, setMissing] = useState(null);

  const load = useCallback(async () => {
    if (!farmId) return;
    try {
      const [hist, lat, rec, w] = await Promise.all([
        api(`/soil/data/${farmId}?limit=60`),
        api(`/soil/data/${farmId}/latest`),
        api(`/reports/personal/${farmId}`),
        api(`/weather/${farmId}`),
      ]);
      setEntries(hist.entries || []);
      setLatest(lat.entry);
      setInsights(lat.insights);
      setRecs(rec.recommendations || []);
      setWeather(w);
      try {
        const m = await api(`/farming/missing-data/${farmId}`);
        setMissing(m);
      } catch (e) { /* non-blocking */ }

      setMlErr("");
      // health score + ML predictions
      api(`/crop-health/score/${farmId}`).then((d) => setScore(d.score)).catch(() => {});
      Promise.all([
        api("/crops/recommend", { method: "POST", body: { farm_id: farmId } }),
        api("/irrigation/predict", { method: "POST", body: { farm_id: farmId } }),
      ]).then(([c, i]) => { setCrop(c); setIrr(i); }).catch((e) => setMlErr(e.message));
    } catch (e) { setMlErr(e.message); }
  }, [farmId]);

  useEffect(() => { setLatest(null); setCrop(null); setIrr(null); load(); }, [farmId, load]);

  // Live updates when soil entries arrive over WebSocket
  useEffect(() => {
    if (!farmId) return;
    subscribeFarm(farmId);
    const s = getSocket();
    const onEntry = () => load();
    const onAlert = () => load();
    s.on(`soil_${farmId}`, onEntry);
    s.on(`alerts_${farmId}`, onAlert);
    return () => { s.off(`soil_${farmId}`, onEntry); s.off(`alerts_${farmId}`, onAlert); };
  }, [farmId, load]);

  const series = useMemo(() => entries.slice(-40), [entries]);

  if (!farm) return <Empty />;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end gap-4 justify-between">
        <div>
          <h1 className="display text-3xl font-semibold">{farm.name}</h1>
          <p className="muted">
            {farm.address || "Location not set yet"}{farm.crop ? `, growing ${farm.crop}` : ""}
            {farm.area_acres ? ` · ${farm.area_acres} acres` : ""}
          </p>
        </div>
        {weather && (
          <div className="glass px-4 py-3 flex items-center gap-4">
            <div className="display text-2xl font-semibold">{weather.current.temperature}°C</div>
            <div className="text-sm">
              <div>{weather.current.description}</div>
              <div className="muted text-xs">Humidity {weather.current.humidity}% · Rain {weather.current.rain_prob_next != null ? weather.current.rain_prob_next + "%" : weather.current.rain_status}</div>
            </div>
          </div>
        )}
      </div>

      {mlErr && <div className="glass p-3 text-sm text-danger" role="alert">{mlErr}</div>}

      {!latest && (
        <div className="glass p-4 flex flex-wrap items-center justify-between gap-3" style={{ borderColor: "var(--sun)" }}>
          <span>No soil data yet. Enter your first soil reading to unlock recommendations.</span>
          <Link to="/soil" className="btn btn-sm">{t("soil")}</Link>
        </div>
      )}

      {/* Missing-data summary */}
      {missing && missing.status && (
        <section className="glass p-4" style={{ borderColor: (missing.status.has_crop === false || missing.status.has_sowing_date === false || missing.status.has_location === false || missing.status.has_soil_reading === false) ? "var(--danger)" : "var(--border)" }}>
          <div className="flex items-center justify-between mb-2">
            <h2 className="font-semibold text-sm">Missing data check</h2>
            <span className="text-xs muted">{missing.status.soil_source}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {missing.status.has_crop === false && <span className="pill text-danger">No crop selected</span>}
            {missing.status.has_sowing_date === false && <span className="pill text-danger">No sowing date</span>}
            {missing.status.has_location === false && <span className="pill text-danger">No location</span>}
            {missing.status.has_soil_reading === false && <span className="pill text-danger">No soil reading</span>}
            {missing.missing_data_alerts?.length > 0 && <span className="pill text-danger">{missing.missing_data_alerts.length} action needed</span>}
          </div>
        </section>
      )}

      {/* KPI tiles */}
      <section className="grid gap-4 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
        <Tile label={t("soil_moisture")} value={fmt(latest?.soil_moisture)} unit="%" />
        <Tile label={t("soil_ph")} value={fmt(latest?.soil_ph, 2)} warn={insights?.ph_class === "Acidic" || insights?.ph_class === "Alkaline"} />
        <Tile label="Nitrogen (N)" value={fmt(latest?.nitrogen, 0)} unit="mg/kg" warn={latest?.nitrogen < NPK_LIMITS.nitrogen} />
        <Tile label="Phosphorus (P)" value={fmt(latest?.phosphorus, 0)} unit="mg/kg" warn={latest?.phosphorus < NPK_LIMITS.phosphorus} />
        <Tile label="Potassium (K)" value={fmt(latest?.potassium, 0)} unit="mg/kg" warn={latest?.potassium < NPK_LIMITS.potassium} />
        <Tile label="Crop health" value={score ? String(score.score) : "–"} unit={score ? score.label : ""} />
      </section>

      {/* Charts + gauge */}
      <section className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">{t("soil_moisture")} & nutrients trend</h2>
          <LineChart data={series} unit="" series={[
            { key: "soil_moisture", label: t("soil_moisture") + " %", color: "var(--water)" },
            { key: "nitrogen", label: "N", color: "var(--leaf)" },
            { key: "soil_ph", label: "pH", color: "var(--sun)" },
          ]} />
        </div>
        <div className="glass p-6 flex flex-col items-center justify-center gap-2">
          <h2 className="display text-lg font-semibold">Crop health score</h2>
          <HealthGauge value={score?.score ?? null} label={score?.label} factors={score?.factors} />
        </div>
      </section>

      {/* ML results */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">{t("bestCrop")}</h2>
          {crop ? (
            <div>
              <div className="display text-4xl font-semibold capitalize text-leaf">{crop.recommended_crop}</div>
              <div className="muted text-sm">{Math.round(crop.confidence * 100)}% match · top alternatives</div>
              <div className="mt-4 flex flex-col gap-2">
                {crop.alternatives.slice(1).map((a) => (
                  <div key={a.crop} className="flex items-center gap-3 text-sm">
                    <span className="w-24 capitalize">{a.crop}</span>
                    <div className="flex-1 h-2 rounded-full" style={{ background: "var(--border)" }}>
                      <div className="h-2 rounded-full" style={{ width: `${a.probability * 100}%`, background: "var(--leaf)" }} />
                    </div>
                    <span className="w-10 text-right">{Math.round(a.probability * 100)}%</span>
                  </div>
                ))}
              </div>
              <Link to="/crops" className="btn btn-sm mt-4">Suitability & fertilizer →</Link>
            </div>
          ) : <p className="muted">Waiting for soil data.</p>}
        </div>

        <div className="glass p-6">
          <h2 className="display text-lg font-semibold">{t("irrigationPlan")}</h2>
          {irr ? (
            <div className="mt-4">
              {irr.needs_irrigation ? (
                <>
                  <div className="display text-4xl font-semibold text-water">{irr.irrigation_minutes} min</div>
                  <div className="muted text-sm">about {irr.water_volume_litres} L to reach {irr.target_moisture}% moisture</div>
                </>
              ) : (
                <>
                  <div className="display text-3xl font-semibold text-leaf">No watering needed</div>
                  <div className="muted text-sm">{irr.skipped_due_to_rain ? "Rain reported or expected." : `Moisture is at or above the ${irr.target_moisture}% target.`}</div>
                </>
              )}
              <Link to="/irrigation" className="btn btn-sm mt-4">Schedule & water usage →</Link>
            </div>
          ) : <p className="muted">Waiting for soil data.</p>}
        </div>
      </section>

      {/* AI recommendations */}
      <section className="glass p-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="display text-lg font-semibold">AI recommendations for your farm</h2>
          <Link to="/reports" className="btn btn-sm">Full report →</Link>
        </div>
        {recs.length === 0 && <p className="muted">Recommendations appear after your first soil entry.</p>}
        <ul className="flex flex-col gap-2">
          {recs.map((r, i) => (
            <li key={i} className="flex gap-3 items-start border-b pb-2" style={{ borderColor: "var(--border)" }}>
              <span className="text-xl leading-none mt-0.5">{r.icon}</span>
              <div>
                <div className="font-semibold text-sm">{r.title}
                  <span className={`pill ml-2 ${r.priority === "high" ? "text-danger" : r.priority === "medium" ? "text-sun" : "muted"}`}>{r.priority}</span>
                </div>
                <div className="text-sm muted">{r.message}</div>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function fmt(v, d = 1) { return typeof v === "number" ? v.toFixed(d) : "–"; }

function Tile({ label, value, unit, warn, sub }) {
  return (
    <div className="glass p-4" style={warn ? { borderColor: "var(--danger)" } : undefined}>
      <div className="text-xs muted">{label}</div>
      <div className="display text-2xl font-semibold mt-1" style={warn ? { color: "var(--danger)" } : undefined}>
        {value}<span className="text-sm muted font-normal"> {unit}</span>
      </div>
      {warn && <div className="text-xs text-danger">Out of range</div>}
      {sub && <div className="text-xs muted">{sub}</div>}
    </div>
  );
}

function Empty() {
  return <div className="glass p-8 muted">No farm to show yet. Each farmer gets a farm automatically when they register.</div>;
}
