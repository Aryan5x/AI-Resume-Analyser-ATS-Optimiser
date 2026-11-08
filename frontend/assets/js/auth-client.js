// Auth client: Supabase Auth (supabase-js) when the server is configured for it, otherwise the built-in JWT login.
// Supabase sends the real e-mails (sign-up confirmation, password reset) from your Supabase project.
const SDK_URL = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js";
const LOCAL_KEY = "resumeiq.token";
let cfgPromise = null;
let client = null;

export function authConfig() {
  cfgPromise ||= fetch("/api/auth/config").then(r => r.json()).catch(() => ({ provider: "local" }));
  return cfgPromise;
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if (window.supabase?.createClient) return resolve();
    const s = Object.assign(document.createElement("script"), { src, async: true, crossOrigin: "anonymous" });
    s.onload = resolve;
    s.onerror = () => reject(new Error("Could not load the Supabase SDK. Check your internet connection."));
    document.head.appendChild(s);
  });
}

/** supabase-js client, or null when the server uses local auth. */
export async function supabase() {
  const cfg = await authConfig();
  if (cfg.provider !== "supabase") return null;
  if (!client) {
    await loadScript(SDK_URL);
    client = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, {
      // implicit flow: confirmation / reset links work even when opened on another device or browser
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit" },
    });
  }
  return client;
}

const local = {
  get() { try { return localStorage.getItem(LOCAL_KEY); } catch { return null; } },
  set(t) { try { localStorage.setItem(LOCAL_KEY, t); } catch { /* storage blocked */ } },
  clear() { try { localStorage.removeItem(LOCAL_KEY); } catch { /* ignore */ } },
};
export const localToken = local;

/** Current access token (Supabase session token refreshes automatically). */
export async function getToken() {
  const sb = await supabase();
  if (sb) {
    const { data } = await sb.auth.getSession();
    return data.session?.access_token || null;
  }
  return local.get();
}

export async function isLoggedIn() {
  return !!(await getToken());
}

export async function signOut() {
  const sb = await supabase();
  if (sb) await sb.auth.signOut();
  local.clear();
}

export const redirectUrl = (params = "") => `${location.origin}/auth.html${params}`;
