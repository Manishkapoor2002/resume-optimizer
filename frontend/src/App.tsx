import * as React from "react";
import { SpeedInsights } from "@vercel/speed-insights/react";
import { LogOut, UserCheck } from "lucide-react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { useAuth } from "@/context/useAuth";
import { apiClient } from "@/lib/api";
import { AuthPage } from "@/pages/AuthPage";
import { Dashboard } from "@/pages/Dashboard";
import { ProjectDetail } from "@/pages/ProjectDetail";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { Settings } from "@/pages/Settings";
import type { HealthResponse } from "@/types/api";

export function AppRoutes() {
  const { user, loading: authLoading, isAuthenticated, logout } = useAuth();
  const [health, setHealth] = React.useState<HealthResponse | null>(null);

  const refreshHealth = React.useCallback(async () => {
    try {
      const data = await apiClient.getHealth();
      setHealth(data);
    } catch {
      setHealth(null);
    }
  }, []);

  React.useEffect(() => {
    void refreshHealth();
  }, [refreshHealth, isAuthenticated]);

  return (
    <AppShell health={health}>
      {authLoading ? (
        <div className="py-16">
          <LoadingSpinner label="Verifying session..." />
        </div>
      ) : !isAuthenticated ? (
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="*" element={<AuthPage />} />
        </Routes>
      ) : (
        <>
          <div className="glass-subtle mb-6 flex flex-wrap items-center justify-between gap-2 rounded-full px-4 py-1.5 text-xs text-muted-foreground">
            <span className="flex items-center gap-2 font-medium text-foreground">
              <UserCheck className="h-3.5 w-3.5 text-primary" />
              Signed in as {user?.email}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 rounded-full px-3 text-xs"
              onClick={() => void logout()}
            >
              <LogOut className="mr-1.5 h-3.5 w-3.5" />
              Sign Out
            </Button>
          </div>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/projects/:projectId" element={<ProjectDetail />} />
            <Route
              path="/settings"
              element={<Settings health={health} onRefreshHealth={refreshHealth} />}
            />
          </Routes>
        </>
      )}
    </AppShell>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
          <SpeedInsights />
        </AuthProvider>
      </BrowserRouter>
    </ThemeProvider>
  );
}
