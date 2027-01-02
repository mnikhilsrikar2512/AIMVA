import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { answered, get, post } from "./api";

const AuthContext = createContext(null);

// /api/auth/me returns the person and, separately, the client workspace they're working in. Keep both on `user`
// (workspace is null in their own account) so client-role checks and per-workspace defaults work.
const withWorkspace = (d) => ({ ...d.user, workspace: d.workspace || null });

export function AuthProvider({ children }) {
  const [me] = useState(() => answered("/api/auth/me"));  // asked while the page opened, and already here
  const [user, setUserState] = useState(() => (me ? withWorkspace(me) : null));
  const [loading, setLoading] = useState(!me);

  useEffect(() => {
    if (me) return;
    get("/api/auth/me")
      .then((d) => setUserState(withWorkspace(d)))
      .catch(() => setUserState(null))
      .finally(() => setLoading(false));
  }, [me]);

  // Sign-in replies carry only the person: look up the workspace they land in.
  const setUser = useCallback((u) => {
    setUserState(u);
    if (u && !("workspace" in u)) {
      get("/api/auth/me").then((d) => setUserState((cur) => (cur && cur.id === d.user.id ? { ...cur, workspace: d.workspace || null } : cur))).catch(() => {});
    }
  }, []);

  const logout = useCallback(async () => {
    await post("/api/auth/logout").catch(() => {});
    setUserState(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, setUser, loading, logout }}>{children}</AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
/** A client (view-only) in the workspace they're looking at: the app skips anything they aren't allowed to do. */
export const useIsClient = () => useContext(AuthContext)?.user?.workspace?.role === "client";
