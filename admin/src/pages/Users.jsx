import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { ago, api, date } from "../lib/api.js";
import { Empty, ErrorBox, Loading, Pager, Plan, useLoad } from "../lib/ui.jsx";

const FILTERS = [["all", "All"], ["pro", "Pro"], ["free", "Free"], ["banned", "Banned"], ["admin", "Admins"]];

export default function Users() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const filter = params.get("filter") || "all";
  const sort = params.get("sort") || "newest";
  const page = +(params.get("page") || 1);
  const q = params.get("q") || "";
  const [text, setText] = useState(q);
  const set = (k, v) => setParams(p => { const n = new URLSearchParams(p); v && v !== "all" && !(k === "page" && v === 1) ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); return n; });

  useEffect(() => { const t = setTimeout(() => { if (text !== q) set("q", text.trim()); }, 300); return () => clearTimeout(t); }, [text]); // eslint-disable-line react-hooks/exhaustive-deps

  const { data, error, loading } = useLoad(() => api.get("/api/admin/users", { q, filter, sort, page, page_size: 25 }), [q, filter, sort, page]);

  return (
    <>
      <header className="head"><h1>Users</h1>{data && <span className="muted">{data.total} {filter === "all" ? "accounts" : FILTERS.find(f => f[0] === filter)[1].toLowerCase()}</span>}</header>
      <div className="toolbar">
        <input className="search" type="search" placeholder="Search e-mail or name" value={text} onChange={e => setText(e.target.value)} />
        <div className="seg">{FILTERS.map(([v, l]) => <button key={v} className={filter === v ? "on" : ""} onClick={() => set("filter", v)}>{l}</button>)}</div>
        <select value={sort} onChange={e => set("sort", e.target.value)} aria-label="Sort">
          <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
          <option value="last_seen">Recently active</option><option value="email">E-mail A–Z</option>
        </select>
      </div>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && (data.items.length ? (
        <section className="card flush">
          <table className="rows">
            <thead><tr><th>Account</th><th>Plan</th><th className="num">Resumes</th><th className="num">Analyses</th><th>Joined</th><th>Last seen</th><th /></tr></thead>
            <tbody>{data.items.map(u => (
              <tr key={u.id} onClick={() => navigate(`/users/${u.id}`)}>
                <td><Link to={`/users/${u.id}`} onClick={e => e.stopPropagation()}><b>{u.email}</b></Link><div className="muted small">{u.full_name || "—"} · {u.auth}</div></td>
                <td><Plan tier={u.tier} until={u.pro_until} /></td>
                <td className="num">{u.resumes}</td><td className="num">{u.analyses}</td>
                <td className="muted">{date(u.created_at)}</td><td className="muted">{ago(u.last_seen_at)}</td>
                <td><div className="tags">{u.banned && <span className="badge failed">banned</span>}{u.is_admin && <span className="badge ink">admin</span>}</div></td>
              </tr>))}</tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={p => set("page", p)} />
        </section>
      ) : <Empty>No users match.</Empty>)}
    </>
  );
}
