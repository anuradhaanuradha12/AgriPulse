import { useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";
import Icon from "../components/Icon";

const CROPS = ["", "rice", "maize", "ragi", "chickpea", "groundnut", "cotton", "sugarcane", "tomato", "banana", "coffee", "mango", "pigeonpea"];

const SOIL_FIELDS = [
  ["soil_moisture", "Soil moisture", "%", 0, 100, "0.1"],
  ["soil_temp", "Soil temperature", "°C", -10, 60, "0.1"],
  ["soil_ph", "Soil pH", "", 0, 14, "0.1"],
  ["nitrogen", "Nitrogen (N)", "mg/kg", 0, 500, "1"],
  ["phosphorus", "Phosphorus (P)", "mg/kg", 0, 300, "1"],
  ["potassium", "Potassium (K)", "mg/kg", 0, 600, "1"],
  ["air_temp", "Air temperature", "°C", -20, 55, "0.1"],
  ["air_humidity", "Air humidity", "%", 0, 100, "1"],
  ["rain_status", "Rain status", "", 0, 100, "1"],
];

export default function SoilProfile() {
  const { t } = useApp();
  const { farm, farmId, refresh } = useFarm();
  const [busy, setBusy] = useState(false);
  const [info, setInfo] = useState("");   // progress / success
  const [err, setErr] = useState("");     // real failures only
  const [entryMsg, setEntryMsg] = useState("");
  const [manual, setManual] = useState({ latitude: "", longitude: "" });
  const [settings, setSettings] = useState({ name: "", crop: "", irrigation_method: "drip", area_acres: 1, soil_type: "", previous_crop: "", sowing_date: "" });
  const [entry, setEntry] = useState({});
  const [latest, setLatest] = useState(null);
  const [insights, setInsights] = useState(null);
  const [saved, setSaved] = useState(false);

  const loadLatest = () => {
    if (!farmId) return;
    api(`/soil/data/${farmId}/latest`).then((d) => {
      setLatest(d.entry);
      setInsights(d.insights);
      // Seed the input fields from the last saved reading so they are never blank.
      if (d.entry) applyProfileReading(d.entry);
    }).catch(() => {});
  };

  useEffect(loadLatest, [farmId]);
  // Accepts either the API's flat `reading` object or the stored `soil_profile.soil` shape
  // (where pH is `ph` and soil temperature is only available as `air_temp`).
  const normalizeReading = (src) => {
    if (!src) return {};
    const allowed = new Set(SOIL_FIELDS.map(([k]) => k));
    const out = {};
    Object.entries(src).forEach(([k, v]) => {
      const key = k === "ph" ? "soil_ph" : k;
      if (key === "rain_status") { if (v) out.rain_status = v; return; }
      if (typeof v === "number" && allowed.has(key)) out[key] = v;
    });
    if (out.soil_temp == null && typeof src.air_temp === "number") out.soil_temp = src.air_temp;
    return out;
  };

  const applyProfileReading = (reading, replace = false) => {
    const body = normalizeReading(reading);
    if (!Object.keys(body).length) return false;
    setEntry((e) => (replace ? { ...body } : { ...e, ...body }));
    return true;
  };

  useEffect(() => {
    const prof = farm?.soil_profile;
    if (!prof) return;
    applyProfileReading(prof.reading || prof.soil);
  }, [farm?.soil_profile]);

  const analyse = async (lat, lon, attempt = 0) => {
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      setErr("Enter a valid latitude and longitude.");
      return null;
    }
    // Use the resolved farm's id: the farmId in localStorage can be stale after the
    // database is reseeded, which made the API answer "Farm not found".
    const targetFarmId = farm?.id || farmId;
    if (!targetFarmId) {
      setErr("No farm is linked to this account yet. Create your farm details on the right, then detect again.");
      return null;
    }
    setBusy(true); setErr(""); setInfo("Looking up your village and soil layers…");
    try {
      const p = await api("/soil/profile", { method: "POST", body: { latitude: lat, longitude: lon, farm_id: targetFarmId } });
      // Fill the input fields straight from the detected values.
      applyProfileReading(p?.reading || p?.profile?.soil, true);
      await refresh();
      loadLatest();
      setInfo("Detected values filled in below. Check them against your soil test card, edit if needed, then press Save soil reading.");
      return p;
    } catch (e) {
      // The stored farm id can outlive the record it points at. Reload the farm list once
      // and retry, so the user does not have to work out what went stale.
      if (attempt === 0 && /farm not found/i.test(e.message || "")) {
        const farms = await refresh().catch(() => []) || [];
        const freshId = farms[0]?.id;
        if (freshId && freshId !== targetFarmId) {
          return analyse(lat, lon, 1);
        }
        setInfo("");
        setErr("This farm record no longer exists on the server. Reload the page (your account may have been re-seeded) and try again.");
        setBusy(false);
        return null;
      }
      setInfo("");
      setErr(e.message);
      return null;
    } finally { setBusy(false); }
  };

  const detect = () => {
    if (!navigator.geolocation) { setErr("This browser cannot share location. Enter coordinates below."); return; }
    setBusy(true); setErr(""); setInfo("Waiting for your location permission…");
    navigator.geolocation.getCurrentPosition(
      (pos) => analyse(pos.coords.latitude, pos.coords.longitude).catch(() => {}),
      (err) => { setBusy(false); setInfo(""); setErr(`Location unavailable (${err.message}). Enter coordinates below.`); },
      { enableHighAccuracy: true, timeout: 15000 }
    );
  };

  const saveSettings = async (e) => {
    e.preventDefault();
    await api(`/farms/${farmId}`, { method: "PUT", body: { ...settings, area_acres: Number(settings.area_acres) || 1, sowing_date: settings.sowing_date || null } });
    await refresh(); setSaved(true); setTimeout(() => setSaved(false), 2500);
  };

  const submitEntry = async (e) => {
    e.preventDefault(); setEntryMsg("");
    const body = {};
    Object.entries(entry).forEach(([k, v]) => {
      if (k === "rain_status") { if (v) body.rain_status = v; return; }
      if (v !== "" && v != null) body[k] = Number(v);
    });
    try {
      const d = await api(`/soil/data/${farmId}`, { method: "POST", body });
      setEntryMsg(`Saved. ${d.new_alerts?.length ? d.new_alerts.length + " new alert(s) generated." : "No alerts - values look healthy."}`);
      loadLatest();
    } catch (e2) { setEntryMsg(e2.message); }
  };

  if (!farm) return null;
  const profile = farm.soil_profile;
  const soil = profile?.soil;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">{t("soil")}</h1>
        <p className="muted">Enter soil test values manually (from your soil health card or a kit), or auto-detect your location to pull the global soil database profile.</p>
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]">
        {/* Manual soil data entry */}
        <div className="glass p-6 flex flex-col gap-4">
          <h2 className="display text-lg font-semibold">Enter soil reading</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {SOIL_FIELDS.map(([key, label, unit, min, max, step]) => (
              <label key={key} className="field">{label}{unit ? ` (${unit})` : ""}
                {key === "rain_status" ? (
                  <select className="input" value={entry.rain_status ?? "clear"} onChange={(e) => setEntry({ ...entry, rain_status: e.target.value })}>
                    <option value="clear">Clear / no rain</option>
                    <option value="drizzle">Drizzle</option>
                    <option value="rain">Rain</option>
                    <option value="heavy">Heavy rain</option>
                  </select>
                ) : (
                  <input className="input" type="number" min={min} max={max} step={step}
                    value={entry[key] ?? ""} onChange={(e) => setEntry({ ...entry, [key]: e.target.value })} />
                )}
              </label>
            ))}
          </div>
          <button className="btn btn-primary self-start" onClick={submitEntry}>Save soil reading</button>
          {entryMsg && <p className="text-sm" role="status">{entryMsg}</p>}

          {insights && (
            <div className="flex flex-wrap gap-2 text-xs">
              {["nitrogen", "phosphorus", "potassium"].map((n) => insights[n] && (
                <span key={n} className={`pill ${insights[n] === "Low" ? "text-danger" : insights[n] === "Optimal" ? "text-leaf" : "text-sun"}`}>
                  {n.slice(0, 1).toUpperCase()}: {insights[n]}
                </span>
              ))}
              {insights.ph_class && <span className="pill">pH: {insights.ph_class}</span>}
              {insights.moisture_status && <span className="pill">Moisture: {insights.moisture_status}</span>}
            </div>
          )}
        </div>

        {/* Farm details */}
        <form className="glass p-6 flex flex-col gap-4" onSubmit={saveSettings}>
          <h2 className="display text-lg font-semibold">Farm details</h2>
          <label className="field">Farm name<input className="input" value={settings.name} onChange={(e) => setSettings({ ...settings, name: e.target.value })} /></label>
          <label className="field">Crop you are growing
            <select className="input" value={settings.crop} onChange={(e) => setSettings({ ...settings, crop: e.target.value })}>
              {CROPS.map((c) => <option key={c} value={c}>{c ? c[0].toUpperCase() + c.slice(1) : "Not decided yet"}</option>)}
            </select>
          </label>
          <label className="field">Previous crop
            <select className="input" value={settings.previous_crop} onChange={(e) => setSettings({ ...settings, previous_crop: e.target.value })}>
              {CROPS.map((c) => <option key={c} value={c}>{c ? c[0].toUpperCase() + c.slice(1) : "Unknown"}</option>)}
            </select>
          </label>
          <label className="field">Sowing date
            <input className="input" type="date" value={settings.sowing_date} onChange={(e) => setSettings({ ...settings, sowing_date: e.target.value })} />
          </label>
          <label className="field">Irrigation method
            <select className="input" value={settings.irrigation_method} onChange={(e) => setSettings({ ...settings, irrigation_method: e.target.value })}>
              <option value="drip">Drip</option><option value="sprinkler">Sprinkler</option>
              <option value="flood">Flood / furrow</option><option value="rainfed">Rain-fed</option>
            </select>
          </label>
          <label className="field">Soil type
            <select className="input" value={settings.soil_type} onChange={(e) => setSettings({ ...settings, soil_type: e.target.value })}>
              <option value="">Not set</option>
              {["Sandy", "Loamy Sand", "Sandy Loam", "Loam", "Silt Loam", "Clay Loam", "Clay"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <label className="field">Area (acres)<input className="input" type="number" min="0.1" step="0.1" value={settings.area_acres} onChange={(e) => setSettings({ ...settings, area_acres: e.target.value })} /></label>
          <button className="btn btn-primary">{saved ? "Saved" : "Save farm details"}</button>
        </form>
      </div>

      {/* Geolocation soil profile */}
      <div className="glass p-6">
        <div className="flex flex-wrap gap-3 items-center">
          <button className="btn btn-primary" onClick={detect} disabled={busy}><Icon name="pin" /> {t("detectLocation")}</button>
          {(busy || info) && <span className="muted text-sm">{info}</span>}
        </div>
        {err && <p className="text-sm text-danger mt-3" role="alert">{err}</p>}
        <form className="flex flex-wrap gap-3 items-end mt-5" onSubmit={(e) => { e.preventDefault(); analyse(Number(manual.latitude), Number(manual.longitude)); }}>
          <label className="field">Latitude<input className="input" style={{ width: 140 }} required type="number" step="any" min={-90} max={90} value={manual.latitude} onChange={(e) => setManual({ ...manual, latitude: e.target.value })} /></label>
          <label className="field">Longitude<input className="input" style={{ width: 140 }} required type="number" step="any" min={-180} max={180} value={manual.longitude} onChange={(e) => setManual({ ...manual, longitude: e.target.value })} /></label>
          <button className="btn" disabled={busy}>Use these coordinates</button>
        </form>

        {soil ? (
          <div className="mt-8">
            <div className="text-sm muted">{profile.location?.display_name || farm.address}</div>
            <div className="display text-4xl font-semibold mt-1">{soil.texture}</div>
            <div className="text-xs muted mt-1">Source: {soil.source}{soil.fallback ? ". The soil database was unreachable, so a regional estimate is shown." : ""}</div>
            <TextureBar soil={soil} />
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-6">
              <Stat label="pH (water)" value={soil.ph} />
              <Stat label="Organic carbon" value={soil.organic_carbon} unit="g/kg" />
              <Stat label="Bulk density" value={soil.bulk_density} unit="g/cm³" />
              <Stat label="Total nitrogen" value={soil.nitrogen} unit="g/kg" />
            </div>
          </div>
        ) : <p className="muted mt-8">No soil profile yet. Detect your farm location to create one.</p>}
      </div>
    </div>
  );
}

function Stat({ label, value, unit }) {
  return (
    <div>
      <div className="text-xs muted">{label}</div>
      <div className="display text-xl font-semibold">{value ?? "–"} <span className="text-xs muted font-normal">{unit}</span></div>
    </div>
  );
}

function TextureBar({ soil }) {
  const parts = [
    { k: "Sand", v: soil.sand, c: "var(--sun)" },
    { k: "Silt", v: soil.silt, c: "var(--soil)" },
    { k: "Clay", v: soil.clay, c: "var(--water)" },
  ];
  const total = parts.reduce((s, p) => s + (p.v || 0), 0) || 1;
  return (
    <div className="mt-5">
      <div className="flex h-4 rounded-full overflow-hidden" role="img" aria-label={`Sand ${soil.sand}%, silt ${soil.silt}%, clay ${soil.clay}%`}>
        {parts.map((p) => <div key={p.k} style={{ width: `${(p.v / total) * 100}%`, background: p.c }} />)}
      </div>
      <div className="flex gap-5 text-sm mt-2">
        {parts.map((p) => <span key={p.k}><span className="dot mr-1.5" style={{ color: p.c }} />{p.k} {p.v}%</span>)}
      </div>
    </div>
  );
}
