// Small shared pieces: toasts, confirm dialog, pagination, badges, empty states.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastHost({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((text, kind = "ok") => {
    const id = Math.random();
    setItems(t => [...t, { id, text, kind }]);
    setTimeout(() => setItems(t => t.filter(x => x.id !== id)), 4200);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status">{items.map(t => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}</div>
    </ToastCtx.Provider>
  );
}

/** Modal dialog; children may render inputs. onConfirm may return a promise. */
export function Dialog({ title, children, confirm = "Confirm", danger, disabled, onConfirm, onClose }) {
  const [busy, setBusy] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    const k = e => { if (e.key === "Escape" && !busy) onClose(); };
    document.addEventListener("keydown", k);
    ref.current?.querySelector("input, textarea, select, button")?.focus();
    return () => document.removeEventListener("keydown", k);
  }, [busy, onClose]);
  const go = async () => {
    setBusy(true);
    try { await onConfirm(); onClose(); } catch { /* caller showed the error */ } finally { setBusy(false); }
  };
  return (
    <div className="dlg-back" onMouseDown={e => { if (e.target === e.currentTarget && !busy) onClose(); }}>
      <div className="dlg" role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <h3>{title}</h3>
        <div className="dlg-body">{children}</div>
        <div className="dlg-actions">
          <button className="btn ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button className={`btn ${danger ? "danger" : ""}`} onClick={go} disabled={busy || disabled}>{busy ? "Working…" : confirm}</button>
        </div>
      </div>
    </div>
  );
}

export function Pager({ page, pageSize, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return <div className="pager muted">{total} {total === 1 ? "result" : "results"}</div>;
  return (
    <div className="pager">
      <span className="muted">{(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}</span>
      <button className="btn ghost sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
      <button className="btn ghost sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </div>
  );
}

export function Plan({ tier, until }) {
  return tier === "pro" ? <span className="badge pro" title={until ? `until ${new Date(until).toLocaleDateString()}` : ""}>Pro</span>
    : <span className="badge">Free</span>;
}

export const Empty = ({ children }) => <div className="empty">{children}</div>;
export const Loading = () => <div className="loading" aria-busy="true"><span /><span /><span /></div>;
export const ErrorBox = ({ error }) => error ? <div className="alert">{error.message || String(error)}</div> : null;

export function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const reload = useCallback(() => {
    setState(s => ({ ...s, loading: true }));
    return fn().then(data => setState({ data, error: null, loading: false }), error => setState({ data: null, error, loading: false }));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}
