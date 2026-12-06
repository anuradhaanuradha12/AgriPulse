import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { LANGUAGES } from "../i18n";
import { Brand } from "../components/Layout";
import { homePath } from "../roles";

export function AuthShell({ title, subtitle, children }) {
  const { theme, setTheme } = useApp();
  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between p-12">
        <Brand />
        <div>
          <h1 className="display font-semibold leading-[1.05]" style={{ fontSize: "clamp(2.6rem, 4.2vw, 4rem)" }}>
            Smarter decisions,<br />from soil to harvest.
          </h1>
          <p className="muted mt-5 max-w-md text-lg">
            Enter your soil data, upload a leaf photo and get AI-powered crop, irrigation, fertilizer and yield advice in your own language.
          </p>
        </div>
        <FieldPulse />
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="glass w-full max-w-md p-8">
          <div className="lg:hidden mb-6"><Brand /></div>
          <div className="flex items-start justify-between">
            <div>
              <h2 className="display text-2xl font-semibold">{title}</h2>
              <p className="muted text-sm mt-1">{subtitle}</p>
            </div>
            <button className="btn btn-sm" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label="Toggle theme">
              {theme === "dark" ? "☀" : "☾"}
            </button>
          </div>
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

function FieldPulse() {
  // decorative live-feel sensor trace for the sign-in page
  return (
    <svg viewBox="0 0 600 90" className="w-full" aria-hidden="true">
      <path d="M0 60 C60 60 70 30 120 35 S200 70 250 55 S330 20 380 30 S470 75 520 50 S580 40 600 42"
        fill="none" stroke="var(--water)" strokeWidth="2.5" style={{ filter: "drop-shadow(0 0 6px var(--water))" }} />
      <path d="M0 75 C80 72 120 60 180 66 S300 80 360 70 S480 58 600 64" fill="none" stroke="var(--leaf)" strokeWidth="2" opacity=".7" />
    </svg>
  );
}

export default function Login() {
  const { signIn } = useApp();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const d = await api("/auth/login", { method: "POST", body: form });
      signIn(d.token, d.user);
      navigate(homePath(d.user.role));
    } catch (ex) { setErr(ex.message); } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Sign in" subtitle="Farmers, agronomists, buyers and cooperative officers">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <label className="field">Email
          <input className="input" type="email" required autoComplete="email" value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label className="field">Password
          <input className="input" type="password" required autoComplete="current-password" value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        {err && <div className="text-sm text-danger" role="alert">{err}</div>}
        <button className="btn btn-primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="text-sm muted">New farmer? <Link to="/register" className="text-leaf font-semibold">Create an account</Link></p>
      </form>
    </AuthShell>
  );
}

export function Register() {
  const { signIn, lang } = useApp();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", phone: "", village: "", language: lang });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  // eslint-disable-next-line no-unused-vars
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const d = await api("/auth/register", { method: "POST", body: form });
      signIn(d.token, d.user);
      navigate("/soil");
    } catch (ex) { setErr(ex.message); } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Create farmer account" subtitle="A demo sensor node is attached so you can see live data right away">
      <form onSubmit={submit} className="flex flex-col gap-3.5">
        <label className="field">Full name<input className="input" required value={form.name} onChange={set("name")} /></label>
        <label className="field">Email<input className="input" type="email" required value={form.email} onChange={set("email")} /></label>
        <label className="field">Password<input className="input" type="password" required minLength={6} value={form.password} onChange={set("password")} /></label>
        <div className="grid grid-cols-2 gap-3">
          <label className="field">Phone<input className="input" value={form.phone} onChange={set("phone")} /></label>
          <label className="field">Village<input className="input" value={form.village} onChange={set("village")} /></label>
        </div>
        <label className="field">Preferred language
          <select className="input" value={form.language} onChange={set("language")}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native} ({l.name})</option>)}
          </select>
        </label>
        {err && <div className="text-sm text-danger" role="alert">{err}</div>}
        <button className="btn btn-primary" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
        <p className="text-sm muted">Already registered? <Link to="/login" className="text-leaf font-semibold">Sign in</Link></p>
      </form>
    </AuthShell>
  );
}
