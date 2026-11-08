// Sign in / sign up / password reset. Uses Supabase Auth (real e-mails) when configured, else the built-in login.
import { api } from "../api.js";
import { authConfig, isLoggedIn, localToken, redirectUrl, supabase } from "../auth-client.js";
import { $, $$, esc, qs, setBusy, toast, initTransitions } from "../ui.js";

const next = qs("next") || "/dashboard.html";
const cfg = await authConfig();
const sb = await supabase().catch(err => { showError("formError", err.message); return null; });
let mode = qs("mode") === "register" || qs("mode") === "signup" ? "signup" : "signin";
let lastEmail = "";

$("#providerPill").innerHTML = cfg.provider === "supabase" ? "<i></i> Supabase Auth with e-mail verification" : "<i></i> Built-in authentication";

// ---------- views ----------
function view(name) {
  for (const v of ["main", "forgot", "reset", "sent"]) $(`#v-${v}`).classList.toggle("hide", v !== name);
}
function showError(id, msg) { const el = $(`#${id}`); el.textContent = msg; el.classList.toggle("hide", !msg); }
function setMode(m) {
  mode = m;
  $$(".seg button").forEach(b => b.classList.toggle("active", b.dataset.mode === m));
  const up = m === "signup";
  $("#nameField").classList.toggle("hide", !up);
  $("#pwStrength").classList.toggle("hide", !up);
  $("#forgotLink").classList.toggle("hide", up);
  $("#password").autocomplete = up ? "new-password" : "current-password";
  $("#heading").textContent = up ? "Create your account" : "Sign in to ResumeIQ";
  $("#subheading").textContent = up ? "Free to start. Upgrade to Pro when you need it" : "Your resumes, analyses and applications";
  $("#submitBtn").textContent = up ? "Create free account" : "Sign in";
  document.title = `${up ? "Create account" : "Sign in"} · ResumeIQ`;
  showError("formError", "");
}
$$(".seg button").forEach(b => b.addEventListener("click", () => setMode(b.dataset.mode)));
$$("[data-back]").forEach(a => a.addEventListener("click", e => { e.preventDefault(); view("main"); setMode("signin"); }));
$("#forgotLink").onclick = e => { e.preventDefault(); $("#fEmail").value = $("#email").value; view("forgot"); };
$("#togglePw").onclick = () => { const p = $("#password"); p.type = p.type === "password" ? "text" : "password"; };

// password strength meter
$("#password").addEventListener("input", () => {
  const v = $("#password").value;
  const score = [v.length >= 8, /[a-z]/i.test(v) && /\d/.test(v), /[^a-z0-9]/i.test(v) || v.length >= 12, v.length >= 14].filter(Boolean).length;
  const colors = ["var(--danger)", "var(--warning)", "var(--success)", "var(--success)"];
  $$(".pw-meter i").forEach((el, i) => { el.style.background = i < score ? colors[score - 1] : ""; });
  $("#pwHint").textContent = ["Too short", "Weak: add numbers or symbols", "Good", "Strong", "Very strong"][score];
});

// ---------- arrival states (links from e-mails) ----------
if (sb) {
  sb.auth.onAuthStateChange(event => { if (event === "PASSWORD_RECOVERY") view("reset"); });
  const err = new URLSearchParams(location.hash.slice(1)).get("error_description") || qs("error_description");
  if (err) showError("formError", decodeURIComponent(err.replace(/\+/g, " ")));
}
if (qs("mode") === "reset") view("reset");
else if (await isLoggedIn()) {
  if (qs("confirmed")) toast("E-mail confirmed. You're signed in", "success");
  setTimeout(() => location.href = next === "/dashboard.html" && qs("confirmed") ? "/upload.html?welcome=1" : next, qs("confirmed") ? 900 : 0);
}
setMode(mode);

// ---------- sign in / sign up ----------
$("#authForm").addEventListener("submit", async e => {
  e.preventDefault();
  const email = $("#email").value.trim().toLowerCase(), password = $("#password").value, fullName = $("#full_name").value.trim();
  showError("formError", "");
  if (!/^\S+@\S+\.\S+$/.test(email) || !password) return showError("formError", "Enter a valid e-mail and your password.");
  if (mode === "signup" && (password.length < 8 || !/\d/.test(password) || !/[a-z]/i.test(password)))
    return showError("formError", "Use at least 8 characters with letters and numbers.");
  const btn = $("#submitBtn");
  setBusy(btn, true, mode === "signup" ? "Creating account…" : "Signing in…");
  try {
    if (sb) {
      if (mode === "signup") {
        const { data, error } = await sb.auth.signUp({ email, password,
          options: { data: { full_name: fullName }, emailRedirectTo: redirectUrl("?confirmed=1") } });
        if (error) throw error;
        if (data.session) { location.href = "/upload.html?welcome=1"; return; } // e-mail confirmation disabled in the project
        lastEmail = email;
        $("#sentTo").textContent = email;
        view("sent");
      } else {
        const { error } = await sb.auth.signInWithPassword({ email, password });
        if (error) throw error;
        location.href = next;
      }
    } else {
      const body = mode === "signup" ? { email, password, full_name: fullName } : { email, password };
      const res = mode === "signup"
        ? await api.post("/api/auth/register", body, { allow401: true })
        : await api.post("/api/auth/login", body, { allow401: true });
      localToken.set(res.access_token);
      location.href = mode === "signup" ? "/upload.html?welcome=1" : next;
    }
  } catch (ex) {
    const msg = ex.message || "Something went wrong";
    if (/not confirmed/i.test(msg)) {
      lastEmail = email;
      showError("formError", "Please confirm your e-mail first. We can send the link again.");
      $("#sentTo").textContent = email;
      $("#sentTitle").textContent = "Confirm your e-mail";
      setTimeout(() => view("sent"), 1200);
    } else {
      showError("formError", /invalid login/i.test(msg) ? "Incorrect e-mail or password." : msg);
    }
  }
  setBusy(btn, false);
});

$("#resendBtn").onclick = async () => {
  if (!sb || !lastEmail) return;
  const btn = $("#resendBtn");
  setBusy(btn, true, "Sending…");
  const { error } = await sb.auth.resend({ type: "signup", email: lastEmail, options: { emailRedirectTo: redirectUrl("?confirmed=1") } });
  setBusy(btn, false);
  error ? toast(error.message, "error") : toast(`Confirmation e-mail sent to ${lastEmail}`, "success");
};

// ---------- forgot / reset password ----------
$("#forgotForm").addEventListener("submit", async e => {
  e.preventDefault();
  const email = $("#fEmail").value.trim().toLowerCase();
  showError("forgotError", "");
  if (!/^\S+@\S+\.\S+$/.test(email)) return showError("forgotError", "Enter a valid e-mail.");
  if (!sb) return showError("forgotError", "Password reset by e-mail needs Supabase Auth to be configured on this server.");
  const btn = $("#forgotBtn");
  setBusy(btn, true, "Sending…");
  const { error } = await sb.auth.resetPasswordForEmail(email, { redirectTo: redirectUrl("?mode=reset") });
  setBusy(btn, false);
  if (error) return showError("forgotError", error.message);
  lastEmail = "";
  $("#sentTitle").textContent = "Reset link sent";
  $("#sentText").innerHTML = `If an account exists for <b>${esc(email)}</b>, you'll get an e-mail with a secure link to choose a new password.`;
  $("#resendBtn").classList.add("hide");
  view("sent");
});

$("#resetForm").addEventListener("submit", async e => {
  e.preventDefault();
  const pw = $("#newPw").value;
  showError("resetError", "");
  if (pw.length < 8 || !/\d/.test(pw) || !/[a-z]/i.test(pw)) return showError("resetError", "Use at least 8 characters with letters and numbers.");
  if (!sb) return showError("resetError", "Supabase Auth is not configured.");
  const btn = $("#resetBtn");
  setBusy(btn, true, "Updating…");
  const { error } = await sb.auth.updateUser({ password: pw });
  setBusy(btn, false);
  if (error) return showError("resetError", /session/i.test(error.message) ? "This reset link has expired. Request a new one." : error.message);
  toast("Password updated. You're signed in.", "success");
  setTimeout(() => location.href = "/dashboard.html", 900);
});

initTransitions();
