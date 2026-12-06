import * as React from "react";
import { FileText, Lock, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/context/useAuth";
import { ApiClientError } from "@/lib/api";

type AuthMode = "login" | "register";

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
    <div className="mx-auto flex max-w-md flex-col gap-6 py-10">
      <div className="text-center">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <FileText className="h-6 w-6" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {mode === "login" ? "Sign in to Resume Optimizer" : "Create your account"}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your projects, resumes, and exports are isolated to your account.
        </p>
      </div>

      <Card>
        <CardHeader className="pb-4">
          <div className="grid grid-cols-2 gap-2 rounded-lg bg-muted p-1">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                mode === "login"
                  ? "bg-background text-foreground shadow-sm"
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
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Create Account
            </button>
          </div>
          <CardTitle className="pt-2 text-lg">
            {mode === "login" ? "Welcome back" : "Register new workspace"}
          </CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Authenticate with your email and password."
              : "Minimum 10 characters password recommended."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error ? <ErrorBanner message={error.message} code={error.code} /> : null}
          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {mode === "register" ? (
              <div className="space-y-1.5">
                <label htmlFor="auth-full-name" className="text-sm font-medium text-foreground">
                  Full Name (optional)
                </label>
                <Input
                  id="auth-full-name"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Morgan"
                />
              </div>
            ) : null}

            <div className="space-y-1.5">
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
                placeholder="you@example.com"
              />
            </div>

            <div className="space-y-1.5">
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
            </div>

            <Button type="submit" className="w-full" disabled={submitting}>
              <Lock className="mr-2 h-4 w-4" />
              {submitting
                ? mode === "login"
                  ? "Signing in..."
                  : "Creating account..."
                : mode === "login"
                  ? "Sign In"
                  : "Register Account"}
            </Button>
          </form>

          <div className="flex items-start gap-2 rounded-md border bg-muted/40 p-3 text-xs text-muted-foreground">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
            <span>
              Sessions use HttpOnly cookies with CSRF protection. Resumes are only sent to Gemini
              when you explicitly acknowledge disclosure on a project.
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
