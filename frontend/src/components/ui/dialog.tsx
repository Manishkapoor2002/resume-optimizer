import * as React from "react";
import { X, Minimize2, Maximize2, AlertTriangle } from "lucide-react";
import { Button } from "./button";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  fullscreen?: boolean;
  onFullscreenChange?: (fullscreen: boolean) => void;
}

export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  fullscreen = false,
  onFullscreenChange,
}: DialogProps) {
  React.useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/30 p-0 backdrop-blur-md transition-opacity duration-200 dark:bg-black/55 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dialog-title"
      onClick={(event) => {
        if (!fullscreen && event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        className={`
          glass-elevated pb-safe overflow-y-auto transition-all duration-200 ease-apple-spring
          ${
            fullscreen
              ? "max-h-[100dvh] w-full max-w-full rounded-none p-5 sm:max-h-[100dvh] sm:rounded-none sm:p-7"
              : "max-h-[88dvh] w-full max-w-lg rounded-t-[28px] p-5 sm:max-h-[90dvh] sm:rounded-[28px] sm:p-7"
          }
        `}
      >
        <div
          aria-hidden="true"
          className="mx-auto mb-3 h-1 w-10 rounded-full bg-border sm:hidden"
        />
        <div className="mb-5 flex items-center justify-between gap-4 border-b border-border/60 pb-4">
          <div>
            <h2 id="dialog-title" className="font-display text-lg font-semibold text-foreground">
              {title}
            </h2>
            {description ? (
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{description}</p>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            {onFullscreenChange && (
              <button
                type="button"
                onClick={() => onFullscreenChange(!fullscreen)}
                aria-label={fullscreen ? "Exit fullscreen" : "Enter fullscreen"}
                className="glass-subtle rounded-full p-1.5 text-muted-foreground transition-[transform,color,background-color] duration-150 ease-apple-spring hover:text-foreground active:scale-95 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/25"
              >
                {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="glass-subtle rounded-full p-1.5 text-muted-foreground transition-[transform,color,background-color] duration-150 ease-apple-spring hover:text-foreground active:scale-95 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/25"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        {children}
      </div>
    </div>
  );
}

interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  message: string;
  onConfirm: () => void;
  confirmText?: string;
  cancelText?: string;
  variant?: "default" | "destructive";
}

export function ConfirmDialog({
  open,
  onClose,
  title,
  message,
  onConfirm,
  confirmText = "Confirm",
  cancelText = "Cancel",
  variant = "default",
}: ConfirmDialogProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/30 p-4 backdrop-blur-md"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="confirm-title"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="glass-elevated w-full max-w-md rounded-2xl p-6 motion-safe:animate-pop-in">
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400 mt-0.5" />
          <div className="flex-1">
            <h3 id="confirm-title" className="font-display text-lg font-semibold text-foreground">
              {title}
            </h3>
            <p className="mt-2 text-sm text-muted-foreground">{message}</p>
          </div>
        </div>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onClose}>
            {cancelText}
          </Button>
          <Button size="sm" variant={variant} onClick={() => { onConfirm(); onClose(); }}>
            {confirmText}
          </Button>
        </div>
      </div>
    </div>
  );
}
