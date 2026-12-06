import * as React from "react";
import { AuthContext, type AuthContextValue } from "@/context/useAuth";
import { ApiClientError, apiClient, registerUnauthorizedHandler } from "@/lib/api";
import type { AuthUser } from "@/types/api";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [loading, setLoading] = React.useState(true);

  const refreshUser = React.useCallback(async () => {
    try {
      const me = await apiClient.getMe();
      setUser(me.user);
    } catch (err) {
      if (err instanceof ApiClientError && (err.status === 401 || err.status === 403)) {
        setUser(null);
      } else {
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    registerUnauthorizedHandler(() => {
      setUser(null);
    });
    void refreshUser();
    return () => {
      registerUnauthorizedHandler(null);
    };
  }, [refreshUser]);

  const login = React.useCallback(async (email: string, password: string) => {
    const res = await apiClient.login({ email, password });
    setUser(res.user);
  }, []);

  const register = React.useCallback(
    async (email: string, fullName: string, password: string) => {
      const res = await apiClient.register({
        email,
        full_name: fullName.trim() || undefined,
        password,
      });
      setUser(res.user);
    },
    []
  );

  const logout = React.useCallback(async () => {
    await apiClient.logout();
    setUser(null);
  }, []);

  const value = React.useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      isAuthenticated: user !== null,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, loading, login, register, logout, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
