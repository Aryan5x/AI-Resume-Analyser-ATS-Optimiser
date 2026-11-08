// Minimal API client: attaches the current access token (Supabase or local), JSON helpers, typed errors.
import { getToken, isLoggedIn, localToken, signOut } from "./auth-client.js";

export class ApiError extends Error {
  constructor(status, detail) {
    const msg = typeof detail === "string" ? detail
      : detail?.message || (Array.isArray(detail) ? detail.map(d => d.msg).join("; ") : "Request failed");
    super(msg);
    this.status = status;
    this.detail = detail;
    this.code = detail?.code;
  }
}

// kept for pages that need sync-ish helpers
export const auth = {
  setLocal: t => localToken.set(t),
  loggedIn: () => isLoggedIn(),
  signOut: () => signOut(),
};

async function request(method, path, body, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  const token = await getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload = body;
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  if (res.status === 401 && !opts.allow401) {
    await signOut();
    if (!location.pathname.endsWith("auth.html")) location.href = `/auth.html?next=${encodeURIComponent(location.pathname + location.search)}`;
    throw new ApiError(401, "Please sign in again.");
  }
  if (opts.raw) {
    if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail);
    return res;
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data.detail ?? data);
  return data;
}

export const api = {
  get: (p, o) => request("GET", p, undefined, o),
  post: (p, b, o) => request("POST", p, b ?? {}, o),
  put: (p, b, o) => request("PUT", p, b, o),
  patch: (p, b, o) => request("PATCH", p, b, o),
  del: (p, o) => request("DELETE", p, undefined, o),
  upload: (p, formData) => request("POST", p, formData),
  async download(path, fallbackName) {
    const res = await request("GET", path, undefined, { raw: true });
    const cd = res.headers.get("Content-Disposition") || "";
    const name = (cd.match(/filename="?([^"]+)"?/) || [])[1] || fallbackName;
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};
