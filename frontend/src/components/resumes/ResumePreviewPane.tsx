import * as React from "react";
import { FileText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import type { ResumeDocument } from "@/types/api";

interface ResumePreviewPaneProps {
  projectId: string;
  document: ResumeDocument;
}

export function ResumePreviewPane({ projectId, document }: ResumePreviewPaneProps) {
  const isPdf = document.mime_type === "application/pdf";
  const previewUrl = apiClient.getResumePreviewUrl(projectId);
  const [textPreview, setTextPreview] = React.useState<string>(document.extracted_text ?? "");

  React.useEffect(() => {
    setTextPreview(document.extracted_text ?? "");
    if (!isPdf) {
      void apiClient
        .getResumeTextPreview(projectId)
        .then((res) => setTextPreview(res.content))
        .catch(() => setTextPreview(document.extracted_text ?? ""));
    }
  }, [projectId, document, isPdf]);

  const meta = document.processing_metadata;

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <FileText className="h-4 w-4 text-primary" />
            <span className="truncate">{document.original_filename}</span>
          </CardTitle>
          <div className="flex flex-wrap gap-1.5">
            <Badge variant="secondary">{document.extraction_method ?? "extracted"}</Badge>
            {meta ? <Badge variant="outline">{meta.page_count} page(s)</Badge> : null}
            {meta && meta.ocr_pages.length > 0 ? (
              <Badge variant="warning">OCR pages: {meta.ocr_pages.join(", ")}</Badge>
            ) : null}
          </div>
        </div>
        <CardDescription>
          {(document.file_size_bytes / 1024).toFixed(1)} KB • {meta?.char_count ?? 0} extracted chars
        </CardDescription>
      </CardHeader>
      <CardContent className="flex-1">
        {meta && meta.warnings.length > 0 ? (
          <div className="mb-3 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-amber-950/40 dark:text-amber-200">
            {meta.warnings.join(" ")}
          </div>
        ) : null}

        {isPdf ? (
          <iframe
            title="Uploaded Resume PDF Preview"
            src={previewUrl}
            className="h-[640px] w-full rounded-md border bg-muted"
          />
        ) : (
          <pre className="h-[640px] overflow-auto whitespace-pre-wrap rounded-md border bg-muted/40 p-4 font-mono text-xs leading-relaxed text-foreground">
            {textPreview}
          </pre>
        )}
      </CardContent>
    </Card>
  );
}
