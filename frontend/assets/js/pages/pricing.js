import { api } from "../api.js";
import { isLoggedIn } from "../auth-client.js";
import { startCheckout } from "../checkout.js";
import { $, $$, esc, handleError, initApp, money } from "../ui.js";

const user = (await isLoggedIn()) ? await initApp("Pricing") : null;
if (!user) {
  // public visitors: lightweight header instead of the app shell
  document.body.classList.add("paper");
  document.body.insertAdjacentHTML("afterbegin", `<nav class="public-nav"><a class="brand" href="/"><span class="brand-mark"></span>ResumeIQ</a>
    <div class="links"><a class="navlink" href="/auth.html">Sign in</a><a class="btn" href="/auth.html?mode=signup">Get started</a></div></nav>`);
  document.body.style.padding = "0 0 64px";
  document.body.children[1].style.marginTop = "64px";
  [...document.body.children].slice(1).forEach(el => { el.style.paddingLeft = "16px"; el.style.paddingRight = "16px"; });
}
const isPro = user?.subscription?.tier === "pro";
let interval = "month";

try {
  const data = await api.get("/api/subscriptions/plans");
  const monthly = data.plans.find(p => p.code === "pro_monthly"), yearly = data.plans.find(p => p.code === "pro_yearly");
  if (data.yearly_savings_pct) $("#save").textContent = `save ${data.yearly_savings_pct}%`;
  const F = data.features;
  const proOnly = Object.entries(F).filter(([, f]) => f.free === false && f.pro).map(([, f]) => f.label);
  const limited = Object.entries(F).filter(([, f]) => typeof f.free === "number").map(([, f]) => `${f.label}: ${f.free} on Free`);

  const draw = () => {
    const plan = interval === "month" ? monthly : yearly;
    $("#cards").innerHTML = `
      <div class="card price-card"><h3>Free</h3><div class="price">₹0</div><p class="text-2">Essential resume analysis</p>
        <ul class="check-list">${Object.values(F).filter(f => f.free === true).map(f => `<li>${esc(f.label)}</li>`).join("")}${limited.map(l => `<li>${esc(l)}</li>`).join("")}</ul>
        ${user ? (isPro ? "" : '<button class="btn secondary block" disabled>Current plan</button>') : '<a class="btn secondary block" href="/auth.html?mode=register">Start free</a>'}</div>
      <div class="card price-card featured">
        <h3>Pro</h3><div class="price">${money(plan.price_amount, plan.currency)}<span class="small muted" style="font-weight:500"> / ${interval === "month" ? "month" : "year"}</span></div>
        <p class="text-2">AI career assistant</p>
        <ul class="check-list"><li>Everything in Free, unlimited</li>${proOnly.map(l => `<li>${esc(l)}</li>`).join("")}</ul>
        <button class="btn pro block lg" id="buy">${isPro ? "Add another " + (interval === "month" ? "month" : "year") : "Upgrade to Pro"}</button>
        <p class="small muted mt-s" style="text-align:center">${data.payment_provider === "dev" ? "Development mode: test checkout, no real payment" : "Secure payment via Razorpay"}</p></div>`;
    $("#buy").onclick = () => user ? startCheckout(plan.code) : (location.href = "/auth.html?mode=register&next=/pricing.html");
  };
  draw();
  $$(".toggle button").forEach(b => b.onclick = () => { interval = b.dataset.int; $$(".toggle button").forEach(x => x.classList.toggle("active", x === b)); draw(); });
  const cell = v => v === true ? '<span style="color:var(--success)">✓</span>' : v === false ? '<span class="muted">—</span>' : v == null ? "Unlimited" : esc(v);
  $("#matrix").innerHTML = `<table><thead><tr><th>Feature</th><th>Free</th><th>Pro</th></tr></thead><tbody>
    ${Object.values(F).map(f => `<tr><td>${esc(f.label)}</td><td>${cell(f.free)}</td><td>${cell(f.pro)}</td></tr>`).join("")}</tbody></table>`;
} catch (e) { handleError(e); }
