import * as React from "react";
import { cn } from "@/lib/utils";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type = "text", ...props }, ref) => (
    <input
      ref={ref}
      type={type}
      className={cn(
        "flex h-11 w-full rounded-xl border border-input/85 bg-white/75 px-3.5 py-2 text-base text-foreground shadow-[inset_0_1px_2px_rgba(15,23,42,0.04)] backdrop-blur-md transition-[border-color,background-color,box-shadow] duration-200 ease-apple-ease placeholder:text-muted-foreground/75 focus-visible:border-primary focus-visible:bg-white focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20 dark:bg-white/[0.06] dark:shadow-[inset_0_1px_2px_rgba(0,0,0,0.25)] dark:focus-visible:bg-white/[0.09] disabled:cursor-not-allowed disabled:opacity-50 sm:h-10 sm:text-sm",
        className
      )}
      {...props}
    />
  )
);
Input.displayName = "Input";
