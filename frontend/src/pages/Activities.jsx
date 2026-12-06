import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFarm } from "../context/FarmContext";

const TYPES = ["irrigation", "fertilizer", "pesticide", "sowing", "harvest", "other"];
const ICONS = { irrigation: "💧", fertilizer: "🧪", pesticide: "🐛", sowing: "🌱", harvest: "🌾", other: "📋" };

export default function Activities() {
  const { farmId } = useFarm();
  const [items, setItems] = useState([]);
  const [filter, setFilter] = useState("");
  const [form, setForm] = useState({ type: "irrigation", date: "", detail1: "", detail2: "", cost: "", notes: "" });
  const [msg, setMsg] = useState("");
  const [advice, setAdvice] = useState(null);
  const [adviceBusy, setAdviceBusy] = useState(false);

  // Whenever the activity type changes, pull a suggestion built from this farm's
  // saved soil reading, crop and sowing date. Only types with real data get one.
  useEffect(() => {
    let cancelled = false;
    setAdvice(null);
    if (!farmId || !["fertilizer", "irrigation", "harvest", "pesticide"].includes(form.type)) {
      setAdviceBusy(false);
      return undefined;
    }
    setAdviceBusy(true);
    (async () => {
      try {
        if (form.type === "fertilizer") {
          const d = await api(`/farming/fertilizer-safe/${farmId}`, { method: "POST", body: {} });
          if (!cancelled) setAdvice({ kind: "fertilizer", data: d });
        } else if (form.type === "irrigation") {
          const d = await api("/irrigation/predict", { method: "POST", body: { farm_id: farmId } });
          if (!cancelled) setAdvice({ kind: "irrigation", data: d });
        } else if (form.type === "pesticide") {
          const d = await api(`/farming/pest-watch/${farmId}`);
          if (!cancelled) setAdvice({ kind: "pesticide", data: d });
        } else {
          const d = await api("/crops/harvest", { method: "POST", body: { farm_id: farmId } });
          if (!cancelled) setAdvice({ kind: "harvest", data: d });
        }
      } catch (e) {
        if (!cancelled) setAdvice({ kind: form.type, error: e.message });
      } finally {
        if (!cancelled) setAdviceBusy(false);
      }
    })();
    return () => { cancelled = true; };
  }, [farmId, form.type]);

  const load = useCallback(() => {
    if (!farmId) return;
    api(`/activities/${farmId}${filter ? `?type=${filter}` : ""}`).then((d) => setItems(d.activities)).catch((e) => setMsg(e.message));
  }, [farmId, filter]);
  useEffect(() => { load(); }, [load]);

  const add = async (e) => {
    e.preventDefault(); setMsg("");
    const details = {};
    if (form.detail1) details[form.type === "irrigation" ? "duration" : form.type === "fertilizer" ? "product" : form.type === "pesticide" ? "product" : "description"] = form.detail1;
    if (form.detail2) details[form.type === "fertilizer" ? "quantity" : form.type === "pesticide" ? "dose" : "area"] = form.detail2;
    try {
      await api(`/activities/${farmId}`, {
        method: "POST",
        body: { type: form.type, date: form.date || undefined, details, cost: form.cost || undefined, notes: form.notes },
      });
      setForm({ ...form, detail1: "", detail2: "", cost: "", notes: "" });
      load();
    } catch (e2) { setMsg(e2.message); }
  };

  const del = async (id) => { await api(`/activities/${farmId}/${id}`, { method: "DELETE" }); load(); };

  const detailLabels = {
    irrigation: ["Duration / quantity", "Area covered"], fertilizer: ["Product (urea, DAP…)", "Quantity (kg)"],
    pesticide: ["Product", "Dose"], sowing: ["Variety / description", "Area"], harvest: ["Quantity harvested", "Area"],
    other: ["Description", "Extra"],
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Farm activities</h1>
        <p className="muted">Record every operation - irrigation, fertilizer, pesticide, sowing and harvesting - with cost notes.</p>
      </div>
      {msg && <div className="glass p-3 text-sm text-danger" role="alert">{msg}</div>}

      <form className="glass p-6 grid gap-4 md:grid-cols-6 items-end" onSubmit={add}>
        <label className="field">Type
          <select className="input" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
            {TYPES.map((ty) => <option key={ty} value={ty}>{ICONS[ty]} {ty}</option>)}
          </select>
        </label>
        <label className="field">Date<input className="input" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
        <label className="field">{detailLabels[form.type][0]}<input className="input" value={form.detail1} onChange={(e) => setForm({ ...form, detail1: e.target.value })} /></label>
        <label className="field">{detailLabels[form.type][1]}<input className="input" value={form.detail2} onChange={(e) => setForm({ ...form, detail2: e.target.value })} /></label>
        <label className="field">Cost (₹)<input className="input" type="number" min="0" value={form.cost} onChange={(e) => setForm({ ...form, cost: e.target.value })} /></label>
        <button className="btn btn-primary">Record activity</button>
      </form>

      {(adviceBusy || advice) && (
        <section className="glass p-5" style={{ borderColor: advice?.error ? "var(--danger)" : "var(--border)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <h2 className="font-semibold">Suggested {form.type}</h2>
            <span className="text-xs muted">from your saved soil reading, crop and sowing date</span>
          </div>

          {adviceBusy && !advice && <p className="muted text-sm">Checking your farm data…</p>}
          {advice?.error && <p className="text-sm text-danger" role="alert">{advice.error}</p>}

          {advice?.kind === "fertilizer" && advice.data && (
            <div className="text-sm flex flex-col gap-3">
              {advice.data.status !== "ok" ? (
                <div>
                  <p className="text-sun">{advice.data.message}</p>
                  {advice.data.missing_inputs?.length > 0 && (
                    <p className="text-xs muted mt-1">Missing: {advice.data.missing_inputs.join(", ")}. Enter these on the Soil page for a precise quantity.</p>
                  )}
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap gap-2 text-xs">
                    {["nitrogen", "phosphorus", "potassium"].map((k) => (
                      <span key={k} className={`pill ${advice.data.plan.status[k] === "Low" ? "text-danger" : advice.data.plan.status[k] === "Optimal" ? "text-leaf" : "text-sun"}`}>
                        {k.slice(0, 1).toUpperCase()}: {advice.data.plan.status[k]}
                      </span>
                    ))}
                  </div>
                  <div>
                    Per acre: <strong>Urea {advice.data.plan.per_acre_kg.urea} kg</strong> · <strong>DAP {advice.data.plan.per_acre_kg.dap} kg</strong> · <strong>MOP {advice.data.plan.per_acre_kg.mop} kg</strong>
                  </div>
                  <div className="text-xs muted">
                    For {advice.data.plan.area_acres} acre(s): Urea {advice.data.plan.total_farm_requirements.urea_kg} kg · DAP {advice.data.plan.total_farm_requirements.dap_kg} kg · MOP {advice.data.plan.total_farm_requirements.mop_kg} kg. First split at {advice.data.plan.split_schedule[0].timing}.
                  </div>
                  {advice.data.deficiency_notes?.length > 0 && (
                    <ul className="text-xs muted list-disc pl-4">
                      {advice.data.deficiency_notes.map((n, i) => <li key={i}>{n}</li>)}
                    </ul>
                  )}
                  <button
                    type="button"
                    className="btn btn-sm self-start"
                    onClick={() => {
                      const first = advice.data.plan.split_schedule[0];
                      const basal = Math.round((Number(first.dap_kg) || 0) + (Number(first.urea_kg) || 0) + (Number(first.mop_kg) || 0));
                      setForm((f) => ({ ...f, detail1: "DAP + Urea + MOP", detail2: String(basal) }));
                    }}
                  >
                    Use this amount
                  </button>
                </>
              )}
            </div>
          )}

          {advice?.kind === "irrigation" && advice.data && (
            <div className="text-sm flex flex-col gap-2">
              {advice.data.needs_irrigation ? (
                <div>
                  Run the pump for about <strong>{advice.data.irrigation_minutes} min</strong> (~{advice.data.water_volume_litres} L) to reach {advice.data.target_moisture}% moisture.
                </div>
              ) : (
                <div className="text-leaf">No irrigation needed now - soil moisture is at or above the {advice.data.target_moisture}% target.</div>
              )}
              <button
                type="button"
                className="btn btn-sm self-start"
                onClick={() => setForm((f) => ({ ...f, detail1: `${advice.data.irrigation_minutes} min`, detail2: `${advice.data.water_volume_litres} L` }))}
              >
                Use this
              </button>
            </div>
          )}

          {advice?.kind === "pesticide" && advice.data && (
            <div className="text-sm flex flex-col gap-3">
              {advice.data.status !== "ok" ? (
                <p className="text-sun">{advice.data.message}</p>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`pill ${advice.data.pressure === "high" ? "text-danger" : advice.data.pressure === "moderate" ? "text-sun" : "text-leaf"}`}>
                      Disease pressure: {advice.data.pressure}
                    </span>
                    {advice.data.weather?.temperature != null && (
                      <span className="muted">{advice.data.weather.temperature}°C · {advice.data.weather.humidity}% humidity</span>
                    )}
                  </div>
                  <p className="text-xs muted">{advice.data.pressure_note}</p>
                  <div className="flex flex-col gap-2">
                    {advice.data.diseases.slice(0, 3).map((d) => (
                      <div key={d.key} className="border-t pt-2" style={{ borderColor: "var(--border)" }}>
                        <div className="font-semibold">{d.name} <span className="text-xs muted">({d.type})</span></div>
                        <div className="text-xs muted">Watch for: {d.symptoms}</div>
                        {d.management?.[0] && <div className="text-xs text-sun mt-1">{d.management[0]}</div>}
                      </div>
                    ))}
                  </div>
                  <p className="text-xs muted">{advice.data.note}</p>
                  <a className="btn btn-sm self-start" href="/health">Scan a leaf to confirm</a>
                </>
              )}
            </div>
          )}

          {advice?.kind === "harvest" && advice.data && (
            <div className="text-sm flex flex-col gap-1">
              <div>Estimated harvest: <strong>{advice.data.expected_harvest_date}</strong> ({advice.data.duration_days} days from {advice.data.sowing_date})</div>
              <div className="text-xs muted">Window {advice.data.window} · {advice.data.estimate_source === "variety_reference" ? `variety ${advice.data.variety}` : "crop base duration"}</div>
            </div>
          )}
        </section>
      )}

      <div className="flex gap-2 items-center">
        <select className="input" style={{ width: "auto" }} value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter by type">
          <option value="">All types</option>
          {TYPES.map((ty) => <option key={ty} value={ty}>{ty}</option>)}
        </select>
        <span className="muted text-sm">{items.length} record(s)</span>
      </div>

      <div className="glass">
        <table className="table">
          <thead><tr><th>Date</th><th>Type</th><th>Details</th><th>Cost</th><th>Notes</th><th></th></tr></thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id}>
                <td>{a.date}</td>
                <td className="font-semibold">{ICONS[a.type]} {a.type}</td>
                <td className="text-sm">{Object.entries(a.details || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "–"}</td>
                <td>{a.cost != null ? `₹${a.cost}` : "–"}</td>
                <td className="muted text-sm">{a.notes}</td>
                <td><button className="btn btn-sm btn-danger" onClick={() => del(a.id)} aria-label="Delete">✕</button></td>
              </tr>
            ))}
            {items.length === 0 && <tr><td colSpan={6} className="muted">No activities recorded yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
