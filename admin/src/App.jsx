import { useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { api, signOut } from "./lib/api.js";
import { Loading } from "./lib/ui.jsx";
import Audit from "./pages/Audit.jsx";
import Login from "./pages/Login.jsx";
import Overview from "./pages/Overview.jsx";
import Payments from "./pages/Payments.jsx";
import System from "./pages/System.jsx";
import UserDetail from "./pages/UserDetail.jsx";
import Users from "./pages/Users.jsx";

const NAV = [["/", "Overview"], ["/users", "Users"], ["/payments", "Payments"], ["/audit", "Audit log"], ["/system", "System"]];

export default function App() {
  // status: loading | out | denied | in
  const [session, setSession] = useState({ status: "loading", admin: null, error: "" });
  const [theme, setTheme] = useState(() => { try { return localStorage.getItem("admin.theme") || "light"; } catch { return "light"; } });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("admin.theme", theme); } catch { /* blocked */ }
  }, [theme]);

  const check = useCallback(async () => {
    try {
      const admin = await api.get("/api/admin/me");
      setSession({ status: "in", admin, error: "" });
    } catch (e) {
      if (e.status === 403) {
        await signOut();
        setSession({ status: "denied", admin: null, error: e.detail?.code === "account_suspended" ? e.message : "This account doesn't have admin access." });
      } else setSession({ status: "out", admin: null, error: e.status === 401 || !e.status ? "" : e.message });
    }
  }, []);

  useEffect(() => {
    check();
    const out = () => setSession(s => (s.status === "in" ? { status: "out", admin: null, error: "Your session ended. Sign in again." } : s));
    window.addEventListener("admin:signed-out", out);
    return () => window.removeEventListener("admin:signed-out", out);
  }, [check]);

  if (session.status === "loading") return <div className="boot"><Loading /></div>;
  if (session.status !== "in") return <Login error={session.error} onSignedIn={check} />;

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="mark" />Console</div>
        <nav>{NAV.map(([to, label]) => <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>)}</nav>
        <div className="side-foot">
          <div className="who" title={session.admin.email}>{session.admin.email}</div>
          <div className="row">
            <button className="btn ghost sm" onClick={() => setTheme(t => (t === "dark" ? "light" : "dark"))}>{theme === "dark" ? "Light" : "Dark"}</button>
            <button className="btn ghost sm" onClick={async () => { await signOut(); setSession({ status: "out", admin: null, error: "" }); }}>Sign out</button>
          </div>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/users" element={<Users />} />
          <Route path="/users/:id" element={<UserDetail me={session.admin} />} />
          <Route path="/payments" element={<Payments />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/system" element={<System />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
