import * as React from "react";
import { Download, Minimize2, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface PdfViewerModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  pdfUrl: string;
  downloadUrl?: string;
  onDownloadClick?: (event: React.MouseEvent<HTMLAnchorElement>) => void;
}

export function PdfViewerModal({
  open,
  onClose,
  title,
  subtitle,
  pdfUrl,
  downloadUrl,
  onDownloadClick,
}: PdfViewerModalProps) {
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
      className="fixed inset-0 z-50 flex flex-col bg-slate-950/70 p-0 backdrop-blur-lg transition-opacity duration-200 sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="glass-elevated pt-safe pb-safe flex h-full w-full flex-col overflow-hidden rounded-none p-3 sm:rounded-[26px] sm:p-4 motion-safe:animate-sheet-in">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border/60 pb-3 sm:gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="truncate font-display text-base font-semibold text-foreground sm:text-lg">
              {title}
            </h2>
            {subtitle ? (
              <p className="truncate text-xs text-muted-foreground">{subtitle}</p>
            ) : null}
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {downloadUrl ? (
              <a
                href={downloadUrl}
                download
                onClick={onDownloadClick}
                className="inline-flex h-8 items-center gap-1.5 rounded-full bg-primary px-3.5 text-xs font-medium text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.28)] transition-[transform,filter] duration-150 ease-apple-spring hover:brightness-105 active:scale-[0.97]"
              >
                <Download className="h-3.5 w-3.5" />
                Download PDF
              </a>
            ) : null}
            <Button type="button" size="sm" variant="outline" onClick={onClose}>
              <Minimize2 className="h-3.5 w-3.5" />
              Exit Full Screen
            </Button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close full screen preview"
              className="glass-subtle rounded-full p-1.5 text-muted-foreground transition-[transform,color] duration-150 ease-apple-spring hover:text-foreground active:scale-95 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/25"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <iframe
          title={`${title} (Full Screen)`}
          src={pdfUrl}
          className="h-full w-full flex-1 rounded-2xl border border-border/60 bg-white"
        />
      </div>
    </div>
  );
}
