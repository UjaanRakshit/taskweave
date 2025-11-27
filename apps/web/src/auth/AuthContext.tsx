// Session-aware auth state. On mount we probe /auth/me; routes use this to gate
// access. Login/signup set the session cookie (handled by the API), then we
// refresh the actor.

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { ApiError } from "@/api/client";
import { auth } from "@/api/resources";
import type { Me } from "@/api/types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    auth
      .me()
      .then(setMe)
      .catch((err) => {
        if (!(err instanceof ApiError && err.status === 401)) {
          // a non-auth error still leaves us logged out, but is worth not hiding
          console.error("auth probe failed", err);
        }
        setMe(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    await auth.login(email, password);
    setMe(await auth.me());
  };
  const signup = async (email: string, password: string) => {
    await auth.signup(email, password);
    await auth.login(email, password);
    setMe(await auth.me());
  };
  const logout = async () => {
    await auth.logout();
    setMe(null);
  };

  return <Ctx.Provider value={{ me, loading, login, signup, logout }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
