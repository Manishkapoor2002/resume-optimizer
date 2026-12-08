import * as React from "react";
import { ArrowLeft, CheckCircle2, Lock, Mail, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { useAuth } from "@/context/useAuth";
import { ApiClientError, apiClient } from "@/lib/api";

type AuthMode = "login" | "register" | "forgot";

const AUTH_OPTIONS: readonly { value: "login" | "register"; label: string }[] = [
  { value: "login", label: "Sign In" },
  { value: "register", label: "Create Account" },
];

const WORKFLOW_PILLARS = [
  {
    index: "01",
    title: "Structured Extraction & Audit",
    detail: "Parse PDF, DOCX, TXT, or Markdown resumes locally while checking structural and ATS signals.",
  },
  {
    index: "02",
    title: "Verified Candidate Context",
    detail: "Close resume gaps with targeted questions and approve only grounded, factual improvements.",
  },
  {
    index: "03",
    title: "Print-Verified Export & Re-Score",
    detail: "Render ATS-safe PDFs with WeasyPrint, run geometry QA, and compare before/after rubric deltas.",
  },
];

export function AuthPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = React.useState<AuthMode>("login");
  const [email, setEmail] = React.useState("");
  const [fullName, setFullName] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<ApiClientError | null>(null);
  const [forgotMessage, setForgotMessage] = React.useState<string | null>(null);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setForgotMessage(null);
    if (mode === "forgot") {
      if (!email.trim()) {
        setError(
          new ApiClientError(
            {
              code: "VALIDATION_ERROR",
              message: "Please enter your account email address.",
              retryable: false,
              details: {},
            },
            422
          )
        );
        return;
      }
      setSubmitting(true);
      try {
        const res = await apiClient.forgotPassword(email.trim());
        setForgotMessage(res.message);
      } catch (err) {
        if (err instanceof ApiClientError) {
          setError(err);
        } else {
          setError(
            new ApiClientError(
              {
                code: "FORGOT_PASSWORD_FAILED",
                message: "Unable to send reset link right now. Please try again.",
                retryable: true,
                details: {},
              },
              0
            )
          );
        }
      } finally {
        setSubmitting(false);
      }
      return;
    }
    if (mode === "register" && !fullName.trim()) {
      setError(
        new ApiClientError(
          {
            code: "VALIDATION_ERROR",
            message: "Full name is required.",
            retryable: false,
            details: {},
          },
          422
        )
      );
      return;
    }
    if (!email.trim() || !password) {
      setError(
        new ApiClientError(
          {
            code: "VALIDATION_ERROR",
            message: "Email and password are required.",
            retryable: false,
            details: {},
          },
          422
        )
      );
      return;
    }
    if (mode === "register" && password.length < 10) {
      setError(
        new ApiClientError(
          {
            code: "VALIDATION_ERROR",
            message: "Password must be at least 10 characters long.",
            retryable: false,
            details: {},
          },
          422
        )
      );
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email.trim(), password);
      } else {
        await register(email.trim(), fullName.trim(), password);
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              {
                code: "AUTH_ERROR",
                message: "Authentication failed. Please try again.",
                retryable: true,
                details: {},
              },
              0
            )
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid grid-cols-1 items-start gap-10 py-4 md:py-10 lg:grid-cols-[1.15fr_0.85fr] lg:gap-14">
      {/* Left-aligned editorial overview */}
      <section className="space-y-8 pt-2 motion-safe:animate-fade-up">
        <div className="space-y-4">
          <p className="glass-subtle inline-flex items-center gap-2 rounded-full px-3.5 py-1 text-xs font-medium text-primary">
            <span className="h-1.5 w-1.5 rounded-full bg-primary" />
            Evidence-Based Resume Engineering
          </p>
          <h1 className="font-display text-4xl font-semibold leading-[1.06] tracking-tight text-foreground md:text-5xl">
            {mode === "login"
              ? "Sign in to your optimization workspace."
              : "Create a private optimization workspace."}
          </h1>
          <p className="max-w-[60ch] text-base leading-relaxed text-muted-foreground">
            Transform raw career history into calibrated, ATS-verified documents without inventing
            metrics. Projects, parsed profiles, and exported PDFs stay strictly isolated to your
            account.
          </p>
        </div>

        <div className="glass-surface overflow-hidden rounded-3xl divide-y divide-border/60">
          {WORKFLOW_PILLARS.map((pillar, idx) => (
            <div
              key={pillar.index}
              style={{ animationDelay: `${idx * 70}ms` }}
              className="grid grid-cols-[3rem_1fr] items-start gap-4 p-5 motion-safe:animate-fade-up"
            >
              <span className="glass-subtle flex h-8 w-10 items-center justify-center rounded-xl font-mono text-xs font-semibold text-primary tabular-nums">
                {pillar.index}
              </span>
              <div>
                <h2 className="text-sm font-semibold text-foreground">{pillar.title}</h2>
                <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{pillar.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Right column Apple Glasslight authentication panel */}
      <Card className="w-full glass-elevated motion-safe:animate-sheet-in">
        <CardHeader className="pb-4">
          {mode !== "forgot" ? (
            <SegmentedControl
              options={AUTH_OPTIONS}
              value={mode}
              onChange={(nextMode) => {
                setMode(nextMode);
                setError(null);
                setForgotMessage(null);
              }}
              ariaLabel="Authentication mode"
            />
          ) : (
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
                setForgotMessage(null);
              }}
              className="inline-flex items-center gap-1.5 self-start text-xs font-medium text-primary hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Sign In
            </button>
          )}
          <CardTitle className="pt-4 text-xl">
            {mode === "login"
              ? "Welcome back"
              : mode === "register"
                ? "Register new workspace"
                : "Reset your password"}
          </CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Authenticate with your account email and password."
              : mode === "register"
                ? "Set up an isolated workspace protected by session cookies and CSRF tokens."
                : "Enter your account email and we will send a 15-minute password reset link."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error ? <ErrorBanner message={error.message} code={error.code} /> : null}
          {forgotMessage ? (
            <div
              role="status"
              className="flex items-start gap-2 rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-900 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              <span>{forgotMessage}</span>
            </div>
          ) : null}
          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {mode === "register" ? (
              <div className="flex flex-col gap-2 motion-safe:animate-fade-up">
                <label htmlFor="auth-full-name" className="text-sm font-medium text-foreground">
                  Full Name
                </label>
                <Input
                  id="auth-full-name"
                  type="text"
                  autoComplete="name"
                  required
                  minLength={1}
                  maxLength={120}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Devon Patel"
                />
                <span className="text-xs text-muted-foreground">
                  Required for display inside your workspace profile.
                </span>
              </div>
            ) : null}

            <div className="flex flex-col gap-2">
              <label htmlFor="auth-email" className="text-sm font-medium text-foreground">
                Email Address
              </label>
              <Input
                id="auth-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@domain.com"
              />
            </div>

            {mode !== "forgot" ? (
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="auth-password" className="text-sm font-medium text-foreground">
                    Password
                  </label>
                  {mode === "login" ? (
                    <button
                      type="button"
                      onClick={() => {
                        setMode("forgot");
                        setError(null);
                        setForgotMessage(null);
                      }}
                      className="text-xs font-medium text-primary hover:underline"
                    >
                      Forgot password?
                    </button>
                  ) : null}
                </div>
                <Input
                  id="auth-password"
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  required
                  minLength={mode === "register" ? 10 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                />
                <span className="text-xs text-muted-foreground">
                  {mode === "register"
                    ? "Use at least 10 characters with mixed case or symbols."
                    : "Sessions are hashed with Argon2id on the backend."}
                </span>
              </div>
            ) : null}

            <Button type="submit" className="w-full" disabled={submitting}>
              {mode === "forgot" ? <Mail className="h-4 w-4" /> : <Lock className="h-4 w-4" />}
              {submitting
                ? mode === "login"
                  ? "Signing in..."
                  : mode === "register"
                    ? "Creating account..."
                    : "Sending reset link..."
                : mode === "login"
                  ? "Sign In"
                  : mode === "register"
                    ? "Register Account"
                    : "Send Reset Link"}
            </Button>
          </form>

          <div className="glass-subtle flex items-start gap-2.5 rounded-2xl p-3.5 text-xs leading-relaxed text-muted-foreground">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
            <span>
              Sessions use HttpOnly cookies with CSRF protection. Extracted text is transmitted to
              Gemini only after per-project privacy confirmation.
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
