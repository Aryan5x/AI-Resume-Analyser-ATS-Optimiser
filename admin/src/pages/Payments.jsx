import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, dateTime, money } from "../lib/api.js";
import { Dialog, Empty, ErrorBox, Loading, Pager, useLoad, useToast } from "../lib/ui.jsx";

const STATUSES = [["all", "All"], ["paid", "Paid"], ["created", "Started"], ["failed", "Failed"], ["refunded", "Refunded"]];

export default function Payments() {
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "all";
  const page = +(params.get("page") || 1);
  const [q, setQ] = useState("");
  const [refunding, setRefunding] = useState(null);
  const toast = useToast();
  const set = (k, v) => setParams(p => { const n = new URLSearchParams(p); v && v !== "all" && v !== 1 ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); return n; });
  const { data, error, loading, reload } = useLoad(() => api.get("/api/admin/payments", { status, q, page, page_size: 25 }), [status, q, page]);

  return (
    <>
      <header className="head"><h1>Payments</h1></header>
      <div className="toolbar">
        <input className="search" type="search" placeholder="Search e-mail or receipt" defaultValue={q}
          onKeyDown={e => { if (e.key === "Enter") { setQ(e.currentTarget.value.trim()); set("page", 1); } }} />
        <div className="seg">{STATUSES.map(([v, l]) => <button key={v} className={status === v ? "on" : ""} onClick={() => set("status", v)}>{l}</button>)}</div>
      </div>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && (data.items.length ? (
        <section className="card flush">
          <table>
            <thead><tr><th>Receipt</th><th>User</th><th>Plan</th><th className="num">Amount</th><th>Status</th><th>Created</th><th /></tr></thead>
            <tbody>{data.items.map(p => (
              <tr key={p.id}>
                <td className="mono">{p.receipt_number}<div className="muted small">{p.provider}{p.provider_payment_id ? ` · ${p.provider_payment_id}` : ""}</div></td>
                <td><Link to={`/users/${p.user_id}`}>{p.email}</Link></td><td>{p.plan}</td>
                <td className="num">{money(p.amount, p.currency)}</td>
                <td><span className={`badge ${p.status}`}>{p.status}</span>{p.failure_reason && <div className="muted small">{p.failure_reason}</div>}</td>
                <td className="muted">{dateTime(p.created_at)}</td>
                <td>{p.status === "paid" && <button className="btn ghost sm" onClick={() => setRefunding(p)}>Refund</button>}</td>
              </tr>))}</tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={p => set("page", p)} />
        </section>
      ) : <Empty>No payments.</Empty>)}
      {refunding && (
        <Dialog title={`Refund ${money(refunding.amount, refunding.currency)}?`} confirm="Refund in full" danger onClose={() => setRefunding(null)}
          onConfirm={async () => {
            try { await api.post(`/api/admin/payments/${refunding.id}/refund`); toast("Refunded. Their Pro access has ended."); await reload(); }
            catch (e) { toast(e.message, "err"); throw e; }
          }}>
          <p>Refunds receipt <b>{refunding.receipt_number}</b> to {refunding.email} through {refunding.provider === "razorpay" ? "Razorpay" : "the test gateway"} and ends their Pro access now. This can't be undone.</p>
        </Dialog>
      )}
    </>
  );
}
