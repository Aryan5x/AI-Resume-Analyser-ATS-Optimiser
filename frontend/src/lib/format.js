export const fmtDate = d => d ? new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—";
export const fmtDateTime = d => d ? new Date(d).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
export const money = (minor, cur = "INR") => new Intl.NumberFormat("en-IN", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(minor / 100);
export const scoreClass = s => s == null ? "" : s >= 80 ? "success" : s >= 65 ? "primary" : s >= 50 ? "warning" : "danger";
export const scoreColor = s => s == null ? "var(--muted)" : s >= 80 ? "var(--success)" : s >= 65 ? "var(--primary)" : s >= 50 ? "var(--warning)" : "var(--danger)";
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export const pct = v => v == null ? "—" : `${Math.round(v)}`;
export const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;
export const words = s => (s || "").trim().split(/\s+/).filter(Boolean).length;
