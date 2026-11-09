// Upgrade flow: create order (backend) -> Razorpay Checkout or the dev test checkout -> backend signature check.
import { api } from "./api.js";
import { money } from "./format.js";
import { handleError, openModal, toast } from "./ui-store.jsx";

function loadRazorpay() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = resolve;
    s.onerror = () => reject(new Error("Could not load Razorpay Checkout. Check your internet connection."));
    document.head.appendChild(s);
  });
}

/** onPaid runs after the backend has verified the payment (refresh the session, go to the Pro page). */
export async function startCheckout(planCode, onPaid) {
  let order;
  try { order = await api.post("/api/payments/create-order", { plan_code: planCode }); } catch (e) { return handleError(e); }

  const verify = async payload => {
    await api.post("/api/payments/verify", payload);
    toast("Payment verified. Pro is now active", "success", 6000);
    await onPaid?.();
  };

  if (order.provider === "razorpay") {
    try { await loadRazorpay(); } catch (e) { return handleError(e); }
    const rzp = new window.Razorpay({
      key: order.key_id, amount: order.amount, currency: order.currency, order_id: order.order_id,
      name: "ResumeIQ", description: order.plan.name, prefill: order.prefill, theme: { color: "#2446c7" },
      handler: resp => verify(resp).catch(handleError), // the backend checks the HMAC signature and the payment with Razorpay
      modal: { ondismiss: () => toast("Checkout closed. You have not been charged.", "info") },
    });
    rzp.on("payment.failed", r => {
      api.post("/api/payments/failed", { order_id: order.order_id, reason: r.error?.description || "payment failed" }).catch(() => {});
      toast(`Payment failed: ${r.error?.description || "unknown error"}`, "error", 7000);
    });
    rzp.open();
    return;
  }

  // Development-only simulated checkout (never available when APP_ENV=production)
  openModal({
    title: "Test checkout (development mode)",
    body: <>
      <div className="alert warning"><div>No real money moves. Razorpay keys are not configured, so this simulates the Razorpay Checkout step.
        The response is still HMAC-signed and verified by the backend exactly like a real payment.</div></div>
      <dl className="kv mt"><dt>Plan</dt><dd>{order.plan.name}</dd><dt>Amount</dt><dd>{money(order.amount, order.currency)}</dd>
        <dt>Order ID</dt><dd className="mono">{order.order_id}</dd><dt>Receipt</dt><dd className="mono">{order.receipt}</dd></dl>
    </>,
    actions: [
      { label: "Simulate failure", cls: "secondary", onClick: async () => {
        await api.post("/api/payments/failed", { order_id: order.order_id, reason: "simulated failure (test checkout)" }).catch(() => {});
        toast("Payment failed (simulated). Pro was not activated.", "error");
      } },
      { label: `Pay ${money(order.amount, order.currency)} (test)`, cls: "success", busyText: "Verifying…", onClick: async () => {
        try { await verify(await api.post("/api/payments/dev/simulate", { order_id: order.order_id })); } catch (e) { handleError(e); }
      } },
    ],
  });
}
