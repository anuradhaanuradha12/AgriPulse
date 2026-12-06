import { useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

const CROPS = ["rice", "maize", "ragi", "chickpea", "groundnut", "cotton", "sugarcane", "tomato", "banana", "coffee", "mango", "pigeonpea"];
const STORAGE_PREFIX = "agripulse_crop_sel_";

function readSaved(farmId) {
  try { return JSON.parse(localStorage.getItem(STORAGE_PREFIX + farmId)) || null; }
  catch { return null; }
}

export default function Crops() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [crop, setCrop] = useState(null);
  const [sel, setSel] = useState("");
  const [variety, setVariety] = useState("");
  const [suit, setSuit] = useState(null);
  const [fert, setFert] = useState(null);
  const [catalog, setCatalog] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [hydratedFor, setHydratedFor] = useState("");
  const [defaultedFor, setDefaultedFor] = useState("");

  const loadAll = async () => {
    if (!farmId) return;
    setBusy(true); setErr("");
    try {
      const [c, f, cat] = await Promise.all([
        api("/crops/recommend", { method: "POST", body: { farm_id: farmId } }),
        api("/crops/fertilizer", { method: "POST", body: { farm_id: farmId } }),
        api("/crops/catalog"),
      ]);
      setCrop(c); setFert(f); setCatalog(cat.crops);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  useEffect(() => { loadAll(); }, [farmId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Restore this field's last crop/variety selection and analysis result.
  useEffect(() => {
    if (!farmId) return;
    const saved = readSaved(farmId);
    setSel(saved?.sel || "");
    setVariety(saved?.variety || "");
    setSuit(saved?.suit || null);
    setHydratedFor(farmId);
  }, [farmId]);

  // Default to the field's crop only once, when nothing was ever saved for it.
  useEffect(() => {
    if (!farmId || hydratedFor !== farmId || defaultedFor === farmId) return;
    if (!readSaved(farmId)?.sel && farm?.crop) setSel(farm.crop);
    setDefaultedFor(farmId);
  }, [farmId, hydratedFor, defaultedFor, farm]);

  // Keep the selection saved per field so switching fields (or pages) does not lose it.
  useEffect(() => {
    if (!farmId || hydratedFor !== farmId) return;
    try { localStorage.setItem(STORAGE_PREFIX + farmId, JSON.stringify({ sel, variety, suit })); }
    catch { /* storage unavailable */ }
  }, [farmId, hydratedFor, sel, variety, suit]);

  const checkSuitability = async () => {
    if (!sel) return;
    setBusy(true); setErr("");
    try { setSuit(await api("/crops/suitability", { method: "POST", body: { farm_id: farmId, crop: sel, variety: variety } })); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Crop intelligence</h1>
        <p className="muted">ML crop recommendation, per-crop suitability analysis and fertilizer plans from your soil data.</p>
      </div>
      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">{t("bestCrop")}</h2>
          {crop ? (
            <div>
              <div className="display text-4xl font-semibold capitalize text-leaf">{crop.recommended_crop}</div>
              <div className="muted text-sm">{Math.round(crop.confidence * 100)}% confidence from the Random Forest classifier</div>
              <div className="mt-4 flex flex-col gap-2">
                {crop.alternatives.map((a) => (
                  <div key={a.crop} className="flex items-center gap-3 text-sm">
                    <span className="w-28 capitalize">{a.crop}</span>
                    <div className="flex-1 h-2 rounded-full" style={{ background: "var(--border)" }}>
                      <div className="h-2 rounded-full" style={{ width: `${a.probability * 100}%`, background: "var(--leaf)" }} />
                    </div>
                    <span className="w-10 text-right">{Math.round(a.probability * 100)}%</span>
                  </div>
                ))}
              </div>
            </div>
          ) : <p className="muted">Enter soil data first.</p>}
        </div>

        <div className="glass p-6 flex flex-col gap-3">
          <h2 className="display text-lg font-semibold">Crop suitability analysis</h2>
          <div className="flex gap-2 items-end">
            <label className="field flex-1">Crop
              <select className="input" value={sel} onChange={(e) => { setSel(e.target.value); setVariety(""); }}>
                <option value="">Choose a crop…</option>
                {CROPS.map((c) => <option key={c} value={c}>{c[0].toUpperCase() + c.slice(1)}</option>)}
              </select>
            </label>
            <button className="btn btn-primary" onClick={checkSuitability} disabled={busy || !sel}>Analyze</button>
          </div>
          {sel && (
            <div className="flex gap-2 items-end">
              <label className="field flex-1">Variety (optional)
                <select className="input" value={variety} onChange={(e) => setVariety(e.target.value)}>
                  <option value="">Any variety (use crop default)</option>
                  {catalog.filter(c => c.key === sel).flatMap(c =>
                    c.varieties && c.varieties.length > 0
                      ? c.varieties.map(v => <option key={v.key} value={v.key}>{v.name} ({v.duration_days} days)</option>)
                      : []
                  )}
                </select>
              </label>
            </div>
          )}
          {suit && (
            <div className="mt-2">
              <div className="flex items-center gap-4">
                <div className="display text-4xl font-semibold" style={{ color: suit.suitability_score >= 70 ? "var(--leaf)" : suit.suitability_score >= 45 ? "var(--sun)" : "var(--danger)" }}>
                  {suit.suitability_score}%
                </div>
                <div className="font-semibold">{suit.verdict}</div>
              </div>
              {suit.variety && (
                <div className="text-xs muted mt-1">Variety: {suit.variety} ({suit.duration_days} days, yield {suit.yield_range_t_ha[0]}-{suit.yield_range_t_ha[1]} t/ha)</div>
              )}
              <div className="text-xs muted mt-1">ML probability {Math.round(suit.ml_probability * 100)}% · agronomic rules {Math.round(suit.rule_score * 100)}%</div>
              <ul className="text-sm mt-3 flex flex-col gap-1">
                {suit.reasons.map((r, i) => <li key={i}>• {r}</li>)}
              </ul>
            </div>
          )}
        </div>
      </section>

      {fert && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-1">Fertilizer recommendation{fert.crop !== "general" ? ` — ${fert.crop}` : ""}</h2>
          <p className="muted text-sm">Per acre: Urea {fert.per_acre_kg.urea} kg · DAP {fert.per_acre_kg.dap} kg · MOP {fert.per_acre_kg.mop} kg · FYM {fert.total_farm_requirements.fym_tonnes} t</p>
          <div className="mt-4 overflow-x-auto">
            <table className="table">
              <thead><tr><th>Stage</th><th>Timing</th><th>Urea (kg)</th><th>DAP (kg)</th><th>MOP (kg)</th><th>Instructions</th></tr></thead>
              <tbody>
                {fert.split_schedule.map((s, i) => (
                  <tr key={i}>
                    <td className="font-semibold">{s.stage}</td>
                    <td>{s.timing}</td>
                    <td>{s.urea_kg}</td><td>{s.dap_kg}</td><td>{s.mop_kg}</td>
                    <td className="muted text-sm">{s.instructions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {fert.soil_amendment && <div className="mt-3 text-sm text-sun">⚖️ {fert.soil_amendment}</div>}
          <div className="flex gap-2 mt-3 text-xs">
            <span className={`pill ${fert.status.nitrogen === "Low" ? "text-danger" : "text-leaf"}`}>N: {fert.status.nitrogen}</span>
            <span className={`pill ${fert.status.phosphorus === "Low" ? "text-danger" : "text-leaf"}`}>P: {fert.status.phosphorus}</span>
            <span className={`pill ${fert.status.potassium === "Low" ? "text-danger" : "text-leaf"}`}>K: {fert.status.potassium}</span>
          </div>
        </section>
      )}

      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Sowing windows & crop catalog</h2>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {catalog.map((c) => (
            <div key={c.key} className="glass p-4">
              <div className="font-semibold">{c.name}</div>
              <div className="text-xs muted">{c.season} · {c.duration_days} days</div>
              <div className="text-sm mt-2">💧 {c.water_need}</div>
              <div className="text-sm">🧪 N-P-K {c.fertilizer_kg_acre.urea}/{c.fertilizer_kg_acre.dap}/{c.fertilizer_kg_acre.mop} kg/acre (urea/dap/mop ref)</div>
              <div className="text-sm">🌾 Yield {c.yield_range_t_ha[0]}-{c.yield_range_t_ha[1]} t/ha</div>
              <div className="text-xs muted mt-1">Sow: {Object.values(c.sowing_windows).join(" · ")}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
