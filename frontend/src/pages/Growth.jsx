import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFarm } from "../context/FarmContext";

const CROPS = ["rice", "maize", "ragi", "chickpea", "groundnut", "cotton", "sugarcane", "tomato", "banana", "coffee", "mango", "pigeonpea"];

export default function Growth() {
  const { farm, farmId, refresh } = useFarm();
  const [data, setData] = useState(null);
  const [cycles, setCycles] = useState([]);
  const [yieldPred, setYieldPred] = useState(null);
  const [checklist, setChecklist] = useState(null);
  const [sow, setSow] = useState({ crop: "", sowing_date: "" });
  const [event, setEvent] = useState({ note: "", stage_observed: "" });
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!farmId) return;
    try {
      const [s, c, y, h] = await Promise.all([
        api(`/growth/stage/${farmId}`),
        api(`/growth/cycles/${farmId}`),
        api(`/growth/yield/${farmId}`, { method: "POST", body: {} }).catch(() => null),
        api(`/growth/harvest-checklist/${farmId}`).catch(() => null),
      ]);
      setData(s); setCycles(c.cycles); setYieldPred(y); setChecklist(h);
    } catch (e) { setMsg(e.message); }
  }, [farmId]);
  useEffect(() => { load(); }, [load]);

  // A new field starts from its own crop/sowing date, and a half-typed
  // observation for another field must not carry over.
  useEffect(() => {
    setSow({ crop: farm?.crop || "", sowing_date: (farm?.sowing_date || "").slice(0, 10) });
    setEvent({ note: "", stage_observed: "" });
  }, [farmId, farm?.crop, farm?.sowing_date]);

  const recordSowing = async (e) => {
    e.preventDefault(); setMsg(""); setBusy(true);
    try {
      await api(`/growth/sowing/${farmId}`, {
        method: "POST",
        body: { crop: sow.crop, sowing_date: sow.sowing_date || undefined },
      });
      await refresh(); setSow({ crop: "", sowing_date: "" }); load();
    } catch (e2) { setMsg(e2.message); } finally { setBusy(false); }
  };

  const addEvent = async (e) => {
    e.preventDefault(); setMsg("");
    try { await api(`/growth/event/${farmId}`, { method: "POST", body: event }); setEvent({ note: "", stage_observed: "" }); load(); }
    catch (e2) { setMsg(e2.message); }
  };

  const delEvent = async (id) => { await api(`/growth/event/${farmId}/${id}`, { method: "DELETE" }); load(); };

  const g = data?.growth;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Growth tracking & yield</h1>
        <p className="muted">Track your crop from sowing to harvest and get an ML yield estimate.</p>
      </div>
      {msg && <div className="glass p-3 text-sm text-danger" role="alert">{msg}</div>}

      {!data?.cycle && (
        <form className="glass p-6 grid gap-4 md:grid-cols-4 items-end" onSubmit={recordSowing}>
          <h2 className="display text-lg font-semibold md:col-span-4">Record sowing to start tracking</h2>
          <p className="muted text-sm md:col-span-4">
            Growth tracking starts with a sowing record for this field. Until then, observations cannot be saved.
          </p>
          <label className="field">Crop
            <select className="input" required value={sow.crop} onChange={(e) => setSow({ ...sow, crop: e.target.value })}>
              <option value="">Choose…</option>
              {CROPS.map((c) => <option key={c} value={c}>{c[0].toUpperCase() + c.slice(1)}</option>)}
            </select>
          </label>
          <label className="field">Sowing date<input className="input" type="date" value={sow.sowing_date} onChange={(e) => setSow({ ...sow, sowing_date: e.target.value })} /></label>
          <button className="btn btn-primary" disabled={busy}>Start tracking</button>
        </form>
      )}

      {g && data?.cycle && (
        <section className="glass p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="display text-lg font-semibold capitalize">{data.cycle.crop} — {g.stage}</h2>
              <p className="muted text-sm">Sown {g.sowing_date} · day {g.days_after_sowing} · expected harvest {g.expected_harvest_date}</p>
            </div>
            <div className="text-3xl font-semibold" style={{ color: "var(--leaf)" }}>{g.progress_percent}%</div>
          </div>
          <div className="h-3 rounded-full mt-4" style={{ background: "var(--border)" }}>
            <div className="h-3 rounded-full" style={{ width: `${g.progress_percent}%`, background: "var(--leaf)", transition: "width 1s ease" }} />
          </div>
          {g.next_stage && <p className="text-sm muted mt-2">Next stage: <strong>{g.next_stage}</strong> in about {g.next_stage_in_days} day(s)</p>}
        </section>
      )}

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Yield prediction (ML)</h2>
          {yieldPred ? (
            <div>
              <div className="display text-4xl font-semibold text-leaf">{yieldPred.yield_t_ha} t/ha</div>
              <div className="muted text-sm">≈ {yieldPred.estimated_total_tonnes} tonnes on {yieldPred.area_acres} acres · irrigation adequacy {Math.round(yieldPred.irrigation_adequacy_used * 100)}%</div>
              {yieldPred.change_vs_previous != null && (
                <div className={`text-sm mt-1 ${yieldPred.change_vs_previous >= 0 ? "text-leaf" : "text-danger"}`}>
                  {yieldPred.change_vs_previous >= 0 ? "▲" : "▼"} {Math.abs(yieldPred.change_vs_previous)}% vs previous recorded yield
                </div>
              )}
              <p className="text-xs muted mt-2">{yieldPred.confidence_note}</p>
            </div>
          ) : <p className="muted">Yield prediction needs soil data and a known crop on the farm.</p>}
        </div>

        <form className="glass p-6 flex flex-col gap-3" onSubmit={addEvent}>
          <h2 className="display text-lg font-semibold">Add growth observation</h2>
          <label className="field">Stage observed
            <input className="input" placeholder="e.g. flowering started" value={event.stage_observed} onChange={(e) => setEvent({ ...event, stage_observed: e.target.value })} />
          </label>
          <label className="field">Note<textarea className="input" rows={2} value={event.note} onChange={(e) => setEvent({ ...event, note: e.target.value })} /></label>
          <button className="btn btn-primary self-start" disabled={!data?.cycle || busy}>Save observation</button>
          {!data?.cycle && <p className="text-xs muted">Record sowing first (use the form above).</p>}
          {data?.events?.length > 0 && (
            <div className="mt-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              {data.events.map((ev) => (
                <div key={ev.id} className="flex justify-between text-sm border-b py-1" style={{ borderColor: "var(--border)" }}>
                  <span>{ev.date}: {ev.stage_observed || ev.note}</span>
                  <button type="button" className="btn btn-sm btn-danger" onClick={() => delEvent(ev.id)} aria-label="Delete">✕</button>
                </div>
              ))}
            </div>
          )}
        </form>
      </section>

      {checklist && (
        <section className="glass p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="display text-lg font-semibold">Harvest readiness checklist</h2>
              <p className="muted text-sm">{checklist.verdict}</p>
            </div>
            <div className="text-right">
              <div className="display text-3xl font-semibold"
                style={{ color: checklist.score >= 85 ? "var(--leaf)" : checklist.score >= 55 ? "#d9a441" : "var(--danger)" }}>
                {checklist.score}%
              </div>
              <div className="text-xs muted">{checklist.ready_count} of {checklist.total} checks clear</div>
            </div>
          </div>
          <ul className="flex flex-col gap-2">
            {checklist.checks.map((c) => (
              <li key={c.key} className="flex gap-3 items-start text-sm">
                <span className="dot mt-1.5" style={{
                  color: c.status === "ready" ? "var(--leaf)" : c.status === "attention" ? "#d9a441" : "var(--muted)",
                }} />
                <div className="flex-1">
                  <div className="font-semibold">{c.label}</div>
                  <div className="muted">{c.detail}</div>
                  {c.action && <div className="text-xs" style={{ color: "var(--leaf)" }}>{c.action}</div>}
                </div>
                <span className="pill text-xs" style={{ textTransform: "capitalize" }}>{c.status}</span>
              </li>
            ))}
          </ul>
          {checklist.harvest && (
            <p className="text-xs muted mt-4">Reference: {checklist.harvest.crop} harvest window {checklist.harvest.window}</p>
          )}
        </section>
      )}

      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Crop cycles</h2>
        <table className="table">
          <thead><tr><th>Crop</th><th>Sowing</th><th>Expected harvest</th><th>Status</th></tr></thead>
          <tbody>
            {cycles.map((c) => (
              <tr key={c.id}><td className="capitalize">{c.crop}</td><td>{c.sowing_date}</td>
                <td>{c.expected_harvest_date}</td><td>{c.status}</td></tr>
            ))}
            {cycles.length === 0 && <tr><td colSpan={4} className="muted">No cycles recorded.</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
