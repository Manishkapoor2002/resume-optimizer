import { AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";
import type { HealthResponse } from "@/types/api";

interface SystemStatusBannerProps {
  health: HealthResponse | null;
}

export function SystemStatusBanner({ health }: SystemStatusBannerProps) {
  if (!health) return null;

  const warnings: string[] = [];
  if (!health.openrouter.api_key_configured) {
    warnings.push("OpenRouter API key is not configured in backend .env (AI features disabled).");
  }
  if (!health.capabilities.tesseract_available) {
    warnings.push("Tesseract OCR binary not detected (scanned PDF OCR unavailable).");
  }
  if (!health.capabilities.weasyprint_available) {
    warnings.push("WeasyPrint libraries unavailable (PDF generation disabled).");
  }
  if (!health.capabilities.spacy_model_loaded) {
    warnings.push("spaCy English model (en_core_web_sm) is not installed.");
  }

  if (warnings.length === 0) return null;

  return (
    <div
      role="status"
      className="border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 sm:px-6"
    >
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
          <span>
            <strong>System notices:</strong> {warnings.join(" • ")}
          </span>
        </div>
        <Link to="/settings" className="font-medium underline hover:text-amber-700">
          Inspect Settings
        </Link>
      </div>
    </div>
  );
}
