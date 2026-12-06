import { cn } from "@/lib/utils";

interface LoadingSpinnerProps {
  label?: string;
  className?: string;
}

export function LoadingSpinner({ label = "Loading...", className }: LoadingSpinnerProps) {
  return (
    <div
      className={cn("space-y-4 py-6", className)}
      role="status"
      aria-live="polite"
      aria-label={label}
    >
      <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
        <span>{label}</span>
        <span className="font-mono uppercase tracking-wider text-[11px] opacity-75">Syncing</span>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {[0, 1, 2].map((slot) => (
          <div
            key={slot}
            className="relative overflow-hidden rounded-xl border border-border/70 bg-card p-5"
          >
            <div className="h-4 w-2/3 rounded bg-muted" />
            <div className="mt-3 h-3 w-1/2 rounded bg-muted/80" />
            <div className="mt-6 flex items-center justify-between">
              <div className="h-3 w-20 rounded bg-muted" />
              <div className="h-6 w-16 rounded-full bg-muted/80" />
            </div>
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/30 to-transparent motion-safe:animate-shimmer dark:via-white/5"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
