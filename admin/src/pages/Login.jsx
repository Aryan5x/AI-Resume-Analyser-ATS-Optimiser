import { useEffect, useState } from "react";
import { api, authConfig, localToken, supabase } from "../lib/api.js";

const GoogleMark = () => (
  <svg className="g-mark" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

export default function Login({ error: initialError, onSignedIn }) {
  const [cfg, setCfg] = useState(null);
  const [sb, setSb] = useState(null);
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState(initialError || "");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const c = await authConfig();
        const client = await supabase();
        if (!alive) return;
        setCfg(c); setSb(client);
        if (client && (await client.auth.getSession()).data.session) onSignedIn();  // back from Google
      } catch (e) { if (alive) setError(e.message); }
    })();
    return () => { alive = false; };
  }, [onSignedIn]);

  async function submit(e) {
    e.preventDefault();
    if (!cfg) return;
    setError(""); setBusy(true);
    try {
      if (sb) {
        const { error } = await sb.auth.signInWithPassword({ email: form.email.trim(), password: form.password });
        if (error) throw error;
      } else {
        const r = await api.post("/api/auth/login", { email: form.email.trim(), password: form.password });
        localToken.set(r.access_token);
      }
      await onSignedIn();
    } catch (ex) {
      setError(/invalid login/i.test(ex.message) ? "Incorrect e-mail or password." : ex.message);
    } finally { setBusy(false); }
  }

  async function google() {
    setError("");
    const { error } = await sb.auth.signInWithOAuth({ provider: "google", options: { redirectTo: location.origin + "/", queryParams: { prompt: "select_account" } } });
    if (error) setError(error.message);
  }

  return (
    <div className="login">
      <form className="login-card" onSubmit={submit} noValidate>
        <div className="brand"><span className="mark" />Console</div>
        <h1>Sign in</h1>
        <p className="muted">Administrator accounts only.</p>
        {error && <div className="alert">{error}</div>}
        {sb && <><button type="button" className="btn oauth block" onClick={google}><GoogleMark />Continue with Google</button><div className="or">or</div></>}
        <label>E-mail<input type="email" autoComplete="username" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} required /></label>
        <label>Password<input type="password" autoComplete="current-password" value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} required /></label>
        <button className="btn block" disabled={busy || !cfg}>{!cfg ? "Connecting to the API…" : busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </div>
  );
}
