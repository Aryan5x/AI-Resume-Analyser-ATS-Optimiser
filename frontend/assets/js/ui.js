// Shared UI: app shell (sidebar/topbar), toasts, modals, upgrade prompts, formatting helpers.
import { api, ApiError } from "./api.js";
import { isLoggedIn, signOut } from "./auth-client.js";
import { initTransitions, navigate } from "./transitions.js";

export { initTransitions, navigate };

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
export const qs = name => new URLSearchParams(location.search).get(name);
export const fmtDate = d => d ? new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—";
export const fmtDateTime = d => d ? new Date(d).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
export const money = (minor, cur = "INR") => new Intl.NumberFormat("en-IN", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(minor / 100);
export const scoreClass = s => s == null ? "" : s >= 80 ? "success" : s >= 65 ? "primary" : s >= 50 ? "warning" : "danger";
export const scoreColor = s => s == null ? "var(--muted)" : s >= 80 ? "var(--success)" : s >= 65 ? "var(--primary)" : s >= 50 ? "var(--warning)" : "var(--danger)";

// ---------- icons (inline SVG, Feather-style paths) ----------
const P = {
  home: '<path d="M3 10.5 12 3l9 7.5V21H3z"/><path d="M9 21v-7h6v7"/>',
  upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 20h16"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  chart: '<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/>',
  wand: '<path d="m15 4 5 5L9 20l-5-5z"/><path d="M14 9 9 4"/><path d="M19 2v3M17.5 3.5h3"/>',
  layers: '<path d="m12 2 10 6-10 6L2 8z"/><path d="m2 16 10 6 10-6"/><path d="m2 12 10 6 10-6"/>',
  briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
  download: '<path d="M12 4v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  map: '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3z"/><path d="M9 3v15M15 6v15"/>',
  code: '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
  cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 9.2-9.2M17 6l3 3M14 9l2 2"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.4 8.3 8 9 4.6-.7 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
  zap: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  sparkles: '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M14 7h7v7"/>',
};
export const icon = (name, cls = "icon") => `<svg class="${cls}" viewBox="0 0 24 24">${P[name] || P.info}</svg>`;

// ---------- toasts ----------
export function toast(message, type = "info", ms = 4200) {
  let box = $("#toasts");
  if (!box) { box = Object.assign(document.createElement("div"), { id: "toasts" }); document.body.appendChild(box); }
  const t = document.createElement("div");
  t.className = `toast ${type}`;
  t.innerHTML = `${icon(type === "success" ? "check" : type === "error" ? "alert" : "info")}<div>${esc(message)}</div>`;
  box.appendChild(t);
  setTimeout(() => { t.style.opacity = "0"; t.style.transition = "opacity .3s"; setTimeout(() => t.remove(), 300); }, ms);
}

export function handleError(err, fallback = "Something went wrong") {
  if (err instanceof ApiError && err.status === 402) return upgradeModal(err.detail);
  toast(err?.message || fallback, "error", 6000);
  console.error(err);
}

// ---------- modals ----------
export function modal({ title, body, wide = false, actions = [] }) {
  const back = document.createElement("div");
  back.className = "modal-back";
  back.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
      <div class="modal-head"><h2>${esc(title)}</h2><button class="modal-close" aria-label="Close">&times;</button></div>
      <div class="modal-body"></div><div class="row mt" style="justify-content:flex-end"></div></div>`;
  const bodyEl = $(".modal-body", back);
  if (typeof body === "string") bodyEl.innerHTML = body; else if (body) bodyEl.appendChild(body);
  const close = () => { back.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = e => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  $(".modal-close", back).onclick = close;
  back.addEventListener("mousedown", e => { if (e.target === back) close(); });
  const bar = $(".row.mt", back);
  for (const a of actions) {
    const b = document.createElement("button");
    b.className = `btn ${a.cls || "secondary"}`;
    b.textContent = a.label;
    b.onclick = async () => { const r = await a.onClick?.(close, b); if (r !== false && a.close !== false) close(); };
    bar.appendChild(b);
  }
  if (!actions.length) bar.remove();
  document.body.appendChild(back);
  return { el: back, body: bodyEl, close };
}

export function confirmDialog(title, message, okLabel = "Confirm", danger = false) {
  return new Promise(resolve => {
    modal({ title, body: `<p class="text-2">${esc(message)}</p>`, actions: [
      { label: "Cancel", onClick: () => resolve(false) },
      { label: okLabel, cls: danger ? "danger" : "", onClick: () => resolve(true) },
    ] });
  });
}

const PRO_BENEFITS = [
  "Personalised project recommendations ranked against your skill gaps",
  "Company- and role-specific resume optimisation with before/after edits",
  "Career gap analysis and a prioritised 'Build My Profile' roadmap",
  "Requirement-by-requirement semantic evidence and ML fit prediction",
  "Unlimited analyses, AI rewrites, resume versions and advanced analytics",
];
let upgradeShownAt = 0;
export function upgradeModal(detail = {}) {
  if (Date.now() - upgradeShownAt < 1500) return; // avoid stacking prompts
  upgradeShownAt = Date.now();
  modal({
    title: detail.code === "quota_exceeded" || detail.code === "limit_reached" ? "You've reached a Free plan limit" : "This is a Pro feature",
    body: `<p class="text-2">${esc(detail.message || "Upgrade to Pro to unlock this feature.")}</p>
      <div class="card flat"><strong>Pro includes</strong>
      <ul class="check-list">${PRO_BENEFITS.map(b => `<li>${esc(b)}</li>`).join("")}</ul></div>`,
    actions: [{ label: "Maybe later" }, { label: "See Pro plans", cls: "pro", onClick: () => { navigate("/pricing.html"); } }],
  });
}

export function lockedCard(title, text) {
  return `<div class="card locked" style="min-height:180px"><div class="lock-overlay">${icon("lock")}
    <strong>${esc(title)}</strong><span class="small text-2">${esc(text)}</span>
    <a class="btn pro sm" href="/pricing.html">Upgrade to Pro</a></div><div class="skeleton" style="height:120px"></div></div>`;
}

export function setBusy(btn, busy, label) {
  if (!btn) return;
  if (busy) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> ${esc(label || "Working…")}`; }
  else { btn.disabled = false; btn.innerHTML = btn.dataset.label || btn.innerHTML; }
}

export const loadingBlock = (text = "Loading…") => `<div class="loading-block"><span class="spinner dark"></span>${esc(text)}</div>`;
// empty states share one small drawing: two sheets of paper, one line highlighted, a blue-pen tick
const ILLUS = `<svg class="illus" viewBox="0 0 96 76" aria-hidden="true">
  <rect class="sh back" x="30" y="6" width="44" height="58" rx="3" transform="rotate(8 52 35)"/>
  <rect class="sh" x="20" y="10" width="44" height="58" rx="3"/>
  <rect class="ln" x="27" y="19" width="22" height="3" rx="1.5"/>
  <rect class="ln" x="27" y="28" width="30" height="2.5" rx="1.25"/>
  <rect class="hl" x="25" y="34" width="27" height="6" rx="1"/>
  <rect class="ln" x="27" y="36" width="23" height="2.5" rx="1.25"/>
  <rect class="ln" x="27" y="45" width="30" height="2.5" rx="1.25"/>
  <rect class="ln" x="27" y="52" width="18" height="2.5" rx="1.25"/>
  <path class="pen" d="M66 50l5 5 10-13"/></svg>`;
export const emptyState = (_ic, title, text, actionHtml = "") =>
  `<div class="empty">${ILLUS}<h3>${esc(title)}</h3><p>${esc(text)}</p>${actionHtml}</div>`;

// ---------- app shell ----------
const NAV = [
  { section: "Workspace" },
  { href: "/dashboard.html", label: "Dashboard", icon: "home" },
  { href: "/upload.html", label: "Resumes", icon: "upload" },
  { href: "/analyze.html", label: "New analysis", icon: "target" },
  { href: "/jobs.html", label: "Job analyzer", icon: "search" },
  { href: "/optimizer.html", label: "Resume optimizer", icon: "wand" },
  { href: "/versions.html", label: "Versions", icon: "layers" },
  { href: "/applications.html", label: "Applications", icon: "briefcase" },
  { section: "Career assistant" },
  { href: "/pro.html", label: "Pro dashboard", icon: "star", pro: true },
  { section: "Account" },
  { href: "/pricing.html", label: "Pricing", icon: "tag" },
  { href: "/settings.html", label: "Profile and billing", icon: "settings" },
];

export let currentUser = null;

// ---------- theme (light / dark) ----------
export function currentTheme() { return document.documentElement.dataset.theme === "dark" ? "dark" : "light"; }
export function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("resumeiq.theme", t); } catch { /* ignore */ }
}
export function themeToggle(btn) {
  const draw = () => { btn.innerHTML = currentTheme() === "dark" ? icon("sun") : icon("moon"); btn.title = currentTheme() === "dark" ? "Light mode" : "Dark mode"; };
  draw();
  btn.onclick = () => { setTheme(currentTheme() === "dark" ? "light" : "dark"); draw(); };
}
const initials = u => (u.full_name || u.email || "?").split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(s => s[0].toUpperCase()).join("");

export async function initApp(title, { requireAuth = true } = {}) {
  if (requireAuth && !(await isLoggedIn())) {
    location.href = `/auth.html?next=${encodeURIComponent(location.pathname + location.search)}`;
    throw new Error("redirecting");
  }
  document.title = `${title} · ResumeIQ`;

  // Later page changes (Barba transition): the shell is already on screen, only refresh what depends on the page.
  if ($("#sidebar")) {
    $(".topbar .title").textContent = title;
    $$(".nav a").forEach(a => a.classList.toggle("active", a.getAttribute("href") === location.pathname));
    return currentUser;
  }

  // First load: keep the page's own container (Barba swaps it later) and build the shell around it.
  let container = document.querySelector('[data-barba="container"]');
  if (container) container.remove();
  else { container = document.createElement("main"); container.innerHTML = document.body.innerHTML; }
  container.classList.add("content");
  document.body.removeAttribute("data-barba");
  document.body.innerHTML = `<div class="shell">
    <aside class="sidebar" id="sidebar">
      <a class="brand" href="/dashboard.html"><span class="brand-mark"></span>ResumeIQ</a>
      <nav class="nav">${NAV.map(n => n.section ? `<div class="nav-section">${n.section}</div>` :
        `<a href="${n.href}" class="${location.pathname === n.href ? "active" : ""}">${icon(n.icon)}${n.label}${n.pro ? '<span class="pro-tag">Pro</span>' : ""}</a>`).join("")}</nav>
      <div id="upgradeSlot"></div>
      <div class="sidebar-foot"><a href="#" id="logout" class="btn ghost sm block">${icon("logout")} Sign out</a></div>
    </aside>
    <div class="main" data-barba="wrapper">
      <header class="topbar"><button class="menu-btn" id="menuBtn" aria-label="Menu">${icon("menu")}</button>
        <div class="title">${esc(title)}</div><div class="spacer"></div><div id="planBadge"></div>
        <button class="icon-btn" id="themeBtn" aria-label="Toggle dark mode"></button>
        <div class="user-chip"><div class="avatar" id="avatar">·</div><div class="who"><b id="userName"></b><span id="userEmail"></span></div></div></header>
    </div></div><div id="toasts"></div>`;
  $(".main").appendChild(container);
  $("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");
  themeToggle($("#themeBtn"));
  $("#logout").onclick = async e => {
    e.preventDefault();
    try { await api.post("/api/auth/logout"); } catch { /* token may already be invalid */ }
    await signOut(); location.href = "/auth.html";
  };
  initTransitions();
  if (requireAuth) {
    currentUser = await api.get("/api/auth/me");
    const sub = currentUser.subscription;
    $("#userName").textContent = currentUser.full_name || currentUser.email.split("@")[0];
    $("#userEmail").textContent = currentUser.email;
    $("#avatar").textContent = initials(currentUser);
    $("#planBadge").innerHTML = sub.tier === "pro"
      ? `<span class="badge pro">Pro plan${sub.status === "cancelled" ? " · ends " + fmtDate(sub.current_period_end) : ""}</span>`
      : `<a href="/pricing.html" class="badge">Free plan</a>`;
    $("#upgradeSlot").innerHTML = sub.tier === "pro"
      ? `<div class="plan-card"><b>${esc(sub.plan_name || "Pro")}</b>${sub.status === "cancelled" ? "Ends" : "Active until"}
          <span class="mono">${fmtDate(sub.current_period_end)}</span></div>`
      : `<div class="upgrade-card"><b>Pro plan</b>Project ideas for your skill gaps, company-specific
          edits and a learning roadmap <a class="btn secondary sm block mt" href="/pricing.html">See Pro</a></div>`;
  }
  return currentUser;
}

export const isPro = () => currentUser?.subscription?.tier === "pro";

export async function resumeOptions(select, selectedId) {
  const list = await api.get("/api/resumes");
  select.innerHTML = list.length ? list.map(r => `<option value="${r.id}" ${String(r.id) === String(selectedId) ? "selected" : ""}>${esc(r.title)} (${fmtDate(r.created_at)})</option>`).join("")
    : `<option value="">No resumes yet: upload one first</option>`;
  return list;
}
