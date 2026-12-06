import * as React from "react";
import { FileUp, UploadCloud } from "lucide-react";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { ApiClientError, apiClient } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ResumeDocument } from "@/types/api";

const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"];
const MAX_FILE_BYTES = 10 * 1024 * 1024;

interface ResumeUploadZoneProps {
  projectId: string;
  onUploaded: (doc: ResumeDocument) => void;
}

export function ResumeUploadZone({ projectId, onUploaded }: ResumeUploadZoneProps) {
  const inputRef = React.useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = React.useState(false);
  const [uploading, setUploading] = React.useState(false);
  const [progress, setProgress] = React.useState(0);
  const [error, setError] = React.useState<{ code?: string; message: string; retryable?: boolean } | null>(
    null
  );

  const validateFile = (file: File): string | null => {
    const lower = file.name.toLowerCase();
    const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!hasAllowedExt) {
      return `Unsupported file type. Allowed formats: ${ALLOWED_EXTENSIONS.join(", ")}.`;
    }
    if (file.size === 0) {
      return "Selected file is empty.";
    }
    if (file.size > MAX_FILE_BYTES) {
      return "File exceeds the 10 MB size limit.";
    }
    return null;
  };

  const handleFile = async (file: File) => {
    const validationMsg = validateFile(file);
    if (validationMsg) {
      setError({ code: "CLIENT_VALIDATION_ERROR", message: validationMsg, retryable: false });
      return;
    }

    setError(null);
    setUploading(true);
    setProgress(0);
    try {
      const doc = await apiClient.uploadResume(projectId, file, setProgress);
      onUploaded(doc);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ code: err.code, message: err.message, retryable: err.retryable });
      } else {
        setError({ code: "UPLOAD_FAILED", message: "Resume upload failed.", retryable: true });
      }
    } finally {
      setUploading(false);
    }
  };

  const onInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      void handleFile(file);
    }
    e.target.value = "";
  };

  const onDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      void handleFile(file);
    }
  };

  return (
    <div className="space-y-3">
      {error ? (
        <ErrorBanner
          title="Upload failed"
          code={error.code}
          message={error.message}
          retryable={error.retryable}
          onDismiss={() => setError(null)}
        />
      ) : null}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors",
          isDragging ? "border-primary bg-primary/5" : "border-border bg-card hover:bg-muted/30"
        )}
      >
        <UploadCloud className="h-10 w-10 text-primary" />
        <p className="mt-3 text-sm font-semibold text-foreground">
          Drag and drop your resume here
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          Supports PDF (including scanned PDFs via OCR), DOCX, TXT, and Markdown up to 10 MB.
        </p>

        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,.txt,.md"
          onChange={onInputChange}
          aria-label="Choose resume file"
          className="hidden"
        />

        <Button
          className="mt-4"
          variant="outline"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          <FileUp className="h-4 w-4" />
          {uploading ? `Uploading (${progress}%)...` : "Select Resume File"}
        </Button>

        {uploading ? (
          <div className="mt-4 w-full max-w-xs">
            <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
              <div
                className="h-full bg-primary transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
