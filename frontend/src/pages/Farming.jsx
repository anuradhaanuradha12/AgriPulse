import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

const CROPS = ["rice","maize","ragi","chickpea","groundnut","cotton","sugarcane","tomato","banana","coffee","mango","pigeonpea"];

export default function Farming() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const [varieties, setVarieties] = useState(null);
  const [selCrop, setSelCrop] = useState("");
  const [selVariety, setSelVariety] = useState("");
  const [varietalHarvest, setVarietalHarvest] = useState(null);

  const [missing, setMissing] = useState(null);
  const [fert, setFert] = useState(null);
  const [fertStatus, setFertStatus] = useState(null);

  const [market, setMarket] = useState(null);
  const [cost, setCost] = useState(null);
  const [models, setModels] = useState(null);

  const load = useCallback(async () => {
    if (!farmId) return;
    setBusy(true); setErr("");
    try {
      const v = await api("/farming/varieties");
      setVarieties(v.crops || v);
      const m = await api(`/farming/missing-data/${farmId}`);
      setMissing(m);
      const f = await api(`/farming/fertilizer-safe/${farmId}`, { method: "POST", body: {} });
      setFert(f.plan);
      setFertStatus(f.status);
      const mk = await api(`/farming/market/${farmId}`);
      setMarket(mk.analysis || mk);
      const c = await api(`/farming/farming-cost/${farmId}`);
      setCost(c);
      try { setModels(await api("/ml/models")); } catch (e) { /* non-blocking */ }
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }, [farmId]);

  useEffect(() => { load(); }, [load]);

  const runHarvest = async () => {
    if (!selCrop || !farmId) return;
    setBusy(true); setVarietalHarvest(null);
    try {
      const body = { farm_id: farmId, crop: selCrop, sowing_date: farm?.sowing_date || undefined };
      if (selVariety) body.variety = selVariety;
      const r = await api("/crops/harvest", { method: "POST", body });
      setVarietalHarvest(r);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  if (!farm) return <div className="glass p-8 muted">No farm selected.</div>;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Farm decision support</h1>
        <p className="muted">Varieties, missing-data checks, crop-specific fertilizer plan, market analysis and farming cost/profit.</p>
      </div>
      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      {/* Varieties + varietal harvest */}
      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Crop varieties & harvest estimate</h2>
        <div className="flex gap-2 items-end flex-wrap">
          <label className="field flex-1 min-w-[160px]">
            Crop
            <select className="input" value={selCrop} onChange={(e) => { setSelCrop(e.target.value); setSelVariety(""); setVarietalHarvest(null); }}>
              <option value="">Choose a crop…</option>
              {CROPS.map(c => <option key={c} value={c}>{c[0].toUpperCase()+c.slice(1)}</option>)}
            </select>
          </label>
          <label className="field flex-1 min-w-[160px]">
            Variety (optional)
            <select className="input" value={selVariety} onChange={(e) => { setSelVariety(e.target.value); setVarietalHarvest(null); }}>
              <option value="">Base crop duration…</option>
              {varieties && varieties[selCrop]?.varieties.map((vv) => (
                <option key={vv.key} value={vv.key}>{vv.name} ({vv.duration_days} days)</option>
              ))}
            </select>
          </label>
          <button className="btn btn-primary" disabled={busy || !selCrop} onClick={runHarvest}>
            {busy ? "Estimating…" : "Estimate harvest"}
          </button>
        </div>
        {varietalHarvest && (
          <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex gap-3 flex-wrap">
              <div><div className="text-xs muted">Crop</div><div className="font-semibold capitalize">{varietalHarvest.crop}</div></div>
              {varietalHarvest.variety && (
                <div><div className="text-xs muted">Variety</div><div className="font-semibold">{varietalHarvest.variety}</div></div>
              )}
              <div><div className="text-xs muted">Estimated harvest</div><div className="font-semibold">{varietalHarvest.expected_harvest_date}</div></div>
              <div><div className="text-xs muted">Duration</div><div className="font-semibold">{varietalHarvest.duration_days} days</div></div>
              <div><div className="text-xs muted">Source</div><div className="font-semibold text-xs">{varietalHarvest.estimate_source} — {varietalHarvest.reference}</div></div>
            </div>
            {varietalHarvest.yield_range_t_ha && (
              <div className="mt-2 text-xs muted">Reference yield range: {varietalHarvest.yield_range_t_ha[0]}-{varietalHarvest.yield_range_t_ha[1]} t/ha (verify with actual harvest).</div>
            )}
            {varietalHarvest.ml_estimate && (
              <div className="mt-2 text-xs text-sun">
                Trained model cross-check: {varietalHarvest.ml_estimate.model_days_to_maturity} days
                ({varietalHarvest.ml_estimate.model_algorithm}, {varietalHarvest.ml_estimate.delta_vs_reference_days > 0 ? "+" : ""}{varietalHarvest.ml_estimate.delta_vs_reference_days} d vs reference).
                {" "}{varietalHarvest.ml_estimate.label}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Missing-data summary */}
      {missing && (
        <section className="glass p-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="display text-lg font-semibold">Missing data & nutrient status</h2>
            <span className="text-xs muted">{missing.status.soil_source}</span>
          </div>
          {missing.status.has_crop === false && (
            <div className="text-sm text-danger">Missing Data: No crop selected yet. Choose a crop to unlock recommendations.</div>
          )}
          {missing.status.has_sowing_date === false && farm?.sowing_date === undefined && (
            <div className="text-sm text-danger">Missing Data: Sowing date is not recorded. Add it to enable harvest prediction.</div>
          )}
          {missing.status.has_location === false && (
            <div className="text-sm text-danger">Missing Data: Farm location is not set. Set it on the Soil Profile page.</div>
          )}

          <div className="overflow-x-auto mt-3">
            <table className="table">
              <thead><tr><th>Required input</th><th>Status</th><th>Value / note</th></tr></thead>
              <tbody>
                {missing.summary.required_inputs.map((row) => (
                  <tr key={row.key}>
                    <td className="font-semibold">{row.label}</td>
                    <td>
                      <span className={`pill text-xs ${
                        row.status === "available" ? "text-leaf"
                        : row.status === "estimated" ? "text-sun"
                        : "text-danger"
                      }`}>{row.status === "available" ? "Available"
                        : row.status === "estimated" ? "Estimated"
                        : "Missing"}</span>
                    </td>
                    <td className="text-sm muted">{row.display_value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {missing.deficiencies.length > 0 && (
            <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--danger)" }}>
              <h3 className="font-semibold text-danger">Nutrient / pH warnings</h3>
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

          {missing.missing_data_alerts.length > 0 && (
            <div className="mt-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              <h3 className="font-semibold text-sun">Action needed</h3>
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
        </section>
      )}

      {/* Fertilizer-safe recommendation */}
      {fertStatus !== null && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Crop-specific NPK fertilizer plan</h2>
          {fertStatus === "partial" && (
            <div className="mb-3 text-sm text-sun">{fert?.message}</div>
          )}
          {fertStatus === "incomplete" && (
            <div className="mb-3 text-sm text-danger">{fert?.message}</div>
          )}
          {fert && fertStatus === "ok" && (
            <div>
              <div className="flex gap-4 flex-wrap text-sm">
                <div><span className="muted">Area:</span> {fert.plan.area_acres} acres</div>
                <div><span className="muted">Per acre — Urea:</span> {fert.plan.per_acre_kg.urea} kg</div>
                <div><span className="muted">Per acre — DAP:</span> {fert.plan.per_acre_kg.dap} kg</div>
                <div><span className="muted">Per acre — MOP:</span> {fert.plan.per_acre_kg.mop} kg</div>
              </div>
              <div className="mt-3 overflow-x-auto">
                <table className="table">
                  <thead><tr><th>Stage</th><th>Timing</th><th>Urea (kg)</th><th>DAP (kg)</th><th>MOP (kg)</th><th>Instructions</th></tr></thead>
                  <tbody>
                    {fert.plan.split_schedule.map((s, i) => (
                      <tr key={i}>
                        <td className="font-semibold">{s.stage}</td>
                        <td>{s.timing}</td>
                        <td>{s.urea_kg}</td>
                        <td>{s.dap_kg}</td>
                        <td>{s.mop_kg}</td>
                        <td className="muted text-sm">{s.instructions}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {fert.plan.soil_amendment && (
                <div className="mt-3 text-sm text-sun">⚖️ {fert.plan.soil_amendment}</div>
              )}
              <div className="flex gap-2 mt-3 text-xs">
                <span className={`pill ${fert.plan.status.nitrogen === "Low" ? "text-danger" : "text-leaf"}`}>N: {fert.plan.status.nitrogen}</span>
                <span className={`pill ${fert.plan.status.phosphorus === "Low" ? "text-danger" : "text-leaf"}`}>P: {fert.plan.status.phosphorus}</span>
                <span className={`pill ${fert.plan.status.potassium === "Low" ? "text-danger" : "text-leaf"}`}>K: {fert.plan.status.potassium}</span>
              </div>
              {fert.inputs_status && (
                <div className="mt-2 text-xs muted">
                  Inputs used: {
                    Object.entries(fert.inputs_status)
                      .filter(([, v]) => v.status === "available" || v.status === "estimated")
                      .map(([k, v]) => `${k} (${v.status}${v.source ? ", "+v.source : ""})`)
                      .join(", ") || "none"
                  }
                </div>
              )}
            </div>
          )}
          {fertStatus === "partial" || fertStatus === "incomplete" ? (
            <div>
              <div className="text-sm muted mt-2">
                Available inputs: {Object.keys(fert.inputs_status || {}).filter((k) => (fert.inputs_status[k]?.status === "available")).join(", ") || "none"}
              </div>
              <div className="text-sm text-danger mt-1">
                Missing inputs: {fert.missing_inputs?.join(", ") || "none"}
              </div>
              {fert.estimated_inputs?.length > 0 && (
                <div className="text-sm text-sun mt-1">
                  Estimated inputs (confirm with soil test): {fert.estimated_inputs.join(", ")}
                </div>
              )}
            </div>
          ) : null}
        </section>
      )}

      {/* Market analysis */}
      {market && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Market price analysis (one year)</h2>
          {market.status === "missing_data" ? (
            <div className="text-sm text-danger">{market.message}</div>
          ) : (
            <div>
              <div className="flexible flex gap-4 flex-wrap text-sm">
                <div><span className="muted">Crop:</span> {market.crop}</div>
                <div><span className="muted">Source:</span> {market.analysis.source}</div>
                <div><span className="muted">Period:</span> {market.analysis.period_start} → {market.analysis.period_end}</div>
                <div><span className="muted">Average price:</span> ₹{market.analysis.average_price?.toLocaleString()}</div>
                <div><span className="muted">Latest price:</span> ₹{market.analysis.latest_price?.toLocaleString()}</div>
                <div><span className="muted">Trend:</span> {market.analysis.trend}</div>
                <div><span className="muted">Volatility:</span> {market.analysis.volatility_percent}%</div>
              </div>
              {market.analysis.predicted_price != null && (
                <div className="mt-2 text-xs text-sun">
                  Predicted (reference): ₹{market.analysis.predicted_price?.toLocaleString()} — {market.analysis.predicted_note}
                </div>
              )}
              {market.analysis.ml_price_prediction && (
                <div className="mt-2 text-xs text-sun">
                  Trained model next-day estimate: ₹{market.analysis.ml_price_prediction.predicted_price?.toLocaleString()}
                  {market.analysis.ml_price_prediction.change_percent != null && ` (${market.analysis.ml_price_prediction.change_percent > 0 ? "+" : ""}${market.analysis.ml_price_prediction.change_percent}% vs last observed)`}
                  {" · "}{market.analysis.ml_price_prediction.label}
                </div>
              )}
              <div className="mt-2 text-xs muted">
                Actual (sample/reference) price series is shown because no live market feed is wired yet. Add real market observations to replace the sample series.
              </div>
            </div>
          )}
        </section>
      )}

      {/* Farming cost + profit/loss */}
      {cost && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Farming cost & profit/loss</h2>
          {cost.status === "missing_data" ? (
            <div className="text-sm text-danger">{cost.message}</div>
          ) : (
            <div>
              <div className="text-sm muted">Area: {cost.costs?.area_acres} acres · Crop: {cost.crop}</div>
              <div className="border-t mt-3 pt-3" style={{ borderColor: "var(--border)" }}>
                <div className="flex justify-between text-sm">
                  <span className="muted">Seeds</span><span>₹{cost.costs?.breakdown?.seeds?.toLocaleString()} ({cost.costs?.breakdown?.seeds_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Fertilizers</span><span>₹{cost.costs?.breakdown?.fertilizers?.toLocaleString()} ({cost.costs?.breakdown?.fertilizers_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Pesticides</span><span>₹{cost.costs?.breakdown?.pesticides?.toLocaleString()} ({cost.costs?.breakdown?.pesticides_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Labour</span><span>₹{cost.costs?.breakdown?.labour?.toLocaleString()} ({cost.costs?.breakdown?.labour_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Irrigation</span><span>₹{cost.costs?.breakdown?.irrigation?.toLocaleString()} ({cost.costs?.breakdown?.irrigation_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Transport</span><span>₹{cost.costs?.breakdown?.transport?.toLocaleString()} ({cost.costs?.breakdown?.transport_source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Other</span><span>₹{cost.costs?.breakdown?.other?.toLocaleString()} ({cost.costs?.breakdown?.other_source})</span>
                </div>
                <div className="flex justify-between text-sm font-semibold mt-2" style={{ borderTop: "1px solid var(--border)", paddingTop: 6 }}>
                  <span>Total cost</span><span>₹{cost.costs?.total_cost?.toLocaleString()}</span>
                </div>
              </div>

              <div className="mt-3 grid gap-3">
                <div className="flex justify-between text-sm">
                  <span className="muted">Estimated yield</span>
                  <span>{cost.yield?.t_ha} t/ha · {cost.yield?.total_tonnes} tonnes ({cost.yield?.note})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Market price</span>
                  <span>₹{cost.market?.price_per_quintal?.toLocaleString()}/quintal ({cost.market?.source})</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Price per tonne</span>
                  <span>₹{cost.market?.price_per_tonne?.toLocaleString()}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Expected revenue</span>
                  <span>₹{cost.revenue?.toLocaleString()}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="muted">Total cost</span>
                  <span>₹{cost.total_cost?.toLocaleString()}</span>
                </div>
                <div className="flex justify-between text-sm font-semibold" style={{ borderTop: "1px solid var(--border)", paddingTop: 6 }}>
                  <span>Profit / Loss</span>
                  <span style={{ color: cost.label === "profit" ? "var(--leaf)" : cost.label === "loss" ? "var(--danger)" : "var(--sun)" }}>
                    {cost.label === "profit" ? "+" : ""}₹{cost.profit_loss?.toLocaleString()} ({cost.margin_percent}%)
                  </span>
                </div>
              </div>
              {cost.notes?.cost_assumption && (
                <div className="mt-2 text-xs text-sun">{cost.notes.cost_assumption}</div>
              )}
              {cost.notes?.market_price_note && (
                <div className="mt-1 text-xs text-sun">{cost.notes.market_price_note}</div>
              )}
            </div>
          )}
        </section>
      )}

      {/* AI Model Management */}
      {models && models.models && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-1">AI models used on this page</h2>
          <p className="text-xs muted mb-3">{models.note}</p>
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr><th>Model</th><th>Task</th><th>Algorithm</th><th>Held-out metrics</th><th>Training data</th></tr>
              </thead>
              <tbody>
                {models.models.map((m) => (
                  <tr key={m.key}>
                    <td className="font-semibold">{m.name}</td>
                    <td className="text-sm muted">{m.task || "–"}</td>
                    <td className="text-sm">{m.algorithm || "–"}</td>
                    <td className="text-sm">
                      {m.metrics
                        ? Object.entries(m.metrics).filter(([, v]) => v != null).map(([k, v]) => `${k}: ${v}`).join(" · ") || "–"
                        : "not trained"}
                      {m.validation && <div className="text-xs muted">{m.validation}</div>}
                    </td>
                    <td className="text-xs muted">{m.data_provenance || "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs muted mt-3">
            {models.trained_count} of {models.models.length} models have held-out evaluation results.
          </p>
        </section>
      )}

      {!busy && (
        <div className="text-xs muted">
          This page layers onto the existing system. Existing soil, fertilizer, growth, alerts, reports and market listing features are unchanged.
        </div>
      )}
    </div>
  );
}
