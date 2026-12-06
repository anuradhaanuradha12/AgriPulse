import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";
import HealthGauge from "../components/HealthGauge";

export default function CropHealth() {
  const { t } = useApp();
  const { farm, farmId } = useFarm();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [cropInput, setCropInput] = useState("");
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [score, setScore] = useState(null);
  const [reference, setReference] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const fileRef = useRef(null);

  const loadSide = useCallback((showLatest = false) => {
    if (!farmId) return;
    api(`/crop-health/score/${farmId}`).then((d) => setScore(d.score)).catch(() => {});
    api(`/crop-health/history/${farmId}`)
      .then((d) => {
        setHistory(d.checks);
        // Show this field's most recent stored analysis, so coming back to a
        // field displays its result instead of an empty panel.
        if (showLatest) setResult(d.checks?.[0]?.result || null);
      })
      .catch(() => {});
  }, [farmId]);

  useEffect(() => {
    // A photo picked for the previous field must not carry over.
    setFile(null); setPreview(null); setErr("");
    loadSide(true);
    const savedCrop = localStorage.getItem(`agripulse_health_crop_${farmId}`);
    setCropInput(savedCrop || farm?.crop || "");
    api("/crop-health/pests").then(setReference).catch(() => {});
  }, [farmId, farm?.crop, loadSide]);

  useEffect(() => {
    if (!farmId) return;
    try { localStorage.setItem(`agripulse_health_crop_${farmId}`, cropInput); } catch { /* storage unavailable */ }
  }, [farmId, cropInput]);

  const pick = (f) => {
    setFile(f); setResult(null); setErr("");
    if (f) setPreview(URL.createObjectURL(f)); else setPreview(null);
  };

  const analyze = async () => {
    if (!file) return;
    setBusy(true); setErr("");
    try {
      const fd = new FormData();
      fd.append("image", file);
      if (cropInput) fd.append("crop", cropInput);
      if (farmId) fd.append("farm_id", farmId);
      const token = localStorage.getItem("agripulse_token");
      const res = await fetch(`/api/crop-health/analyze`, {
        method: "POST", headers: { Authorization: `Bearer ${token}` }, body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Analysis failed (${res.status})`);
      setResult(data);
      loadSide();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Crop health</h1>
        <p className="muted">Upload a leaf photo for disease/pest analysis, track your crop health score and browse the symptom reference.</p>
      </div>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)_minmax(0,0.6fr)]">
        {/* Upload */}
        <div className="glass p-6 flex flex-col gap-3">
          <h2 className="display text-lg font-semibold">Analyze a leaf</h2>
          <label className="field">Crop (optional, improves advice)
            <input className="input" placeholder="e.g. tomato" value={cropInput} onChange={(e) => setCropInput(e.target.value)} />
          </label>
          <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
          <button className="btn" onClick={() => fileRef.current?.click()}>Choose leaf photo</button>
          {preview && (
            <img src={preview} alt="Leaf preview" className="rounded-xl max-h-56 object-contain border" style={{ borderColor: "var(--border)" }} />
          )}
          <button className="btn btn-primary" onClick={analyze} disabled={!file || busy}>{busy ? "Analyzing…" : "Analyze image"}</button>
          {err && <p className="text-sm text-danger" role="alert">{err}</p>}
          <p className="text-xs muted">Tip: a close-up photo of an affected leaf against a plain background gives the best result. Max 8 MB.</p>
        </div>

        {/* Result */}
        <div className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Analysis result</h2>
          {!result && !busy && <p className="muted">Upload a leaf photo and press Analyze.</p>}
          {busy && <p className="muted">Reading pixels and matching symptoms…</p>}
          {result && (
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <span className={`pill ${result.category === "healthy" ? "text-leaf" : "text-danger"}`}>
                  {result.category === "healthy" ? "✔ Healthy" : result.category === "disease" ? "⚠ Disease" : "🐛 Pest"}
                </span>
                <span className="display text-xl font-semibold">{result.candidates?.[0]?.label || result.top_prediction}</span>
                <span className="muted text-sm">{Math.round(result.confidence * 100)}% confidence</span>
                {result.severity && result.severity !== "healthy" && (
                  <span className={`pill ${result.severity === "severe" ? "text-danger" : "text-sun"}`}>
                    Severity: {result.severity} (~{result.severity_percent}%)
                  </span>
                )}
              </div>
              {result.disease && (
                <div className="mt-3 text-sm">
                  <div><strong>{result.disease.name}</strong> — {result.disease.pathogen} ({result.disease.type})</div>
                  <div className="muted mt-1">{result.disease.symptoms}</div>
                  <div className="muted mt-1">Favors: {result.disease.conditions}</div>
                </div>
              )}
              {result.pest && (
                <div className="mt-3 text-sm">
                  <div><strong>{result.pest.name}</strong> ({result.pest.type})</div>
                  <div className="muted mt-1">{result.pest.symptoms}</div>
                </div>
              )}
              {result.crop_context && <div className="text-sm mt-2 text-sun">{result.crop_context}</div>}
              {result.model_variant && !result.model_variant.error && (
                <div className="text-xs muted mt-2">
                  Model check: <strong>{result.model_variant.model}</strong> also predicts {result.model_variant.predicted_class}.
                </div>
              )}
              {(result.prevention || result.management) && (
                <div className="mt-3">
                  <div className="text-sm font-semibold">{result.prevention ? "Prevention & management" : "Management"}</div>
                  <ul className="text-sm mt-1 flex flex-col gap-1">
                    {(result.prevention || result.management).map((s, i) => <li key={i}>• {s}</li>)}
                  </ul>
                </div>
              )}
              {result.advice && <p className="text-sm mt-3 text-leaf">{result.advice}</p>}
              <details className="mt-3">
                <summary className="text-xs muted cursor-pointer">Image features used</summary>
                <div className="text-xs muted mt-1">
                  necrotic {(result.features?.necrotic_ratio * 100).toFixed(1)}% · chlorotic {(result.features?.chlorotic_ratio * 100).toFixed(1)}% ·
                  powdery {(result.features?.powdery_ratio * 100).toFixed(1)}% · spot density {(result.features?.spot_density * 100).toFixed(1)}%
                </div>
              </details>
            </div>
          )}
        </div>

        {/* Score */}
        <div className="glass p-6 flex flex-col items-center justify-center">
          <h2 className="display text-lg font-semibold mb-2">Health score</h2>
          <HealthGauge value={score?.score ?? null} label={score?.label} factors={score?.factors} />
        </div>
      </section>

      {/* History */}
      <section className="glass p-6">
        <h2 className="display text-lg font-semibold mb-3">Analysis history</h2>
        {history.length === 0 && <p className="muted">No analyses yet.</p>}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {history.map((h) => (
            <div key={h.id} className="glass p-4">
              <div className="flex justify-between text-sm">
                <strong>{(h.result?.candidates?.[0]?.label) || h.result?.top_prediction}</strong>
                <span className={h.result?.category === "healthy" ? "text-leaf" : "text-danger"}>{h.result?.category}</span>
              </div>
              <div className="text-xs muted">{new Date(h.created_at).toLocaleString()} · {h.crop || "crop not set"} · {Math.round((h.result?.confidence || 0) * 100)}%</div>
            </div>
          ))}
        </div>
      </section>

      {/* Reference */}
      {reference && (
        <section className="glass p-6">
          <h2 className="display text-lg font-semibold mb-3">Pest & disease symptom reference</h2>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {reference.diseases.map((d) => (
              <div key={d.key} className="glass p-4 text-sm">
                <div className="font-semibold">{d.name} <span className="muted text-xs">({d.type})</span></div>
                <div className="muted">{d.symptoms}</div>
                <div className="text-xs mt-1">Favors: {d.conditions}</div>
              </div>
            ))}
            {reference.pests.map((p) => (
              <div key={p.key} className="glass p-4 text-sm">
                <div className="font-semibold">🐛 {p.name} <span className="muted text-xs">({p.type})</span></div>
                <div className="muted">{p.symptoms}</div>
                <details className="mt-1"><summary className="text-xs cursor-pointer">Management</summary>
                  <ul className="text-xs mt-1">{p.management.map((m, i) => <li key={i}>• {m}</li>)}</ul>
                </details>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
