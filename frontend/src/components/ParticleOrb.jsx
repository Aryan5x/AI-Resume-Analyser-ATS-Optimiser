// A particle orb drawn on a 2D canvas and driven by Motion springs.
// Points sit on a Fibonacci sphere; about one in ten is highlighter yellow (the "matched keywords").
// form 0 -> 1 gathers scattered particles into the sphere (on entrance, or from a scroll-linked MotionValue).
// Hover swells it, press squeezes it, drag throws it into a spin, and the cursor tilts it.
// mode "analyzing" spins faster and breathes while a request is running.
import { animate, useAnimationFrame, useInView, useMotionValue, useReducedMotion, useSpring, useTransform, motion } from "motion/react";
import { useEffect, useMemo, useRef } from "react";

function buildPoints(n) {
  const golden = Math.PI * (3 - Math.sqrt(5));
  const pts = [];
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * (i + 0.5)) / n;
    const r = Math.sqrt(1 - y * y);
    const phi = i * golden;
    // a scattered starting position, further out, swirled by a per-point angle while gathering
    const u = Math.random() * 2 - 1, th = Math.random() * Math.PI * 2, rr = 1.5 + Math.random() * 1.6;
    const su = Math.sqrt(1 - u * u);
    pts.push({
      bx: Math.cos(phi) * r, by: y, bz: Math.sin(phi) * r,
      sx: Math.cos(th) * su * rr, sy: u * rr, sz: Math.sin(th) * su * rr,
      swirl: (Math.random() - 0.5) * 3,
      hl: Math.random() < 0.1,
      s: 0.7 + Math.random() * 0.7,
    });
  }
  return pts;
}

function readColors() {
  const cs = getComputedStyle(document.documentElement);
  return { ink: cs.getPropertyValue("--orb-ink").trim() || "#2446c7", hl: cs.getPropertyValue("--orb-hl").trim() || "#d4a400",
    ring: cs.getPropertyValue("--orb-ring").trim() || "rgba(36,70,199,.18)" };
}

export default function ParticleOrb({ size = 340, mode = "idle", form: formProp, count, children, className = "" }) {
  const wrap = useRef(null);
  const canvas = useRef(null);
  const reduced = useReducedMotion();
  const inView = useInView(wrap, { margin: "160px" });
  const ownForm = useMotionValue(0);
  const form = formProp || ownForm;
  const hover = useSpring(1, { stiffness: 220, damping: 16 });
  const squeeze = useSpring(1, { stiffness: 420, damping: 12 });
  const tiltX = useSpring(0, { stiffness: 50, damping: 14 });
  const tiltY = useSpring(0, { stiffness: 50, damping: 14 });
  const coreScale = useTransform([squeeze, hover], ([s, h]) => s * (0.96 + (h - 1) * 0.6));
  const coreOpacity = useTransform(form, f => Math.max(0, Math.min(1, (f - 0.55) / 0.35)));
  const points = useMemo(() => buildPoints(count || (size > 280 ? 1500 : 900)), [size, count]);
  const st = useRef({ a: 0, b: 0.32, vel: 0, drag: null, colors: null });

  // entrance: gather the particles once the orb scrolls into view
  useEffect(() => {
    if (formProp) return;
    if (reduced) { ownForm.set(1); return; }
    if (inView && ownForm.get() < 1) {
      const c = animate(ownForm, 1, { type: "spring", stiffness: 26, damping: 12, restDelta: 0.001 });
      return () => c.stop();
    }
  }, [inView, formProp, reduced, ownForm]);

  // follow the light / dark theme
  useEffect(() => {
    st.current.colors = readColors();
    const mo = new MutationObserver(() => { st.current.colors = readColors(); });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);

  useAnimationFrame((t, delta) => {
    const cv = canvas.current;
    if (!cv || (!inView && t > 500)) return;
    const s = st.current;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (cv.width !== size * dpr) { cv.width = size * dpr; cv.height = size * dpr; }
    const ctx = cv.getContext("2d");
    const dt = Math.min(delta, 50) / 1000;
    const analyzing = mode === "analyzing";
    const base = reduced ? 0 : analyzing ? 1.15 : 0.16;
    s.a += (base + s.vel) * dt;
    s.vel *= Math.pow(0.9, dt * 60);
    const f = form.get();
    const breath = analyzing && !reduced ? 1 - 0.035 * (1 + Math.sin(t / 260)) : 1;
    const R = size * 0.34 * hover.get() * squeeze.get() * breath * dpr;
    const cx = (size * dpr) / 2, cy = (size * dpr) / 2;
    const yaw = s.a + tiltY.get(), pitch = s.b + tiltX.get();
    const ca = Math.cos(yaw), sa = Math.sin(yaw), cb = Math.cos(pitch), sb = Math.sin(pitch);
    const col = s.colors || readColors();
    ctx.clearRect(0, 0, cv.width, cv.height);

    // faint outline of the sphere once it has formed
    if (f > 0.6) {
      ctx.globalAlpha = (f - 0.6) * 1.5;
      ctx.strokeStyle = col.ring;
      ctx.lineWidth = 1 * dpr;
      ctx.beginPath(); ctx.arc(cx, cy, R * 1.02, 0, Math.PI * 2); ctx.stroke();
    }

    const fe = f;
    for (let pass = 0; pass < 2; pass++) {
      ctx.fillStyle = pass === 0 ? col.ink : col.hl;
      for (let i = 0; i < points.length; i++) {
        const p = points[i];
        if (p.hl !== (pass === 1)) continue;
        const w = (1 - fe) * p.swirl;
        const cw = Math.cos(w), sw = Math.sin(w);
        const sx = p.sx * cw - p.sz * sw, sz = p.sx * sw + p.sz * cw;
        const x = sx + (p.bx - sx) * fe, y = p.sy + (p.by - p.sy) * fe, z = sz + (p.bz - sz) * fe;
        const x1 = x * ca - z * sa, z1 = x * sa + z * ca;
        const y1 = y * cb - z1 * sb, z2 = y * sb + z1 * cb;
        const persp = 2.8 / (2.8 + z2);
        const front = Math.max(0, Math.min(1, (1 - z2) / 2));
        ctx.globalAlpha = (0.12 + 0.88 * front * front) * (0.35 + 0.65 * fe) * (pass === 1 ? 1 : 0.9);
        const d = (0.8 + 1.5 * front) * p.s * dpr * (pass === 1 ? 1.25 : 1);
        ctx.fillRect(cx + x1 * R * persp - d / 2, cy + y1 * R * persp - d / 2, d, d);
      }
    }
    ctx.globalAlpha = 1;
  });

  const local = e => {
    const r = wrap.current.getBoundingClientRect();
    return { nx: ((e.clientX - r.left) / r.width) * 2 - 1, ny: ((e.clientY - r.top) / r.height) * 2 - 1 };
  };

  return (
    <div
      ref={wrap}
      className={`orb ${className}`}
      style={{ width: size, height: size }}
      onPointerEnter={() => !reduced && hover.set(1.06)}
      onPointerLeave={() => { hover.set(1); tiltX.set(0); tiltY.set(0); squeeze.set(1); st.current.drag = null; }}
      onPointerDown={e => { if (reduced) return; squeeze.set(0.88); st.current.drag = { x: e.clientX, y: e.clientY }; e.currentTarget.setPointerCapture?.(e.pointerId); }}
      onPointerUp={() => { squeeze.set(1); st.current.drag = null; }}
      onPointerCancel={() => { squeeze.set(1); st.current.drag = null; }}
      onPointerMove={e => {
        if (reduced) return;
        const { nx, ny } = local(e);
        tiltX.set(ny * 0.35); tiltY.set(nx * 0.45);
        const dr = st.current.drag;
        if (dr) {
          st.current.vel += (e.clientX - dr.x) * 0.012; // throw: horizontal drag spins it
          st.current.b = Math.max(-1, Math.min(1, st.current.b + (e.clientY - dr.y) * 0.004));
          st.current.drag = { x: e.clientX, y: e.clientY };
        }
      }}
    >
      <canvas ref={canvas} style={{ width: size, height: size }} aria-hidden="true" />
      {children && <motion.div className="orb-core" style={{ scale: coreScale, opacity: coreOpacity }}>{children}</motion.div>}
    </div>
  );
}

/** The thing floating inside the orb: a small resume sheet with one highlighted line. */
export function OrbSheet() {
  return (
    <svg className="orb-sheet" viewBox="0 0 64 80" aria-hidden="true">
      <rect x="6" y="4" width="52" height="72" rx="4" className="paper" />
      <rect x="14" y="14" width="26" height="4" rx="2" className="ln dark" />
      <rect x="14" y="24" width="36" height="3" rx="1.5" className="ln" />
      <rect x="12" y="31" width="34" height="8" rx="1" className="hl" />
      <rect x="14" y="33.5" width="30" height="3" rx="1.5" className="ln" />
      <rect x="14" y="44" width="36" height="3" rx="1.5" className="ln" />
      <rect x="14" y="51" width="22" height="3" rx="1.5" className="ln" />
      <path d="M38 60l5 5 9-11" className="pen" />
    </svg>
  );
}
