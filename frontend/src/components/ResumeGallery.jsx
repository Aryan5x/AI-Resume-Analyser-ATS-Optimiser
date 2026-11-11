// Resume gallery: every uploaded resume as a paper sheet in a 3D stage, in several arrangements.
//   list       sheets ride a receding line from front-left to back-right on a loop (drag to scrub, hover slows it)
//   grid       all sheets flat
//   helix      a turning spiral
//   ring       a turning carousel
//   stack      a shuffled pile, arrows bring the next sheet to the top
//   coverflow  the chosen sheet faces you, the rest fan away
//   table      the plain table
// Switching arrangement morphs every sheet from where it is to where it goes, one after another.
// Positions are driven by one animation loop that writes transforms straight to the DOM (no React renders per frame).
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { handleError } from "../lib/ui-store.jsx";
import { TLink } from "./Curtains.jsx";
import Icon from "./Icon.jsx";

const MODES = [["list", "List"], ["grid", "Grid"], ["helix", "Helix"], ["ring", "Ring"], ["stack", "Stack"], ["coverflow", "Coverflow"], ["table", "Table"]];
const HINT = {
  list: "Drag to scroll · hover to slow down", grid: "Click a sheet to open it", helix: "Drag to turn", ring: "Drag to turn",
  stack: "← → to shuffle · click the top sheet", coverflow: "← → to choose · click to open",
};
const P = 1100; // perspective, px
const KEYS = ["x", "y", "z", "rx", "ry", "rz", "s", "o"];
const RATIO = 11 / 8.5;

const lerp = (a, b, u) => a + (b - a) * u;
const wrapDeg = d => ((((d + 180) % 360) + 360) % 360) - 180;
const atDepth = (screen, z) => (screen * (P - z)) / P; // world offset that lands on a screen offset at depth z

// Where sheet k sits in an arrangement. In list the sheets are repeated to fill the line (S slots);
// elsewhere only the first N are shown and the repeats hide behind their originals.
function place(mode, k, c) {
  const { N, S, t, spin, W, H, CW, CH, focus, hover } = c;
  const i = mode === "list" ? k : k % N;
  const p = { x: 0, y: 0, z: 0, rx: 0, ry: 0, rz: 0, s: 1, o: 1, u: 0 };
  if (mode === "list") {
    const u = ((((k + t) % S) + S) % S) / S, e = 1 - Math.pow(1 - u, 1.6), z = lerp(280, -2300, u);
    Object.assign(p, { u, z, x: atDepth(lerp(-0.7 * W, 0.6 * W, e), z), y: atDepth(lerp(0.2 * H, -0.2 * H, e), z), ry: -34, o: u > 0.84 ? (1 - u) / 0.16 : 1 });
    if (hover === k) p.y -= 18;
  } else if (mode === "grid") {
    let cols = 1, sc = 0;
    for (let n = 1; n <= N; n++) {
      const v = Math.min((W - 96) / (n * (CW + 28)), (H - 200) / (Math.ceil(N / n) * (CH + 36)), 1.05);
      if (v > sc) { sc = v; cols = n; }
    }
    const rows = Math.ceil(N / cols), r = Math.floor(i / cols), inRow = r === rows - 1 ? N - r * cols : cols;
    Object.assign(p, { x: ((i % cols) - (inRow - 1) / 2) * (CW + 28) * sc, y: (r - (rows - 1) / 2) * (CH + 36) * sc + 30, s: sc });
    if (hover === k) p.y -= 8 * sc;
  } else if (mode === "helix") {
    const a = i * 0.7 + spin, R = Math.min(W * 0.26, 320), gap = Math.min(64, (H * 0.5) / Math.max(1, N - 1)), cz = Math.cos(a);
    Object.assign(p, { x: Math.sin(a) * R, z: cz * R - R, y: (i - (N - 1) / 2) * gap + 26, ry: (a * 180) / Math.PI, s: 0.78, o: 0.3 + 0.7 * ((cz + 1) / 2) });
  } else if (mode === "ring") {
    const a = (2 * Math.PI * i) / N + spin * 0.7, R = Math.min(Math.max(N * CW * 0.32, 210), W * 0.34), cz = Math.cos(a);
    Object.assign(p, { x: Math.sin(a) * R, z: cz * R - R, y: 26, ry: (a * 180) / Math.PI, s: 0.8, o: 0.28 + 0.72 * ((cz + 1) / 2) });
  } else if (mode === "stack") {
    const d = (i - focus + N) % N;
    Object.assign(p, { x: d * 18 + 40, y: d * -14 + 34, z: d * -60, rz: d ? (d % 2 ? 2.5 : -2) * Math.min(d, 3) : 0, s: 1.1, o: d < 7 ? 1 - d * 0.1 : 0 });
  } else if (mode === "coverflow") {
    const off = i - focus, a = Math.abs(off), sg = Math.sign(off);
    Object.assign(p, a === 0 ? { y: 30, s: 1.18 } : { x: sg * (CW * 0.7 + a * CW * 0.42), y: 30, z: -140 - a * 60, ry: -sg * 50, s: 0.92 });
    p.o = a > 5 ? 0 : 1 - a * 0.14;
  }
  if (mode !== "list" && k >= N) p.o = 0;
  return p;
}

function Sheet({ r, d }) {
  const p = d?.parsed;
  const skills = (p?.skills || []).slice(0, 6).map(s => s.name);
  return (
    <div className="rg-sheet">
      <div className="rg-name">{p?.name || r.title}</div>
      <div className="rg-head">{p?.headline || r.detected_category || r.original_filename}</div>
      <div className="rg-h">Experience</div>
      {p ? p.experience.slice(0, 2).map((e, i) => (
        <div key={i} className="rg-role"><b>{e.title || "Role"}</b>{e.organization ? `, ${e.organization}` : ""}</div>
      )) : null}
      <i className="rg-ln" /><i className="rg-ln" style={{ width: "86%" }} /><i className="rg-ln" style={{ width: "72%" }} />
      <div className="rg-h">Skills</div>
      <div className="rg-skills">{skills.length ? skills.map(s => <span key={s}>{s}</span>) : <><i className="rg-ln" /><i className="rg-ln" style={{ width: "60%" }} /></>}</div>
      <i className="rg-ln" style={{ width: "90%" }} /><i className="rg-ln" style={{ width: "54%" }} />
    </div>
  );
}

function Detail({ r, d, onClose, onDelete }) {
  const p = d?.parsed;
  useEffect(() => {
    const k = e => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <motion.div className="rg-back" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}
      onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <motion.div className="rg-detail" role="dialog" aria-modal="true" aria-label={r.title}
        initial={{ opacity: 0, y: 28, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 16, scale: 0.98 }}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}>
        <motion.div className="rg-detail-sheet" initial={{ rotateY: -24, x: -30, opacity: 0 }} animate={{ rotateY: 0, x: 0, opacity: 1 }}
          transition={{ type: "spring", stiffness: 180, damping: 22, delay: 0.05 }}><Sheet r={r} d={d} /></motion.div>
        <motion.div className="rg-detail-info" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0, transition: { delay: 0.15 } }} exit={{ opacity: 0, transition: { duration: 0.08 } }}>
          <div className="row between"><span className="kicker">Resume</span>
            <button className="modal-close" onClick={onClose} aria-label="Close">&times;</button></div>
          <h2 className="serif-title" style={{ fontSize: 30, margin: "6px 0 4px" }}>{r.title}</h2>
          <p className="small muted" style={{ margin: 0 }}>{r.original_filename} · {(r.file_size / 1024).toFixed(0)} KB · uploaded {fmtDate(r.created_at)}</p>
          <dl className="kv mt">
            <dt>Detected domain</dt><dd>{r.detected_category ? `${r.detected_category} (${Math.round(100 * r.category_confidence)}%)` : "—"}</dd>
            {p && <><dt>Skills</dt><dd>{p.skills.length}</dd>
              <dt>Experience</dt><dd>{p.experience.length} entries{p.total_experience_months ? ` · ${(p.total_experience_months / 12).toFixed(1)} years` : ""}</dd>
              <dt>Projects</dt><dd>{p.projects.length}</dd><dt>Words</dt><dd>{p.word_count}</dd></>}
          </dl>
          {p?.skills?.length > 0 && <div className="chips mt">{p.skills.slice(0, 12).map(s => <span key={s.name} className="chip match">{s.name}</span>)}</div>}
          <div className="rg-actions">
            <TLink className="btn lg" to={`/analyze?resume=${r.id}`}>Analyze this resume <Icon name="arrow" /></TLink>
            <TLink className="btn secondary" to={`/resumes/${r.id}`}><Icon name="edit" /> Review and edit</TLink>
            <button className="btn ghost" onClick={() => api.download(`/api/resumes/${r.id}/file`, r.original_filename).catch(handleError)}><Icon name="download" /> Original</button>
            <button className="btn ghost" onClick={() => onDelete(r)} aria-label="Delete resume"><Icon name="trash" /></button>
          </div>
        </motion.div>
      </motion.div>
    </motion.div>
  );
}

function Modes({ mode, setMode, className = "" }) {
  return (
    <div className={`rg-modes ${className}`} role="tablist" aria-label="Arrangement">
      {MODES.map(([id, label], n) => (
        <button key={id} role="tab" aria-selected={mode === id} className={mode === id ? "on" : ""} onClick={() => setMode(id)}>
          <i>{n + 1}</i>{label}
        </button>
      ))}
    </div>
  );
}

export default function ResumeGallery({ rows, details, focusId, onDelete, list }) {
  const reduced = useReducedMotion();
  const N = rows.length;
  const S = N >= 8 ? N : N * Math.ceil(8 / N); // slots on the list line
  const [mode, setModeState] = useState("list");
  const [focus, setFocus] = useState(0);
  const [open, setOpen] = useState(null);
  const [cw, setCw] = useState(180);
  const stage = useRef(null);
  const els = useRef([]);
  const sim = useRef({ t: 0, spin: 0, speed: 0.3, cur: [], hover: -1, hoverStage: false, drag: null, moved: false, visible: true, W: 900, H: 560, CW: 180, switchedAt: performance.now() });

  const setMode = m => { if (m === mode) return; sim.current.switchedAt = performance.now(); setModeState(m); };
  sim.current.mode = mode;
  sim.current.focus = focus;
  sim.current.reduced = reduced;
  els.current.length = S;

  // a newly uploaded (or requested) resume becomes the chosen one, and rides near the front of the line
  useEffect(() => {
    if (focusId == null) return;
    const i = rows.findIndex(r => r.id === focusId);
    if (i < 0) return;
    setFocus(i);
    sim.current.t = 0.3 * S - i;
  }, [focusId, rows, S]);
  useEffect(() => { if (focus > N - 1) setFocus(Math.max(0, N - 1)); }, [N, focus]);

  // stage size drives sheet size and the arrangements
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      const { width: W, height: H } = e.contentRect;
      const CW = Math.round(Math.min(Math.max(W * 0.17, 118), 190, (H - 210) / RATIO));
      Object.assign(sim.current, { W, H, CW });
      setCw(CW);
    });
    const io = new IntersectionObserver(([e]) => { sim.current.visible = e.isIntersecting; });
    ro.observe(el); io.observe(el);
    return () => { ro.disconnect(); io.disconnect(); };
  }, [mode === "table"]);

  // the animation loop
  useEffect(() => {
    if (mode === "table") return;
    let raf, last = performance.now();
    const tick = now => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const st = sim.current;
      if (!st.visible) return;
      const m = st.mode;
      const want = st.reduced || st.drag ? 0 : st.hoverStage ? 0.05 : 0.3;
      st.speed += (want - st.speed) * (1 - Math.exp(-dt * 4));
      if (m === "list") st.t += st.speed * dt;
      if (m === "helix" || m === "ring") st.spin += st.speed * 1.1 * dt;
      const c = { N, S, t: st.t, spin: st.spin, W: st.W, H: st.H, CW: st.CW, CH: st.CW * RATIO, focus: st.focus, hover: st.hover };
      const f = st.reduced ? 1 : 1 - Math.exp(-dt * 7);
      const since = (now - st.switchedAt) / 1000;
      for (let k = 0; k < S; k++) {
        const el = els.current[k];
        if (!el) continue;
        const tg = place(m, k, c);
        let cur = st.cur[k];
        if (!cur) cur = st.cur[k] = { ...tg, o: 0, y: tg.y + 40, s: tg.s * 0.86 }; // first appearance rises in
        if (st.reduced || since > Math.min(k, 12) * 0.03) { // sheets set off one after another
          const snap = st.reduced || (m === "list" && Math.abs(tg.u - cur.u) > 0.5); // wrapped round the loop, both ends invisible
          tg.ry = cur.ry + wrapDeg(tg.ry - cur.ry);
          for (const key of KEYS) cur[key] = snap ? tg[key] : cur[key] + (tg[key] - cur[key]) * f;
          cur.u = tg.u;
        }
        el.style.transform = `translate3d(${cur.x}px,${cur.y}px,${cur.z}px) rotateX(${cur.rx}deg) rotateY(${cur.ry}deg) rotateZ(${cur.rz}deg) scale(${cur.s})`;
        el.style.opacity = cur.o;
        el.style.visibility = cur.o < 0.02 ? "hidden" : "visible";
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [N, S, mode === "table"]);

  // drag: scrub the line, turn the helix or ring, flick through coverflow and stack
  const onPointerDown = e => {
    if (e.button !== 0) return;
    const st = sim.current;
    st.drag = { x: e.clientX, last: e.clientX };
    st.moved = false;
    const move = ev => {
      const dx = ev.clientX - st.drag.last;
      st.drag.last = ev.clientX;
      if (Math.abs(ev.clientX - st.drag.x) > 5) { st.moved = true; stage.current?.classList.add("dragging"); }
      if (st.mode === "list") st.t += dx / (st.W * 0.11);
      if (st.mode === "helix" || st.mode === "ring") st.spin += dx * 0.006;
    };
    const up = ev => {
      const total = ev.clientX - st.drag.x;
      if ((st.mode === "coverflow" || st.mode === "stack") && Math.abs(total) > 40) step(total < 0 ? 1 : -1);
      st.drag = null;
      stage.current?.classList.remove("dragging");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setTimeout(() => { st.moved = false; }, 0);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const step = dir => setFocus(f => (mode === "stack" ? (f + dir + N) % N : Math.max(0, Math.min(N - 1, f + dir))));

  const clickCard = k => {
    if (sim.current.moved) return;
    const i = k % N;
    if ((mode === "coverflow" || mode === "stack") && i !== focus) return setFocus(i);
    setFocus(i);
    setOpen(rows[i].id);
  };

  const onKeyDown = e => {
    const n = +e.key;
    if (n >= 1 && n <= MODES.length) return setMode(MODES[n - 1][0]);
    const dir = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (dir) {
      e.preventDefault();
      if (mode === "list") sim.current.t += dir;
      else if (mode === "helix" || mode === "ring") sim.current.spin += dir * 0.7;
      else step(dir);
    }
    if (e.key === "Enter" && rows[focus]) setOpen(rows[focus].id);
  };

  const openRow = rows.find(r => r.id === open);

  return (
    <div className="rg">
      {mode === "table" ? (
        <motion.div key="table" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <div className="rg-tablebar">
            <div className="row" style={{ gap: 12 }}><h3 style={{ margin: 0 }}>Your resumes</h3><span className="kicker">{N} uploaded</span></div>
            <Modes mode={mode} setMode={setMode} className="static" />
          </div>
          {list}
        </motion.div>
      ) : (
        <div ref={stage} className={`rg-stage mode-${mode}`} style={{ "--cw": `${cw}px` }} tabIndex={0}
          aria-label="Resume gallery. Number keys change the arrangement, arrow keys move, Enter opens."
          onKeyDown={onKeyDown} onPointerDown={onPointerDown}
          onPointerEnter={() => { sim.current.hoverStage = true; }} onPointerLeave={() => { sim.current.hoverStage = false; sim.current.hover = -1; }}>
          <div className={`rg-title ${mode === "list" ? "" : "small"}`}>
            <h2>Your<br />resumes</h2>
            <span className="kicker">{N} uploaded{mode === "coverflow" || mode === "stack" ? ` · ${focus + 1} of ${N}` : ""}</span>
          </div>
          <div className="rg-world">
            {Array.from({ length: S }, (_, k) => {
              const r = rows[k % N];
              return (
                <div key={k} ref={el => { els.current[k] = el; }} className="rg-card" onClick={() => clickCard(k)}
                  onPointerEnter={() => { sim.current.hover = k; }} onPointerLeave={() => { if (sim.current.hover === k) sim.current.hover = -1; }}
                  aria-hidden={k >= N} role="button" aria-label={`Open ${r.title}`}>
                  <div className="rg-idx"><b>{String((k % N) + 1).padStart(2, "0")}</b><span>{r.title}</span></div>
                  <Sheet r={r} d={details[r.id]} />
                </div>
              );
            })}
          </div>
          <div className="rg-foot">
            <Modes mode={mode} setMode={setMode} />
            <span className="rg-hint">{HINT[mode]}</span>
          </div>
        </div>
      )}

      <AnimatePresence>
        {openRow && <Detail key={openRow.id} r={openRow} d={details[openRow.id]} onClose={() => setOpen(null)}
          onDelete={async r => { if (await onDelete(r)) setOpen(null); }} />}
      </AnimatePresence>
    </div>
  );
}
