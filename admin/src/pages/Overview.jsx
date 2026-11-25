import { Link } from "react-router";
import { api, dateTime, money } from "../lib/api.js";
import { ErrorBox, Loading, useLoad } from "../lib/ui.jsx";

const sumMoney = obj => Object.entries(obj || {}).map(([cur, amt]) => money(amt, cur)).join(" + ") || money(0);

function Signups({ days }) {
  const max = Math.max(1, ...days.map(d => d.count));
  return (
    <div className="bars" role="img" aria-label="Sign-ups per day for the last 30 days">
      {days.map(d => <span key={d.date} style={{ height: `${Math.max(3, (d.count / max) * 100)}%` }} title={`${d.date}: ${d.count}`} className={d.count ? "" : "zero"} />)}
    </div>
  );
}

export default function Overview() {
  const { data, error, loading } = useLoad(() => api.get("/api/admin/overview"), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const { users, content, payments } = data;
  const tiles = [
    ["Users", users.total, `${users.new_7d} new this week`],
    ["Active, 7 days", users.active_7d, `of ${users.total} accounts`],
    ["Pro right now", users.pro, `${users.total ? Math.round((100 * users.pro) / users.total) : 0}% of users`],
    ["Revenue, 30 days", sumMoney(payments.revenue_30d), `all time ${sumMoney(payments.revenue)}`],
    ["Analyses", content.analyses, `${content.analyses_7d} this week`],
    ["Resumes", content.resumes, `${content.applications} applications tracked`],
    ["Banned", users.banned, `${users.admins} admin${users.admins === 1 ? "" : "s"}`],
    ["Payments", payments.paid, `${payments.failed_30d} failed in 30 days · ${payments.refunded} refunded`],
  ];
  return (
    <>
      <header className="head"><h1>Overview</h1><span className="muted">Payments: {payments.provider}</span></header>
      <div className="tiles">{tiles.map(([k, v, sub]) => <div className="tile" key={k}><span>{k}</span><b>{v}</b><small>{sub}</small></div>)}</div>
      <section className="card">
        <div className="card-head"><h2>Sign-ups, last 30 days</h2><span className="muted">{users.new_30d} total</span></div>
        <Signups days={data.signups_30d} />
      </section>
      <section className="card">
        <div className="card-head"><h2>Recent payments</h2><Link to="/payments">All payments</Link></div>
        {data.recent_payments.length ? (
          <table><thead><tr><th>User</th><th>Plan</th><th>Amount</th><th>Status</th><th>When</th></tr></thead>
            <tbody>{data.recent_payments.map(p => (
              <tr key={p.id}><td><Link to={`/users/${p.user_id}`}>{p.email}</Link></td><td>{p.plan}</td><td className="num">{money(p.amount, p.currency)}</td>
                <td><span className={`badge ${p.status}`}>{p.status}</span></td><td className="muted">{dateTime(p.created_at)}</td></tr>))}</tbody></table>
        ) : <p className="muted">No payments yet.</p>}
      </section>
    </>
  );
}
