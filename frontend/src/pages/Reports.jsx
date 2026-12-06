import { useEffect, useState } from "react";
import { api, downloadFile } from "../api";
import { useFarm } from "../context/FarmContext";
import { useApp } from "../context/AppContext";

export default function Reports() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [report, setReport] = useState(null);
  const [history, setHistory] = useState([]);
  const [missing, setMissing] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => {
    if (!farmId) return;
    setBusy(true); setErr("");
    api(`/reports/farm/${farmId}`).then(setReport).catch((e) => setErr(e.message));
    api(`/reports/history/${farmId}`).then((d) => setHistory(d.recommendations)).catch(() => {});
    api(`/farming/missing-data/${farmId}`).then(setMissing).catch(() => {});
    setBusy(false);
  };
  useEffect(() => { load(); }, [farmId]); // eslint-disable-line react-hooks/exhaustive-deps

  const s = report?.summary;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-semibold">{t("generateReport") || "Farm report"}</h1>
          <p className="muted">Everything about {farm?.name} in one view - soil, weather, ML predictions, water and health.</p>
        </div>
        <div className="flex gap-2">
          <button className="btn" onClick={load} disabled={busy}>{busy ? "Building…" : "Refresh"}</button>
          <button className="btn btn-primary" onClick={() => downloadFile(`/reports/farm/${farmId}/export.pdf`, "krushiiq_farm_report.pdf")}>Download PDF</button>
        </div>
      </div>
      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      {s && (
        <section className="grid gap-4 grid-cols-2 lg:grid-cols-5">
          <Card label="Crop" value={s.crop} />
          <Card label="Stage" value={s.stage || "–"} />
          <Card label="Health" value={s.health_score != null ? `${s.health_score}/100` : "–"} />
          <Card label="Irrigation needed" value={s.irrigation_needed == null ? "–" : s.irrigation_needed ? "Yes" : "No"} />
          <Card label="Est. yield" value={s.yield_t_ha ? `${s.yield_t_ha} t/ha` : "–"} />
        </section>
      )}

      {/* Per-farm missing-data & nutrient status */}
      {missing && missing.status && (
        <section className="glass p-5" style={{ borderColor: (missing.status.has_crop === false || missing.status.has_sowing_date === false || missing.status.has_location === false || missing.status.has_soil_reading === false) ? "var(--danger)" : "var(--border)" }}>
          <div className="flex items-center justify-between mb-2">
            <h2 className="display text-lg font-semibold">Missing data & nutrient status</h2>
            <span className="text-xs muted">{missing.status.soil_source}</span>
          </div>
          <div className="flex flex-wrap gap-2 mb-3">
            {missing.status.has_crop === false && <span className="pill text-danger">No crop selected</span>}
            {missing.status.has_sowing_date === false && <span className="pill text-danger">No sowing date</span>}
            {missing.status.has_location === false && <span className="pill text-danger">No location</span>}
            {missing.status.has_soil_reading === false && <span className="pill text-danger">No soil reading</span>}
            {missing.missing_data_alerts?.length > 0 && <span className="pill text-danger">{missing.missing_data_alerts.length} action needed</span>}
            {missing.deficiencies?.length > 0 && <span className="pill text-danger">{missing.deficiencies.length} deficiency warning(s)</span>}
          </div>

          {missing.missing_data_alerts.length > 0 && (
            <div className="border-t pt-3" style={{ borderColor: "var(--border)" }}>
              <h3 className="font-semibold text-sm text-sun">Action needed (data missing or out of range)</h3>
              <ul className="text-sm flex flex-col gap-2 mt-2">
                {missing.missing_data_alerts.map((a, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="dot" style={{ color: a.severity === "high" ? "var(--danger)" : "var(--sun)" }} />
                    <div>
                      <div className="font-semibold">{a.title}</div>
                      <div className="muted text-xs">{a.message}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {missing.deficiencies.length > 0 && (
            <div className="border-t pt-3" style={{ borderColor: "var(--danger)" }}>
              <h3 className="font-semibold text-sm text-danger">Nutrient / pH warnings</h3>
              <ul className="text-sm flex flex-col gap-2 mt-2">
                {missing.deficiencies.map((d, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="dot text-danger" />
                    <div>
                      <div className="font-semibold">{d.title}</div>
                      <div className="muted text-xs">{d.message}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {missing.missing_data_alerts.length === 0 && missing.deficiencies.length === 0 && (
            <div className="text-sm muted">All required soil, crop and location data is available for this farm.</div>
          )}
        </section>
      )}

      {report && (
        <section className="grid gap-6 lg:grid-cols-2">
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Soil insights</h2>
            {report.soil?.latest ? (
              <div className="text-sm flex flex-col gap-1">
                <div>Latest entry: {new Date(report.soil.latest.timestamp).toLocaleString()} ({report.soil.entries_count} total)</div>
                <div>Moisture <strong>{report.soil.latest.soil_moisture}%</strong> · pH <strong>{report.soil.latest.soil_ph}</strong></div>
                <div>N <strong>{report.soil.latest.nitrogen}</strong> · P <strong>{report.soil.latest.phosphorus}</strong> · K <strong>{report.soil.latest.potassium}</strong> mg/kg</div>
                {report.soil.insights && <div className="muted">N {report.soil.insights.nitrogen} · P {report.soil.insights.phosphorus} · K {report.soil.insights.potassium} · pH {report.soil.insights.ph_class}</div>}
              </div>
            ) : <p className="muted">No soil data yet.</p>}
          </div>
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Water</h2>
            <div className="text-sm flex flex-col gap-1">
              {report.water?.estimate && <div>Seasonal plan: <strong>{(report.water.estimate.seasonal_requirement_litres / 1000).toFixed(1)} m³</strong> ({report.water.estimate.seasonal_requirement_mm} mm)</div>}
              {report.water?.usage && <div>Used so far: <strong>{report.water.usage.total_used_litres} L</strong> in {report.water.usage.sessions} sessions</div>}
              {report.water?.usage?.saving_percent != null && (
                <div className={report.water.usage.saving_percent >= 0 ? "text-leaf" : "text-danger"}>
                  {report.water.usage.saving_percent >= 0 ? "Saving" : "Excess"}: {Math.abs(report.water.usage.saving_percent)}% vs plan
                </div>
              )}
            </div>
          </div>
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Weather now</h2>
            <div className="text-sm">
              {report.weather?.current?.temperature}°C · {report.weather?.current?.description} · humidity {report.weather?.current?.humidity}%
            </div>
            <ul className="text-sm mt-2 flex flex-col gap-1">
              {(report.weather?.advisories || []).slice(0, 3).map((a, i) => <li key={i}>• <strong>{a.title}</strong> - {a.message}</li>)}
            </ul>
          </div>
          <div className="glass p-6">
            <h2 className="display text-lg font-semibold mb-3">Recent alerts</h2>
            {(report.alerts || []).length === 0 && <p className="muted text-sm">No alerts.</p>}
            <ul className="text-sm flex flex-col gap-1">
              {(report.alerts || []).slice(0, 6).map((a) => (
                <li key={a.id}><span className={a.severity === "high" ? "text-danger" : "text-sun"}>[{a.severity}]</span> {a.title}</li>
              ))}
            </ul>
          </div>
        </section>
      )}

      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Recommendation history</h2>
        {history.length === 0 && <p className="muted">No recommendations stored yet.</p>}
        <table className="table">
          <thead><tr><th>When</th><th>Type</th><th>Key result</th></tr></thead>
          <tbody>
            {history.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.created_at).toLocaleString()}</td>
                <td className="font-semibold">{r.type}</td>
                <td className="text-sm muted">{summarize(r.type, r.result)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function summarize(type, r) {
  if (!r) return "–";
  if (type === "crop") return `Recommended ${r.recommended_crop} (${Math.round((r.confidence || 0) * 100)}%)`;
  if (type === "irrigation") return r.needs_irrigation ? `${r.irrigation_minutes} min (~${r.water_volume_litres} L)` : "No irrigation needed";
  if (type === "fertilizer") return `Urea ${r.per_acre_kg?.urea} kg, DAP ${r.per_acre_kg?.dap} kg, MOP ${r.per_acre_kg?.mop} kg per acre`;
  if (type === "yield") return `${r.yield_t_ha} t/ha`;
  if (type === "suitability") return `${r.crop_name}: ${r.suitability_score}% - ${r.verdict}`;
  if (String(type).startsWith("ai_")) return (r.text || "").slice(0, 100) + "…";
  return "–";
}

function Card({ label, value }) {
  return (
    <div className="glass p-4">
      <div className="text-xs muted">{label}</div>
      <div className="display text-xl font-semibold mt-1 capitalize">{value}</div>
    </div>
  );
}
