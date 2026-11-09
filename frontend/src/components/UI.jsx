// Small shared pieces. Motion is used for meaning: numbers count to their value, tabs slide a pill to the
// selection, cards rise in once. Nothing loops.
import { animate, motion, useInView, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";
import { TLink } from "./Curtains.jsx";

export const EASE_OUT = [0.22, 1, 0.36, 1];

export function Brand({ to = "/" }) {
  return <TLink className="brand" to={to}><span className="brand-mark" />ResumeIQ</TLink>;
}

export function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const flip = () => {
    const t = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem("resumeiq.theme", t); } catch { /* ignore */ }
    setTheme(t);
  };
  return (
    <button className="icon-btn" onClick={flip} aria-label="Toggle dark mode" title={theme === "dark" ? "Light mode" : "Dark mode"}>
      <motion.span key={theme} initial={{ rotate: -40, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} transition={{ duration: 0.25, ease: EASE_OUT }} style={{ display: "grid" }}>
        <Icon name={theme === "dark" ? "sun" : "moon"} />
      </motion.span>
    </button>
  );
}

/** Two sheets of paper, one line highlighted, a blue-pen tick: the empty state drawing. */
export function EmptyState({ title, text, action, compact = false }) {
  return (
    <div className={`empty ${compact ? "compact" : ""}`}>
      <svg className="illus" viewBox="0 0 96 76" aria-hidden="true">
        <rect className="sh back" x="30" y="6" width="44" height="58" rx="3" transform="rotate(8 52 35)" />
        <rect className="sh" x="20" y="10" width="44" height="58" rx="3" />
        <rect className="ln" x="27" y="19" width="22" height="3" rx="1.5" />
        <rect className="ln" x="27" y="28" width="30" height="2.5" rx="1.25" />
        <rect className="hl" x="25" y="34" width="27" height="6" rx="1" />
        <rect className="ln" x="27" y="36" width="23" height="2.5" rx="1.25" />
        <rect className="ln" x="27" y="45" width="30" height="2.5" rx="1.25" />
        <rect className="ln" x="27" y="52" width="18" height="2.5" rx="1.25" />
        <motion.path className="pen" d="M66 50l5 5 10-13" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 0.25, duration: 0.5, ease: EASE_OUT }} />
      </svg>
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {action}
    </div>
  );
}

export const Loading = ({ text = "Loading…" }) => <div className="loading-block"><span className="spinner dark" />{text}</div>;
export const Skeleton = ({ h = 16, style }) => <div className="skeleton" style={{ height: h, ...style }} />;

export function Button({ busy, busyText, children, className = "", ...rest }) {
  return (
    <button className={`btn ${className}`} disabled={busy || rest.disabled} {...rest}>
      {busy ? <><span className="spinner" />{busyText || "Working…"}</> : children}
    </button>
  );
}

export function LockedCard({ title, text }) {
  return (
    <div className="card locked" style={{ minHeight: 180 }}>
      <div className="lock-overlay"><Icon name="lock" /><strong style={{ fontWeight: 500 }}>{title}</strong>
        <span className="small text-2">{text}</span><TLink className="btn pro sm" to="/pricing">Upgrade to Pro</TLink></div>
      <Skeleton h={120} />
    </div>
  );
}

export function Chips({ items, cls, empty = "None" }) {
  if (!items?.length) return <span className="small muted">{empty}</span>;
  return <div className="chips">{items.map((s, i) => <span key={`${s}-${i}`} className={`chip ${cls}`}>{s}</span>)}</div>;
}

/** A number that counts up to its value the first time it is seen. */
export function CountUp({ value, decimals = 0, suffix = "" }) {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true });
  const reduced = useReducedMotion();
  const mv = useMotionValue(0);
  const text = useTransform(mv, v => `${v.toFixed(decimals)}${suffix}`);
  useEffect(() => {
    if (value == null || Number.isNaN(+value)) return;
    if (reduced) { mv.set(+value); return; }
    if (!inView) return;
    const c = animate(mv, +value, { duration: 0.9, ease: EASE_OUT });
    return () => c.stop();
  }, [value, inView, reduced, mv]);
  if (value == null || Number.isNaN(+value)) return <span ref={ref}>—</span>;
  return <motion.span ref={ref}>{text}</motion.span>;
}

export function Tile({ tint, label, value, sub, children, index = 0 }) {
  return (
    <motion.div className={`tile ${tint}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.05 * index, duration: 0.4, ease: EASE_OUT }}>
      <span className="label">{label}</span>
      <span className="value">{typeof value === "number" ? <CountUp value={value} /> : value ?? "—"}</span>
      {sub && <span className="sub">{sub}</span>}
      {children}
    </motion.div>
  );
}

/** Cards that rise in once, staggered. */
export function Rise({ children, i = 0, className, style, as = "div", ...rest }) {
  const C = motion[as];
  return (
    <C className={className} style={style} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(i, 8) * 0.05, duration: 0.42, ease: EASE_OUT }} {...rest}>{children}</C>
  );
}

/** Segmented control / tabs with a pill that slides to the selected option. */
export function Segmented({ options, value, onChange, id, className = "tabs" }) {
  return (
    <div className={className} role="tablist">
      {options.map(o => {
        const v = o.value ?? o;
        const active = v === value;
        return (
          <button key={v} role="tab" aria-selected={active} className={`tab ${active ? "active" : ""}`} onClick={() => onChange(v)}>
            {active && <motion.span layoutId={`seg-${id}`} className="tab-pill" transition={{ type: "spring", bounce: 0.18, duration: 0.4 }} />}
            <span className="tab-label">{o.label ?? o}</span>
          </button>
        );
      })}
    </div>
  );
}

export function Bar({ value, cls = "", max = 100 }) {
  const w = Math.max(0, Math.min(100, (100 * (value || 0)) / max));
  return <div className={`bar ${cls}`}><motion.span initial={{ width: 0 }} animate={{ width: `${w}%` }} transition={{ duration: 0.7, ease: EASE_OUT }} /></div>;
}

export function Alert({ type = "info", icon, children }) {
  return <div className={`alert ${type}`}><Icon name={icon || (type === "danger" ? "alert" : type === "success" ? "check" : type === "warning" ? "alert" : "info")} /><div>{children}</div></div>;
}

export function PageHead({ title, sub, actions }) {
  return (
    <Rise className="page-head">
      <div><h1>{title}</h1>{sub && <p>{sub}</p>}</div>
      {actions && <div className="row">{actions}</div>}
    </Rise>
  );
}
