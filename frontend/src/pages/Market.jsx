import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";

const UNITS = ["kg", "quintal", "tonne", "bag", "piece", "dozen"];
const QUALITY = ["", "a", "b", "c"];
const money = (n) => `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const fmt = (v) => (v ? new Date(v).toLocaleDateString("en-IN", { dateStyle: "medium" }) : "");

export default function Market() {
  const { user } = useApp();
  const { farms, farmId } = useFarm();
  const role = user?.role;
  const [summary, setSummary] = useState(null);
  const [listings, setListings] = useState([]);
  const [orders, setOrders] = useState([]);
  const [err, setErr] = useState("");
  const [priceHint, setPriceHint] = useState(null);

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (role === "farmer") params.set("mine", "1");
      else params.set("status", "active");
      const d = await api(`/market/listings?${params}`);
      setListings(d.listings);
      const o = await api("/market/orders");
      setOrders(o.orders);
      const s = await api("/market/summary");
      setSummary(s.summary);
      setErr("");
    } catch (e) { setErr(e.message); }
  }, [role]);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">Marketplace</h1>
        <p className="muted">
          {role === "farmer" && "List harvest lots, accept buyer orders and book the sale against your farm."}
          {role === "buyer" && "Browse produce listed by farms in the district and place orders directly."}
          {role === "agronomist" && "Read-only view of what farmers are offering this season."}
          {role === "government" && "District market activity: listings, orders and traded value."}
          {role === "admin" && "Cooperative-wide marketplace activity."}
        </p>
      </div>

      {err && <div className="glass p-3 text-sm text-danger" role="alert">{err}</div>}

      {summary && <Summary role={role} s={summary} />}

      {role === "farmer" && (
        <>
          <ForecastCard farmId={farmId} onUse={(hint) => setPriceHint({ ...hint, ts: Date.now() })} />
          <ListingForm farms={farms} farmId={farmId} hint={priceHint} onCreated={load} />
          <MyListings items={listings} onChange={load} onError={setErr} />
          <OrdersTable orders={orders} role={role} onChange={load} onError={setErr} />
        </>
      )}

      {role === "buyer" && (
        <>
          <BrowseListings items={listings} onOrdered={load} onError={setErr} />
          <OrdersTable orders={orders} role={role} onChange={load} onError={setErr} />
        </>
      )}

      {["admin", "government", "agronomist"].includes(role) && (
        <>
          <BrowseListings items={listings} readOnly />
          <OrdersTable orders={orders} role={role} />
        </>
      )}
    </div>
  );
}

function Summary({ role, s }) {
  const cards = role === "buyer"
    ? [["Active orders", s.active_orders], ["Committed value", money(s.committed_value)],
       ["Orders placed", s.orders], ["Listings available", s.listings_available]]
    : role === "farmer"
      ? [["Active listings", s.active_listings], ["Pending orders", s.pending_orders],
         ["Pending value", money(s.pending_value)], ["Fulfilled orders", s.fulfilled_orders]]
      : [["Active listings", s.active_listings], ["Pending orders", s.pending_orders], ["Traded value", money(s.gmv)]];
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map(([label, value]) => (
        <div key={label} className="glass p-4">
          <div className="text-xs muted uppercase tracking-wide">{label}</div>
          <div className="display text-xl font-semibold">{value}</div>
        </div>
      ))}
    </div>
  );
}

function ListingForm({ farms, farmId, hint, onCreated }) {
  const [form, setForm] = useState({
    farm_id: farmId || farms[0]?.id || "", crop: "", quantity: "", unit: "kg",
    price_per_unit: "", quality_grade: "", village: "", description: "",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!form.farm_id && (farmId || farms[0]?.id)) setForm((f) => ({ ...f, farm_id: farmId || farms[0].id }));
  }, [farmId, farms]);
  // "Use this price" from the forecast panel fills crop + price in one go.
  useEffect(() => {
    if (!hint) return;
    setForm((f) => ({ ...f, crop: hint.crop, unit: hint.unit || f.unit, price_per_unit: String(hint.price) }));
  }, [hint]);

  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await api("/market/listings", { method: "POST", body: form });
      setForm({ ...form, crop: "", quantity: "", price_per_unit: "", description: "" });
      onCreated();
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  return (
    <form className="glass p-6 grid gap-4" onSubmit={submit}>
      <h2 className="font-semibold">List produce for sale</h2>
      <div className="grid gap-4 md:grid-cols-3">
        <label className="field">Farm
          <select className="input" value={form.farm_id} required
            onChange={(e) => setForm({ ...form, farm_id: e.target.value })}>
            {farms.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </label>
        <label className="field">Crop
          <input className="input" required value={form.crop}
            onChange={(e) => setForm({ ...form, crop: e.target.value })} />
        </label>
        <label className="field">Village
          <input className="input" value={form.village} onChange={(e) => setForm({ ...form, village: e.target.value })} />
        </label>
        <label className="field">Quantity
          <input className="input" required type="number" min="0.01" step="0.01" value={form.quantity}
            onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
        </label>
        <label className="field">Unit
          <select className="input" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })}>
            {UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
        <label className="field">Price per unit (₹)
          <input className="input" required type="number" min="0.01" step="0.01" value={form.price_per_unit}
            onChange={(e) => setForm({ ...form, price_per_unit: e.target.value })} />
        </label>
        <label className="field">Quality grade
          <select className="input" value={form.quality_grade}
            onChange={(e) => setForm({ ...form, quality_grade: e.target.value })}>
            {QUALITY.map((q) => <option key={q} value={q}>{q ? q.toUpperCase() : "Not graded"}</option>)}
          </select>
        </label>
        <label className="field md:col-span-2">Description
          <input className="input" value={form.description} placeholder="Variety, harvest date, pickup notes"
            onChange={(e) => setForm({ ...form, description: e.target.value })} />
        </label>
      </div>
      {err && <div className="text-sm text-danger" role="alert">{err}</div>}
      <div><button className="btn btn-primary" disabled={busy || !farms.length}>
        {busy ? "Publishing…" : "Publish listing"}
      </button></div>
    </form>
  );
}

function ForecastCard({ farmId, onUse }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!farmId) { setData(null); return; }
    let alive = true;
    setLoading(true);
    api(`/market/price-forecast/${farmId}`)
      .then((r) => { if (alive) setData(r); })
      .catch(() => { if (alive) setData(null); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [farmId]);

  if (loading && !data) return <div className="glass p-5 muted text-sm">Analysing the last one year of prices for this field…</div>;
  if (!data) return null;
  if (data.status === "missing_data") return <div className="glass p-5 text-sm muted">{data.message}</div>;

  const f = data.forecast || {};
  const cur = data.current || {};
  const y = data.year || {};
  const n = (v) => Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  const arrow = y.trend === "up" ? "▲" : y.trend === "down" ? "▼" : "▬";
  const best = data.best_months || [];

  return (
    <section className="glass p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="display text-lg font-semibold capitalize">Price you can expect — {data.crop}</h2>
          <p className="muted text-sm">
            {f.harvest_date
              ? `Harvest around ${fmt(f.harvest_date)}${f.days_away != null ? ` · ${f.days_away} day(s) away` : ""}`
              : "No harvest date recorded for this field yet"}
          </p>
        </div>
        <span className="pill text-xs" style={{ textTransform: "capitalize" }}>
          {y.trend || "stable"} over the year {arrow}
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 mt-4">
        <div>
          <div className="text-xs muted uppercase tracking-wide">Forecast at harvest</div>
          <div className="display text-3xl font-semibold text-leaf">₹{n(f.expected_price)}</div>
          <div className="text-xs muted">per quintal · likely ₹{n(f.low_price)}–₹{n(f.high_price)}</div>
        </div>
        <div>
          <div className="text-xs muted uppercase tracking-wide">Current market rate</div>
          <div className="display text-xl font-semibold">₹{n(cur.price)}</div>
          <div className="text-xs muted">per quintal{cur.date ? ` · ${fmt(cur.date)}` : ""}</div>
        </div>
        <div>
          <div className="text-xs muted uppercase tracking-wide">One-year average</div>
          <div className="display text-xl font-semibold">₹{n(y.average_price)}</div>
          <div className="text-xs muted">₹{n(y.min_price)}–₹{n(y.max_price)} · volatility {y.volatility_percent}%</div>
        </div>
        <div>
          <div className="text-xs muted uppercase tracking-wide">Best months to sell</div>
          <div className="display text-xl font-semibold">{best.map((m) => m.month).join(", ") || "—"}</div>
          <div className="text-xs muted">{best.map((m) => `${m.month} ₹${n(m.average_price)}`).join(" · ")}</div>
        </div>
      </div>

      {f.expected_price != null && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button className="btn btn-sm btn-primary"
            onClick={() => onUse({ crop: data.crop, price: f.expected_price, unit: "quintal" })}>
            Use ₹{n(f.expected_price)}/quintal in my listing
          </button>
          <span className="text-xs muted">
            {f.note} Based on {f.basis?.replace(/\.$/, "").toLowerCase() || "the past year"}.
          </span>
        </div>
      )}
      {data.ml_price_prediction && (
        <p className="text-xs text-sun mt-2">
          Trained model next-day estimate: ₹{n(data.ml_price_prediction.predicted_price)} per quintal
          {data.ml_price_prediction.change_percent != null && ` (${data.ml_price_prediction.change_percent > 0 ? "+" : ""}${data.ml_price_prediction.change_percent}% vs last price)`}
          {" · "}{data.ml_price_prediction.label}
        </p>
      )}
      <p className="text-xs muted mt-2">{data.source_note}</p>
    </section>
  );
}

function MyListings({ items, onChange, onError }) {
  const patch = async (id, body) => {
    try { await api(`/market/listings/${id}`, { method: "PATCH", body }); onChange(); }
    catch (e) { onError(e.message); }
  };
  const remove = async (id) => {
    try { await api(`/market/listings/${id}`, { method: "DELETE" }); onChange(); }
    catch (e) { onError(e.message); }
  };
  return (
    <div className="glass p-5 overflow-x-auto">
      <h2 className="font-semibold mb-3">My listings</h2>
      {items.length === 0 ? <p className="muted text-sm">Nothing listed yet.</p> : (
        <table className="table">
          <thead><tr><th>Crop</th><th>Quantity</th><th>Price</th><th>Status</th><th>Listed</th><th /></tr></thead>
          <tbody>
            {items.map((l) => (
              <tr key={l.id}>
                <td className="font-semibold">{l.crop}{l.quality_grade ? ` · grade ${l.quality_grade.toUpperCase()}` : ""}</td>
                <td>{l.quantity} {l.unit}</td>
                <td>{money(l.price_per_unit)}/{l.unit}</td>
                <td>{l.status}</td>
                <td>{fmt(l.created_at)}</td>
                <td className="flex gap-2">
                  {l.status === "active"
                    ? <button className="btn btn-sm" onClick={() => patch(l.id, { status: "withdrawn" })}>Withdraw</button>
                    : l.status === "withdrawn"
                      ? <button className="btn btn-sm" onClick={() => patch(l.id, { status: "active" })}>Relist</button>
                      : null}
                  <button className="btn btn-sm" onClick={() => remove(l.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function BrowseListings({ items, readOnly, onOrdered, onError }) {
  const [openId, setOpenId] = useState("");
  const [qty, setQty] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const order = async (id) => {
    setBusy(true);
    try {
      await api(`/market/listings/${id}/orders`, { method: "POST", body: { quantity: qty, message } });
      setOpenId(""); setQty(""); setMessage(""); onOrdered();
    } catch (e) { onError(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="glass p-5">
      <h2 className="font-semibold mb-3">Available produce</h2>
      {items.length === 0 ? <p className="muted text-sm">No active listings right now.</p> : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {items.map((l) => (
            <div key={l.id} className="p-4 rounded-lg flex flex-col gap-2" style={{ border: "1px solid var(--border)" }}>
              <div className="flex items-center justify-between">
                <div className="font-semibold">{l.crop}</div>
                <div className="text-xs muted">{l.village || "—"}</div>
              </div>
              <div className="text-sm">{l.quantity} {l.unit} available</div>
              <div className="display text-lg font-semibold">{money(l.price_per_unit)}<span className="text-xs muted">/{l.unit}</span></div>
              <div className="text-xs muted">{l.farm_name} · {l.farmer_name}{l.quality_grade ? ` · grade ${l.quality_grade.toUpperCase()}` : ""}</div>
              {l.description && <p className="text-sm">{l.description}</p>}
              {!readOnly && l.status === "active" && (
                openId === l.id ? (
                  <div className="flex flex-col gap-2 mt-1">
                    <input className="input" type="number" min="0.01" step="0.01" placeholder={`Quantity (max ${l.quantity} ${l.unit})`}
                      value={qty} onChange={(e) => setQty(e.target.value)} />
                    <input className="input" placeholder="Message (optional)" value={message}
                      onChange={(e) => setMessage(e.target.value)} />
                    <div className="flex gap-2">
                      <button className="btn btn-primary btn-sm" disabled={busy || !qty} onClick={() => order(l.id)}>
                        {busy ? "Placing…" : `Place order · ${money(Number(qty || 0) * l.price_per_unit)}`}
                      </button>
                      <button className="btn btn-sm" onClick={() => { setOpenId(""); setQty(""); setMessage(""); }}>Cancel</button>
                    </div>
                  </div>
                ) : (
                  <button className="btn btn-sm mt-1" onClick={() => { setOpenId(l.id); setQty(""); }}>Order this lot</button>
                )
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function OrdersTable({ orders, role, onChange, onError }) {
  const act = async (id, status) => {
    try { await api(`/market/orders/${id}`, { method: "PATCH", body: { status } }); onChange(); }
    catch (e) { onError(e.message); }
  };
  const title = role === "farmer" ? "Incoming orders" : role === "buyer" ? "My orders" : "All orders";
  return (
    <div className="glass p-5 overflow-x-auto">
      <h2 className="font-semibold mb-3">{title}</h2>
      {orders.length === 0 ? <p className="muted text-sm">No orders yet.</p> : (
        <table className="table">
          <thead><tr><th>Crop</th><th>Quantity</th><th>Value</th><th>{role === "buyer" ? "Farm" : "Buyer"}</th><th>Status</th><th>Placed</th><th /></tr></thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.id}>
                <td className="font-semibold">{o.crop}</td>
                <td>{o.quantity} {o.unit}</td>
                <td>{money(o.total_amount)}</td>
                <td>{role === "buyer" ? (o.farm_name || "—") : (o.buyer_name || "—")}</td>
                <td>{o.status}</td>
                <td>{fmt(o.created_at)}</td>
                <td className="flex gap-2">
                  {role === "farmer" && o.status === "pending" && (
                    <>
                      <button className="btn btn-sm" onClick={() => act(o.id, "accepted")}>Accept</button>
                      <button className="btn btn-sm" onClick={() => act(o.id, "rejected")}>Reject</button>
                    </>
                  )}
                  {role === "farmer" && o.status === "accepted" && (
                    <button className="btn btn-sm btn-primary" onClick={() => act(o.id, "fulfilled")}>Fulfil & book sale</button>
                  )}
                  {role === "buyer" && ["pending", "accepted"].includes(o.status) && (
                    <button className="btn btn-sm" onClick={() => act(o.id, "cancelled")}>Cancel</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
