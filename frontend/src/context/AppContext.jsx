import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api";
import { disconnectSocket } from "../socket";
import { translate } from "../i18n";
import { setPageLanguage } from "../translate";

const Ctx = createContext(null);

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState(() => localStorage.getItem("agripulse_theme") || "dark");
  const [lang, setLangState] = useState(() => localStorage.getItem("agripulse_lang") || "en");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("agripulse_theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", lang);
    localStorage.setItem("agripulse_lang", lang);
    // Translate the whole page, not just the navigation labels.
    setPageLanguage(lang);
  }, [lang]);

  const logout = useCallback(() => {
    localStorage.removeItem("agripulse_token");
    disconnectSocket();
    setUser(null);
  }, []);

  useEffect(() => {
    const onLogout = () => { disconnectSocket(); setUser(null); };
    window.addEventListener("agripulse:logout", onLogout);
    if (!localStorage.getItem("agripulse_token")) { setLoading(false); return () => window.removeEventListener("agripulse:logout", onLogout); }
    api("/auth/me")
      .then((d) => { setUser(d.user); if (d.user.language) setLangState(d.user.language); })
      .catch(() => localStorage.removeItem("agripulse_token"))
      .finally(() => setLoading(false));
    return () => window.removeEventListener("agripulse:logout", onLogout);
  }, []);

  const signIn = (token, u) => {
    localStorage.setItem("agripulse_token", token);
    setUser(u);
    if (u.language) setLangState(u.language);
  };

  const setLang = (code) => {
    setLangState(code);
    if (user) api("/auth/me", { method: "PUT", body: { language: code } }).catch(() => {});
  };

  const t = useCallback((key) => translate(key, lang), [lang]);

  return (
    <Ctx.Provider value={{ user, loading, signIn, logout, theme, setTheme, lang, setLang, t }}>
      {children}
    </Ctx.Provider>
  );
}

export const useApp = () => useContext(Ctx);
