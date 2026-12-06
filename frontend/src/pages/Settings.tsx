import * as React from "react";
import { CheckCircle2, Cpu, PlugZap, XCircle } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiClientError, apiClient } from "@/lib/api";
import type { GeminiTestResponse, HealthResponse, ModelRegistryResponse } from "@/types/api";

interface SettingsProps {
  health: HealthResponse | null;
  onRefreshHealth: () => Promise<void>;
}

export function Settings({ health, onRefreshHealth }: SettingsProps) {
  const [registry, setRegistry] = React.useState<ModelRegistryResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<ApiClientError | null>(null);
  const [testing, setTesting] = React.useState(false);
  const [testResult, setTestResult] = React.useState<GeminiTestResponse | null>(null);

  const loadSettings = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [modelsData] = await Promise.all([apiClient.getModelRegistry(), onRefreshHealth()]);
      setRegistry(modelsData);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              { code: "SETTINGS_FAILED", message: "Failed to load settings.", retryable: true, details: {} },
              0
            )
      );
    } finally {
      setLoading(false);
    }
  }, [onRefreshHealth]);

  React.useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const handleTestConnection = async () => {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const result = await apiClient.testGemini();
      setTestResult(result);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "TEST_FAILED",
                message: "Gemini API connection test failed.",
                retryable: true,
                details: {},
              },
              0
            )
      );
    } finally {
      setTesting(false);
    }
  };

  if (loading) {
    return <LoadingSpinner label="Loading AI & system settings..." />;
  }

  return (
    <div className="space-y-6 motion-safe:animate-fade-up">
      <div className="space-y-1.5">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-foreground">
          Settings & System Capabilities
        </h1>
        <p className="max-w-[65ch] text-sm leading-relaxed text-muted-foreground">
          Inspect backend Google Gemini API configuration, per-task model routing, and native
          document dependencies. API keys remain strictly server-side.
        </p>
      </div>

      {error ? (
        <ErrorBanner
          code={error.code}
          message={error.message}
          retryable={error.retryable}
          onRetry={handleTestConnection}
          onDismiss={() => setError(null)}
        />
      ) : null}

      {testResult ? (
        <div
          role="status"
          className="flex items-center justify-between rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-900 backdrop-blur-md motion-safe:animate-fade-up dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            <span className="tabular-nums">
              {testResult.message} ({testResult.latency_ms} ms, {testResult.total_tokens} tokens)
            </span>
          </div>
        </div>
      ) : null}

      <div className="grid gap-5 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Google Gemini API Connection</CardTitle>
            <CardDescription>
              Configured in backend <code>.env</code> and never exposed to the browser.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">API Key Status</span>
              {registry?.api_key_configured ? (
                <Badge variant="success">Configured</Badge>
              ) : (
                <Badge variant="destructive">Not Configured</Badge>
              )}
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Provider</span>
              <span className="font-mono text-xs">{registry?.provider}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Default Model</span>
              <span className="font-mono text-xs">{registry?.default_model}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Timeout / Max Retries</span>
              <span className="font-mono text-xs tabular-nums">
                {registry?.timeout_seconds}s / {registry?.max_retries}
              </span>
            </div>
            <Button onClick={handleTestConnection} disabled={testing} className="mt-2 w-full">
              <PlugZap className="h-4 w-4" />
              {testing ? "Testing Gemini API..." : "Test Gemini Connection"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Local System Capabilities</CardTitle>
            <CardDescription>
              Runtime availability reported by <code>GET /api/v1/health</code>.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {[
              { label: "SQLite Database", ok: health?.database_connected ?? false },
              { label: "SQLite Foreign Keys", ok: health?.foreign_keys_enabled ?? false },
              { label: "Tesseract OCR", ok: health?.capabilities.tesseract_available ?? false },
              { label: "WeasyPrint PDF Engine", ok: health?.capabilities.weasyprint_available ?? false },
              { label: "spaCy NLP Model", ok: health?.capabilities.spacy_model_loaded ?? false },
            ].map((item) => (
              <div
                key={item.label}
                className="glass-subtle flex items-center justify-between rounded-2xl px-3.5 py-2.5"
              >
                <span className="text-muted-foreground">{item.label}</span>
                {item.ok ? (
                  <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-4 w-4" /> Ready
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 font-medium text-amber-700 dark:text-amber-300">
                    <XCircle className="h-4 w-4" /> Unavailable
                  </span>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-primary" />
            Task Model Registry
          </CardTitle>
          <CardDescription>
            Each workflow task resolves its configured model or falls back to the default model.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border/60 text-xs font-medium text-muted-foreground">
                  <th className="py-2.5 pr-4">Task</th>
                  <th className="py-2.5 pr-4">Resolved Model</th>
                  <th className="py-2.5 pr-4">Source</th>
                  <th className="py-2.5">Temperature</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {registry?.tasks.map((task) => (
                  <tr
                    key={task.task}
                    className="transition-colors hover:bg-white/40 dark:hover:bg-white/[0.03]"
                  >
                    <td className="py-3 pr-4 font-medium capitalize">
                      {task.task.replace("_", " ")}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs">{task.model}</td>
                    <td className="py-3 pr-4">
                      <Badge variant={task.is_override ? "default" : "secondary"}>
                        {task.is_override ? "Task Override" : "Default Fallback"}
                      </Badge>
                    </td>
                    <td className="py-3 font-mono text-xs tabular-nums">
                      {task.temperature.toFixed(1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
