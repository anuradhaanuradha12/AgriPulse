import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

// Same flow assumption the backend cost estimator uses (DEFAULT_FLOW_LPH).
const FLOW_LPH = 25000;

export default function Irrigation() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [pred, setPred] = useState(null);
  const [sched, setSched] = useState(null);
  const [req, setReq] = useState(null);
  const [logs, setLogs] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [form, setForm] = useState({ date: "", litres: "", hours: "", source: "pump", notes: "" });
  const [costForm, setCostForm] = useState({
    litres: "", hours: "", pump_hp: 5, energy_source: "electric", tariff_per_kwh: 6.5, diesel_price_per_litre: 92,
  });
  const [cost, setCost] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!farmId) return;
    setBusy(true);
    try {
      const [p, l, a] = await Promise.all([
        api("/irrigation/predict", { method: "POST", body: { farm_id: farmId } }),
        api(`/irrigation/water-logs/${farmId}`),
        api(`/irrigation/water-analysis/${farmId}`),
      ]);
      setPred(p); setLogs(l.logs); setAnalysis(a);
      setReq(await api("/irrigation/requirement", { method: "POST", body: { farm_id: farmId } }).catch(() => null));
    } catch (e) { setMsg(e.message); } finally { setBusy(false); }
  }, [farmId]);

  useEffect(() => { load(); }, [load]);

  const genSchedule = async () => {
    setBusy(true); setMsg("");
    try { setSched(await api("/irrigation/schedule", { method: "POST", body: { farm_id: farmId } })); }
    catch (e) { setMsg(e.message); } finally { setBusy(false); }
  };

  const addLog = async (e) => {
    e.preventDefault(); setMsg("");
    const hours = Number(form.hours);
    if (!hours || hours <= 0) {
      setMsg("Enter the pump hours so the water volume can be worked out.");
      return;
    }
    try {
      await api(`/irrigation/water-logs/${farmId}`, {
        method: "POST",
        body: { ...form, litres: Math.round(hours * FLOW_LPH), hours, date: form.date || undefined },
      });
      setForm({ date: "", litres: "", hours: "", source: "pump", notes: "" });
      load();
    } catch (e2) { setMsg(e2.message); }
  };

  const delLog = async (id) => { await api(`/irrigation/water-logs/${farmId}/${id}`, { method: "DELETE" }); load(); };

  const estimateCost = async (e) => {
    e.preventDefault(); setMsg("");
    try {
      setCost(await api("/irrigation/cost", { method: "POST", body: { ...costForm, farm_id: farmId } }));
    } catch (e2) { setMsg(e2.message); }
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">{t("irrigationPlan")}</h1>
        <p className="muted">ML irrigation prediction, smart schedules and water-usage tracking for {farm?.name}.</p>
      </div>
      {msg && <div className="glass p-3 text-sm text-danger" role="alert">{msg}</div>}

      <section className="grid gap-6 lg:grid-cols-3">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold">Irrigation needed now?</h2>
          {pred ? (
            <div className="mt-3">
              {pred.needs_irrigation ? (
                <>
                  <div className="display text-4xl font-semibold text-water">{pred.irrigation_minutes} min</div>
                  <div className="muted text-sm">≈ {pred.water_volume_litres} litres to reach {pred.target_moisture}% moisture</div>
                </>
              ) : (
                <>
                  <div className="display text-2xl font-semibold text-leaf">No watering needed</div>
                  <div className="muted text-sm">{pred.skipped_due_to_rain ? "Rain reported or expected." : `Moisture ≥ ${pred.target_moisture}% target.`}</div>
                </>
              )}
            </div>
          ) : <p className="muted">Enter soil data first.</p>}
        </div>

        <div className="glass p-6">
          <h2 className="display text-lg font-semibold">Seasonal requirement</h2>
          {req ? (
            <div className="mt-3">
              <div className="display text-3xl font-semibold text-water">{(req.seasonal_requirement_litres / 1000).toFixed(1)} m³</div>
              <div className="muted text-sm">{req.seasonal_requirement_mm} mm · ~{req.daily_average_litres} L/day · {req.reference}</div>
            </div>
          ) : <p className="muted">Set a crop on the farm first.</p>}
        </div>

        <div className="glass p-6">
          <h2 className="display text-lg font-semibold">Water saving</h2>
          {analysis ? (
            <div className="mt-3">
              <div className="display text-3xl font-semibold" style={{ color: (analysis.saving_percent ?? 0) >= 0 ? "var(--leaf)" : "var(--danger)" }}>
                {analysis.saving_percent != null ? `${analysis.saving_percent}%` : "–"}
              </div>
              <div className="muted text-sm">{analysis.sessions} sessions · {analysis.total_used_litres} L used vs {analysis.optimized_estimate_litres ?? "–"} L plan</div>
              {analysis.verdict && <div className="text-sm mt-1">{analysis.verdict}</div>}
            </div>
          ) : <p className="muted">No water logs yet.</p>}
        </div>
      </section>

      <section className="glass p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 className="display text-lg font-semibold">Smart irrigation schedule</h2>
          <button className="btn btn-primary" onClick={genSchedule} disabled={busy}>Generate schedule</button>
        </div>
        {!sched && <p className="muted text-sm">Generate a season-long irrigation schedule based on crop, soil texture and irrigation method.</p>}
        {sched && (
          <>
            <p className="muted text-sm mb-2">{sched.crop} · {sched.method} · {sched.area_acres} acres · every {sched.interval_days} days · {sched.daily_water_need_mm} mm/day</p>
            <div className="overflow-x-auto" style={{ maxHeight: 380 }}>
              <table className="table">
                <thead><tr><th>Date</th><th>Day</th><th>Stage</th><th>Litres</th><th>Minutes</th><th>Preferred time</th></tr></thead>
                <tbody>
                  {sched.sessions.map((s, i) => (
                    <tr key={i}><td>{s.date}</td><td>{s.days_after_sowing}</td><td>{s.stage}</td>
                      <td>{s.recommended_litres}</td><td>{s.duration_minutes}</td><td className="text-sm muted">{s.preferred_time}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      <section className="glass p-6">
        <h2 className="display text-lg font-semibold">Irrigation cost estimator</h2>
        <p className="muted text-sm mb-4">Estimate what one watering session costs in electricity, diesel or solar.</p>
        <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 items-end" onSubmit={estimateCost}>
          <label className="field">Water volume (litres)
            <input className="input" type="number" min="0" value={costForm.litres}
              placeholder={analysis?.total_used_litres ? String(analysis.total_used_litres) : "e.g. 30000"}
              onChange={(e) => setCostForm({ ...costForm, litres: e.target.value })} />
          </label>
          <label className="field">Pump runtime (hours, optional)
            <input className="input" type="number" min="0" step="0.5" value={costForm.hours}
              onChange={(e) => setCostForm({ ...costForm, hours: e.target.value })} />
          </label>
          <label className="field">Pump size (HP)
            <input className="input" type="number" min="0.5" step="0.5" value={costForm.pump_hp}
              onChange={(e) => setCostForm({ ...costForm, pump_hp: e.target.value })} />
          </label>
          <label className="field">Energy source
            <select className="input" value={costForm.energy_source}
              onChange={(e) => setCostForm({ ...costForm, energy_source: e.target.value })}>
              <option value="electric">Electricity</option>
              <option value="diesel">Diesel pump</option>
              <option value="solar">Solar pump</option>
            </select>
          </label>
          {costForm.energy_source === "electric" && (
            <label className="field">Tariff (₹ per kWh)
              <input className="input" type="number" min="0" step="0.1" value={costForm.tariff_per_kwh}
                onChange={(e) => setCostForm({ ...costForm, tariff_per_kwh: e.target.value })} />
            </label>
          )}
          {costForm.energy_source === "diesel" && (
            <label className="field">Diesel price (₹ per litre)
              <input className="input" type="number" min="0" step="0.5" value={costForm.diesel_price_per_litre}
                onChange={(e) => setCostForm({ ...costForm, diesel_price_per_litre: e.target.value })} />
            </label>
          )}
          <button className="btn btn-primary">Estimate cost</button>
        </form>

        {cost && (
          <div className="mt-5 grid gap-4 sm:grid-cols-3">
            <div>
              <div className="text-xs muted uppercase tracking-wide">Total cost</div>
              <div className="display text-2xl font-semibold text-water">₹{cost.total_cost.toLocaleString("en-IN")}</div>
              <div className="text-xs muted">for {cost.litres.toLocaleString("en-IN")} L over {cost.hours} h</div>
            </div>
            <div>
              <div className="text-xs muted uppercase tracking-wide">Per 1,000 litres</div>
              <div className="display text-2xl font-semibold">₹{cost.cost_per_1000_litres}</div>
              <div className="text-xs muted">{cost.energy_label} · {cost.pump_kw} kW · {cost.energy_kwh} kWh</div>
            </div>
            <div>
              <div className="text-xs muted uppercase tracking-wide">Assumptions</div>
              <ul className="text-xs muted list-disc pl-4">
                {cost.assumptions.map((a, i) => <li key={i}>{a}</li>)}
              </ul>
            </div>
          </div>
        )}
      </section>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <form className="glass p-6 flex flex-col gap-3" onSubmit={addLog}>
          <h2 className="display text-lg font-semibold">Record water usage</h2>
          <label className="field">Date<input className="input" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
          <label className="field">Pump hours<input className="input" type="number" min="0" step="0.5" required value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} /></label>
          {Number(form.hours) > 0 && (
            <p className="text-xs muted">
              About <strong>{Math.round(Number(form.hours) * FLOW_LPH).toLocaleString("en-IN")} L</strong> at the
              standard {FLOW_LPH.toLocaleString("en-IN")} L/h pump flow. This is what gets saved.
            </p>
          )}
          <label className="field">Source
            <select className="input" value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })}>
              <option value="pump">Pump / borewell</option><option value="canal">Canal</option>
              <option value="rainwater">Rainwater harvesting</option><option value="tank">Tank</option>
            </select>
          </label>
          <label className="field">Notes<input className="input" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></label>
          <button className="btn btn-primary">Save usage record</button>
        </form>

        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Water usage history</h2>
          {logs.length === 0 && <p className="muted">No records yet.</p>}
          <table className="table">
            <thead><tr><th>Date</th><th>Litres</th><th>Hours</th><th>Source</th><th>Notes</th><th></th></tr></thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id}>
                  <td>{l.date}</td><td>{l.litres}</td><td>{l.hours ?? "–"}</td><td>{l.source}</td>
                  <td className="muted text-sm">{l.notes}</td>
                  <td><button className="btn btn-sm btn-danger" onClick={() => delLog(l.id)} aria-label="Delete">✕</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {analysis?.monthly_litres?.length > 0 && (
            <div className="mt-4">
              <div className="text-xs muted mb-2">Monthly usage (litres)</div>
              <div className="flex items-end gap-2 h-32">
                {analysis.monthly_litres.map((m) => {
                  const max = Math.max(...analysis.monthly_litres.map((x) => x.litres)) || 1;
                  return (
                    <div key={m.month} className="flex flex-col items-center gap-1 flex-1">
                      <div className="w-full rounded-t" style={{ height: `${(m.litres / max) * 100}%`, background: "var(--water)", minHeight: 4 }} title={`${m.litres} L`} />
                      <span className="text-[10px] muted">{m.month.slice(5)}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
