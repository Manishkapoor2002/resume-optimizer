import * as React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { apiClient } from "@/lib/api";
import { Dashboard } from "@/pages/Dashboard";
import { ProjectDetail } from "@/pages/ProjectDetail";
import { Settings } from "@/pages/Settings";
import type { HealthResponse } from "@/types/api";

export function AppRoutes() {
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
  }, [refreshHealth]);

  return (
    <AppShell health={health}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/projects/:projectId" element={<ProjectDetail />} />
        <Route
          path="/settings"
          element={<Settings health={health} onRefreshHealth={refreshHealth} />}
        />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
