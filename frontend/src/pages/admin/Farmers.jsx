import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { useFarm } from "../../context/FarmContext";
import Icon from "../../components/Icon";

export default function Farmers() {
  const [farmers, setFarmers] = useState([]);
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState("");
  const { setFarmId, refresh } = useFarm();
  const navigate = useNavigate();

  const load = () => api("/admin/farmers").then((d) => setFarmers(d.farmers)).catch((e) => setMsg(e.message));
  useEffect(() => { load(); }, []);

  const remove = async (f) => {
    if (!window.confirm(`Delete ${f.name}? This also permanently deletes their farms, soil data, alerts and recommendations.`)) return;
    try {
      const d = await api(`/admin/farmers/${f.id}`, { method: "DELETE" });
      const c = d.cascade;
      setMsg(`Deleted ${f.name}: ${c.farms} farm(s), ${c.soil_entries} soil entry(ies), ${c.alerts} alert(s).`);
      load(); refresh();
    } catch (e) { setMsg(e.message); }
  };

  const view = (farmId) => { setFarmId(farmId); navigate("/"); };
  const shown = farmers.filter((f) => `${f.name} ${f.email} ${f.phone}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-semibold">Farmers</h1>
          <p className="muted">{farmers.length} registered cooperative members.</p>
        </div>
        <input className="input" style={{ maxWidth: 280 }} placeholder="Search name, email or phone" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search farmers" />
      </div>
      {msg && <div className="glass p-3 text-sm" role="status">{msg}</div>}
      <div className="glass scroll-x">
        <table className="table">
          <thead><tr><th>Name</th><th>Email</th><th>Phone</th><th>Language</th><th>Farms</th><th>Soil entries</th><th>Joined</th><th></th></tr></thead>
          <tbody>
            {shown.map((f) => (
              <tr key={f.id}>
                <td className="font-semibold">{f.name}</td>
                <td><a href={`mailto:${f.email}`} className="text-leaf">{f.email}</a></td>
                <td>{f.phone || "–"}</td>
                <td>{f.language}</td>
                <td>
                  {f.farms.map((fm) => (
                    <button key={fm.id} className="btn btn-sm mr-1" onClick={() => view(fm.id)} title={fm.address || ""}>
                      {fm.name}{fm.texture ? `, ${fm.texture}` : ""}
                    </button>
                  ))}
                </td>
                <td>{f.soil_entries}</td>
                <td className="muted">{new Date(f.created_at).toLocaleDateString()}</td>
                <td><button className="btn btn-sm btn-danger" onClick={() => remove(f)} aria-label={`Delete ${f.name}`}><Icon name="trash" size={14} /> Delete</button></td>
              </tr>
            ))}
            {shown.length === 0 && <tr><td colSpan={8} className="muted">No farmers match.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
