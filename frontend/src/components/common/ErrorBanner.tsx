import { AlertCircle, RefreshCw, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ErrorBannerProps {
  title?: string;
  message: string;
  code?: string;
  retryable?: boolean;
  onRetry?: () => void;
  onDismiss?: () => void;
}

export function ErrorBanner({
  title = "Something went wrong",
  message,
  code,
  retryable = false,
  onRetry,
  onDismiss,
}: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-red-500/25 bg-red-500/[0.1] px-4 py-3 text-sm text-red-900 shadow-[inset_0_1px_0_rgba(255,255,255,0.4)] backdrop-blur-md motion-safe:animate-fade-up dark:border-red-400/25 dark:bg-red-500/15 dark:text-red-200 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
        <div>
          <p className="font-semibold">
            {title}
            {code ? (
              <span className="ml-2 font-mono text-xs font-normal text-red-700 dark:text-red-300">
                ({code})
              </span>
            ) : null}
          </p>
          <p className="mt-0.5 text-red-800 dark:text-red-200">{message}</p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {retryable && onRetry ? (
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        ) : null}
        {onDismiss ? (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error"
            className="rounded-full p-1 text-red-700 transition-colors hover:bg-red-500/15 dark:text-red-300 dark:hover:bg-red-400/20"
          >
            <X className="h-4 w-4" />
          </button>
        ) : null}
      </div>
    </div>
  );
}
