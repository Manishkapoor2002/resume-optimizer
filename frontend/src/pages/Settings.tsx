import * as React from "react";
import { CheckCircle2, Cpu, KeyRound, PlugZap, ShieldCheck, Trash2, XCircle } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiClientError, apiClient } from "@/lib/api";
import { AuthContext } from "@/context/useAuth";
import type { HealthResponse, ModelRegistryResponse, AIProviderTestResponse } from "@/types/api";

interface SettingsProps {
  health: HealthResponse | null;
  onRefreshHealth: () => Promise<void>;
}

export function Settings({ health, onRefreshHealth }: SettingsProps) {
  const auth = React.useContext(AuthContext);
  const currentUser = auth?.user ?? null;
  const [registry, setRegistry] = React.useState<ModelRegistryResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<ApiClientError | null>(null);
  const [testing, setTesting] = React.useState<"gemini" | "nemotron" | false>(false);
  const [testResult, setTestResult] = React.useState<AIProviderTestResponse | null>(null);
  const [personalKeyInput, setPersonalKeyInput] = React.useState("");
  const [nemotronKeyInput, setNemotronKeyInput] = React.useState("");
  const [savingKey, setSavingKey] = React.useState<"gemini" | "nemotron" | false>(false);
  const [keyStatusMessage, setKeyStatusMessage] = React.useState<string | null>(null);
  const [savingProvider, setSavingProvider] = React.useState(false);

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

  const handleTestConnection = async (provider: "gemini" | "nemotron") => {
    setTesting(provider);
    setError(null);
    setTestResult(null);
    try {
      const result = await apiClient.testConnection(provider);
      setTestResult(result);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "TEST_FAILED",
                message: `${provider.charAt(0).toUpperCase() + provider.slice(1)} API connection test failed.`,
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

  const handleSavePersonalKey = async (provider: "gemini" | "nemotron", event: React.FormEvent) => {
    event.preventDefault();
    const input = provider === "gemini" ? personalKeyInput : nemotronKeyInput;
    const cleaned = input.trim();
    if (cleaned.length < 10 || /\s/.test(cleaned)) {
      setError(
        new ApiClientError(
          {
            code: "INVALID_API_KEY",
            message: `Enter a valid ${provider.charAt(0).toUpperCase() + provider.slice(1)} API key (at least 10 characters with no spaces).`,
            retryable: false,
            details: {},
          },
          422
        )
      );
      return;
    }

    setSavingKey(provider);
    setError(null);
    setKeyStatusMessage(null);
    setTestResult(null);
    try {
      const updated = provider === "gemini"
        ? await apiClient.saveGeminiKey(cleaned)
        : await apiClient.saveNemotronKey(cleaned);
      setRegistry(updated);
      if (provider === "gemini") setPersonalKeyInput("");
      else setNemotronKeyInput("");
      const hint =
        provider === "gemini"
          ? (updated.gemini_user_key_hint ?? updated.user_api_key_hint ?? "saved")
          : (updated.nemotron_user_key_hint ?? updated.user_api_key_hint ?? "saved");
      setKeyStatusMessage(
        `Personal ${provider.charAt(0).toUpperCase() + provider.slice(1)} API key (${hint}) encrypted and activated for your account.`
      );
      await onRefreshHealth();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "KEY_SAVE_FAILED",
                message: `Failed to save personal ${provider.charAt(0).toUpperCase() + provider.slice(1)} API key.`,
                retryable: true,
                details: {},
              },
              0
            )
      );
    } finally {
      setSavingKey(false);
    }
  };

  const handleDeletePersonalKey = async (provider: "gemini" | "nemotron") => {
    setSavingKey(provider);
    setError(null);
    setKeyStatusMessage(null);
    setTestResult(null);
    try {
      const updated = provider === "gemini"
        ? await apiClient.deleteGeminiKey()
        : await apiClient.deleteNemotronKey();
      setRegistry(updated);
      if (provider === "gemini") setPersonalKeyInput("");
      else setNemotronKeyInput("");
      setKeyStatusMessage(
        updated.server_api_key_configured
          ? `Personal ${provider} key removed. Requests will fall back to the server ${provider} key.`
          : `Personal ${provider.charAt(0).toUpperCase() + provider.slice(1)} API key removed.`
      );
      await onRefreshHealth();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "KEY_DELETE_FAILED",
                message: `Failed to remove personal ${provider.charAt(0).toUpperCase() + provider.slice(1)} API key.`,
                retryable: true,
                details: {},
              },
              0
            )
      );
    } finally {
      setSavingKey(false);
    }
  };

  const handleUpdateDefaultProvider = async (provider: "gemini" | "nemotron") => {
    setSavingProvider(true);
    setError(null);
    setKeyStatusMessage(null);
    try {
      const updated = await apiClient.updateDefaultProvider(provider);
      setRegistry(updated);
      setKeyStatusMessage(`Default AI provider updated to ${provider.charAt(0).toUpperCase() + provider.slice(1)}.`);
      await onRefreshHealth();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "PROVIDER_UPDATE_FAILED",
                message: `Failed to update default AI provider.`,
                retryable: true,
                details: {},
              },
              0
            )
      );
    } finally {
      setSavingProvider(false);
    }
  };

  if (loading) {
    return <LoadingSpinner label="Loading AI & system settings..." />;
  }

  const isAdmin = currentUser
    ? currentUser.role === "admin"
    : Boolean(registry?.is_admin_view || (registry?.tasks?.length ?? 0) > 0);

  const geminiConfigured =
    registry?.gemini_api_key_configured ??
    (registry?.provider !== "nemotron" ? Boolean(registry?.api_key_configured) : false);
  const geminiUserConfigured =
    registry?.gemini_user_key_configured ??
    (registry?.provider !== "nemotron" ? Boolean(registry?.user_api_key_configured) : false);
  const geminiUserHint =
    registry?.gemini_user_key_hint ??
    (registry?.provider !== "nemotron" ? registry?.user_api_key_hint : null);
  const geminiSource =
    registry?.gemini_active_source ??
    (registry?.provider !== "nemotron"
      ? (registry?.active_key_source ?? (geminiConfigured ? "server" : "none"))
      : "none");

  const nemotronConfigured =
    registry?.nemotron_api_key_configured ??
    (registry?.provider === "nemotron" ? Boolean(registry?.api_key_configured) : false);
  const nemotronUserConfigured =
    registry?.nemotron_user_key_configured ??
    (registry?.provider === "nemotron" ? Boolean(registry?.user_api_key_configured) : false);
  const nemotronUserHint =
    registry?.nemotron_user_key_hint ??
    (registry?.provider === "nemotron" ? registry?.user_api_key_hint : null);
  const nemotronSource =
    registry?.nemotron_active_source ??
    (registry?.provider === "nemotron"
      ? (registry?.active_key_source ?? (nemotronConfigured ? "server" : "none"))
      : "none");

  return (
    <div className="space-y-6 motion-safe:animate-fade-up">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1.5">
          <h1 className="font-display text-3xl font-semibold tracking-tight text-foreground">
            {isAdmin ? "Settings & System Capabilities" : "Account & AI Key Settings"}
          </h1>
          <p className="max-w-[65ch] text-sm leading-relaxed text-muted-foreground">
            {isAdmin
              ? "Inspect backend Google Gemini API configuration, per-task model routing, and native document dependencies. API keys remain strictly server-side."
              : "Manage your personal Google Gemini API key (BYOK) and verify your AI connection. Keys are encrypted on the backend and never exposed to the browser."}
          </p>
        </div>
        <Badge variant={isAdmin ? "default" : "secondary"}>
          {isAdmin ? "Administrator" : "Standard Account"}
        </Badge>
      </div>

      {error ? (
        <ErrorBanner
          code={error.code}
          message={error.message}
          retryable={error.retryable}
          onRetry={() => handleTestConnection(registry?.provider === "nemotron" ? "nemotron" : "gemini")}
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

      {keyStatusMessage ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-900 backdrop-blur-md motion-safe:animate-fade-up dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
        >
          <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          <span>{keyStatusMessage}</span>
        </div>
      ) : null}

      {/* Default AI Provider Selector */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-primary" />
            Default AI Provider
          </CardTitle>
          <CardDescription>
            Choose which AI provider to use by default for all tasks. Requires a valid API key for the selected provider.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3.5 text-sm">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Current Default Provider</span>
            <Badge variant={registry?.provider === "nemotron" ? "default" : "secondary"}>
              {registry?.provider === "nemotron" ? "NVIDIA Nemotron" : "Google Gemini"}
            </Badge>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Active Provider</span>
            <Badge variant={registry?.active_key_source === "user" ? "success" : "outline"}>
              {registry?.active_key_source === "user" ? "Personal Key Active" : "Using Server Default"}
            </Badge>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant={registry?.provider === "gemini" ? "default" : "outline"}
              size="sm"
              disabled={savingProvider || registry?.provider === "gemini"}
              onClick={() => handleUpdateDefaultProvider("gemini")}
            >
              <KeyRound className="h-3.5 w-3.5" />
              {savingProvider ? "Switching..." : "Use Google Gemini"}
            </Button>
            <Button
              variant={registry?.provider === "nemotron" ? "default" : "outline"}
              size="sm"
              disabled={savingProvider || registry?.provider === "nemotron"}
              onClick={() => handleUpdateDefaultProvider("nemotron")}
            >
              <Cpu className="h-3.5 w-3.5" />
              {savingProvider ? "Switching..." : "Use NVIDIA Nemotron"}
            </Button>
          </div>
          <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
            <span>
              Your personal API key for the selected provider will be used. If no personal key is set,
              the server default key will be used (if configured). Keys are encrypted and isolated to your account.
            </span>
          </p>
        </CardContent>
      </Card>

      <div className={isAdmin ? "grid gap-5 md:grid-cols-2" : "max-w-2xl"}>
        {/* Gemini API Section */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" />
              Google Gemini API Connection
            </CardTitle>
            <CardDescription>
              Keys are encrypted on the backend and never exposed back to the browser.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Effective Key Status</span>
              {geminiConfigured ? (
                <Badge variant="success">
                  {geminiSource === "user"
                    ? `Personal Key (${geminiUserHint ?? "saved"})`
                    : "Configured"}
                </Badge>
              ) : (
                <Badge variant="destructive">Not Configured</Badge>
              )}
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Active Source</span>
              <span className="font-mono text-xs capitalize">{geminiSource}</span>
            </div>
            {isAdmin ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Provider</span>
                  <span className="font-mono text-xs">google-gemini</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Default Model</span>
                  <span className="font-mono text-xs">
                    {registry?.provider === "gemini"
                      ? registry?.default_model
                      : "gemini-3.5-flash-lite"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Timeout / Max Retries</span>
                  <span className="font-mono text-xs tabular-nums">
                    {registry?.timeout_seconds}s / {registry?.max_retries}
                  </span>
                </div>
              </>
            ) : null}
            <Button onClick={() => handleTestConnection("gemini")} disabled={testing === "gemini"} className="mt-2 w-full">
              <PlugZap className="h-4 w-4" />
              {testing === "gemini" ? "Testing Gemini..." : "Test Gemini Connection"}
            </Button>

            <div className="border-t border-border/60 pt-4">
              <form onSubmit={(e) => handleSavePersonalKey("gemini", e)} noValidate className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <label
                    htmlFor="personal-gemini-key"
                    className="flex items-center gap-1.5 text-xs font-semibold text-foreground"
                  >
                    <KeyRound className="h-3.5 w-3.5 text-primary" />
                    Personal Gemini API Key (Optional BYOK)
                  </label>
                  {geminiUserConfigured ? (
                    <Badge variant="outline" className="font-mono text-[10px]">
                      {geminiUserHint ?? "Saved"}
                    </Badge>
                  ) : null}
                </div>
                <Input
                  id="personal-gemini-key"
                  type="password"
                  autoComplete="off"
                  value={personalKeyInput}
                  onChange={(e) => setPersonalKeyInput(e.target.value)}
                  placeholder="AIza... (replaces server key for your account)"
                />
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" size="sm" variant="outline" disabled={savingKey === "gemini"}>
                    <KeyRound className="h-3.5 w-3.5" />
                    {savingKey === "gemini" ? "Saving..." : "Save Personal Key"}
                  </Button>
                  {geminiUserConfigured ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      disabled={savingKey === "gemini"}
                      onClick={() => void handleDeletePersonalKey("gemini")}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove Key
                    </Button>
                  ) : null}
                </div>
                <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                  <span>
                    Encrypted with server-side secret before storage, never echoed back in API
                    responses, and isolated strictly to your projects.
                  </span>
                </p>
              </form>
            </div>
          </CardContent>
        </Card>

        {/* Nemotron API Section */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-primary" />
              NVIDIA Nemotron API Connection
            </CardTitle>
            <CardDescription>
              Keys are encrypted on the backend and never exposed back to the browser.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Effective Key Status</span>
              {nemotronConfigured ? (
                <Badge variant="success">
                  {nemotronSource === "user"
                    ? `Personal Key (${nemotronUserHint ?? "saved"})`
                    : "Configured"}
                </Badge>
              ) : (
                <Badge variant="destructive">Not Configured</Badge>
              )}
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Active Source</span>
              <span className="font-mono text-xs capitalize">{nemotronSource}</span>
            </div>
            {isAdmin ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Provider</span>
                  <span className="font-mono text-xs">nvidia-nemotron</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Default Model</span>
                  <span className="font-mono text-xs">
                    {registry?.provider === "nemotron"
                      ? registry?.default_model
                      : "nvidia/nemotron-3-ultra-550b-a55b"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Timeout / Max Retries</span>
                  <span className="font-mono text-xs tabular-nums">
                    {registry?.timeout_seconds}s / {registry?.max_retries}
                  </span>
                </div>
              </>
            ) : null}
            <Button onClick={() => handleTestConnection("nemotron")} disabled={testing === "nemotron"} className="mt-2 w-full">
              <PlugZap className="h-4 w-4" />
              {testing === "nemotron" ? "Testing Nemotron..." : "Test Nemotron Connection"}
            </Button>

            <div className="border-t border-border/60 pt-4">
              <form onSubmit={(e) => handleSavePersonalKey("nemotron", e)} noValidate className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <label
                    htmlFor="personal-nemotron-key"
                    className="flex items-center gap-1.5 text-xs font-semibold text-foreground"
                  >
                    <KeyRound className="h-3.5 w-3.5 text-primary" />
                    Personal Nemotron API Key (Optional BYOK)
                  </label>
                  {nemotronUserConfigured ? (
                    <Badge variant="outline" className="font-mono text-[10px]">
                      {nemotronUserHint ?? "Saved"}
                    </Badge>
                  ) : null}
                </div>
                <Input
                  id="personal-nemotron-key"
                  type="password"
                  autoComplete="off"
                  value={nemotronKeyInput}
                  onChange={(e) => setNemotronKeyInput(e.target.value)}
                  placeholder="nvapi-... (replaces server key for your account)"
                />
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" size="sm" variant="outline" disabled={savingKey === "nemotron"}>
                    <KeyRound className="h-3.5 w-3.5" />
                    {savingKey === "nemotron" ? "Saving..." : "Save Personal Key"}
                  </Button>
                  {nemotronUserConfigured ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      disabled={savingKey === "nemotron"}
                      onClick={() => void handleDeletePersonalKey("nemotron")}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove Key
                    </Button>
                  ) : null}
                </div>
                <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                  <span>
                    Encrypted with server-side secret before storage, never echoed back in API
                    responses, and isolated strictly to your projects.
                  </span>
                </p>
              </form>
            </div>
          </CardContent>
        </Card>

        {isAdmin ? (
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
        ) : null}
      </div>

      {isAdmin ? (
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
      ) : null}
    </div>
  );
}
