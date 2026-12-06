import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api";

const Ctx = createContext(null);

export function FarmProvider({ children }) {
  const [farms, setFarms] = useState([]);
  const [farmId, setFarmIdState] = useState(() => localStorage.getItem("agripulse_farm") || "");
  const [loaded, setLoaded] = useState(false);

  const refresh = useCallback(async () => {
    const d = await api("/farms");
    setFarms(d.farms);
    setFarmIdState((cur) => {
      const next = d.farms.some((f) => f.id === cur) ? cur : d.farms[0]?.id || "";
      // Keep the stored id in sync so a reseeded database never leaves a dead farm id behind.
      if (next) localStorage.setItem("agripulse_farm", next);
      else localStorage.removeItem("agripulse_farm");
      return next;
    });
    setLoaded(true);
    return d.farms;
  }, []);

  useEffect(() => { refresh().catch(() => setLoaded(true)); }, [refresh]);

  const setFarmId = (id) => { setFarmIdState(id); localStorage.setItem("agripulse_farm", id); };
  const farm = farms.find((f) => f.id === farmId) || null;

  return <Ctx.Provider value={{ farms, farm, farmId, setFarmId, refresh, loaded }}>{children}</Ctx.Provider>;
}

export const useFarm = () => useContext(Ctx);
