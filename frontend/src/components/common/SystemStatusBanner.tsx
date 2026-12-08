import * as React from "react";
import { AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";
import { AuthContext } from "@/context/useAuth";
import type { HealthResponse } from "@/types/api";

interface SystemStatusBannerProps {
  health: HealthResponse | null;
}

export function SystemStatusBanner({ health }: SystemStatusBannerProps) {
  const auth = React.useContext(AuthContext);
  const currentUser = auth?.user ?? null;

  if (!health) return null;
  if (auth && !currentUser) return null;

  const isAdmin = auth ? currentUser?.role === "admin" : true;
  const warnings: string[] = [];
  if (!health.gemini.api_key_configured) {
    warnings.push(
      "Gemini API key is not configured. Add a personal key in Settings or configure backend .env."
    );
  }
  if (isAdmin) {
    if (!health.capabilities.tesseract_available) {
      warnings.push("Tesseract OCR binary not detected (scanned PDF OCR unavailable).");
    }
    if (!health.capabilities.weasyprint_available) {
      warnings.push("WeasyPrint libraries unavailable (PDF generation disabled).");
    }
    if (!health.capabilities.spacy_model_loaded) {
      warnings.push("spaCy English model (en_core_web_sm) is not installed.");
    }
  }

  if (warnings.length === 0) return null;

  return (
    <div className="mx-auto w-full max-w-[1400px] px-4 pt-3 md:px-8">
      <div
        role="status"
        className="rounded-2xl border border-amber-500/30 bg-amber-500/[0.12] px-4 py-2.5 text-xs text-amber-900 backdrop-blur-md dark:border-amber-400/25 dark:bg-amber-400/10 dark:text-amber-200"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <span>
              <strong>System notices:</strong> {warnings.join(" / ")}
            </span>
          </div>
          <Link
            to="/settings"
            className="font-medium underline underline-offset-2 transition-opacity hover:opacity-80"
          >
            Inspect Settings
          </Link>
        </div>
      </div>
    </div>
  );
}
