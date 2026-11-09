// Toasts and modals as a tiny external store, so any module (API errors, checkout) can open them,
// and React renders them with useSyncExternalStore.
import { useSyncExternalStore } from "react";
import { ApiError } from "./api.js";

let toasts = [];
let modals = [];
const listeners = new Set();
const emit = () => listeners.forEach(l => l());
const subscribe = l => { listeners.add(l); return () => listeners.delete(l); };
let seq = 0;

export function toast(message, type = "info", ms = 4200) {
  const id = ++seq;
  toasts = [...toasts, { id, message, type }];
  emit();
  setTimeout(() => { toasts = toasts.filter(t => t.id !== id); emit(); }, ms);
}

/**
 * Open a modal. body: a React node. actions: [{ label, cls, onClick(close) -> maybe Promise, keepOpen }].
 * An action closes the modal after onClick unless keepOpen is set or onClick returns false.
 */
export function openModal({ title, body, wide = false, actions = [], onClose }) {
  const id = ++seq;
  const close = () => { modals = modals.filter(m => m.id !== id); emit(); onClose?.(); };
  modals = [...modals, { id, title, body, wide, actions, close }];
  emit();
  return { close };
}

export function confirmDialog(title, message, okLabel = "Confirm", danger = false) {
  return new Promise(resolve => {
    let answered = false;
    openModal({
      title, body: <p className="text-2">{message}</p>,
      onClose: () => { if (!answered) resolve(false); },
      actions: [
        { label: "Cancel", cls: "secondary", onClick: () => { answered = true; resolve(false); } },
        { label: okLabel, cls: danger ? "danger" : "", onClick: () => { answered = true; resolve(true); } },
      ],
    });
  });
}

const PRO_BENEFITS = [
  "Project recommendations ranked against your skill gaps",
  "Company- and role-specific resume edits with before and after review",
  "Career gap analysis and a prioritised roadmap",
  "Requirement-by-requirement evidence and ML fit prediction",
  "Unlimited analyses, rewrites, versions and advanced analytics",
];
let upgradeShownAt = 0;
let navigateTo = path => { location.href = path; };
export const setNavigator = fn => { navigateTo = fn; };
export const navigate = path => navigateTo(path);

export function upgradeModal(detail = {}) {
  if (Date.now() - upgradeShownAt < 1500) return; // avoid stacking prompts
  upgradeShownAt = Date.now();
  openModal({
    title: detail.code === "quota_exceeded" || detail.code === "limit_reached" ? "You've reached a Free plan limit" : "This is part of Pro",
    body: <>
      <p className="text-2">{detail.message || "Upgrade to Pro to use this feature."}</p>
      <div className="card flat"><strong style={{ fontWeight: 500 }}>Pro includes</strong>
        <ul className="check-list">{PRO_BENEFITS.map(b => <li key={b}>{b}</li>)}</ul></div>
    </>,
    actions: [{ label: "Maybe later", cls: "secondary" }, { label: "See Pro plans", cls: "pro", onClick: () => navigateTo("/pricing") }],
  });
}

export function handleError(err, fallback = "Something went wrong") {
  if (err instanceof ApiError && err.status === 402) return upgradeModal(err.detail);
  if (err instanceof ApiError && err.status === 401) return; // the sign-in redirect explains itself
  toast(err?.message || fallback, "error", 6000);
  console.error(err);
}

export const useToasts = () => useSyncExternalStore(subscribe, () => toasts);
export const useModals = () => useSyncExternalStore(subscribe, () => modals);
