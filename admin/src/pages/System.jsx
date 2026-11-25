import { api } from "../lib/api.js";
import { ErrorBox, Loading, useLoad } from "../lib/ui.jsx";

const Check = ({ ok, children, hint }) => (
  <li className={ok ? "ok" : "warn"}><span className="dot" /><div><b>{children}</b>{hint && <div className="muted small">{hint}</div>}</div></li>
);

export default function System() {
  const { data, error, loading } = useLoad(() => api.get("/api/admin/system"), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const live = data.payments === "razorpay";
  return (
    <>
      <header className="head"><h1>System</h1><span className="muted">{data.environment} · {data.database} · {data.auth_provider} sign-in</span></header>
      <section className="card"><h2>Ready for real payments?</h2>
        <ul className="checks">
          <Check ok={live} hint={live ? "Razorpay keys are set." : "Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET on the API. Until then upgrades use the test gateway."}>Payment gateway: {data.payments}</Check>
          <Check ok={data.razorpay_live_keys} hint="Live keys start with rzp_live_. Test keys (rzp_test_) never charge real cards.">Live Razorpay keys</Check>
          <Check ok={data.webhook_secret_set} hint="RAZORPAY_WEBHOOK_SECRET confirms payments even if the buyer closes the tab.">Webhook secret</Check>
          <Check ok={data.environment === "production"} hint="APP_ENV=production turns off the test gateway. It needs the three Razorpay values above.">Production mode</Check>
        </ul>
      </section>
      <section className="card"><h2>Admin tools</h2>
        <ul className="checks">
          <Check ok={data.supabase_admin_key_set} hint="SUPABASE_SERVICE_ROLE_KEY lets bans and deletions also apply to the Supabase sign-in.">Supabase admin key</Check>
          <Check ok={data.admin_emails_configured > 0} hint="ADMIN_EMAILS on the API always keeps these accounts as admins.">ADMIN_EMAILS ({data.admin_emails_configured})</Check>
        </ul>
      </section>
      <section className="card"><h2>AI and models</h2>
        <ul className="checks">
          <Check ok={data.llm.generative} hint={data.llm.reason || data.llm.model}>AI provider: {data.llm.provider}</Check>
          {data.models.map(m => <Check key={m.name} ok={m.loaded || m.error === "disabled by configuration"} hint={m.error}>{m.name}</Check>)}
        </ul>
      </section>
    </>
  );
}
