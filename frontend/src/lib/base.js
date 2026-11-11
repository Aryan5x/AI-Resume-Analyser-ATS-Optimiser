// Where the API lives. Empty (same origin) when FastAPI serves the app; set VITE_API_URL at build time when the
// site is hosted separately (e.g. Vercel) and the API runs elsewhere (e.g. Render).
export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
