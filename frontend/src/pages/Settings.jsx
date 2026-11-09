import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { useCurtain } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Bar, Button, Loading, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { redirectUrl, signOut, supabase } from "../lib/auth.js";
import { fmtDate, money } from "../lib/format.js";
import { useSession } from "../lib/session.jsx";
import { confirmDialog, handleError, toast } from "../lib/ui-store.jsx";
import { TLink } from "../components/Curtains.jsx";

const STATUS = { free: "Free plan", pro_active: "Pro · active", cancelled: "Pro · cancelled (access until period end)", pro_expired: "Pro expired", payment_pending: "Payment pending" };

export default function Settings() {
  const { user, refresh } = useSession();
  const run = useCurtain();
  const navigate = useNavigate();
  const [p, setP] = useState({ full_name: user.full_name || "", target_role: user.target_role || "", target_company: user.target_company || "", experience_level: user.experience_level || "" });
  const [pw, setPw] = useState({ current: "", next: "" });
  const [billing, setBilling] = useState(null);
  const [busy, setBusy] = useState("");

  const loadBilling = () => Promise.all([api.get("/api/subscriptions/current"), api.get("/api/payments/history")])
    .then(([sub, pays]) => setBilling({ sub, pays })).catch(handleError);
  useEffect(() => { loadBilling(); }, []);

  const set = k => e => setP(x => ({ ...x, [k]: e.target.value }));

  async function saveProfile() {
    setBusy("profile");
    try {
      await api.put("/api/auth/me", { full_name: p.full_name.trim(), target_role: p.target_role.trim() || null, target_company: p.target_company.trim() || null, experience_level: p.experience_level || null });
      await refresh(); toast("Profile saved", "success");
    } catch (e) { handleError(e); }
    setBusy("");
  }

  async function changePw() {
    setBusy("pw");
    try { await api.post("/api/auth/change-password", { current_password: pw.current, new_password: pw.next }); setPw({ current: "", next: "" }); toast("Password updated", "success"); }
    catch (e) { handleError(e); }
    setBusy("");
  }

  async function sendReset() {
    const sb = await supabase();
    const { error } = await sb.auth.resetPasswordForEmail(user.email, { redirectTo: redirectUrl("?mode=reset") });
    error ? toast(error.message, "error") : toast(`Reset link sent to ${user.email}`, "success");
  }

  async function deleteAccount() {
    if (!await confirmDialog("Delete account permanently?", "All your resumes, files, analyses, versions and applications will be deleted. This cannot be undone.", "Delete everything", true)) return;
    run({ effect: "stagger", area: "full", label: "ResumeIQ" }, async () => {
      try { await api.del("/api/auth/me"); navigate("/", { replace: true }); await signOut(); await refresh(); } catch (e) { handleError(e); }
    });
  }

  async function cancelSub() {
    const sub = billing.sub;
    if (!await confirmDialog("Cancel Pro?", `You'll keep Pro until ${fmtDate(sub.current_period_end)}. No further charges will be made.`, "Cancel subscription", true)) return;
    try { await api.post("/api/subscriptions/cancel"); toast("Subscription cancelled", "success"); await refresh(); loadBilling(); } catch (e) { handleError(e); }
  }

  const sub = billing?.sub;
  return (
    <>
      <PageHead title="Profile and billing" sub="Your account, subscription, payments and privacy controls." />
      <div className="grid g2">
        <div className="stack">
          <Rise className="card" i={1}><h3>Profile</h3>
            <div className="field"><label>Full name</label><input type="text" maxLength={120} value={p.full_name} onChange={set("full_name")} /></div>
            <div className="field"><label>E-mail</label><input type="email" disabled value={user.email} /></div>
            <div className="grid g2"><div className="field"><label>Target role</label><input type="text" maxLength={120} value={p.target_role} onChange={set("target_role")} /></div>
              <div className="field"><label>Target company</label><input type="text" maxLength={120} value={p.target_company} onChange={set("target_company")} /></div></div>
            <div className="field"><label>Experience level</label><select value={p.experience_level} onChange={set("experience_level")}><option value="">Not set</option><option value="student">Student</option>
              <option value="entry">Entry level (0-2 yrs)</option><option value="mid">Mid level (3-5 yrs)</option><option value="senior">Senior (6+ yrs)</option></select></div>
            <Button busy={busy === "profile"} busyText="Saving…" onClick={saveProfile}>Save profile</Button></Rise>
          <Rise className="card" i={2}>
            {user.auth === "supabase" ? <><h3>Password</h3>
              <p className="small text-2">Your sign-in is managed by Supabase Auth (e-mail verified: <b style={{ fontWeight: 500 }}>{user.email}</b>). We'll e-mail you a secure link to choose a new password.</p>
              <button className="btn secondary" onClick={sendReset}>Send password reset e-mail</button></>
              : <><h3>Change password</h3>
                <div className="field"><label>Current password</label><input type="password" autoComplete="current-password" value={pw.current} onChange={e => setPw(x => ({ ...x, current: e.target.value }))} /></div>
                <div className="field"><label>New password</label><input type="password" autoComplete="new-password" value={pw.next} onChange={e => setPw(x => ({ ...x, next: e.target.value }))} /><div className="hint">At least 8 characters.</div></div>
                <Button className="secondary" busy={busy === "pw"} busyText="Updating…" onClick={changePw}>Update password</Button></>}
          </Rise>
          <Rise className="card danger-zone" i={3}><h3>Delete account</h3><p className="small text-2">Permanently deletes your account, uploaded resume files, versions, analyses and applications. This cannot be undone.</p>
            <button className="btn danger" onClick={deleteAccount}>Delete my account</button></Rise>
        </div>
        <div className="stack">
          {!billing ? <div className="card"><Loading /></div> : <>
            <Rise className="card" i={1}><div className="card-head"><h3>Subscription</h3><span className={`badge ${sub.tier === "pro" ? "pro" : ""}`}>{STATUS[sub.status]}</span></div>
              {sub.tier === "pro" ? <>
                <dl className="kv"><dt>Plan</dt><dd>{sub.plan_name}</dd><dt>Current period</dt><dd>{fmtDate(sub.current_period_start)} → {fmtDate(sub.current_period_end)}</dd>
                  <dt>Renewal</dt><dd>{sub.cancel_at_period_end ? `Cancelled: Pro ends on ${fmtDate(sub.current_period_end)}` : "No automatic renewal. Buy another period any time; it stacks."}</dd></dl>
                <div className="row mt"><TLink className="btn pro" to="/pricing">Extend Pro</TLink>{!sub.cancel_at_period_end && <button className="btn secondary" onClick={cancelSub}>Cancel subscription</button>}</div>
              </> : <><p className="text-2">{sub.status === "pro_expired" ? "Your Pro period has ended." : "You're on the Free plan."} Unlock the AI career assistant with Pro.</p><TLink className="btn pro" to="/pricing">Upgrade to Pro</TLink></>}
            </Rise>
            <Rise className="card" i={2}><h3>Plan usage</h3>
              {Object.entries(sub.entitlements).filter(([, f]) => f.used_this_month !== undefined || typeof f.value === "number").map(([k, f]) => {
                const lim = f.value, used = f.used_this_month;
                return <div key={k} className="meter-row" style={{ gridTemplateColumns: "1fr 120px 90px" }}><span className="small">{f.label}</span>
                  <Bar value={lim ? Math.min(100, (100 * (used || 0)) / lim) : 8} cls={lim && used >= lim ? "danger" : ""} />
                  <span className="val small">{used !== undefined ? used : ""}{lim == null ? " · ∞" : `${used !== undefined ? " / " : "max "}${lim}`}</span></div>;
              })}</Rise>
            <Rise className="card" i={3}><h3>Payment history</h3>
              {billing.pays.length ? <div className="table-wrap"><table><thead><tr><th>Date</th><th>Plan</th><th>Amount</th><th>Status</th><th /></tr></thead>
                <tbody>{billing.pays.map(x => (
                  <tr key={x.id}><td className="small">{fmtDate(x.paid_at || x.created_at)}</td><td className="small">{x.plan}{x.provider === "dev" && <> <span className="badge">test</span></>}</td>
                    <td>{money(x.amount, x.currency)}</td><td><span className={`badge ${x.status === "paid" ? "success" : x.status === "failed" ? "danger" : x.status === "refunded" ? "warning" : ""}`}>{x.status}</span></td>
                    <td>{["paid", "refunded"].includes(x.status) && <button className="btn sm ghost" onClick={() => api.download(`/api/payments/${x.id}/receipt`, `${x.receipt_number}.pdf`).catch(handleError)}><Icon name="download" /> Receipt</button>}</td></tr>))}</tbody></table></div>
                : <p className="small muted">No payments yet.</p>}</Rise>
          </>}
        </div>
      </div>
    </>
  );
}
