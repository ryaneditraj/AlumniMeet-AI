"use client";

/* Auth context: session state shared across pages. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { get, post, tokens } from "./api";

export type Role = "SUPER_ADMIN" | "INSTITUTION_ADMIN" | "STUDENT" | "ALUMNI";

export interface SessionUser {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  institution_id: string | null;
  institution_name?: string | null;
  institution_slug?: string | null;
  status: string;
  visibility: string;
  avatar_url?: string | null;
  bio?: string | null;
  profile?: Record<string, unknown> | null;
  profile_complete?: boolean;
}

interface AuthCtx {
  user: SessionUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<SessionUser>;
  register: (payload: Record<string, unknown>) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [loading, setLoading] = useState<boolean>(() => Boolean(tokens.access));

  const refreshUser = useCallback(async () => {
    if (!tokens.access) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await get<SessionUser>("/api/auth/me");
      setUser(me);
    } catch {
      setUser(null);
      tokens.clear();
    } finally {
      setLoading(false);
    }
  }, []);

  // Initial session probe: promise callbacks only (no synchronous setState in the effect).
  useEffect(() => {
    if (!tokens.access) return;
    get<SessionUser>("/api/auth/me")
      .then((me) => setUser(me))
      .catch(() => {
        tokens.clear();
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const data = await post<{
      access_token: string;
      refresh_token: string;
      user: SessionUser;
    }>("/api/auth/login", { email, password });
    tokens.set(data.access_token, data.refresh_token);
    const me = await get<SessionUser>("/api/auth/me");
    setUser(me);
    return me;
  }, []);

  const register = useCallback(async (payload: Record<string, unknown>) => {
    const data = await post<{
      access_token: string;
      refresh_token: string;
    }>("/api/auth/register", payload);
    tokens.set(data.access_token, data.refresh_token);
    const me = await get<SessionUser>("/api/auth/me");
    setUser(me);
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokens.refresh;
    if (refresh) {
      try {
        await post("/api/auth/logout", { refresh_token: refresh });
      } catch {
        /* best effort */
      }
    }
    tokens.clear();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshUser }),
    [user, loading, login, register, logout, refreshUser]
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}

export function homeFor(role?: Role | null): string {
  switch (role) {
    case "SUPER_ADMIN":
    case "INSTITUTION_ADMIN":
      return "/admin";
    case "ALUMNI":
      return "/alumni";
    case "STUDENT":
      return "/student";
    default:
      return "/login";
  }
}
