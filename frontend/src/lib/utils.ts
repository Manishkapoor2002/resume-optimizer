import type React from "react";
import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

/** Update optical glasslight specular coordinates without triggering React re-renders. */
export function updateGlassGlint(event: React.MouseEvent<HTMLElement>): void {
  const target = event.currentTarget;
  const rect = target.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const x = Math.round(event.clientX - rect.left);
  const y = Math.round(event.clientY - rect.top);
  target.style.setProperty("--glint-x", `${x}px`);
  target.style.setProperty("--glint-y", `${y}px`);
}
