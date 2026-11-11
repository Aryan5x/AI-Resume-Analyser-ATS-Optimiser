import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";
import { CurtainProvider, useGo } from "./components/Curtains.jsx";
import { ModalHost, Toasts } from "./components/Overlays.jsx";
import Shell from "./components/Shell.jsx";
import { RequireAuth, SessionProvider, useSession } from "./lib/session.jsx";
import { setNavigator } from "./lib/ui-store.jsx";
import Analysis from "./pages/Analysis.jsx";
import Analyze from "./pages/Analyze.jsx";
import Applications from "./pages/Applications.jsx";
import Auth from "./pages/Auth.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Jobs from "./pages/Jobs.jsx";
import Landing from "./pages/Landing.jsx";
import Legal from "./pages/Legal.jsx";
import NotFound from "./pages/NotFound.jsx";
import Optimizer from "./pages/Optimizer.jsx";
import Pricing from "./pages/Pricing.jsx";
import Pro from "./pages/Pro.jsx";
import ResumeDetail from "./pages/ResumeDetail.jsx";
import Resumes from "./pages/Resumes.jsx";
import Settings from "./pages/Settings.jsx";
import Versions from "./pages/Versions.jsx";

// Old multi-page addresses (bookmarks, e-mails, docs) land on the new routes.
const LEGACY = ["index", "dashboard", "upload", "resume", "analyze", "analysis", "jobs", "optimizer", "versions", "applications", "pro", "pricing", "settings"];
function LegacyRedirect() {
  const loc = useLocation();
  const q = new URLSearchParams(loc.search);
  const name = loc.pathname.replace(/^\//, "").replace(/\.html$/, "");
  const id = q.get("id");
  const to = {
    index: "/", upload: "/resumes", resume: id ? `/resumes/${id}` : "/resumes", analysis: id ? `/analysis/${id}` : "/dashboard",
  }[name] || `/${name}`;
  if (name === "resume" || name === "analysis") q.delete("id");
  const rest = q.toString();
  return <Navigate to={to + (rest ? `?${rest}` : "") + loc.hash} replace />;
}

// Lets non-React code (API errors, the upgrade prompt) navigate through the curtains.
function NavBridge() {
  const go = useGo();
  useEffect(() => { setNavigator(p => go(p)); }, [go]);
  return null;
}

function PricingRoute() {
  const { status } = useSession();
  if (status === "loading") return <div className="boot" aria-busy="true"><span className="brand-mark" /></div>;
  return status === "in" ? <Shell><Pricing /></Shell> : <Pricing publicView />;
}

export default function App() {
  return (
    <SessionProvider>
      <CurtainProvider>
        <NavBridge />
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/auth" element={<Auth />} />
          <Route path="/auth.html" element={<Auth />} />
          <Route path="/privacy" element={<Legal doc="privacy" />} />
          <Route path="/terms" element={<Legal doc="terms" />} />
          <Route path="/pricing" element={<PricingRoute />} />
          <Route element={<RequireAuth><Shell /></RequireAuth>}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/resumes" element={<Resumes />} />
            <Route path="/resumes/:id" element={<ResumeDetail />} />
            <Route path="/analyze" element={<Analyze />} />
            <Route path="/analysis/:id" element={<Analysis />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/optimizer" element={<Optimizer />} />
            <Route path="/versions" element={<Versions />} />
            <Route path="/applications" element={<Applications />} />
            <Route path="/pro" element={<Pro />} />
            <Route path="/settings" element={<Settings />} />
          </Route>
          {LEGACY.map(n => <Route key={n} path={`/${n}.html`} element={<LegacyRedirect />} />)}
          <Route path="*" element={<NotFound />} />
        </Routes>
        <Toasts />
        <ModalHost />
      </CurtainProvider>
    </SessionProvider>
  );
}
