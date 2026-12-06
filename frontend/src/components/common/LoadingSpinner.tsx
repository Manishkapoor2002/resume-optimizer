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
        <span className="glass-subtle rounded-full px-2.5 py-0.5 font-mono text-[11px] opacity-85">
          Syncing
        </span>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {[0, 1, 2].map((slot) => (
          <div key={slot} className="glass-surface relative overflow-hidden rounded-3xl p-6">
            <div className="h-4 w-2/3 rounded-full bg-foreground/[0.08]" />
            <div className="mt-3 h-3 w-1/2 rounded-full bg-foreground/[0.06]" />
            <div className="mt-7 flex items-center justify-between">
              <div className="h-3 w-20 rounded-full bg-foreground/[0.07]" />
              <div className="h-6 w-16 rounded-full bg-foreground/[0.06]" />
            </div>
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/55 to-transparent motion-safe:animate-shimmer dark:via-white/10"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
