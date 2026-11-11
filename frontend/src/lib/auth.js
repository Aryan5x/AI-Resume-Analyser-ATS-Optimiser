// Auth client: Supabase Auth when the server is configured for it (real e-mails for sign-up confirmation and
// password reset), otherwise the built-in JWT login. The server decides via GET /api/auth/config.
import { createClient } from "@supabase/supabase-js";
import { API_BASE } from "./base.js";

const LOCAL_KEY = "resumeiq.token";
let cfgPromise = null;
let client = null;

export function authConfig() {
  cfgPromise ||= fetch(`${API_BASE}/api/auth/config`).then(r => r.json()).catch(() => ({ provider: "local" }));
  return cfgPromise;
}

/** supabase-js client, or null when the server uses local auth. */
export async function supabase() {
  const cfg = await authConfig();
  if (cfg.provider !== "supabase") return null;
  client ||= createClient(cfg.supabase_url, cfg.supabase_anon_key, {
    // implicit flow: confirmation / reset links work even when opened on another device or browser
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit" },
  });
  return client;
}

export const localToken = {
  get() { try { return localStorage.getItem(LOCAL_KEY); } catch { return null; } },
  set(t) { try { localStorage.setItem(LOCAL_KEY, t); } catch { /* storage blocked */ } },
  clear() { try { localStorage.removeItem(LOCAL_KEY); } catch { /* ignore */ } },
};

/** Current access token (the Supabase session token refreshes automatically). */
export async function getToken() {
  const sb = await supabase();
  if (sb) {
    const { data } = await sb.auth.getSession();
    return data.session?.access_token || null;
  }
  return localToken.get();
}

export async function isLoggedIn() {
  return !!(await getToken());
}

export async function signOut() {
  const sb = await supabase();
  if (sb) await sb.auth.signOut();
  localToken.clear();
}

// E-mail links come back to /auth.html: that address is already on the Supabase redirect allow-list.
export const redirectUrl = (params = "") => `${location.origin}/auth.html${params}`;
