// Sign in / sign up / password reset. Supabase Auth (real e-mails) when configured, else the built-in login.
// A successful sign-in plays the stagger curtain into the app.
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useCurtain } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Brand, Button, EASE_OUT, Segmented } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { authConfig, isLoggedIn, localToken, redirectUrl, supabase } from "../lib/auth.js";
import { usePaper, useQuery, useTitle } from "../lib/hooks.js";
import { useSession } from "../lib/session.jsx";
import { toast } from "../lib/ui-store.jsx";

const PW_COLORS = ["var(--danger)", "var(--warning)", "var(--success)", "var(--success)"];
const PW_HINT = ["Too short", "Weak: add numbers or symbols", "Good", "Strong", "Very strong"];
const strength = v => [v.length >= 8, /[a-z]/i.test(v) && /\d/.test(v), /[^a-z0-9]/i.test(v) || v.length >= 12, v.length >= 14].filter(Boolean).length;
const validPw = pw => pw.length >= 8 && /\d/.test(pw) && /[a-z]/i.test(pw);

// Google's "G" mark: brand rules keep its four colours; the button around it follows the paper and ink theme.
const GoogleMark = () => (
  <svg className="g-mark" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

const panel = { initial: { opacity: 0, y: 10 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: -8 }, transition: { duration: 0.28, ease: EASE_OUT } };

export default function Auth() {
  usePaper();
  const q = useQuery();
  const navigate = useNavigate();
  const run = useCurtain();
  const { refresh } = useSession();
  const next = q.get("next") || "/dashboard";
  const [mode, setMode] = useState(q.get("mode") === "register" || q.get("mode") === "signup" ? "signup" : "signin");
  const [view, setView] = useState(q.get("mode") === "reset" ? "reset" : "main");
  const [cfg, setCfg] = useState(null);
  const [cfgError, setCfgError] = useState("");
  // set when the API refused a suspended account (lib/api.js); shown once
  const [notice] = useState(() => {
    try { const n = sessionStorage.getItem("resumeiq.notice"); sessionStorage.removeItem("resumeiq.notice"); return n || ""; } catch { return ""; }
  });
  const [sb, setSb] = useState(null);
  const [form, setForm] = useState({ email: "", password: "", full_name: "" });
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState({ title: "Check your inbox", email: "", reset: false });
  const [fEmail, setFEmail] = useState("");
  const [newPw, setNewPw] = useState("");
  const entered = useRef(false);
  const up = mode === "signup";
  useTitle(`${up ? "Create account" : "Sign in"} · ResumeIQ`);

  // into the app behind the stagger curtain
  const enterApp = dest => run({ effect: "stagger", area: "full", label: "ResumeIQ" }, async () => {
    await refresh();
    navigate(dest, { replace: true });
  });

  useEffect(() => {
    let alive = true;
    (async () => {
      let c, client;
      try {
        c = await authConfig();  // waits while a sleeping API wakes up
        client = await supabase();
      } catch (e) {
        if (alive) setCfgError(e.message);
        return;
      }
      if (!alive) return;
      setCfg(c); setSb(client);
      if (client) {
        client.auth.onAuthStateChange(event => { if (event === "PASSWORD_RECOVERY") setView("reset"); });
        const err = new URLSearchParams(location.hash.slice(1)).get("error_description") || q.get("error_description");
        if (err) setError(decodeURIComponent(err.replace(/\+/g, " ")));
      }
      if (q.get("mode") !== "reset" && await isLoggedIn() && !entered.current) {
        entered.current = true;
        if (q.get("confirmed")) toast("E-mail confirmed. You're signed in", "success");
        enterApp(q.get("confirmed") && next === "/dashboard" ? "/resumes?welcome=1" : next);
      }
    })();
    return () => { alive = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));
  const score = strength(form.password);

  async function submit(e) {
    e.preventDefault();
    const email = form.email.trim().toLowerCase(), password = form.password, fullName = form.full_name.trim();
    setError("");
    if (!cfg) return setError("Still connecting to the server. Give it a few seconds and try again.");
    if (!/^\S+@\S+\.\S+$/.test(email) || !password) return setError("Enter a valid e-mail and your password.");
    if (up && !validPw(password)) return setError("Use at least 8 characters with letters and numbers.");
    setBusy(true);
    try {
      if (sb) {
        if (up) {
          const { data, error } = await sb.auth.signUp({ email, password, options: { data: { full_name: fullName }, emailRedirectTo: redirectUrl("?confirmed=1") } });
          if (error) throw error;
          if (data.session) { entered.current = true; return enterApp("/resumes?welcome=1"); } // e-mail confirmation turned off in the project
          setSent({ title: "Check your inbox", email, reset: false });
          setView("sent");
        } else {
          const { error } = await sb.auth.signInWithPassword({ email, password });
          if (error) throw error;
          entered.current = true;
          return enterApp(next);
        }
      } else {
        const res = up ? await api.post("/api/auth/register", { email, password, full_name: fullName }, { allow401: true })
          : await api.post("/api/auth/login", { email, password }, { allow401: true });
        localToken.set(res.access_token);
        entered.current = true;
        return enterApp(up ? "/resumes?welcome=1" : next);
      }
    } catch (ex) {
      const msg = ex.message || "Something went wrong";
      if (/not confirmed/i.test(msg)) {
        setError("Please confirm your e-mail first. We can send the link again.");
        setSent({ title: "Confirm your e-mail", email, reset: false });
        setTimeout(() => setView("sent"), 1200);
      } else setError(/invalid login/i.test(msg) ? "Incorrect e-mail or password." : msg);
    } finally { setBusy(false); }
  }

  // Google sign-in: Supabase sends the browser to Google and back to /auth.html with the session in the URL,
  // which the client picks up on load (the effect above then enters the app). No e-mail is involved.
  const [gBusy, setGBusy] = useState(false);
  async function google() {
    if (!sb) return;
    setError("");
    setGBusy(true);
    const { error } = await sb.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: redirectUrl(next !== "/dashboard" ? `?next=${encodeURIComponent(next)}` : ""), queryParams: { prompt: "select_account" } },
    });
    if (error) { setGBusy(false); setError(/not enabled|unsupported provider/i.test(error.message) ? "Google sign-in isn't switched on for this project yet." : error.message); }
  }

  async function resend() {
    if (!sb || !sent.email) return;
    setBusy(true);
    const { error } = await sb.auth.resend({ type: "signup", email: sent.email, options: { emailRedirectTo: redirectUrl("?confirmed=1") } });
    setBusy(false);
    error ? toast(error.message, "error") : toast(`Confirmation e-mail sent to ${sent.email}`, "success");
  }

  async function forgot(e) {
    e.preventDefault();
    const email = fEmail.trim().toLowerCase();
    setError("");
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Enter a valid e-mail.");
    if (!sb) return setError("Password reset by e-mail needs Supabase Auth to be configured on this server.");
    setBusy(true);
    const { error } = await sb.auth.resetPasswordForEmail(email, { redirectTo: redirectUrl("?mode=reset") });
    setBusy(false);
    if (error) return setError(error.message);
    setSent({ title: "Reset link sent", email, reset: true });
    setView("sent");
  }

  async function reset(e) {
    e.preventDefault();
    setError("");
    if (!validPw(newPw)) return setError("Use at least 8 characters with letters and numbers.");
    if (!sb) return setError("Supabase Auth is not configured.");
    setBusy(true);
    const { error } = await sb.auth.updateUser({ password: newPw });
    setBusy(false);
    if (error) return setError(/session/i.test(error.message) ? "This reset link has expired. Request a new one." : error.message);
    toast("Password updated. You're signed in", "success");
    enterApp("/dashboard");
  }

  const back = e => { e?.preventDefault(); setError(""); setView("main"); setMode("signin"); };
  const err = error && <motion.div className="alert danger" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }}><Icon name="alert" /><div>{error}</div></motion.div>;

  return (
    <div className="auth-wrap">
      <aside className="auth-side">
        <Brand />
        <div>
          <motion.h1 initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease: EASE_OUT }}>See your resume the way the job ad reads it</motion.h1>
          <motion.p className="text-2" style={{ maxWidth: 420, margin: 0 }} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2, duration: 0.5 }}>
            Matched skills, missing skills, an explainable ATS estimate, and rewrites that never invent achievements.</motion.p>
          <motion.div className="auth-showcase mt" initial={{ opacity: 0, y: 20, rotate: 0 }} animate={{ opacity: 1, y: 0, rotate: -1.5 }} transition={{ delay: 0.3, duration: 0.7, ease: EASE_OUT }}>
            <div className="sheet" style={{ transform: "none" }}>
              <div className="role">Backend Intern, Fieldline Logistics <span>2025</span></div>
              <ul>
                <li><span className="strike">Worked on</span> <span className="ins">Built</span> <mark className="hl">REST APIs</mark> in <mark className="hl">Python</mark> and <mark className="hl">FastAPI</mark></li>
                <li>Moved order history to <mark className="hl">PostgreSQL</mark>, cutting report time from 40s to 6s</li>
              </ul>
              <h5>Missing for this job</h5>
              <div className="chips"><span className="chip miss">Kubernetes</span><span className="chip miss">Redis</span></div>
            </div>
          </motion.div>
        </div>
        <p className="small muted" style={{ margin: 0 }}>Illustrative example. Your resume data stays in your account and you can delete it at any time.</p>
      </aside>

      <main className="auth-form">
        <div className="auth-card">
          <AnimatePresence mode="wait">
            {view === "main" && (
              <motion.section key="main" {...panel}>
                <h2>{up ? "Create your account" : "Sign in to ResumeIQ"}</h2>
                <p className="text-2" style={{ margin: 0 }}>{up ? "Free to start. Upgrade to Pro when you need it" : "Your resumes, analyses and applications"}</p>
                <Segmented id="auth" className="seg" value={mode} onChange={m => { setMode(m); setError(""); }}
                  options={[{ value: "signin", label: "Sign in" }, { value: "signup", label: "Create account" }]} />
                {notice && <div className="alert danger"><Icon name="alert" /><div>{notice}</div></div>}
                {cfgError && <div className="alert warning"><Icon name="alert" /><div>{cfgError}
                  <div className="mt-s"><button type="button" className="btn sm secondary" onClick={() => location.reload()}>Try again</button></div></div></div>}
                {(sb || (!cfg && !cfgError)) && <>
                  <motion.button type="button" className="btn oauth-btn block lg" onClick={google} disabled={gBusy || !sb}
                    whileHover={gBusy || !sb ? undefined : { y: -1 }} whileTap={gBusy || !sb ? undefined : { scale: 0.985 }}>
                    <GoogleMark /><span>{!sb ? "Connecting to the server…" : gBusy ? "Opening Google…" : up ? "Sign up with Google" : "Continue with Google"}</span>
                  </motion.button>
                  <div className="divider">or with e-mail</div>
                </>}
                <form onSubmit={submit} noValidate>
                  <AnimatePresence initial={false}>
                    {up && (
                      <motion.div className="field" key="name" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.25, ease: EASE_OUT }} style={{ overflow: "hidden" }}>
                        <label htmlFor="full_name">Full name</label>
                        <div className="input-icon"><Icon name="user" /><input id="full_name" type="text" autoComplete="name" maxLength={120} placeholder="Your name" value={form.full_name} onChange={set("full_name")} /></div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                  <div className="field"><label htmlFor="email">E-mail</label>
                    <div className="input-icon"><Icon name="mail" /><input id="email" type="email" autoComplete="email" required placeholder="you@example.com" value={form.email} onChange={set("email")} /></div></div>
                  <div className="field">
                    <div className="row between"><label htmlFor="password" style={{ margin: 0 }}>Password</label>
                      {!up && <a href="#" className="small" onClick={e => { e.preventDefault(); setFEmail(form.email); setError(""); setView("forgot"); }}>Forgot password?</a>}</div>
                    <div className="input-icon" style={{ marginTop: 6 }}><Icon name="lock" />
                      <input id="password" type={showPw ? "text" : "password"} autoComplete={up ? "new-password" : "current-password"} required minLength={8} maxLength={72}
                        placeholder="••••••••" value={form.password} onChange={set("password")} />
                      <button type="button" className="toggle-pw" onClick={() => setShowPw(s => !s)} aria-label="Show password"><Icon name="eye" /></button></div>
                    {up && <div><div className="pw-meter">{[0, 1, 2, 3].map(i => <i key={i} style={{ background: i < score ? PW_COLORS[score - 1] : undefined }} />)}</div>
                      <div className="hint">{form.password ? PW_HINT[score] : "At least 8 characters with letters and numbers."}</div></div>}
                  </div>
                  {err}
                  <Button className="block lg mt-s" type="submit" busy={busy} busyText={up ? "Creating account…" : "Signing in…"}>{up ? "Create free account" : "Sign in"}</Button>
                </form>
                <div className="divider">secured by</div>
                <p className="small muted" style={{ textAlign: "center", margin: 0 }}>
                  <span className="provider-pill"><i />{cfg ? (cfg.provider === "supabase" ? "Supabase Auth with e-mail verification" : "Built-in authentication") : "…"}</span></p>
              </motion.section>
            )}

            {view === "forgot" && (
              <motion.section key="forgot" {...panel}>
                <h2>Reset your password</h2>
                <p className="text-2">Enter your account e-mail and we'll send you a secure reset link.</p>
                <form className="mt" onSubmit={forgot} noValidate>
                  <div className="field"><label htmlFor="fEmail">E-mail</label><input id="fEmail" type="email" autoComplete="email" placeholder="you@example.com" value={fEmail} onChange={e => setFEmail(e.target.value)} /></div>
                  {err}
                  <Button className="block lg" type="submit" busy={busy} busyText="Sending…">Send reset link</Button>
                </form>
                <p className="small mt" style={{ textAlign: "center" }}><a href="#" onClick={back}>Back to sign in</a></p>
              </motion.section>
            )}

            {view === "reset" && (
              <motion.section key="reset" {...panel}>
                <h2>Choose a new password</h2>
                <p className="text-2">You're signed in through the secure link from your e-mail. Set a new password to finish.</p>
                <form className="mt" onSubmit={reset} noValidate>
                  <div className="field"><label htmlFor="newPw">New password</label><input id="newPw" type="password" autoComplete="new-password" minLength={8} maxLength={72} value={newPw} onChange={e => setNewPw(e.target.value)} /></div>
                  {err}
                  <Button className="block lg" type="submit" busy={busy} busyText="Updating…">Update password</Button>
                </form>
              </motion.section>
            )}

            {view === "sent" && (
              <motion.section key="sent" {...panel} style={{ textAlign: "center" }}>
                <motion.div className="mail-hero" initial={{ scale: 0.6, rotate: -8 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: "spring", bounce: 0.45 }}><Icon name="mail" /></motion.div>
                <h2>{sent.title}</h2>
                {sent.reset
                  ? <p className="text-2">If an account exists for <b>{sent.email}</b>, you'll get an e-mail with a secure link to choose a new password.</p>
                  : <p className="text-2">We sent a confirmation link to <b>{sent.email}</b>. Click it to activate your account.</p>}
                <div className="disclaimer" style={{ textAlign: "left" }}>Didn't get it? Check spam or promotions, wait a minute, then resend. The link opens this site and signs you in.</div>
                <div className="row mt" style={{ justifyContent: "center" }}>
                  {!sent.reset && <Button className="secondary" busy={busy} busyText="Sending…" onClick={resend}>Resend e-mail</Button>}
                  <button className="btn ghost" onClick={back}>Back to sign in</button>
                </div>
              </motion.section>
            )}
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}
