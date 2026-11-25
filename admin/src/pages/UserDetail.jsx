import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ago, api, date, dateTime, money } from "../lib/api.js";
import { Dialog, ErrorBox, Loading, Plan, useLoad, useToast } from "../lib/ui.jsx";

const ACTION_LABEL = {
  "user.ban": "Banned", "user.unban": "Unbanned", "subscription.grant": "Granted Pro", "subscription.revoke": "Revoked Pro",
  "usage.reset": "Reset usage", "user.admin_grant": "Made admin", "user.admin_revoke": "Removed admin", "payment.refund": "Refunded payment",
  "user.delete": "Deleted account",
};
export const actionLabel = a => ACTION_LABEL[a] || a;

function KV({ rows }) {
  return <dl className="kv">{rows.filter(Boolean).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v ?? "—"}</dd></div>)}</dl>;
}

export default function UserDetail({ me }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { data, error, loading, reload } = useLoad(() => api.get(`/api/admin/users/${id}`), [id]);
  const [dlg, setDlg] = useState(null);
  const [reason, setReason] = useState("");
  const [days, setDays] = useState("30");
  const [custom, setCustom] = useState("");
  const [confirmText, setConfirmText] = useState("");

  if (loading && !data) return <Loading />;
  if (error) return <><Link to="/users" className="back">← Users</Link><ErrorBox error={error} /></>;
  const u = data.user, s = data.subscription, self = me.id === u.id;

  const open = kind => { setReason(""); setDays("30"); setCustom(""); setConfirmText(""); setDlg(kind); };
  const run = async (fn, done) => {
    try { const r = await fn(); toast(done(r)); await reload(); } catch (e) { toast(e.message, "err"); throw e; }
  };
  const grantDays = days === "custom" ? parseInt(custom, 10) : parseInt(days, 10);

  const dialogs = {
    ban: <Dialog title={`Ban ${u.email}?`} confirm="Ban account" danger onClose={() => setDlg(null)}
      onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/ban`, { reason }),
        r => `Banned.${r.supabase_synced ? " Also blocked in Supabase Auth." : ""}`)}>
      <p>They're signed out on their next request and can't use the app until you unban them. Their data is kept.</p>
      <label>Reason, shown to them<input value={reason} maxLength={300} onChange={e => setReason(e.target.value)} placeholder="e.g. Abuse of AI features" /></label>
    </Dialog>,
    unban: <Dialog title={`Unban ${u.email}?`} confirm="Unban" onClose={() => setDlg(null)}
      onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/unban`), () => "Unbanned.")}><p>They can sign in and use the app again.</p></Dialog>,
    grant: <Dialog title="Give free Pro" confirm={`Give ${grantDays || 0} days`} disabled={!(grantDays >= 1 && grantDays <= 3650)} onClose={() => setDlg(null)}
      onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/grant-pro`, { days: grantDays, note: reason }),
        r => `Pro until ${date(r.current_period_end)}.`)}>
      <p>{s.tier === "pro" ? "Adds the days on top of their current Pro period." : "Starts Pro now."} No payment is taken.</p>
      <div className="seg wide">{[["7", "7 days"], ["30", "30 days"], ["90", "90 days"], ["365", "1 year"], ["custom", "Custom"]].map(([v, l]) =>
        <button type="button" key={v} className={days === v ? "on" : ""} onClick={() => setDays(v)}>{l}</button>)}</div>
      {days === "custom" && <label>Days<input type="number" min={1} max={3650} value={custom} onChange={e => setCustom(e.target.value)} /></label>}
      <label>Note, for the audit log<input value={reason} maxLength={300} onChange={e => setReason(e.target.value)} placeholder="e.g. Beta tester" /></label>
    </Dialog>,
    revoke: <Dialog title="Revoke Pro now?" confirm="Revoke Pro" danger onClose={() => setDlg(null)}
      onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/revoke-pro`, { reason }), () => "Pro revoked.")}>
      <p>Pro ends immediately. This doesn't refund any payment; use Refund on the payment for that.</p>
      <label>Reason<input value={reason} maxLength={300} onChange={e => setReason(e.target.value)} /></label>
    </Dialog>,
    reset: <Dialog title="Reset this month's usage?" confirm="Reset usage" onClose={() => setDlg(null)}
      onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/reset-usage`), r => `Reset ${r.reset} counter${r.reset === 1 ? "" : "s"}.`)}>
      <p>Clears their monthly counters (analyses, rewrites and so on), so free limits start again.</p>
    </Dialog>,
    admin: <Dialog title={u.is_admin ? "Remove admin access?" : "Make this account an admin?"} confirm={u.is_admin ? "Remove admin" : "Make admin"} danger={!u.is_admin}
      onClose={() => setDlg(null)} onConfirm={() => run(() => api.post(`/api/admin/users/${u.id}/admin`, { is_admin: !u.is_admin }), r => (r.is_admin ? "Now an admin." : "Admin access removed."))}>
      <p>{u.is_admin ? "They lose access to this console." : "They get full access to this console: banning, free Pro, refunds and deleting accounts."}</p>
    </Dialog>,
    del: <Dialog title="Delete this account permanently?" confirm="Delete forever" danger disabled={confirmText.trim().toLowerCase() !== u.email.toLowerCase()}
      onClose={() => setDlg(null)} onConfirm={async () => {
        const r = await api.del(`/api/admin/users/${u.id}`).catch(e => { toast(e.message, "err"); throw e; });
        toast(r.supabase_auth_removed ? "Account deleted, including the sign-in." : "Account deleted. Their Supabase sign-in still exists (no service key).");
        navigate("/users");
      }}>
      <p>Deletes their resumes, files, analyses, versions, applications and payments history. This can't be undone.</p>
      <label>Type <b>{u.email}</b> to confirm<input value={confirmText} onChange={e => setConfirmText(e.target.value)} autoComplete="off" /></label>
    </Dialog>,
  };

  const limits = data.limits || {};
  const usageRows = Object.entries(data.usage_this_month);

  return (
    <>
      <Link to="/users" className="back">← Users</Link>
      <header className="head user-head">
        <div>
          <h1>{u.full_name || u.email}</h1>
          <div className="muted">{u.email} · {u.auth} sign-in · joined {date(u.created_at)} · seen {ago(u.last_seen_at)}</div>
        </div>
        <div className="tags"><Plan tier={s.tier} until={s.current_period_end} />{u.banned && <span className="badge failed">banned</span>}{u.is_admin && <span className="badge ink">admin</span>}{self && <span className="badge">you</span>}</div>
      </header>
      {u.banned && <div className="alert">Banned {dateTime(u.banned_at)}{u.ban_reason ? `: ${u.ban_reason}` : ""}</div>}

      <section className="actions card">
        <button className="btn" onClick={() => open("grant")}>Give free Pro</button>
        {s.tier === "pro" && <button className="btn ghost" onClick={() => open("revoke")}>Revoke Pro</button>}
        <button className="btn ghost" onClick={() => open("reset")}>Reset usage</button>
        {!self && (u.banned ? <button className="btn ghost" onClick={() => open("unban")}>Unban</button>
          : !u.is_admin && <button className="btn ghost danger-text" onClick={() => open("ban")}>Ban</button>)}
        {!self && !u.banned && <button className="btn ghost" onClick={() => open("admin")}>{u.is_admin ? "Remove admin" : "Make admin"}</button>}
        {!self && <button className="btn ghost danger-text push" onClick={() => open("del")}>Delete account</button>}
      </section>

      <div className="grid2">
        <section className="card"><h2>Account</h2>
          <KV rows={[["User ID", u.id], ["E-mail verified", u.email_verified ? "Yes" : "No"], ["Target role", u.target_role],
            ["Target company", u.target_company], ["Experience", u.experience_level],
            ["Content", `${data.counts.resumes} resumes · ${data.counts.versions} versions · ${data.counts.analyses} analyses · ${data.counts.applications} applications`]]} />
        </section>
        <section className="card"><h2>Subscription</h2>
          <KV rows={[["Plan", s.plan_name], ["Status", s.status], s.tier === "pro" && ["Pro until", date(s.current_period_end)],
            s.cancel_at_period_end && ["Renewal", "Cancelled, ends at period end"]]} />
          <h3>Usage this month</h3>
          {usageRows.length ? <KV rows={usageRows.map(([f, n]) => [limits[f]?.label || f.replaceAll("_", " "),
            `${n}${typeof limits[f]?.value === "number" ? ` of ${limits[f].value}` : limits[f] ? " (unlimited)" : ""}`])} /> : <p className="muted">Nothing used yet this month.</p>}
        </section>
      </div>

      <section className="card"><h2>Payments</h2>
        {data.payments.length ? <table><thead><tr><th>Receipt</th><th>Plan</th><th>Amount</th><th>Status</th><th>When</th></tr></thead>
          <tbody>{data.payments.map(p => <tr key={p.id}><td className="mono">{p.receipt_number}</td><td>{p.plan}</td><td className="num">{money(p.amount, p.currency)}</td>
            <td><span className={`badge ${p.status}`}>{p.status}</span></td><td className="muted">{dateTime(p.created_at)}</td></tr>)}</tbody></table>
          : <p className="muted">No payments.</p>}
      </section>

      <div className="grid2">
        <section className="card"><h2>Recent analyses</h2>
          {data.recent_analyses.length ? <table><tbody>{data.recent_analyses.map(a => <tr key={a.id}><td>{a.job_title || "Untitled job"}{a.company ? <span className="muted">, {a.company}</span> : ""}</td>
            <td className="num"><b>{Math.round(a.ats_score)}</b></td><td className="muted">{date(a.created_at)}</td></tr>)}</tbody></table> : <p className="muted">No analyses yet.</p>}
        </section>
        <section className="card"><h2>Subscription history</h2>
          {data.subscriptions.length ? <table><tbody>{data.subscriptions.map(x => <tr key={x.id}><td>{x.plan}</td><td><span className="badge">{x.status}</span></td>
            <td className="muted">{date(x.start)} → {date(x.end)}</td></tr>)}</tbody></table> : <p className="muted">Never had Pro.</p>}
        </section>
      </div>

      <section className="card"><h2>Admin actions on this account</h2>
        {data.admin_history.length ? <table><tbody>{data.admin_history.map(a => <tr key={a.id}><td>{actionLabel(a.action)}</td>
          <td className="muted small">{Object.entries(a.details || {}).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => `${k}: ${v}`).join(" · ")}</td>
          <td className="muted">{a.admin_email}</td><td className="muted">{dateTime(a.created_at)}</td></tr>)}</tbody></table> : <p className="muted">None yet.</p>}
      </section>

      {dlg && dialogs[dlg]}
    </>
  );
}
