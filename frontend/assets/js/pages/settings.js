import { api } from "../api.js";
import { redirectUrl, signOut, supabase } from "../auth-client.js";
import { $, $$, confirmDialog, esc, fmtDate, handleError, icon, initApp, modal, money, setBusy, toast } from "../ui.js";

const user = await initApp("Profile and billing");
$("#pName").value = user.full_name || ""; $("#pEmail").value = user.email;
$("#pRole").value = user.target_role || ""; $("#pCompany").value = user.target_company || ""; $("#pLevel").value = user.experience_level || "";

$("#saveProfile").onclick = async () => {
  try {
    await api.put("/api/auth/me", { full_name: $("#pName").value.trim(), target_role: $("#pRole").value.trim() || null,
      target_company: $("#pCompany").value.trim() || null, experience_level: $("#pLevel").value || null });
    toast("Profile saved", "success");
  } catch (e) { handleError(e); }
};
if (user.auth === "supabase") {
  // password lives in Supabase Auth: send a reset e-mail instead of the local change form
  const card = $("#pwOld").closest(".card");
  card.innerHTML = `<h3>Password</h3><p class="small text-2">Your sign-in is managed by Supabase Auth (e-mail verified: <b>${user.email}</b>).
    We'll e-mail you a secure link to choose a new password.</p><button class="btn secondary" id="sendReset">Send password reset e-mail</button>`;
  $("#sendReset").onclick = async () => {
    const sb = await supabase();
    const { error } = await sb.auth.resetPasswordForEmail(user.email, { redirectTo: redirectUrl("?mode=reset") });
    error ? toast(error.message, "error") : toast(`Reset link sent to ${user.email}`, "success");
  };
}
$("#savePw") && ($("#savePw").onclick = async () => {
  try { await api.post("/api/auth/change-password", { current_password: $("#pwOld").value, new_password: $("#pwNew").value });
    $("#pwOld").value = $("#pwNew").value = ""; toast("Password updated", "success"); } catch (e) { handleError(e); }
});
$("#delAcct").onclick = async () => {
  if (!await confirmDialog("Delete account permanently?", "All your resumes, files, analyses, versions and applications will be deleted. This cannot be undone.", "Delete everything", true)) return;
  try { await api.del("/api/auth/me"); await signOut(); location.href = "/"; } catch (e) { handleError(e); }
};

async function loadBilling() {
  const [sub, pays] = await Promise.all([api.get("/api/subscriptions/current"), api.get("/api/payments/history")]);
  const statusText = { free: "Free plan", pro_active: "Pro · active", cancelled: "Pro · cancelled (access until period end)", pro_expired: "Pro expired", payment_pending: "Payment pending" }[sub.status];
  $("#subCard").innerHTML = `<div class="card-head"><h3>Subscription</h3><span class="badge ${sub.tier === "pro" ? "pro" : ""}">${esc(statusText)}</span></div>
    ${sub.tier === "pro" ? `<dl class="kv"><dt>Plan</dt><dd>${esc(sub.plan_name)}</dd><dt>Current period</dt><dd>${fmtDate(sub.current_period_start)} → ${fmtDate(sub.current_period_end)}</dd>
      <dt>Renewal</dt><dd>${sub.cancel_at_period_end ? "Cancelled: Pro ends on " + fmtDate(sub.current_period_end) : "No automatic renewal. Buy another period any time; it stacks."}</dd></dl>
      <div class="row mt"><a class="btn pro" href="/pricing.html">Extend Pro</a>${sub.cancel_at_period_end ? "" : '<button class="btn secondary" id="cancelSub">Cancel subscription</button>'}</div>`
    : `<p class="text-2">${sub.status === "pro_expired" ? "Your Pro period has ended." : "You're on the Free plan."} Unlock the AI career assistant with Pro.</p><a class="btn pro" href="/pricing.html">Upgrade to Pro</a>`}`;
  $("#cancelSub")?.addEventListener("click", async () => {
    if (!await confirmDialog("Cancel Pro?", `You'll keep Pro until ${fmtDate(sub.current_period_end)}. No further charges will be made.`, "Cancel subscription", true)) return;
    try { await api.post("/api/subscriptions/cancel"); toast("Subscription cancelled", "success"); location.reload(); } catch (e) { handleError(e); }
  });
  $("#usage").innerHTML = Object.entries(sub.entitlements).filter(([, f]) => f.used_this_month !== undefined || typeof f.value === "number").map(([, f]) => {
    const lim = f.value, used = f.used_this_month;
    return `<div class="meter-row" style="grid-template-columns:1fr 120px 90px"><span class="small">${esc(f.label)}</span>
      <div class="bar ${lim && used >= lim ? "danger" : ""}"><span style="width:${lim ? Math.min(100, 100 * (used || 0) / lim) : 8}%"></span></div>
      <span class="val small">${used !== undefined ? used : ""}${lim == null ? " · ∞" : (used !== undefined ? " / " : "max ") + lim}</span></div>`;
  }).join("");
  $("#payments").innerHTML = pays.length ? `<div class="table-wrap"><table><thead><tr><th>Date</th><th>Plan</th><th>Amount</th><th>Status</th><th></th></tr></thead><tbody>
    ${pays.map(p => `<tr><td class="small">${fmtDate(p.paid_at || p.created_at)}</td><td class="small">${esc(p.plan)}${p.provider === "dev" ? ' <span class="badge">test</span>' : ""}</td>
      <td>${money(p.amount, p.currency)}</td><td><span class="badge ${p.status === "paid" ? "success" : p.status === "failed" ? "danger" : p.status === "refunded" ? "warning" : ""}">${p.status}</span></td>
      <td>${["paid", "refunded"].includes(p.status) ? `<button class="btn sm ghost" data-r="${p.id}" data-n="${esc(p.receipt_number)}">${icon("download")} Receipt</button>` : ""}</td></tr>`).join("")}</tbody></table></div>`
    : '<p class="small muted">No payments yet.</p>';
  $$("[data-r]").forEach(b => b.onclick = () => api.download(`/api/payments/${b.dataset.r}/receipt`, `${b.dataset.n}.pdf`).catch(handleError));
}
loadBilling().catch(handleError);
