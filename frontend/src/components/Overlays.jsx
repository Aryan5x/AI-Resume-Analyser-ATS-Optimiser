// Toasts and modals rendered from the ui-store.
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { useModals, useToasts } from "../lib/ui-store.jsx";
import Icon from "./Icon.jsx";

const EASE = [0.22, 1, 0.36, 1];

export function Toasts() {
  const toasts = useToasts();
  return (
    <div id="toasts" aria-live="polite">
      <AnimatePresence initial={false}>
        {toasts.map(t => (
          <motion.div key={t.id} layout className={`toast ${t.type}`}
            initial={{ opacity: 0, y: 12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, x: 24, transition: { duration: 0.18 } }} transition={{ duration: 0.28, ease: EASE }}>
            <Icon name={t.type === "success" ? "check" : t.type === "error" ? "alert" : "info"} /><div>{t.message}</div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

function ModalAction({ a, close }) {
  const [busy, setBusy] = useState(false);
  return (
    <button className={`btn ${a.cls ?? ""}`} disabled={busy} onClick={async () => {
      setBusy(true);
      let r;
      try { r = await a.onClick?.(close); } finally { setBusy(false); }
      if (r !== false && !a.keepOpen) close();
    }}>{busy ? <><span className="spinner" />{a.busyText || "Working…"}</> : a.label}</button>
  );
}

function Modal({ m, top }) {
  useEffect(() => {
    if (!top) return;
    const onKey = e => { if (e.key === "Escape") m.close(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [m, top]);
  return (
    <motion.div className="modal-back" onMouseDown={e => { if (e.target === e.currentTarget) m.close(); }}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
      <motion.div className={`modal ${m.wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={m.title}
        initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8, scale: 0.98 }}
        transition={{ duration: 0.28, ease: EASE }}>
        <div className="modal-head"><h2>{m.title}</h2><button className="modal-close" onClick={m.close} aria-label="Close">&times;</button></div>
        <div className="modal-body">{m.body}</div>
        {m.actions.length > 0 && <div className="row mt" style={{ justifyContent: "flex-end" }}>{m.actions.map(a => <ModalAction key={a.label} a={a} close={m.close} />)}</div>}
      </motion.div>
    </motion.div>
  );
}

export function ModalHost() {
  const modals = useModals();
  return <AnimatePresence>{modals.map((m, i) => <Modal key={m.id} m={m} top={i === modals.length - 1} />)}</AnimatePresence>;
}
