import * as React from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/context/useAuth";
import { ApiClientError } from "@/lib/api";

type AuthMode = "login" | "register";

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

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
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
      <section className="space-y-8 pt-2">
        <div className="space-y-4">
          <p className="inline-flex items-center gap-2 font-mono text-xs uppercase tracking-widest text-primary">
            <span className="h-1.5 w-1.5 rounded-full bg-primary" />
            Evidence-Based Resume Engineering
          </p>
          <h1 className="font-display text-4xl font-semibold leading-[1.08] tracking-tighter text-foreground md:text-5xl">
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

        <div className="divide-y divide-border/80 border-y border-border/80">
          {WORKFLOW_PILLARS.map((pillar) => (
            <div key={pillar.index} className="grid grid-cols-[2.75rem_1fr] gap-4 py-4">
              <span className="font-mono text-xs font-medium tracking-wider text-primary tabular-nums">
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

      {/* Right column authentication panel */}
      <Card className="w-full">
        <CardHeader className="pb-4">
          <div className="grid grid-cols-2 gap-1.5 rounded-lg bg-muted p-1">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                mode === "login"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                mode === "register"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Create Account
            </button>
          </div>
          <CardTitle className="pt-3 text-xl">
            {mode === "login" ? "Welcome back" : "Register new workspace"}
          </CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Authenticate with your account email and password."
              : "Set up an isolated workspace protected by session cookies and CSRF tokens."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error ? <ErrorBanner message={error.message} code={error.code} /> : null}
          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {mode === "register" ? (
              <div className="flex flex-col gap-2">
                <label htmlFor="auth-full-name" className="text-sm font-medium text-foreground">
                  Full Name (optional)
                </label>
                <Input
                  id="auth-full-name"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Devon Patel"
                />
                <span className="text-xs text-muted-foreground">
                  Used for display inside your workspace navigation.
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

            <div className="flex flex-col gap-2">
              <label htmlFor="auth-password" className="text-sm font-medium text-foreground">
                Password
              </label>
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

            <Button type="submit" className="w-full" disabled={submitting}>
              <Lock className="h-4 w-4" />
              {submitting
                ? mode === "login"
                  ? "Signing in..."
                  : "Creating account..."
                : mode === "login"
                  ? "Sign In"
                  : "Register Account"}
            </Button>
          </form>

          <div className="flex items-start gap-2.5 rounded-lg border border-border/70 bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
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
