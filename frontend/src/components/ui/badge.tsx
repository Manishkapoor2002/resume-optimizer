import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium backdrop-blur-md transition-[background-color,border-color,color] duration-150",
  {
    variants: {
      variant: {
        default:
          "border-primary/25 bg-primary/10 text-primary dark:border-primary/30 dark:bg-primary/20 dark:text-primary",
        secondary:
          "border-border/70 bg-white/65 text-secondary-foreground dark:border-white/10 dark:bg-white/[0.08]",
        outline: "border-border/80 bg-transparent text-foreground",
        success:
          "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-300",
        warning:
          "border-amber-500/30 bg-amber-500/[0.12] text-amber-800 dark:border-amber-400/30 dark:bg-amber-400/15 dark:text-amber-300",
        destructive:
          "border-red-500/25 bg-red-500/10 text-red-700 dark:border-red-400/25 dark:bg-red-500/15 dark:text-red-300",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}
