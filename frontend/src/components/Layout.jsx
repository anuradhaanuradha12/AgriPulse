import { useEffect, useRef, useState } from "react";
import { NavLink, Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";
import { LANGUAGES } from "../i18n";
import { api } from "../api";
import { getSocket, subscribeFarm } from "../socket";
import Icon from "./Icon";
import { ROLE_LABELS, isFarmRole } from "../roles";
import { refreshTranslation } from "../translate";

export default function Layout() {
  const { user, logout, theme, setTheme, lang, setLang, t } = useApp();
  const { farms, farmId, setFarmId } = useFarm();
  const [unread, setUnread] = useState(0);
  const [alerts, setAlerts] = useState([]);
  const [bellOpen, setBellOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [toast, setToast] = useState(null);
  const bellRef = useRef(null);
  const toastTimer = useRef(null);
  const navigate = useNavigate();
  const location = useLocation();
  const isAdmin = user?.role === "admin";
  const farmRole = isFarmRole(user?.role);

  // Newly rendered page text needs the translator re-applied after navigation.
  useEffect(() => {
    const id = setTimeout(refreshTranslation, 400);
    return () => clearTimeout(id);
  }, [location.pathname]);

  // Notification popup: initial alerts + live NPK alerts over WebSocket (spec 3.3)
  useEffect(() => {
    if (!farmId) return;
    let cancelled = false;
    api(`/alerts/${farmId}`).then((d) => {
      if (cancelled) return;
      setAlerts(d.alerts || []);
      setUnread(d.unread || 0);
    }).catch(() => {});
    subscribeFarm(farmId);
    const s = getSocket();
    const ev = `alerts_${farmId}`;
    const onAlert = (a) => {
      setAlerts((list) => [a, ...list].slice(0, 50));
      setUnread((n) => n + 1);
      setToast(a);
      clearTimeout(toastTimer.current);
      toastTimer.current = setTimeout(() => setToast(null), 7000);
    };
    const onRead = () => { setUnread(0); setAlerts((list) => list.map((a) => ({ ...a, read: true }))); };
    s.on(ev, onAlert);
    window.addEventListener("agripulse:alerts-read", onRead);
    return () => {
      cancelled = true;
      s.off(ev, onAlert);
      window.removeEventListener("agripulse:alerts-read", onRead);
      clearTimeout(toastTimer.current);
    };
  }, [farmId]);

  // Close the notification popup on outside click or Escape.
  useEffect(() => {
    if (!bellOpen) return;
    const onDown = (e) => { if (bellRef.current && !bellRef.current.contains(e.target)) setBellOpen(false); };
    const onKey = (e) => { if (e.key === "Escape") setBellOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [bellOpen]);

  const markAllRead = async () => {
    if (!farmId) return;
    setAlerts((list) => list.map((a) => ({ ...a, read: true })));
    setUnread(0);
    try {
      await api(`/alerts/${farmId}/read`, { method: "POST" });
      window.dispatchEvent(new Event("agripulse:alerts-read"));
    } catch { /* count refreshes on next load */ }
  };

  const farmerLinks = [
    { to: "/", label: t("dashboard"), icon: "field", end: true },
    { to: "/soil", label: t("soil"), icon: "soil" },
    { to: "/weather", label: t("weather"), icon: "sun" },
    { to: "/crops", label: t("crops"), icon: "ai" },
    { to: "/irrigation", label: t("irrigation"), icon: "drop" },
    { to: "/health", label: t("cropHealth"), icon: "leaf" },
    { to: "/growth", label: t("growth"), icon: "growth" },
    { to: "/activities", label: t("activities"), icon: "list" },
    { to: "/farm-ops", label: "Farm ops", icon: "field" },
    { to: "/consultations", label: "Ask an expert", icon: "mic" },
    { to: "/market", label: "Marketplace", icon: "store" },
    { to: "/reports", label: t("reports"), icon: "report" },
    { to: "/agronomist", label: t("agronomist"), icon: "mic" },
    { to: "/alerts", label: t("alerts"), icon: "bell", badge: unread },
    { to: "/farming", label: "Farm decisions", icon: "tool" },
  ];
  const adminLinks = [
    { to: "/admin", label: "Control center", icon: "hub", end: true },
    { to: "/admin/farmers", label: "Farmers", icon: "users" },
    { to: "/admin/staff", label: "Staff accounts", icon: "users" },
    { to: "/admin/reports", label: "Data reports", icon: "report" },
    { to: "/oversight", label: "District oversight", icon: "hub" },
    { to: "/consultations", label: "Consultations", icon: "mic" },
    { to: "/market", label: "Marketplace", icon: "store" },
  ];
  const agronomistLinks = [
    { to: "/consultations", label: "Consultation queue", icon: "mic" },
    { to: "/market", label: "Marketplace", icon: "store" },
  ];
  const buyerLinks = [{ to: "/market", label: "Marketplace", icon: "store" }];
  const governmentLinks = [
    { to: "/oversight", label: "District oversight", icon: "hub" },
    { to: "/consultations", label: "Expert desk", icon: "mic" },
    { to: "/market", label: "Marketplace", icon: "store" },
  ];
  const roleLinks = { agronomist: agronomistLinks, buyer: buyerLinks, government: governmentLinks }[user?.role] || [];
  // Admin sees the cooperative links plus the farm view, without duplicating the shared pages.
  const farmLinks = isAdmin
    ? farmerLinks.filter((l) => !["/consultations", "/market"].includes(l.to))
    : farmerLinks;

  const nav = (
    <nav className="flex flex-col gap-1" onClick={() => setMenuOpen(false)}>
      {isAdmin && <div className="text-xs muted px-3 pt-2 pb-1">Cooperative</div>}
      {isAdmin && adminLinks.map((l) => <NavItem key={l.to} {...l} />)}
      {isAdmin && <div className="text-xs muted px-3 pt-4 pb-1">Farm view</div>}
      {roleLinks.map((l) => <NavItem key={l.to} {...l} />)}
      {(farmRole || isAdmin) && farmLinks.map((l) => <NavItem key={l.to} {...l} />)}
    </nav>
  );

  return (
    <div className="min-h-screen md:grid md:grid-cols-[250px_1fr]">
      <aside className="no-print hidden md:flex flex-col gap-6 p-5 sticky top-0 h-screen border-r" style={{ borderColor: "var(--border)" }}>
        <Brand />
        {nav}
        <div className="mt-auto text-sm">
          <div className="font-semibold">{user?.name}</div>
          <div className="muted text-xs mb-3">{ROLE_LABELS[user?.role] || "Member"}</div>
          <button className="btn btn-sm w-full" onClick={() => { logout(); navigate("/login"); }}>
            <Icon name="logout" size={15} /> {t("signOut")}
          </button>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="no-print sticky top-0 z-20 flex flex-wrap items-center gap-2 md:gap-3 px-4 md:px-8 py-3"
          style={{ background: "color-mix(in srgb, var(--bg) 75%, transparent)", backdropFilter: "blur(12px)", borderBottom: "1px solid var(--border)" }}>
          <button className="md:hidden btn btn-sm" aria-label="Open menu" onClick={() => setMenuOpen((o) => !o)}>☰</button>
          <div className="md:hidden hidden sm:block"><Brand small /></div>
          {farmRole && farms.length > 0 && (
            <select className="input order-last sm:order-none basis-full sm:basis-auto" style={{ maxWidth: 260 }} value={farmId} onChange={(e) => setFarmId(e.target.value)} aria-label="Select farm">
              {farms.map((f) => <option key={f.id} value={f.id}>{f.name}{isAdmin && f.farmer_name ? ` (${f.farmer_name})` : ""}</option>)}
            </select>
          )}
          <div className="ml-auto flex items-center gap-2">
            <select className="input" style={{ width: "auto" }} value={lang} onChange={(e) => setLang(e.target.value)} aria-label="Language">
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native}</option>)}
            </select>
            <button className="btn btn-sm" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
              <Icon name={theme === "dark" ? "sun" : "moon"} />
            </button>
            {farmRole && (
              <div className="relative" ref={bellRef}>
                <button className="btn btn-sm relative" onClick={() => setBellOpen((o) => !o)}
                  aria-label={`${unread} unread alerts`} aria-expanded={bellOpen}>
                  <Icon name="bell" />
                  {unread > 0 && <span className="absolute -top-1.5 -right-1.5 text-[10px] font-bold rounded-full px-1.5"
                    style={{ background: "var(--danger)", color: "white" }}>{unread > 99 ? "99+" : unread}</span>}
                </button>
                {bellOpen && (
                  <div className="glass absolute right-0 top-[calc(100%+8px)] z-50 w-[min(92vw,390px)] overflow-hidden no-print"
                    role="dialog" aria-label="Notifications">
                    <div className="flex items-center justify-between gap-2 px-4 py-3 border-b" style={{ borderColor: "var(--border)" }}>
                      <div className="font-semibold">
                        {unread > 0 ? `${unread} new notification${unread > 1 ? "s" : ""}` : "Notifications"}
                      </div>
                      <button className="btn btn-sm" onClick={() => setBellOpen(false)} aria-label="Close notifications">×</button>
                    </div>
                    <div className="max-h-[60vh] overflow-auto flex flex-col">
                      {alerts.length === 0 && (
                        <div className="px-4 py-6 text-sm muted">No alerts. Your soil nutrients are within the healthy range and the forecast is calm.</div>
                      )}
                      {alerts.slice(0, 20).map((a) => (
                        <div key={a.id} className="px-4 py-3 border-b flex gap-3 items-start text-sm"
                          style={{ borderColor: "var(--border)", background: a.read ? "transparent" : "color-mix(in srgb, var(--danger) 7%, transparent)" }}>
                          <span className="dot mt-1.5 shrink-0" style={{ color: a.read ? "var(--muted)" : "var(--danger)" }} />
                          <div className="flex-1 min-w-0">
                            <div className="font-semibold">{a.title}</div>
                            <div className="muted">{a.message}</div>
                            <div className="text-xs muted mt-0.5">
                              {a.created_at ? new Date(a.created_at).toLocaleString() : ""}
                              {a.category ? ` · ${a.category}` : ""}
                            </div>
                          </div>
                          <span className="pill text-danger shrink-0">{a.severity}</span>
                        </div>
                      ))}
                    </div>
                    <div className="flex items-center justify-between gap-2 px-4 py-3">
                      {unread > 0
                        ? <button className="btn btn-sm" onClick={markAllRead}>Mark all as read</button>
                        : <span className="text-xs muted">All caught up</span>}
                      <Link to="/alerts" className="btn btn-sm" onClick={() => setBellOpen(false)}>
                        Alert settings
                      </Link>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        {menuOpen && (
          <div className="md:hidden glass m-3 p-3 no-print">
            {nav}
            <button className="btn btn-sm w-full mt-3" onClick={() => { logout(); navigate("/login"); }}>{t("signOut")}</button>
          </div>
        )}

        <main className="print-area px-4 md:px-8 py-6 max-w-[1400px]">
          <Outlet />
        </main>
      </div>

      {toast && (
        <div role="status" className="glass fixed bottom-5 right-5 z-50 p-4 max-w-sm no-print flex gap-3 items-start"
          style={{ borderColor: "var(--danger)" }}>
          <div className="flex-1 cursor-pointer" onClick={() => { setToast(null); setBellOpen(true); }}>
            <div className="font-semibold text-danger">{toast.title}</div>
            <div className="text-sm">{toast.message}</div>
            <div className="text-xs muted mt-1">Click to open notifications</div>
          </div>
          <button className="btn btn-sm" aria-label="Dismiss notification" onClick={() => setToast(null)}>×</button>
        </div>
      )}
    </div>
  );
}

function NavItem({ to, label, icon, end, badge }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
      <Icon name={icon} /> <span className="flex-1">{label}</span>
      {badge > 0 && <span className="text-xs font-bold text-danger">{badge}</span>}
    </NavLink>
  );
}

export function Brand({ small }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg width={small ? 26 : 34} height={small ? 26 : 34} viewBox="0 0 40 40" aria-hidden="true">
        <path d="M4 26h8l3-8 5 14 4-20 4 14h8" fill="none" stroke="var(--leaf)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"
          style={{ filter: "drop-shadow(0 0 4px var(--leaf))" }} />
      </svg>
      <div>
        <div className="display font-bold text-lg leading-none">AgriPulse</div>
        {!small && <div className="text-xs muted">Smart farm node</div>}
      </div>
    </div>
  );
}
