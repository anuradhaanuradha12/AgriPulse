import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";

const TABS = ["Overview", "Regions", "Advisories", "Audit trail"];
const SEVERITIES = ["info", "watch", "critical"];
const money = (n) => `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const fmt = (v) => (v ? new Date(v).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "");

export default function Oversight() {
  const { user } = useApp();
  const [tab, setTab] = useState("Overview");
  const [overview, setOverview] = useState(null);
  const [regions, setRegions] = useState([]);
  const [audit, setAudit] = useState([]);
  const [advisories, setAdvisories] = useState([]);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [o, r, a, adv] = await Promise.all([
        api("/gov/overview"), api("/gov/regions"), api("/gov/audit?limit=100"), api("/advisories?all=1"),
      ]);
      setOverview(o.overview); setRegions(r.regions); setAudit(a.entries); setAdvisories(adv.advisories);
      setErr("");
    } catch (e) { setErr(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">District oversight</h1>
        <p className="muted">Cooperative-level view of farms, production, farm economics, expert load and market activity.</p>
      </div>

      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t}
            className={`btn btn-sm ${tab === t ? "btn-primary" : ""}`} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>

      {tab === "Overview" && <OverviewTab data={overview} />}
      {tab === "Regions" && <RegionsTab rows={regions} />}
      {tab === "Advisories" && <AdvisoriesTab items={advisories} role={user?.role} onChange={load} onError={setErr} />}
      {tab === "Audit trail" && <AuditTab rows={audit} />}
    </div>
  );
}

function Stat({ label, value, tone }) {
  return (
    <div className="glass p-4">
      <div className="text-xs muted uppercase tracking-wide">{label}</div>
      <div className={`display text-xl font-semibold ${tone || ""}`}>{value}</div>
    </div>
  );
}

function OverviewTab({ data }) {
  if (!data) return <p className="muted">Loading district data…</p>;
  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Farmers" value={data.users.farmers} />
        <Stat label="Farms · acres" value={`${data.farms} · ${data.area_acres}`} />
        <Stat label="Harvested" value={data.production.harvested.toLocaleString("en-IN")} />
        <Stat label="Margin" value={money(data.finance.margin)}
          tone={data.finance.margin >= 0 ? "text-leaf" : "text-danger"} />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Unresolved consultations" value={data.consultations.unresolved} />
        <Stat label="High-severity alerts" value={data.alerts.high} tone={data.alerts.high ? "text-danger" : ""} />
        <Stat label="Active listings" value={data.marketplace.active_listings} />
        <Stat label="Marketplace GMV" value={money(data.marketplace.gmv)} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="glass p-5 overflow-x-auto">
          <h2 className="font-semibold mb-3">Crop distribution</h2>
          {data.crop_distribution.length === 0 ? <p className="muted text-sm">No farms registered.</p> : (
            <table className="table">
              <thead><tr><th>Crop</th><th>Farms</th><th>Acres</th><th>Harvested</th><th>Revenue</th></tr></thead>
              <tbody>
                {data.crop_distribution.map((c) => {
                  const perf = data.crop_performance.find((p) => p.crop === c.crop) || {};
                  return (
                    <tr key={c.crop}>
                      <td className="font-semibold">{c.crop}</td>
                      <td>{c.farms}</td><td>{c.acres}</td>
                      <td>{perf.harvested ?? 0}</td><td>{money(perf.revenue ?? 0)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="glass p-5">
          <h2 className="font-semibold mb-3">Programme health</h2>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <Row label="Revenue" value={money(data.finance.revenue)} />
            <Row label="Recorded expenses" value={money(data.finance.expenses)} />
            <Row label="Margin %" value={`${data.finance.margin_pct}%`} />
            <Row label="Harvest losses" value={`${data.production.losses} (${data.production.records} records)`} />
            <Row label="Crop checks" value={`${data.crop_health.checks} (${data.crop_health.disease} disease · ${data.crop_health.pest} pest)`} />
            <Row label="Alerts unread" value={`${data.alerts.unread} of ${data.alerts.total}`} />
            <Row label="Consultations resolved" value={data.consultations.resolved} />
            <Row label="Marketplace orders" value={`${data.marketplace.pending_orders} pending · ${data.marketplace.fulfilled_orders} fulfilled`} />
            <Row label="Active advisories" value={data.advisories} />
            <Row label="Villages covered" value={data.villages} />
            <Row label="Agronomists" value={data.users.agronomists} />
            <Row label="Registered buyers" value={data.users.buyers} />
          </dl>
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }) {
  return (
    <div>
      <dt className="text-xs muted uppercase tracking-wide">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}

function RegionsTab({ rows }) {
  return (
    <div className="glass p-5 overflow-x-auto">
      <h2 className="font-semibold mb-3">Village scorecard</h2>
      {rows.length === 0 ? <p className="muted text-sm">No village data yet.</p> : (
        <table className="table">
          <thead><tr><th>Village</th><th>Farmers</th><th>Farms</th><th>Acres</th><th>Harvested</th><th>Revenue</th><th>Expenses</th><th>Margin</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.village}>
                <td className="font-semibold">{r.village}</td>
                <td>{r.farmers}</td><td>{r.farms}</td><td>{r.acreage}</td>
                <td>{r.harvested}</td><td>{money(r.revenue)}</td><td>{money(r.expenses)}</td>
                <td className={r.margin >= 0 ? "text-leaf" : "text-danger"}>{money(r.margin)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function AdvisoriesTab({ items, role, onChange, onError }) {
  const [form, setForm] = useState({ title: "", body: "", crop: "all", region: "all", severity: "info", expires_on: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const publish = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await api("/advisories", { method: "POST", body: form });
      setForm({ ...form, title: "", body: "" });
      onChange();
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const retire = async (id, active) => {
    try { await api(`/advisories/${id}`, { method: "PATCH", body: { active } }); onChange(); }
    catch (e) { onError(e.message); }
  };

  return (
    <div className="flex flex-col gap-5">
      <form className="glass p-6 grid gap-4" onSubmit={publish}>
        <h2 className="font-semibold">Publish a district advisory</h2>
        <div className="grid gap-4 md:grid-cols-4">
          <label className="field md:col-span-2">Title
            <input className="input" required minLength={3} value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </label>
          <label className="field">Crop
            <input className="input" value={form.crop} placeholder="all or tomato"
              onChange={(e) => setForm({ ...form, crop: e.target.value })} />
          </label>
          <label className="field">Region
            <input className="input" value={form.region} placeholder="all or village"
              onChange={(e) => setForm({ ...form, region: e.target.value })} />
          </label>
          <label className="field">Severity
            <select className="input" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label className="field">Expires on
            <input className="input" type="date" value={form.expires_on}
              onChange={(e) => setForm({ ...form, expires_on: e.target.value })} />
          </label>
          <label className="field md:col-span-2">Message
            <textarea className="input" rows={2} required minLength={10} value={form.body}
              onChange={(e) => setForm({ ...form, body: e.target.value })} />
          </label>
        </div>
        {err && <div className="text-sm text-danger" role="alert">{err}</div>}
        <div><button className="btn btn-primary" disabled={busy}>{busy ? "Publishing…" : "Publish advisory"}</button></div>
      </form>

      <div className="glass p-5">
        <h2 className="font-semibold mb-3">Published advisories</h2>
        {items.length === 0 ? <p className="muted text-sm">Nothing published yet.</p> : (
          <div className="flex flex-col gap-2">
            {items.map((a) => (
              <div key={a.id} className="flex flex-wrap items-center gap-3 p-3 rounded-lg" style={{ border: "1px solid var(--border)" }}>
                <div className="flex-1 min-w-[220px]">
                  <div className="text-xs muted">
                    <span className="font-bold uppercase">{a.severity}</span> · {a.crop} · {a.region} · {a.active ? "active" : "retired"}
                    {a.expires_on ? ` · until ${a.expires_on}` : ""}
                  </div>
                  <div className="font-semibold">{a.title}</div>
                  <div className="text-sm">{a.body}</div>
                  <div className="text-xs muted">{a.author_name} · {fmt(a.created_at)}</div>
                </div>
                <button className="btn btn-sm" onClick={() => retire(a.id, !a.active)}>
                  {a.active ? "Retire" : "Reactivate"}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function AuditTab({ rows }) {
  return (
    <div className="glass p-5 overflow-x-auto">
      <h2 className="font-semibold mb-3">Audit trail (latest 100)</h2>
      {rows.length === 0 ? <p className="muted text-sm">No privileged actions recorded yet.</p> : (
        <table className="table">
          <thead><tr><th>When</th><th>Actor</th><th>Role</th><th>Action</th><th>Entity</th><th>Detail</th></tr></thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.id}>
                <td>{fmt(e.created_at)}</td>
                <td className="font-semibold">{e.actor_name}</td>
                <td>{e.actor_role}</td><td>{e.action}</td><td>{e.entity}</td>
                <td className="text-xs muted" style={{ whiteSpace: "normal", maxWidth: 320 }}>
                  {Object.keys(e.detail || {}).length ? JSON.stringify(e.detail) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
