import { Navigate, Route, Routes } from "react-router-dom";
import { useApp } from "./context/AppContext";
import { FarmProvider } from "./context/FarmContext";
import Layout from "./components/Layout";
import Login, { Register } from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import SoilProfile from "./pages/SoilProfile";
import Weather from "./pages/Weather";
import Crops from "./pages/Crops";
import Irrigation from "./pages/Irrigation";
import CropHealth from "./pages/CropHealth";
import Activities from "./pages/Activities";
import FarmOps from "./pages/FarmOps";
import Growth from "./pages/Growth";
import Reports from "./pages/Reports";
import Agronomist from "./pages/Agronomist";
import Alerts from "./pages/Alerts";
import ControlCenter from "./pages/admin/ControlCenter";
import Farmers from "./pages/admin/Farmers";
import AdminReports from "./pages/admin/Reports";
import Staff from "./pages/admin/Staff";
import Consultations from "./pages/Consultations";
import Market from "./pages/Market";
import Oversight from "./pages/Oversight";
import Farming from "./pages/Farming";
import { homePath } from "./roles";

function Protected({ children, admin, roles }) {
  const { user, loading } = useApp();
  if (loading) return <div className="p-10 muted">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (admin && user.role !== "admin") return <Navigate to={homePath(user.role)} replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to={homePath(user.role)} replace />;
  return children;
}

/** Farmers and admins land on the farm dashboard; other roles go to their workspace. */
function Home() {
  const { user } = useApp();
  if (user && user.role !== "farmer" && user.role !== "admin") {
    return <Navigate to={homePath(user.role)} replace />;
  }
  return <Dashboard />;
}

export default function App() {
  const { user } = useApp();
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to={homePath(user.role)} /> : <Login />} />
      <Route path="/register" element={user ? <Navigate to={homePath(user.role)} /> : <Register />} />
      <Route element={<Protected><FarmProvider key={user?.id}><Layout /></FarmProvider></Protected>}>
        <Route index element={<Home />} />
        <Route path="soil" element={<SoilProfile />} />
        <Route path="weather" element={<Weather />} />
        <Route path="crops" element={<Crops />} />
        <Route path="irrigation" element={<Irrigation />} />
        <Route path="health" element={<CropHealth />} />
        <Route path="activities" element={<Activities />} />
        <Route path="farm-ops" element={<FarmOps />} />
        <Route path="growth" element={<Growth />} />
        <Route path="reports" element={<Reports />} />
        <Route path="agronomist" element={<Agronomist />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="admin" element={<Protected admin><ControlCenter /></Protected>} />
        <Route path="admin/farmers" element={<Protected admin><Farmers /></Protected>} />
        <Route path="admin/reports" element={<Protected admin><AdminReports /></Protected>} />
        <Route path="admin/staff" element={<Protected admin><Staff /></Protected>} />
        <Route path="consultations" element={<Consultations />} />
        <Route path="market" element={<Market />} />
        <Route path="oversight" element={<Protected roles={["government", "admin"]}><Oversight /></Protected>} />
        <Route path="farming" element={<Farming />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
