import * as React from "react";
import { ArrowLeft, CheckCircle2, Lock } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiClientError, apiClient } from "@/lib/api";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [newPassword, setNewPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<ApiClientError | null>(null);
  const [successMessage, setSuccessMessage] = React.useState<string | null>(null);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!token) {
      setError(
        new ApiClientError(
          {
            code: "MISSING_RESET_TOKEN",
            message: "Reset token is missing. Please request a new password reset link.",
            retryable: false,
            details: {},
          },
          400
        )
      );
      return;
    }
    if (newPassword.length < 10) {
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
    if (newPassword !== confirmPassword) {
      setError(
        new ApiClientError(
          {
            code: "PASSWORD_MISMATCH",
            message: "Passwords do not match.",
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
      const res = await apiClient.resetPassword(token, newPassword);
      setSuccessMessage(res.message);
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError(
          new ApiClientError(
            {
              code: "RESET_FAILED",
              message: "Failed to reset password. Please request a new link.",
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
  };

  return (
    <div className="mx-auto flex min-h-[calc(100vh-14rem)] max-w-md items-center justify-center py-6">
      <Card className="glass-elevated w-full motion-safe:animate-sheet-in">
        <CardHeader>
          <CardTitle className="text-xl">Set New Password</CardTitle>
          <CardDescription>
            Choose a strong password (at least 10 characters). All previous sessions will be signed
            out.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error ? <ErrorBanner message={error.message} code={error.code} /> : null}
          {successMessage ? (
            <div className="space-y-4">
              <div
                role="status"
                className="flex items-start gap-2 rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-900 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                <span>{successMessage}</span>
              </div>
              <Link
                to="/"
                className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full bg-primary px-5 text-sm font-medium text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.28)] transition-[transform,filter] duration-150 ease-apple-spring hover:brightness-105 active:scale-[0.98]"
              >
                <ArrowLeft className="h-4 w-4" />
                Continue to Sign In
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <div className="flex flex-col gap-2">
                <label htmlFor="reset-new-password" className="text-sm font-medium text-foreground">
                  New Password
                </label>
                <Input
                  id="reset-new-password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={10}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 10 characters"
                />
              </div>

              <div className="flex flex-col gap-2">
                <label
                  htmlFor="reset-confirm-password"
                  className="text-sm font-medium text-foreground"
                >
                  Confirm New Password
                </label>
                <Input
                  id="reset-confirm-password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={10}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Repeat new password"
                />
              </div>

              <Button type="submit" className="w-full" disabled={submitting}>
                <Lock className="h-4 w-4" />
                {submitting ? "Updating password..." : "Update Password"}
              </Button>

              <Link
                to="/"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Sign In
              </Link>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
