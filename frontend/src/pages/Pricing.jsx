import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { TLink } from "../components/Curtains.jsx";
import { Brand, EASE_OUT, Rise, Segmented, ThemeToggle } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { startCheckout } from "../lib/checkout.jsx";
import { money } from "../lib/format.js";
import { usePaper, useTitle } from "../lib/hooks.js";
import { useSession } from "../lib/session.jsx";
import { handleError, navigate as curtainNavigate } from "../lib/ui-store.jsx";

const FAQ = [
  ["Is the ATS score what employers see?", "No. It's an estimate from this application's own models (skill coverage, semantic similarity, keywords, experience, education and structure). Employers use proprietary ATS software whose scoring is not public."],
  ["Will the AI make up achievements?", "No. Every suggestion passes a fabrication guard that blocks new numbers, metrics or technologies not already in your resume. You approve every change."],
  ["Where does company-specific advice come from?", "Actual requirements come only from the job description you paste. Market signals come from 785k real 2023 job postings (data_jobs dataset) and are labelled as inferred. We don't claim to know any company's internal hiring criteria."],
  ["How are payments handled?", "Through Razorpay. Card details go straight to Razorpay and are never stored by us. Pro activates only after our server verifies the payment signature."],
  ["Can I cancel?", "Yes, any time from Profile and billing. You keep Pro until the end of the period you paid for. Subscriptions don't auto-renew; you can buy another period whenever you like."],
];

export default function Pricing({ publicView = false }) {
  usePaper(publicView);
  useTitle("Pricing · ResumeIQ");
  const { user, isPro, refresh } = useSession();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [interval, setBilling] = useState("month");
  useEffect(() => { api.get("/api/subscriptions/plans").then(setData).catch(handleError); }, []);

  const F = data?.features || {};
  const monthly = data?.plans.find(p => p.code === "pro_monthly"), yearly = data?.plans.find(p => p.code === "pro_yearly");
  const plan = interval === "month" ? monthly : yearly;
  const proOnly = Object.values(F).filter(f => f.free === false && f.pro).map(f => f.label);
  const limited = Object.values(F).filter(f => typeof f.free === "number").map(f => `${f.label}: ${f.free} on Free`);
  const cell = v => v === true ? <span style={{ color: "var(--success)" }}>✓</span> : v === false ? <span className="muted">—</span> : v == null ? "Unlimited" : v;

  const buy = () => user
    ? startCheckout(plan.code, async () => { await refresh(); curtainNavigate("/pro?welcome=1"); })
    : navigate("/auth?mode=signup&next=/pricing");

  const body = (
    <>
      <Rise style={{ textAlign: "center", maxWidth: 720, margin: "0 auto 24px" }}>
        <h1 className="serif-title">Simple pricing</h1>
        <p className="text-2">Start free with the full analysis. Upgrade to Pro for project ideas, company-specific edits and a roadmap.</p>
        <Segmented id="interval" className="toggle mt-s" value={interval} onChange={setBilling}
          options={[{ value: "month", label: "Monthly" }, { value: "year", label: <>Yearly {data?.yearly_savings_pct ? <span className="badge success">save {data.yearly_savings_pct}%</span> : null}</> }]} />
      </Rise>
      {data && <>
        <div className="grid g2" style={{ maxWidth: 920, margin: "0 auto" }}>
          <Rise className="card price-card" i={1}><h3>Free</h3><div className="price">₹0</div><p className="text-2">Essential resume analysis</p>
            <ul className="check-list">{Object.values(F).filter(f => f.free === true).map(f => <li key={f.label}>{f.label}</li>)}{limited.map(l => <li key={l}>{l}</li>)}</ul>
            {user ? (isPro ? null : <button className="btn secondary block" disabled>Current plan</button>) : <TLink className="btn secondary block" to="/auth?mode=signup">Start free</TLink>}</Rise>
          <Rise className="card price-card featured" i={2}><h3>Pro</h3>
            <div className="price">
              <AnimatePresence mode="wait" initial={false}>
                <motion.span key={interval} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.2, ease: EASE_OUT }} style={{ display: "inline-block" }}>
                  {money(plan.price_amount, plan.currency)}</motion.span>
              </AnimatePresence>
              <span className="small muted" style={{ fontWeight: 400 }}> / {interval === "month" ? "month" : "year"}</span></div>
            <p className="text-2">AI career assistant</p>
            <ul className="check-list"><li>Everything in Free, unlimited</li>{proOnly.map(l => <li key={l}>{l}</li>)}</ul>
            <button className="btn pro block lg" onClick={buy}>{isPro ? `Add another ${interval === "month" ? "month" : "year"}` : "Upgrade to Pro"}</button>
            <p className="small muted mt-s" style={{ textAlign: "center" }}>{data.payment_provider === "dev" ? "Development mode: test checkout, no real payment" : "Secure payment via Razorpay"}</p></Rise>
        </div>
        <Rise className="card mt" i={3} style={{ maxWidth: 920, marginLeft: "auto", marginRight: "auto" }}><h3>Compare plans</h3>
          <div className="table-wrap"><table><thead><tr><th>Feature</th><th>Free</th><th>Pro</th></tr></thead>
            <tbody>{Object.values(F).map(f => <tr key={f.label}><td>{f.label}</td><td>{cell(f.free)}</td><td>{cell(f.pro)}</td></tr>)}</tbody></table></div></Rise>
      </>}
      <div style={{ maxWidth: 920, margin: "24px auto 0" }}>
        <h3>Frequently asked questions</h3>
        {FAQ.map(([qq, a]) => <details className="faq" key={qq}><summary>{qq}</summary><p className="text-2 mt-s">{a}</p></details>)}
      </div>
    </>
  );

  if (!publicView) return body;
  return (
    <div className="landing">
      <nav className="public-nav"><Brand />
        <div className="links"><span style={{ margin: "0 4px" }}><ThemeToggle /></span><TLink className="navlink" to="/auth">Sign in</TLink><TLink className="btn" to="/auth?mode=signup">Get started</TLink></div></nav>
      <div className="section" style={{ paddingTop: 64 }}>{body}</div>
    </div>
  );
}
