import { useEffect, useState } from "react";
import { api, downloadFile } from "../../api";
import { useFarm } from "../../context/FarmContext";
import Icon from "../../components/Icon";

const COLS = [
  ["timestamp", "Time"], ["soil_moisture", "Moisture %"],
  ["soil_temp", "Soil °C"], ["soil_ph", "pH"], ["nitrogen", "N"], ["phosphorus", "P"], ["potassium", "K"],
  ["air_temp", "Air °C"], ["air_humidity", "Humidity %"], ["rain_status", "Rain"], ["notes", "Notes"],
];

export default function Reports() {
  const { farms } = useFarm();
  const [f, setF] = useState({ farm_id: "", from: "", to: "", limit: 200 });
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const qs = () => {
    const p = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => {
      if (!v) return;
      if (k === "from" || k === "to") p.set(k, new Date(v).toISOString()); else p.set(k, v);
    });
    return p.toString();
  };

  const load = async () => {
    setBusy(true); setErr("");
    try { const d = await api(`/admin/reports?${qs()}`); setRows(d.rows); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const exportCsv = () => downloadFile(`/admin/reports/export.csv?${qs()}`, `krushiiq_soil_entries_${new Date().toISOString().slice(0, 10)}.csv`).catch((e) => setErr(e.message));
  const farmName = farms.find((x) => x.id === f.farm_id)?.name || "All farms";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-semibold">Data reports</h1>
          <p className="muted">Filter logged soil entries across all farms, then export to Excel or print a PDF report.</p>
        </div>
        <div className="flex gap-2 no-print">
          <button className="btn" onClick={exportCsv}><Icon name="download" /> Export to Excel (CSV)</button>
          <button className="btn" onClick={() => window.print()}><Icon name="print" /> Print PDF report</button>
        </div>
      </div>

      <form className="glass p-5 grid gap-4 md:grid-cols-5 items-end no-print" onSubmit={(e) => { e.preventDefault(); load(); }}>
        <label className="field md:col-span-2">Farm
          <select className="input" value={f.farm_id} onChange={(e) => setF({ ...f, farm_id: e.target.value })}>
            <option value="">All farms</option>
            {farms.map((x) => <option key={x.id} value={x.id}>{x.name}{x.farmer_name ? ` (${x.farmer_name})` : ""}</option>)}
          </select>
        </label>
        <label className="field">From<input className="input" type="datetime-local" value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} /></label>
        <label className="field">To<input className="input" type="datetime-local" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} /></label>
        <button className="btn btn-primary" disabled={busy}>{busy ? "Loading…" : "Show entries"}</button>
      </form>

      <div className="hidden print:block">
        <h2 className="display text-xl font-semibold">KrushiIQ Nova soil data report</h2>
        <p>{farmName}. Generated {new Date().toLocaleString()}. {rows.length} entries.</p>
      </div>

      {err && <div className="glass p-3 text-danger">{err}</div>}
      <div className="glass scroll-x">
        <table className="table">
          <thead><tr>{COLS.map(([, l]) => <th key={l}>{l}</th>)}</tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                {COLS.map(([k]) => (
                  <td key={k}>{k === "timestamp" ? new Date(r[k]).toLocaleString() : r[k] ?? "–"}</td>
                ))}
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={COLS.length} className="muted">No entries match these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
