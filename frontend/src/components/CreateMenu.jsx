// "Create" button that expands into a grid of actions (shared layout animation + clip-path reveal),
// in the spirit of Motion's create-button example.
import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useGo } from "./Curtains.jsx";
import Icon from "./Icon.jsx";

const ITEMS = [
  { label: "Upload resume", hint: "PDF or DOCX", icon: "upload", to: "/resumes", tint: "yellow" },
  { label: "New analysis", hint: "resume vs job", icon: "target", to: "/analyze", tint: "blue" },
  { label: "Analyze a job", hint: "what it asks for", icon: "search", to: "/jobs", tint: "peach" },
  { label: "Tailor bullets", hint: "safe rewrites", icon: "wand", to: "/optimizer", tint: "yellow" },
  { label: "Track a job", hint: "application", icon: "briefcase", to: "/applications?new=1", tint: "mint" },
  { label: "Career plan", hint: "Pro", icon: "compass", to: "/pro", tint: "blue" },
];

export default function CreateMenu() {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const go = useGo();

  useEffect(() => {
    if (!open) return;
    const onKey = e => { if (e.key === "Escape") setOpen(false); };
    const onDown = e => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("pointerdown", onDown); };
  }, [open]);

  return (
    <MotionConfig transition={{ type: "spring", bounce: 0.18, duration: 0.45 }}>
      <div className="create" ref={box}>
        <AnimatePresence initial={false} mode="popLayout">
          {!open ? (
            <motion.button key="btn" layoutId="create-surface" className="create-btn" onClick={() => setOpen(true)}
              aria-haspopup="menu" aria-expanded="false" style={{ borderRadius: 8 }}>
              <motion.span layout="position" className="row" style={{ gap: 6 }}><Icon name="plus" />Create</motion.span>
            </motion.button>
          ) : (
            <motion.div key="panel" layoutId="create-surface" className="create-panel" role="menu" style={{ borderRadius: 14 }}>
              <motion.div className="create-head" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.12 } }} exit={{ opacity: 0, transition: { duration: 0.05 } }}>
                <span className="kicker">Create new</span>
                <button className="icon-btn sm" onClick={() => setOpen(false)} aria-label="Close"><Icon name="x" /></button>
              </motion.div>
              <div className="create-grid">
                {ITEMS.map((it, i) => (
                  <motion.button key={it.label} role="menuitem" className={`create-item tint-${it.tint}`}
                    initial={{ opacity: 0, clipPath: "inset(0 0 100% 0 round 10px)" }}
                    animate={{ opacity: 1, clipPath: "inset(0 0 0% 0 round 10px)", transition: { delay: 0.08 + i * 0.035, duration: 0.3, ease: [0.22, 1, 0.36, 1] } }}
                    exit={{ opacity: 0, transition: { duration: 0.08 } }}
                    onClick={() => { setOpen(false); go(it.to); }}>
                    <span className="ci-icon"><Icon name={it.icon} /></span>
                    <span className="ci-label">{it.label}</span>
                    <span className="ci-hint">{it.hint}</span>
                  </motion.button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </MotionConfig>
  );
}
