import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFarm } from "../context/FarmContext";
import PlotSketch from "../components/PlotSketch";

const TABS = ["Plots", "Tasks", "Expenses", "Inventory", "Harvest & sales"];
const today = () => new Date().toISOString().slice(0, 10);

const TASK_CATEGORIES = ["sowing", "irrigation", "fertilizer", "scouting", "pruning", "harvest", "other"];
const EXPENSE_CATEGORIES = ["seed", "fertilizer", "labour", "transport", "water", "equipment", "pesticide", "other"];
const INVENTORY_CATEGORIES = ["seed", "fertilizer", "pesticide", "equipment", "other"];
const PAYMENT_STATUSES = ["pending", "partial", "paid"];

/** Fetch a list endpoint and expose a reload function. */
function useList(farmId, suffix, key) {
  const [items, setItems] = useState([]);
  const [meta, setMeta] = useState({});
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    if (!farmId) return;
    api(`/${suffix}/${farmId}`)
      .then((d) => { setItems(d[key] || []); setMeta(d); setErr(""); })
      .catch((e) => setErr(e.message));
  }, [farmId, suffix, key]);
  useEffect(() => { load(); }, [load]);
  return { items, meta, err, setErr, load };
}

const money = (n) => `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

export default function FarmOps() {
  const { farmId } = useFarm();
  const [tab, setTab] = useState("Plots");
  const [summary, setSummary] = useState(null);

  const loadSummary = useCallback(() => {
    if (!farmId) return;
    api(`/ops/summary/${farmId}`).then((d) => setSummary(d.summary)).catch(() => setSummary(null));
  }, [farmId]);
  useEffect(loadSummary, [loadSummary]);

  if (!farmId) return <p className="muted p-6">Select a farm to manage operations.</p>;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Farm operations</h1>
        <p className="muted">Plots, work calendar, expenses, input stock and crop sales - with a live margin estimate.</p>
      </div>

      {summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Revenue" value={money(summary.revenue)} />
          <Stat label="Recorded costs" value={money(summary.expense_total + summary.transport_total)} />
          <Stat label="Estimated margin" value={money(summary.estimated_margin)}
            tone={summary.estimated_margin >= 0 ? "text-leaf" : "text-danger"} />
          <Stat label="Open tasks" value={`${summary.open_tasks} (${summary.due_within_7_days} due this week)`} />
        </div>
      )}

      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map((name) => (
          <button key={name} role="tab" aria-selected={tab === name}
            className={`btn btn-sm ${tab === name ? "btn-primary" : ""}`} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </div>

      {tab === "Plots" && <PlotsTab farmId={farmId} onChanged={loadSummary} />}
      {tab === "Tasks" && <TasksTab farmId={farmId} onChanged={loadSummary} />}
      {tab === "Expenses" && <ExpensesTab farmId={farmId} onChanged={loadSummary} />}
      {tab === "Inventory" && <InventoryTab farmId={farmId} />}
      {tab === "Harvest & sales" && <TradeTab farmId={farmId} onChanged={loadSummary} />}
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

function Notice({ message }) {
  if (!message) return null;
  return <div className="glass p-3 text-sm text-danger" role="alert">{message}</div>;
}

// ---------------------------------------------------------------- plots
function PlotsTab({ farmId, onChanged }) {
  const { items, err, setErr, load } = useList(farmId, "plots", "plots");
  const emptyForm = { name: "", area_acres: "", soil_type: "", current_crop: "" };
  const [form, setForm] = useState(emptyForm);
  const [sketch, setSketch] = useState([]);
  const [editing, setEditing] = useState(null);

  const reset = () => { setForm(emptyForm); setSketch([]); setEditing(null); };

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api(`/plots/${farmId}`, { method: "POST", body: { ...form, boundary: sketch } });
      reset(); load(); onChanged();
    } catch (e2) { setErr(e2.message); }
  };

  const saveBoundary = async (id) => {
    setErr("");
    try {
      await api(`/plots/${farmId}/${id}`, { method: "PATCH", body: { boundary: sketch } });
      reset(); load();
    } catch (e2) { setErr(e2.message); }
  };

  const editBoundary = (plot) => {
    setEditing(plot.id);
    setSketch((plot.boundary || []).map((p) => [p[0], p[1]]));
  };

  const remove = async (id) => {
    try { await api(`/plots/${farmId}/${id}`, { method: "DELETE" }); load(); onChanged(); }
    catch (e2) { setErr(e2.message); }
  };

  return (
    <>
      <Notice message={err} />
      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <form className="glass p-6 flex flex-col gap-4" onSubmit={submit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="field">Plot name<input className="input" required value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label className="field">Area (acres)<input className="input" type="number" min="0" step="0.1"
              value={form.area_acres} onChange={(e) => setForm({ ...form, area_acres: e.target.value })} /></label>
            <label className="field">Soil type<input className="input" value={form.soil_type}
              onChange={(e) => setForm({ ...form, soil_type: e.target.value })} /></label>
            <label className="field">Current crop<input className="input" value={form.current_crop}
              onChange={(e) => setForm({ ...form, current_crop: e.target.value })} /></label>
          </div>
          <p className="text-xs muted">Optional: click on the grid to trace the plot outline (at least 3 corners).</p>
          <button className="btn btn-primary self-start">Add plot</button>
        </form>
        <div className="glass p-6">
          <PlotSketch points={sketch} onChange={setSketch} label="Plot boundary sketch" />
        </div>
      </div>

      {editing && (
        <div className="glass p-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="flex-1">
            <h3 className="font-semibold">Redraw boundary for “{items.find((p) => p.id === editing)?.name}”</h3>
            <p className="muted text-sm">Click to add corners; the existing shape is loaded below.</p>
          </div>
          <PlotSketch points={sketch} onChange={setSketch} height={180} label="Editing boundary" />
          <div className="flex gap-2">
            <button className="btn btn-primary" onClick={() => saveBoundary(editing)} disabled={sketch.length < 3}>Save boundary</button>
            <button className="btn" onClick={reset}>Cancel</button>
          </div>
        </div>
      )}

      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Plot</th><th>Area</th><th>Soil</th><th>Current crop</th><th>Boundary</th><th></th></tr></thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.id}>
                <td className="font-semibold">{p.name}</td>
                <td>{p.area_acres != null ? `${p.area_acres} ac` : "–"}</td>
                <td>{p.soil_type || "–"}</td>
                <td>{p.current_crop || "–"}</td>
                <td>
                  {p.boundary?.length >= 3 ? (
                    <button className="flex items-center gap-2" onClick={() => editBoundary(p)} title="Redraw boundary">
                      <PlotSketch points={p.boundary} readOnly height={52} />
                      <span className="text-xs muted">{p.boundary_area_pct != null ? `${p.boundary_area_pct}% of grid` : "outlined"}</span>
                    </button>
                  ) : (
                    <button className="btn btn-sm" onClick={() => editBoundary(p)}>Draw outline</button>
                  )}
                </td>
                <td><button className="btn btn-sm btn-danger" onClick={() => remove(p.id)}>✕</button></td>
              </tr>
            ))}
            {items.length === 0 && <tr><td colSpan={6} className="muted">No plots yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- tasks
function TasksTab({ farmId, onChanged }) {
  const { items, err, setErr, load } = useList(farmId, "tasks", "tasks");
  const [form, setForm] = useState({ title: "", category: "irrigation", due_date: today(), notes: "" });

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api(`/tasks/${farmId}`, { method: "POST", body: form });
      setForm({ ...form, title: "", notes: "" });
      load(); onChanged();
    } catch (e2) { setErr(e2.message); }
  };
  const setStatus = async (id, status) => { await api(`/tasks/${farmId}/${id}`, { method: "PATCH", body: { status } }); load(); onChanged(); };
  const remove = async (id) => { await api(`/tasks/${farmId}/${id}`, { method: "DELETE" }); load(); onChanged(); };

  return (
    <>
      <Notice message={err} />
      <form className="glass p-6 grid gap-4 md:grid-cols-5 items-end" onSubmit={submit}>
        <label className="field md:col-span-2">Task<input className="input" required value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Apply DAP to north plot" /></label>
        <label className="field">Category
          <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            {TASK_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="field">Due date<input className="input" type="date" required value={form.due_date}
          onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></label>
        <button className="btn btn-primary">Schedule</button>
      </form>
      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Due</th><th>Task</th><th>Category</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {items.map((t) => (
              <tr key={t.id} style={t.status === "done" ? { opacity: 0.6 } : undefined}>
                <td>{t.due_date}</td>
                <td className="font-semibold">{t.title}{t.notes && <div className="muted text-xs">{t.notes}</div>}</td>
                <td>{t.category}</td>
                <td>{t.status}</td>
                <td className="whitespace-nowrap">
                  {t.status !== "done" && (
                    <button className="btn btn-sm" onClick={() => setStatus(t.id, "done")}>Done</button>
                  )}
                  <button className="btn btn-sm btn-danger ml-1" onClick={() => remove(t.id)}>✕</button>
                </td>
              </tr>
            ))}
            {items.length === 0 && <tr><td colSpan={5} className="muted">Nothing scheduled.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ------------------------------------------------------------- expenses
function ExpensesTab({ farmId, onChanged }) {
  const { items, meta, err, setErr, load } = useList(farmId, "expenses", "expenses");
  const [form, setForm] = useState({ category: "seed", amount: "", date: today(), notes: "" });

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api(`/expenses/${farmId}`, { method: "POST", body: form });
      setForm({ ...form, amount: "", notes: "" });
      load(); onChanged();
    } catch (e2) { setErr(e2.message); }
  };
  const remove = async (id) => { await api(`/expenses/${farmId}/${id}`, { method: "DELETE" }); load(); onChanged(); };

  return (
    <>
      <Notice message={err} />
      <form className="glass p-6 grid gap-4 md:grid-cols-5 items-end" onSubmit={submit}>
        <label className="field">Category
          <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            {EXPENSE_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="field">Amount (₹)<input className="input" type="number" min="0" step="0.01" required
          value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></label>
        <label className="field">Date<input className="input" type="date" value={form.date}
          onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
        <label className="field">Notes<input className="input" value={form.notes}
          onChange={(e) => setForm({ ...form, notes: e.target.value })} /></label>
        <button className="btn btn-primary">Add expense</button>
      </form>
      <div className="flex items-center justify-between">
        <span className="muted text-sm">{items.length} expense(s)</span>
        <span className="font-semibold">Total: {money(meta.total)}</span>
      </div>
      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Date</th><th>Category</th><th>Amount</th><th>Notes</th><th></th></tr></thead>
          <tbody>
            {items.map((x) => (
              <tr key={x.id}>
                <td>{x.date}</td><td className="font-semibold">{x.category}</td>
                <td>{money(x.amount)}</td><td className="muted text-sm">{x.notes || "–"}</td>
                <td><button className="btn btn-sm btn-danger" onClick={() => remove(x.id)}>✕</button></td>
              </tr>
            ))}
            {items.length === 0 && <tr><td colSpan={5} className="muted">No expenses recorded.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ------------------------------------------------------------ inventory
function InventoryTab({ farmId }) {
  const { items, meta, err, setErr, load } = useList(farmId, "inventory", "items");
  const [form, setForm] = useState({
    name: "", category: "fertilizer", quantity: "", unit: "kg", reorder_level: "", expiry_date: "",
  });

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    const { name, category, quantity, unit, reorder_level, expiry_date } = form;
    try {
      await api(`/inventory/${farmId}`, {
        method: "POST",
        body: { name, category, quantity, unit, reorder_level: reorder_level || 0, expiry_date: expiry_date || null },
      });
      setForm({ ...form, name: "", quantity: "", reorder_level: "", expiry_date: "" });
      load();
    } catch (e2) { setErr(e2.message); }
  };
  const remove = async (id) => { await api(`/inventory/${farmId}/${id}`, { method: "DELETE" }); load(); };

  return (
    <>
      <Notice message={err} />
      <div className="flex flex-wrap gap-2 text-sm">
        <span className="glass px-3 py-1">{items.length} item(s)</span>
        <span className="glass px-3 py-1 text-danger">{meta.low_stock || 0} low stock</span>
        <span className="glass px-3 py-1">{meta.expiring_soon || 0} expiring within 30 days</span>
      </div>
      <form className="glass p-6 grid gap-4 md:grid-cols-6 items-end" onSubmit={submit}>
        <label className="field">Item<input className="input" required value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label className="field">Category
          <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            {INVENTORY_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="field">Quantity<input className="input" type="number" min="0" step="0.01" required
          value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></label>
        <label className="field">Unit<input className="input" value={form.unit}
          onChange={(e) => setForm({ ...form, unit: e.target.value })} /></label>
        <label className="field">Reorder at<input className="input" type="number" min="0" step="0.01"
          value={form.reorder_level} onChange={(e) => setForm({ ...form, reorder_level: e.target.value })} /></label>
        <label className="field">Expiry<input className="input" type="date" value={form.expiry_date}
          onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} /></label>
        <button className="btn btn-primary md:col-span-2">Add to stock</button>
      </form>
      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Item</th><th>Stock</th><th>Reorder at</th><th>Expiry</th><th>Flags</th><th></th></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id}>
                <td className="font-semibold">{i.name}<div className="muted text-xs">{i.category}</div></td>
                <td>{i.quantity} {i.unit}</td>
                <td>{i.reorder_level || "–"}</td>
                <td>{i.expiry_date || "–"}</td>
                <td className="text-sm">
                  {i.low_stock && <span className="text-danger">Low stock </span>}
                  {i.expiring_soon && <span className="text-danger">Expiring soon</span>}
                  {!i.low_stock && !i.expiring_soon && "–"}
                </td>
                <td><button className="btn btn-sm btn-danger" onClick={() => remove(i.id)}>✕</button></td>
              </tr>
            ))}
            {items.length === 0 && <tr><td colSpan={6} className="muted">No stock recorded.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ------------------------------------------------------ harvest & sales
function TradeTab({ farmId, onChanged }) {
  const harvest = useList(farmId, "harvest", "harvests");
  const sales = useList(farmId, "sales", "sales");
  const [hForm, setHForm] = useState({ crop: "", quantity: "", unit: "kg", grade: "", losses: "", date: today() });
  const [sForm, setSForm] = useState({
    buyer: "", crop: "", quantity: "", unit: "kg", unit_price: "", transport_cost: "",
    payment_status: "pending", date: today(),
  });
  const [err, setErr] = useState("");

  const addHarvest = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api(`/harvest/${farmId}`, { method: "POST", body: hForm });
      setHForm({ ...hForm, crop: "", quantity: "", grade: "", losses: "" });
      harvest.load(); onChanged();
    } catch (e2) { setErr(e2.message); }
  };
  const addSale = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api(`/sales/${farmId}`, { method: "POST", body: sForm });
      setSForm({ ...sForm, buyer: "", crop: "", quantity: "", unit_price: "", transport_cost: "" });
      sales.load(); onChanged();
    } catch (e2) { setErr(e2.message); }
  };
  const removeHarvest = async (id) => { await api(`/harvest/${farmId}/${id}`, { method: "DELETE" }); harvest.load(); onChanged(); };
  const removeSale = async (id) => { await api(`/sales/${farmId}/${id}`, { method: "DELETE" }); sales.load(); onChanged(); };

  return (
    <>
      <Notice message={err || harvest.err || sales.err} />

      <h2 className="display text-xl font-semibold">Harvest records</h2>
      <form className="glass p-6 grid gap-4 md:grid-cols-6 items-end" onSubmit={addHarvest}>
        <label className="field">Crop<input className="input" value={hForm.crop}
          onChange={(e) => setHForm({ ...hForm, crop: e.target.value })} placeholder="defaults to farm crop" /></label>
        <label className="field">Quantity<input className="input" type="number" min="0" step="0.01" required
          value={hForm.quantity} onChange={(e) => setHForm({ ...hForm, quantity: e.target.value })} /></label>
        <label className="field">Unit<input className="input" value={hForm.unit}
          onChange={(e) => setHForm({ ...hForm, unit: e.target.value })} /></label>
        <label className="field">Grade<input className="input" value={hForm.grade}
          onChange={(e) => setHForm({ ...hForm, grade: e.target.value })} /></label>
        <label className="field">Losses<input className="input" type="number" min="0" step="0.01"
          value={hForm.losses} onChange={(e) => setHForm({ ...hForm, losses: e.target.value })} /></label>
        <button className="btn btn-primary">Record harvest</button>
      </form>
      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Date</th><th>Crop</th><th>Quantity</th><th>Grade</th><th>Losses</th><th></th></tr></thead>
          <tbody>
            {harvest.items.map((h) => (
              <tr key={h.id}>
                <td>{h.date}</td><td className="font-semibold">{h.crop}</td>
                <td>{h.quantity} {h.unit}</td><td>{h.grade || "–"}</td><td>{h.losses || 0}</td>
                <td><button className="btn btn-sm btn-danger" onClick={() => removeHarvest(h.id)}>✕</button></td>
              </tr>
            ))}
            {harvest.items.length === 0 && <tr><td colSpan={6} className="muted">No harvests recorded.</td></tr>}
          </tbody>
        </table>
      </div>

      <h2 className="display text-xl font-semibold mt-4">Sales</h2>
      <form className="glass p-6 grid gap-4 md:grid-cols-4 items-end" onSubmit={addSale}>
        <label className="field">Buyer<input className="input" required value={sForm.buyer}
          onChange={(e) => setSForm({ ...sForm, buyer: e.target.value })} /></label>
        <label className="field">Crop<input className="input" value={sForm.crop}
          onChange={(e) => setSForm({ ...sForm, crop: e.target.value })} placeholder="defaults to farm crop" /></label>
        <label className="field">Quantity<input className="input" type="number" min="0" step="0.01" required
          value={sForm.quantity} onChange={(e) => setSForm({ ...sForm, quantity: e.target.value })} /></label>
        <label className="field">Unit price (₹)<input className="input" type="number" min="0" step="0.01" required
          value={sForm.unit_price} onChange={(e) => setSForm({ ...sForm, unit_price: e.target.value })} /></label>
        <label className="field">Transport (₹)<input className="input" type="number" min="0" step="0.01"
          value={sForm.transport_cost} onChange={(e) => setSForm({ ...sForm, transport_cost: e.target.value })} /></label>
        <label className="field">Payment
          <select className="input" value={sForm.payment_status}
            onChange={(e) => setSForm({ ...sForm, payment_status: e.target.value })}>
            {PAYMENT_STATUSES.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
        <label className="field">Date<input className="input" type="date" value={sForm.date}
          onChange={(e) => setSForm({ ...sForm, date: e.target.value })} /></label>
        <button className="btn btn-primary">Record sale</button>
      </form>
      <div className="flex items-center justify-between">
        <span className="muted text-sm">{sales.items.length} sale(s)</span>
        <span className="font-semibold">Revenue: {money(sales.meta.revenue)}</span>
      </div>
      <div className="glass overflow-x-auto">
        <table className="table">
          <thead><tr><th>Date</th><th>Buyer</th><th>Crop</th><th>Quantity</th><th>Total</th><th>Payment</th><th></th></tr></thead>
          <tbody>
            {sales.items.map((s) => (
              <tr key={s.id}>
                <td>{s.date}</td><td className="font-semibold">{s.buyer}</td><td>{s.crop}</td>
                <td>{s.quantity} {s.unit} @ {money(s.unit_price)}</td>
                <td>{money(s.total_amount)}</td><td>{s.payment_status}</td>
                <td><button className="btn btn-sm btn-danger" onClick={() => removeSale(s.id)}>✕</button></td>
              </tr>
            ))}
            {sales.items.length === 0 && <tr><td colSpan={7} className="muted">No sales recorded.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
