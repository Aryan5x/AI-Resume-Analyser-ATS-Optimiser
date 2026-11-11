// The signed-in layout: top bar navigation (active pill slides between items),
// and the page area. Page changes inside it use the clip curtain; signing out uses the stagger curtain.
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router";
import { fmtDate } from "../lib/format.js";
import { useSession } from "../lib/session.jsx";
import CreateMenu from "./CreateMenu.jsx";
import { routeMeta, TLink, useCurtain } from "./Curtains.jsx";
import Icon from "./Icon.jsx";
import ScrollLines from "./ScrollLines.jsx";
import { Brand, EASE_OUT, ThemeToggle } from "./UI.jsx";

const NAV = [
  { section: "Workspace" },
  { to: "/dashboard", label: "Dashboard", icon: "home" },
  { to: "/resumes", label: "Resumes", icon: "upload" },
  { to: "/analyze", label: "New analysis", icon: "target", also: ["/analysis"] },
  { to: "/jobs", label: "Job analyzer", icon: "search" },
  { to: "/optimizer", label: "Resume optimizer", icon: "wand" },
  { to: "/versions", label: "Versions", icon: "layers" },
  { to: "/applications", label: "Applications", icon: "briefcase" },
  { section: "Career assistant" },
  { to: "/pro", label: "Pro dashboard", icon: "star", pro: true },
  { section: "Account" },
  { to: "/pricing", label: "Pricing", icon: "tag" },
  { to: "/settings", label: "Profile and billing", icon: "settings" },
];

const initials = u => (u?.full_name || u?.email || "?").split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(s => s[0].toUpperCase()).join("");
const isActive = (item, path) => [item.to, ...(item.also || [])].some(p => path === p || path.startsWith(p + "/"));

export default function Shell({ children }) {
  const { user, signOut } = useSession();
  const loc = useLocation();
  const navigate = useNavigate();
  const run = useCurtain();
  const [open, setOpen] = useState(false);
  const meta = routeMeta(loc.pathname);
  const sub = user?.subscription;

  useEffect(() => { document.title = `${meta.label} · ResumeIQ`; setOpen(false); }, [meta.label, loc.pathname]);

  const signOutFlow = e => {
    e.preventDefault();
    // leave the protected area first (behind the curtain), then end the session; the other order would let the
    // route guard send you to the sign-in page instead of home
    run({ effect: "stagger", area: "full", label: "ResumeIQ" }, async () => { navigate("/", { replace: true }); await signOut(); });
  };

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-left">
          <Brand to="/dashboard" />
          <button className="menu-btn" onClick={() => setOpen(o => !o)} aria-label="Menu">
            <Icon name={open ? "x" : "menu"} />
          </button>
        </div>

        <nav className="nav top-nav-links">
          {NAV.filter(n => !n.section).map(n => (
            <TLink key={n.to} to={n.to} className={isActive(n, loc.pathname) ? "active" : ""}>
              {isActive(n, loc.pathname) && (
                <motion.span layoutId="nav-pill" className="nav-pill" transition={{ type: "spring", bounce: 0.15, duration: 0.45 }} />
              )}
              <Icon name={n.icon} /><span>{n.label}</span>{n.pro && <span className="pro-tag">Pro</span>}
            </TLink>
          ))}
        </nav>

        <div className="topbar-right">
          <CreateMenu />
          {sub && (sub.tier === "pro"
            ? <span className="badge pro hide-xs">Pro plan{sub.status === "cancelled" ? ` · ends ${fmtDate(sub.current_period_end)}` : ""}</span>
            : <TLink to="/pricing" className="badge hide-xs">Free plan</TLink>)}
          <ThemeToggle />
          <div className="user-chip">
            <div className="avatar">{initials(user)}</div>
            <div className="who hide-xs">
              <b>{user?.full_name || user?.email?.split("@")[0]}</b>
              <span>{user?.email}</span>
            </div>
          </div>
          <a href="/" className="btn ghost sm" onClick={signOutFlow} title="Sign out">
            <Icon name="logout" /><span className="hide-xs">Sign out</span>
          </a>
        </div>
      </header>

      {open && (
        <div className="mobile-drawer">
          <nav className="nav">
            {NAV.map((n, i) => n.section ? <div key={i} className="nav-section">{n.section}</div> : (
              <TLink key={n.to} to={n.to} className={isActive(n, loc.pathname) ? "active" : ""} onClick={() => setOpen(false)}>
                <Icon name={n.icon} /><span>{n.label}</span>{n.pro && <span className="pro-tag">Pro</span>}
              </TLink>
            ))}
          </nav>
          {sub && sub.tier !== "pro" && (
            <div className="upgrade-card" style={{ margin: "12px 0" }}>
              <b>Pro plan</b>Project ideas for your skill gaps, company-specific edits and a learning roadmap
              <TLink className="btn secondary sm block mt" to="/pricing" onClick={() => setOpen(false)}>See Pro</TLink>
            </div>
          )}
          <div className="mobile-drawer-foot">
            <a href="/" className="btn ghost sm block" onClick={signOutFlow}><Icon name="logout" /> Sign out</a>
          </div>
        </div>
      )}
      {open && <div className="scrim" onClick={() => setOpen(false)} />}

      <ScrollLines />
      <div className="main">
        <motion.main className="content" key={loc.pathname + loc.search}
          initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: EASE_OUT }}>
          {children ?? <Outlet />}
        </motion.main>
      </div>
    </div>
  );
}
