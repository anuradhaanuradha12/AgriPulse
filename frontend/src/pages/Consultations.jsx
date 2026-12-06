import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

const STATUSES = ["open", "in_review", "answered", "resolved"];
const URGENCIES = ["low", "normal", "high"];
const STATUS_TONE = { open: "text-water", in_review: "text-sun", answered: "text-leaf", resolved: "muted" };

const fmt = (v) => (v ? new Date(v).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "");

export default function Consultations() {
  const { user } = useApp();
  const { farms, farmId } = useFarm();
  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState(null);
  const [activeId, setActiveId] = useState("");
  const [advisories, setAdvisories] = useState([]);
  const [status, setStatus] = useState("");
  const [err, setErr] = useState("");

  const staff = ["agronomist", "admin", "government"].includes(user?.role);
  const active = rows.find((r) => r.id === activeId) || null;

  const load = useCallback(async () => {
    try {
      const d = await api(`/consultations${status ? `?status=${status}` : ""}`);
      setRows(d.consultations);
      setActiveId((cur) => (d.consultations.some((c) => c.id === cur) ? cur : d.consultations[0]?.id || ""));
      setErr("");
    } catch (e) { setErr(e.message); }
    if (staff) api("/consultations/summary").then((s) => setSummary(s.summary)).catch(() => {});
    api("/advisories").then((a) => setAdvisories(a.advisories)).catch(() => {});
  }, [status, staff]);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Expert consultations</h1>
        <p className="muted">
          {user?.role === "farmer"
            ? "Ask an agronomist about a crop problem and follow the answer in one thread."
            : "Triage farmer questions, reply with advice and close the loop."}
        </p>
      </div>

      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      {staff && summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Waiting for a reply" value={summary.open + summary.in_review} />
          <Stat label="Answered" value={summary.answered} />
          <Stat label="Resolved" value={summary.resolved} />
          <Stat label="High urgency" value={summary.high_urgency_open} tone={summary.high_urgency_open ? "text-danger" : ""} />
        </div>
      )}

      {user?.role === "farmer" && <AskForm farms={farms} farmId={farmId} onCreated={load} />}

      <div className="grid gap-5 lg:grid-cols-[340px_1fr] items-start">
        <div className="glass p-4">
          <div className="flex items-center justify-between gap-2 mb-3">
            <h2 className="font-semibold">Threads</h2>
            <select className="input" style={{ width: "auto" }} value={status} onChange={(e) => setStatus(e.target.value)}
              aria-label="Filter by status">
              <option value="">All</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
            </select>
          </div>
          {rows.length === 0 && <p className="muted text-sm">No consultations yet.</p>}
          <div className="flex flex-col gap-2">
            {rows.map((c) => (
              <button key={c.id} onClick={() => setActiveId(c.id)}
                className="text-left p-3 rounded-lg"
                style={{
                  display: "block", width: "100%",
                  background: activeId === c.id ? "color-mix(in srgb, var(--water) 16%, transparent)" : "transparent",
                  border: `1px solid ${activeId === c.id ? "var(--water)" : "var(--border)"}`,
                  borderLeft: `4px solid ${activeId === c.id ? "var(--water)" : "transparent"}`,
                }}>
                <div className="font-semibold text-sm truncate">{c.subject}</div>
                <div className="text-xs muted">
                  {c.farmer_name || "Farmer"} · {c.crop || "crop"} · {c.village || "—"}
                </div>
                <div className="text-xs mt-1">
                  <span className={`font-semibold ${STATUS_TONE[c.status] || ""}`}>{c.status.replace("_", " ")}</span>
                  {c.urgency === "high" && <span className="text-danger font-semibold"> · urgent</span>}
                  {" · "}{fmt(c.created_at)}
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="glass p-6">
          {!active && <p className="muted">Select a thread to read the conversation.</p>}
          {active && <Thread key={active.id} c={active} onChanged={load} />}
        </div>
      </div>

      <AdvisoryBoard items={advisories} />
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

function AskForm({ farms, farmId, onCreated }) {
  const [form, setForm] = useState({
    farm_id: farmId || farms[0]?.id || "", subject: "", description: "", urgency: "normal",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!form.farm_id && (farmId || farms[0]?.id)) setForm((f) => ({ ...f, farm_id: farmId || farms[0].id })); },
    [farmId, farms]);

  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await api("/consultations", { method: "POST", body: form });
      setForm({ ...form, subject: "", description: "", urgency: "normal" });
      onCreated();
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  return (
    <form className="glass p-6 grid gap-4" onSubmit={submit}>
      <h2 className="font-semibold">Ask a new question</h2>
      <div className="grid gap-4 md:grid-cols-3">
        <label className="field">Farm
          <select className="input" value={form.farm_id} onChange={(e) => setForm({ ...form, farm_id: e.target.value })} required>
            {farms.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </label>
        <label className="field">Subject
          <input className="input" required minLength={3} value={form.subject}
            onChange={(e) => setForm({ ...form, subject: e.target.value })} />
        </label>
        <label className="field">Urgency
          <select className="input" value={form.urgency} onChange={(e) => setForm({ ...form, urgency: e.target.value })}>
            {URGENCIES.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
      </div>
      <label className="field">What is happening?
        <textarea className="input" rows={3} required minLength={10} value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })} />
      </label>
      {err && <div className="text-sm text-danger" role="alert">{err}</div>}
      <div><button className="btn btn-primary" disabled={busy || !farms.length}>
        {busy ? "Sending…" : "Send to agronomist"}
      </button></div>
    </form>
  );
}

function Thread({ c, onChanged }) {
  const { user } = useApp();
  const [body, setBody] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const canReply = ["agronomist", "admin"].includes(user?.role)
    || (user?.role === "farmer" && c.farmer_id === user.id);
  const canResolve = canReply || user?.role === "government";

  const post = async (path, payload) => {
    setErr(""); setBusy(true);
    try { await api(path, { method: "POST", body: payload }); setBody(""); onChanged(); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const send = async (e) => { e.preventDefault(); await post(`/consultations/${c.id}/replies`, { body }); };
  const setStatus = async (s) => {
    setErr(""); setBusy(true);
    try { await api(`/consultations/${c.id}`, { method: "PATCH", body: { status: s } }); onChanged(); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="display text-xl font-semibold">{c.subject}</h2>
          <div className="text-sm muted">
            {c.farmer_name || "Farmer"} · {c.farm_name || "farm"} · {c.crop || "crop"} · raised {fmt(c.created_at)}
          </div>
          {(c.replies || []).some((r) => r.author_role === "ai") ? (
            <div className="text-xs text-water mt-1">AI has answered. An agronomist is still reviewing this thread.</div>
          ) : (
            <div className="text-xs muted mt-1">No AI analysis on this thread yet.</div>
          )}
        </div>
        <div className="text-sm">
          <span className={`font-semibold ${STATUS_TONE[c.status] || ""}`}>{c.status.replace("_", " ")}</span>
          {c.urgency === "high" && <span className="text-danger font-semibold"> · high urgency</span>}
        </div>
      </div>

      <p className="whitespace-pre-wrap">{c.description}</p>

      <div className="flex flex-col gap-3">
        {(c.replies || []).map((r, i) => {
          const isAi = r.author_role === "ai" || r.ai;
          return (
            <div key={i} className="p-3 rounded-lg"
              style={{
                background: isAi ? "color-mix(in srgb, var(--water) 10%, transparent)" : "color-mix(in srgb, var(--leaf) 7%, transparent)",
                borderLeft: `3px solid ${isAi ? "var(--water)" : "var(--leaf)"}`,
              }}>
              <div className="text-xs muted">
                {r.author_name} ({isAi ? "AI first pass" : r.author_role}) · {fmt(r.created_at)}
                {isAi && r.engine ? ` · ${r.engine}` : ""}
              </div>
              <div className="whitespace-pre-wrap text-sm">{r.body}</div>
            </div>
          );
        })}
        {(!c.replies || c.replies.length === 0) && <p className="muted text-sm">No replies yet.</p>}
      </div>

      {err && <div className="text-sm text-danger" role="alert">{err}</div>}

      <div className="flex flex-wrap gap-2">
        {user?.role === "agronomist" && (!c.assigned_to || c.assigned_to === user.id) && c.status !== "resolved" && (
          <button className="btn btn-sm" disabled={busy} onClick={() => post(`/consultations/${c.id}/claim`, {})}>
            Claim this question
          </button>
        )}
        {canResolve && c.status !== "resolved" && (
          <button className="btn btn-sm" disabled={busy} onClick={() => setStatus("resolved")}>Mark resolved</button>
        )}
        {canResolve && c.status === "resolved" && (
          <button className="btn btn-sm" disabled={busy} onClick={() => setStatus("open")}>Reopen</button>
        )}
        {c.status !== "resolved" && (
          <button className="btn btn-sm" disabled={busy}
            onClick={() => post(`/consultations/${c.id}/ai-reply`, {})}>
            {busy ? "Analysing…" : "Ask AI for analysis"}
          </button>
        )}
      </div>

      {canReply && c.status !== "resolved" && (
        <form onSubmit={send} className="flex flex-col gap-2">
          <label className="field">
            {user?.role === "farmer" ? "Add more detail" : "Your advice"}
            <textarea className="input" rows={3} value={body} required minLength={2} disabled={busy}
              placeholder={user?.role === "farmer"
                ? "Describe what you see on the crop — this goes to the agronomist."
                : "Tell the farmer what to do next."}
              onChange={(e) => setBody(e.target.value)} />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn btn-primary" disabled={busy || body.trim().length < 2}>
              {busy ? "Sending…" : "Send reply"}
            </button>
            <span className="text-xs muted" role={busy ? "status" : undefined}>
              {busy
                ? "Sending your reply — the AI follow-up takes a few seconds."
                : body.trim().length < 2 ? "Type your message above to enable Send reply." : ""}
            </span>
          </div>
        </form>
      )}
      {c.assigned_name && <p className="text-xs muted">Handled by {c.assigned_name}</p>}
    </div>
  );
}

function AdvisoryBoard({ items }) {
  if (!items.length) return null;
  return (
    <div className="glass p-5">
      <h2 className="font-semibold mb-3">Advisory board</h2>
      <div className="grid gap-3 md:grid-cols-2">
        {items.slice(0, 6).map((a) => (
          <div key={a.id} className="p-3 rounded-lg" style={{ border: "1px solid var(--border)" }}>
            <div className="flex items-center gap-2">
              <span className={`text-xs font-bold uppercase ${a.severity === "critical" ? "text-danger" : a.severity === "watch" ? "text-sun" : "text-leaf"}`}>
                {a.severity}
              </span>
              <span className="text-xs muted">{a.crop === "all" ? "all crops" : a.crop} · {a.region === "all" ? "district" : a.region}</span>
            </div>
            <div className="font-semibold text-sm mt-1">{a.title}</div>
            <p className="text-sm whitespace-pre-wrap">{a.body}</p>
            <div className="text-xs muted mt-1">{a.author_name} · {fmt(a.created_at)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
