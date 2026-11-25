import { Link, useSearchParams } from "react-router";
import { api, dateTime } from "../lib/api.js";
import { Empty, ErrorBox, Loading, Pager, useLoad } from "../lib/ui.jsx";
import { actionLabel } from "./UserDetail.jsx";

const KINDS = [["", "All"], ["user.ban", "Bans"], ["user.unban", "Unbans"], ["subscription", "Pro changes"], ["payment", "Refunds"], ["user.admin", "Admin role"], ["user.delete", "Deletions"]];

export default function Audit() {
  const [params, setParams] = useSearchParams();
  const action = params.get("action") || "";
  const page = +(params.get("page") || 1);
  const set = (k, v) => setParams(p => { const n = new URLSearchParams(p); v && v !== 1 ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); return n; });
  const { data, error, loading } = useLoad(() => api.get("/api/admin/audit", { action, page, page_size: 50 }), [action, page]);

  return (
    <>
      <header className="head"><h1>Audit log</h1><span className="muted">Every change made from this console</span></header>
      <div className="toolbar"><div className="seg">{KINDS.map(([v, l]) => <button key={l} className={action === v ? "on" : ""} onClick={() => set("action", v)}>{l}</button>)}</div></div>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && (data.items.length ? (
        <section className="card flush">
          <table>
            <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Account</th><th>Details</th></tr></thead>
            <tbody>{data.items.map(a => (
              <tr key={a.id}>
                <td className="muted">{dateTime(a.created_at)}</td><td>{a.admin_email}</td><td><b>{actionLabel(a.action)}</b></td>
                <td>{a.target_user_id ? <Link to={`/users/${a.target_user_id}`}>{a.target_email}</Link> : <span className="muted">{a.target_email || "—"}</span>}</td>
                <td className="muted small">{Object.entries(a.details || {}).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => `${k}: ${v}`).join(" · ")}</td>
              </tr>))}</tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={p => set("page", p)} />
        </section>
      ) : <Empty>Nothing logged yet.</Empty>)}
    </>
  );
}
