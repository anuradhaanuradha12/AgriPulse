import { useCallback, useEffect, useState } from "react";
import { api } from "../../api";
import { ROLE_LABELS } from "../../roles";

const STAFF_ROLES = ["agronomist", "buyer", "government", "admin"];
const fmt = (v) => (v ? new Date(v).toLocaleDateString("en-IN", { dateStyle: "medium" }) : "");

export default function Staff() {
  const [users, setUsers] = useState([]);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({
    name: "", email: "", password: "", role: "agronomist", phone: "", village: "",
  });
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api("/admin/users")
      .then((d) => { setUsers(d.users); setErr(""); })
      .catch((e) => setErr(e.message));
  }, []);
  useEffect(() => { load(); }, [load]);

  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await api("/admin/users", { method: "POST", body: form });
      setForm({ ...form, name: "", email: "", password: "", phone: "", village: "" });
      load();
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  const toggle = async (u) => {
    try { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { active: u.active === false } }); load(); }
    catch (e) { setErr(e.message); }
  };
  const changeRole = async (u, role) => {
    try { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role } }); load(); }
    catch (e) { setErr(e.message); }
  };
  const remove = async (u) => {
    if (!window.confirm(`Delete the ${ROLE_LABELS[u.role]} account for ${u.name}?`)) return;
    try { await api(`/admin/users/${u.id}`, { method: "DELETE" }); load(); }
    catch (e) { setErr(e.message); }
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Staff accounts</h1>
        <p className="muted">Create agronomist, buyer and government logins. Farmers self-register.</p>
      </div>

      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      <form className="glass p-6 grid gap-4 md:grid-cols-3 items-end" onSubmit={submit}>
        <label className="field">Full name
          <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label className="field">Email
          <input className="input" type="email" required value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label className="field">Temporary password
          <input className="input" type="password" required minLength={6} value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <label className="field">Role
          <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            {STAFF_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
        </label>
        <label className="field">Phone
          <input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </label>
        <label className="field">Village / office
          <input className="input" value={form.village} onChange={(e) => setForm({ ...form, village: e.target.value })} />
        </label>
        <div className="md:col-span-3">
          <button className="btn btn-primary" disabled={busy}>{busy ? "Creating…" : "Create staff account"}</button>
        </div>
      </form>

      <div className="glass p-5 overflow-x-auto">
        <h2 className="font-semibold mb-3">Staff directory</h2>
        {users.length === 0 ? <p className="muted text-sm">No staff accounts yet.</p> : (
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Created</th><th /></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="font-semibold">{u.name}</td>
                  <td>{u.email}</td>
                  <td>
                    <select className="input" style={{ width: "auto" }} value={u.role}
                      onChange={(e) => changeRole(u, e.target.value)} aria-label={`Role for ${u.name}`}>
                      {STAFF_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                    </select>
                  </td>
                  <td className={u.active === false ? "text-danger" : "text-leaf"}>
                    {u.active === false ? "Disabled" : "Active"}
                  </td>
                  <td>{fmt(u.created_at)}</td>
                  <td className="flex gap-2">
                    <button className="btn btn-sm" onClick={() => toggle(u)}>
                      {u.active === false ? "Enable" : "Disable"}
                    </button>
                    <button className="btn btn-sm" onClick={() => remove(u)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
