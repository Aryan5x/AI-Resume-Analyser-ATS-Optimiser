// API client for the admin console. Same backend as the main site; every /api/admin route checks for an admin account.
import { createClient } from "@supabase/supabase-js";

export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const LOCAL_KEY = "resumeiq.admin.token";
const sleep = ms => new Promise(r => setTimeout(r, ms));

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : detail?.message || (Array.isArray(detail) ? detail.map(d => d.msg).join("; ") : "Request failed"));
    this.status = status;
    this.detail = detail;
  }
}

// The API may be asleep on free hosting; keep asking for up to ~100 s before giving up.
let cfgPromise = null;
export function authConfig() {
  cfgPromise ||= (async () => {
    const deadline = Date.now() + 100_000;
    let wait = 1000;
    for (;;) {
      try {
        const r = await fetch(`${API_BASE}/api/auth/config`, { cache: "no-store" });
        if (r.ok) return await r.json();
      } catch { /* waking up */ }
      if (Date.now() > deadline) throw new Error("Can't reach the API. It may be waking up; try again in a minute.");
      await sleep(wait);
      wait = Math.min(wait * 1.6, 5000);
    }
  })().catch(e => { cfgPromise = null; throw e; });
  return cfgPromise;
}

let client = null;
export async function supabase() {
  const cfg = await authConfig();
  if (cfg.provider !== "supabase") return null;
  client ||= createClient(cfg.supabase_url, cfg.supabase_anon_key, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit", storageKey: "resumeiq-admin-auth" },
  });
  return client;
}

export const localToken = {
  get() { try { return sessionStorage.getItem(LOCAL_KEY); } catch { return null; } },
  set(t) { try { sessionStorage.setItem(LOCAL_KEY, t); } catch { /* blocked */ } },
  clear() { try { sessionStorage.removeItem(LOCAL_KEY); } catch { /* blocked */ } },
};

export async function getToken() {
  const sb = await supabase();
  if (sb) return (await sb.auth.getSession()).data.session?.access_token || null;
  return localToken.get();
}

export async function signOut() {
  const sb = await supabase().catch(() => null);
  if (sb) await sb.auth.signOut();
  localToken.clear();
}

async function request(method, path, body) {
  const headers = {};
  const token = await getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(API_BASE + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Can't reach the API.");
  }
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (res.status === 401) window.dispatchEvent(new Event("admin:signed-out"));
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? data);
  return data;
}

export const api = {
  get: (p, params) => request("GET", params ? `${p}?${new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null))}` : p),
  post: (p, b) => request("POST", p, b ?? {}),
  del: p => request("DELETE", p),
};

export const money = (minor, currency = "INR") =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2 }).format((minor || 0) / 100);
export const date = d => (d ? new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");
export const dateTime = d => (d ? new Date(d).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
export function ago(d) {
  if (!d) return "never";
  const s = (Date.now() - new Date(d).getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 86400 * 45) return `${Math.round(s / 86400)} d ago`;
  return date(d);
}
