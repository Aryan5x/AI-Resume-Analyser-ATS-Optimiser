// Page transitions ("curtains"), built on Motion.
//
//   clip    a pastel panel with a bowed leading edge wipes across the content area and names the page you're
//           going to; used between pages inside the app (sidebar and top bar stay put).
//   stagger six ink strips drop in and lift out across the whole screen; used for sign-in, sign-out and
//           moving between the public site and the app.
//
// Flow: cover -> swap (navigate) -> wait two frames for the new page to paint -> reveal.
// Reduced-motion users get an instant swap.
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { createContext, useCallback, useContext, useImperativeHandle, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

export const PUBLIC_PATHS = new Set(["/", "/auth", "/auth.html"]);

const ROUTES = {
  "/dashboard": { label: "Dashboard", tint: "blue" },
  "/resumes": { label: "Resumes", tint: "yellow" },
  "/analyze": { label: "New analysis", tint: "blue" },
  "/analysis": { label: "Analysis", tint: "mint" },
  "/jobs": { label: "Job analyzer", tint: "peach" },
  "/optimizer": { label: "Resume optimizer", tint: "yellow" },
  "/versions": { label: "Versions", tint: "mint" },
  "/applications": { label: "Applications", tint: "peach" },
  "/pro": { label: "Career assistant", tint: "blue" },
  "/pricing": { label: "Pricing", tint: "yellow" },
  "/settings": { label: "Profile and billing", tint: "mint" },
};

export function routeMeta(pathname) {
  if (/^\/resumes\/\d+/.test(pathname)) return { label: "Resume details", tint: "yellow" };
  return ROUTES["/" + (pathname.split("/")[1] || "")] || { label: "ResumeIQ", tint: "blue" };
}

const EASE = [0.65, 0, 0.35, 1];
const BOW = 18; // how far the leading edge bulges, in % of the width
const COLS = 6;
// two frames so React has painted, capped so a paused tab (rAF stops in background tabs) can't hold a navigation
const frames = () => new Promise(r => {
  let done = false;
  const finish = () => { if (!done) { done = true; r(); } };
  requestAnimationFrame(() => requestAnimationFrame(finish));
  setTimeout(finish, 120);
});

// Motion animations run on requestAnimationFrame; in a tab that isn't painting they would never finish,
// so each one is capped at its duration plus a margin and then jumped to the end.
function play(controls, seconds) {
  return Promise.race([controls.then ? controls : controls.finished,
    new Promise(r => setTimeout(r, seconds * 1000 + 250))]).then(() => controls.complete?.());
}

function CurtainLayer({ ref }) {
  const [cfg, setCfg] = useState(null);
  const p = useMotionValue(0); // clip: cover progress
  const q = useMotionValue(0); // clip: reveal progress
  const cols = Array.from({ length: COLS }, () => useMotionValue(0)); // eslint-disable-line react-hooks/rules-of-hooks
  const [origin, setOrigin] = useState(0);

  const d = useTransform([p, q], ([pv, qv]) => {
    if (qv > 0) {
      const x = -BOW + (100 + BOW) * qv;
      return `M${x} 0 L100 0 L100 100 L${x} 100 Q${x + BOW} 50 ${x} 0 Z`;
    }
    const x = -BOW + (100 + BOW) * pv;
    return `M0 0 L${x} 0 Q${x + BOW} 50 ${x} 100 L0 100 Z`;
  });
  const clipLabel = useTransform([p, q], ([pv, qv]) => (qv > 0 ? Math.max(0, 1 - qv * 2.2) : Math.max(0, (pv - 0.45) * 2)));
  const clipLabelY = useTransform([p, q], ([pv, qv]) => (qv > 0 ? -12 * qv : 10 * (1 - pv)));
  const stagLabel = useTransform(cols[COLS - 1], v => Math.max(0, (v - 0.5) * 2));

  useImperativeHandle(ref, () => ({
    async cover(opts) {
      p.set(0); q.set(0); cols.forEach(c => c.set(0)); setOrigin(0);
      setCfg(opts);
      await frames();
      if (opts.effect === "stagger") {
        await Promise.all(cols.map((c, i) => play(animate(c, 1, { duration: 0.4, delay: i * 0.045, ease: EASE }), 0.4 + i * 0.045)));
      } else {
        await play(animate(p, 1, { duration: 0.36, ease: EASE }), 0.36);
      }
    },
    async reveal(opts) {
      if (opts.effect === "stagger") {
        setOrigin(1);
        await frames();
        await Promise.all(cols.map((c, i) => play(animate(c, 0, { duration: 0.42, delay: i * 0.045, ease: EASE }), 0.42 + i * 0.045)));
      } else {
        await play(animate(q, 1, { duration: 0.42, ease: EASE }), 0.42);
      }
      setCfg(null);
    },
  }));

  if (!cfg) return null;
  return (
    <div className={`curtain-layer ${cfg.area === "content" ? "area-content" : ""} curtain-${cfg.tint || "blue"}`} aria-hidden="true">
      {cfg.effect === "stagger" ? (
        <>
          <div className="curtain-cols">
            {cols.map((c, i) => <motion.i key={i} style={{ scaleY: c, originY: origin }} />)}
          </div>
          <motion.div className="curtain-mark" style={{ opacity: stagLabel }}>
            <span className="brand-mark" />ResumeIQ
          </motion.div>
        </>
      ) : (
        <>
          <svg className="curtain-svg" viewBox="0 0 100 100" preserveAspectRatio="none"><motion.path d={d} /></svg>
          <motion.div className="curtain-label" style={{ opacity: clipLabel, y: clipLabelY }}>
            <span className="kicker">ResumeIQ /</span>
            <span className="title">{cfg.label}</span>
          </motion.div>
        </>
      )}
    </div>
  );
}

const CurtainCtx = createContext(null);

export function CurtainProvider({ children }) {
  const layer = useRef(null);
  const busy = useRef(false);
  const reduced = useReducedMotion();

  const run = useCallback(async (opts, swap) => {
    if (busy.current) return;
    busy.current = true;
    try {
      if (reduced || !layer.current) { await swap(); return; }
      await layer.current.cover(opts);
      try { await swap(); } finally {
        await frames();
        await layer.current.reveal(opts);
      }
    } finally { busy.current = false; }
  }, [reduced]);

  return (
    <CurtainCtx.Provider value={run}>
      {children}
      <CurtainLayer ref={layer} />
    </CurtainCtx.Provider>
  );
}

export const useCurtain = () => useContext(CurtainCtx);

/** Navigate with the right curtain: clip inside the app, stagger when the layout changes. */
export function useGo() {
  const run = useCurtain();
  const navigate = useNavigate();
  const loc = useLocation();
  return useCallback((to, opts = {}) => {
    const url = new URL(to, window.location.origin);
    if (!opts.force && url.pathname + url.search === loc.pathname + loc.search) return;
    const inApp = !PUBLIC_PATHS.has(loc.pathname) && !PUBLIC_PATHS.has(url.pathname) && !!document.querySelector(".shell");
    const meta = routeMeta(url.pathname);
    return run({
      effect: opts.effect || (inApp ? "clip" : "stagger"),
      area: inApp ? "content" : "full",
      tint: opts.tint || meta.tint,
      label: opts.label ?? meta.label,
    }, opts.swap || (() => navigate(url.pathname + url.search + url.hash, { replace: !!opts.replace })));
  }, [run, navigate, loc]);
}

/** An <a> that navigates through the curtains (modifier-clicks still open a new tab). */
export function TLink({ to, children, effect, label, onClick, ...rest }) {
  const go = useGo();
  return (
    <a href={to} {...rest} onClick={e => {
      onClick?.(e);
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || rest.target === "_blank") return;
      e.preventDefault();
      go(to, { effect, label });
    }}>{children}</a>
  );
}
