import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { getSocket } from "../socket";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

const CATEGORY_LABELS = {
  weather: "Weather (rain, heat, frost, humidity, wind)",
  soil: "Soil (pH)",
  nutrient: "Nutrients (N, P, K)",
  irrigation: "Irrigation (moisture)",
};

const THRESHOLD_FIELDS = [
  { key: "max_air_temp", label: "Heat alert above (°C)" },
  { key: "min_air_temp", label: "Frost alert below (°C)" },
  { key: "max_humidity", label: "Humidity alert above (%)" },
  { key: "rain_prob", label: "Rain forecast alert above (%)" },
  { key: "max_wind_kmh", label: "Wind alert above (km/h)" },
  { key: "min_moisture", label: "Dry soil alert below (%)" },
  { key: "max_moisture", label: "Wet soil alert above (%)" },
  { key: "min_ph", label: "Acidic pH below" },
  { key: "max_ph", label: "Alkaline pH above" },
];

export default function Alerts() {
  const { t } = useApp();
  const { farmId } = useFarm();
  const [alerts, setAlerts] = useState([]);
  const [prefs, setPrefs] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [missing, setMissing] = useState(null);

  useEffect(() => {
    if (!farmId) return;
    api(`/alerts/${farmId}`).then((d) => setAlerts(d.alerts)).catch(() => {});
    api(`/alerts/${farmId}/preferences`).then((d) => setPrefs(d.preferences)).catch(() => {});
    const s = getSocket();
    const on = (a) => setAlerts((list) => [a, ...list]);
    s.on(`alerts_${farmId}`, on);
    return () => s.off(`alerts_${farmId}`, on);
  }, [farmId]);

  useEffect(() => {
    if (!farmId) return;
    api(`/farming/missing-data/${farmId}`).then(setMissing).catch(() => {});
  }, [farmId]);

  const patch = (fn) => setPrefs((p) => fn({ ...p, categories: { ...p.categories }, thresholds: { ...p.thresholds } }));

  const setThreshold = (key, value) =>
    patch((p) => ({ ...p, thresholds: { ...p.thresholds, [key]: value === "" ? "" : Number(value) } }));

  const save = async () => {
    setBusy(true);
    setMsg("");
    try {
      const body = {
        enabled: prefs.enabled,
        categories: prefs.categories,
        thresholds: Object.fromEntries(
          Object.entries(prefs.thresholds).filter(([, v]) => v !== "" && !Number.isNaN(Number(v))),
        ),
        refresh_minutes: prefs.refresh_minutes,
      };
      const d = await api(`/alerts/${farmId}/preferences`, { method: "PUT", body });
      setPrefs(d.preferences);
      setMsg("Preferences saved. The worker checks this farm's forecast on every pass.");
    } catch (e) {
      setMsg(e.message || "Could not save preferences");
    } finally {
      setBusy(false);
    }
  };

  const refreshNow = async () => {
    setBusy(true);
    setMsg("");
    try {
      const d = await api(`/alerts/${farmId}/refresh`, { method: "POST" });
      if (d.new_alerts.length) {
        setAlerts((list) => [...d.new_alerts, ...list]);
        setMsg(`${d.new_alerts.length} new alert${d.new_alerts.length > 1 ? "s" : ""} raised from the current forecast.`);
      } else {
        setMsg("Forecast checked — nothing new to report.");
      }
    } catch (e) {
      setMsg(e.message || "Could not refresh weather alerts");
    } finally {
      setBusy(false);
    }
  };

  const markRead = async () => {
    await api(`/alerts/${farmId}/read`, { method: "POST" });
    setAlerts((l) => l.map((a) => ({ ...a, read: true })));
    window.dispatchEvent(new Event("agripulse:alerts-read"));
  };

  const unread = alerts.filter((a) => !a.read).length;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-semibold">{t("alerts")}</h1>
          <p className="muted">Soil warnings appear when a reading is saved; weather warnings are raised by the scheduled forecast worker.</p>
        </div>
        <div className="flex gap-2">
          <button className="btn" onClick={refreshNow} disabled={busy}>Refresh forecast now</button>
          {unread > 0 && <button className="btn" onClick={markRead}>Mark all {unread} as read</button>}
        </div>
      </div>

      <div className="flex flex-col gap-3">
        {alerts.length === 0 && <div className="glass p-8 muted">No alerts. Your soil nutrients are within the healthy range and the forecast is calm.</div>}
        {alerts.map((a) => (
          <div key={a.id} className="glass p-4 flex gap-4 items-start" style={!a.read ? { borderColor: "var(--danger)" } : undefined}>
            <span className="dot mt-2" style={{ color: a.read ? "var(--muted)" : "var(--danger)" }} />
            <div className="flex-1">
              <div className="font-semibold">{a.title}</div>
              <div className="text-sm">{a.message}</div>
              <div className="text-xs muted mt-1">
                {new Date(a.created_at).toLocaleString()}
                {a.category ? ` · ${a.category}` : ""}
              </div>
            </div>
            <span className="pill text-danger">{a.severity}</span>
          </div>
        ))}
      </div>

      {/* Per-farm missing-data & nutrient status */}
      {missing && missing.status && (
        <section className="glass p-5" style={{ borderColor: (missing.status.has_crop === false || missing.status.has_sowing_date === false || missing.status.has_location === false || missing.status.has_soil_reading === false) ? "var(--danger)" : "var(--border)" }}>
          <div className="flex items-center justify-between mb-2">
            <h2 className="font-semibold">Missing data & nutrient status</h2>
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

      {prefs && (
        <div className="glass p-5 flex flex-col gap-4">
          <div>
            <h2 className="font-semibold">Alert preferences</h2>
            <p className="muted text-sm">The background worker re-checks this farm{" "}
              {prefs.refresh_minutes ? `every ${prefs.refresh_minutes} minutes` : "on a schedule"} and suppresses repeats for a few hours.</p>
          </div>

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={prefs.enabled}
              onChange={(e) => patch((p) => ({ ...p, enabled: e.target.checked }))}
            />
            Enable alerts for this farm
          </label>

          <div className="grid gap-2 sm:grid-cols-2">
            {Object.entries(CATEGORY_LABELS).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={prefs.categories[key] !== false}
                  onChange={(e) => patch((p) => ({ ...p, categories: { ...p.categories, [key]: e.target.checked } }))}
                />
                {label}
              </label>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            {THRESHOLD_FIELDS.map((f) => (
              <label key={f.key} className="field">
                {f.label}
                <input
                  className="input"
                  type="number"
                  step="0.5"
                  value={prefs.thresholds[f.key] ?? ""}
                  onChange={(e) => setThreshold(f.key, e.target.value)}
                />
              </label>
            ))}
          </div>

          <div className="flex items-center gap-3">
            <button className="btn btn-primary" onClick={save} disabled={busy}>Save preferences</button>
            {msg && <span className="text-sm muted">{msg}</span>}
          </div>
        </div>
      )}
    </div>
  );
}
