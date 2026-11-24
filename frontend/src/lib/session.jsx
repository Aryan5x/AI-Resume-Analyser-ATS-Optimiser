// Who is signed in: one context for the whole app, so pages, the shell and transitions share it.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation } from "react-router";
import { api } from "./api.js";
import { isLoggedIn, signOut as clearSession, supabase } from "./auth.js";

const SessionContext = createContext(null);

export function SessionProvider({ children }) {
  const [state, setState] = useState({ status: "loading", user: null });

  const refresh = useCallback(async () => {
    let signedIn = false;
    try { signedIn = await isLoggedIn(); } catch { /* server unreachable: treat as signed out; the sign-in page retries */ }
    if (!signedIn) { setState({ status: "out", user: null }); return null; }
    try {
      const user = await api.get("/api/auth/me");
      setState({ status: "in", user });
      return user;
    } catch {
      setState({ status: "out", user: null });
      return null;
    }
  }, []);

  const signOut = useCallback(async () => {
    try { await api.post("/api/auth/logout"); } catch { /* the token may already be invalid */ }
    await clearSession();
    setState({ status: "out", user: null });
  }, []);

  useEffect(() => {
    refresh();
    const onExpired = () => setState({ status: "out", user: null });
    window.addEventListener("resumeiq:signed-out", onExpired);
    let unsub = () => {};
    supabase().catch(() => null).then(sb => {
      if (!sb) return;
      const { data } = sb.auth.onAuthStateChange(event => { if (event === "SIGNED_OUT") onExpired(); });
      unsub = () => data.subscription.unsubscribe();
    });
    return () => { window.removeEventListener("resumeiq:signed-out", onExpired); unsub(); };
  }, [refresh]);

  const value = useMemo(() => ({
    ...state, refresh, signOut,
    isPro: state.user?.subscription?.tier === "pro",
  }), [state, refresh, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export const useSession = () => useContext(SessionContext);

/** Renders children only for a signed-in user; otherwise sends them to sign in and back afterwards. */
export function RequireAuth({ children }) {
  const { status } = useSession();
  const loc = useLocation();
  if (status === "loading") return <div className="boot" aria-busy="true"><span className="brand-mark" /></div>;
  if (status === "out") return <Navigate to={`/auth?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  return children;
}
