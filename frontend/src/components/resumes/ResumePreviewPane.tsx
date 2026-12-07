import * as React from "react";
import { FileText, Maximize2 } from "lucide-react";
import { PdfViewerModal } from "@/components/common/PdfViewerModal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAuthenticatedMediaUrl } from "@/lib/useAuthenticatedMediaUrl";
import type { ResumeDocument } from "@/types/api";

interface ResumePreviewPaneProps {
  projectId: string;
  document: ResumeDocument;
}

export function ResumePreviewPane({ projectId, document }: ResumePreviewPaneProps) {
  const isPdf = document.mime_type === "application/pdf";
  const previewUrl = apiClient.getResumePreviewUrl(projectId);
  const resolvedPdfUrl = useAuthenticatedMediaUrl(previewUrl, isPdf);
  const [textPreview, setTextPreview] = React.useState<string>(document.extracted_text ?? "");
  const [fullscreenOpen, setFullscreenOpen] = React.useState(false);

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
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="secondary">{document.extraction_method ?? "extracted"}</Badge>
            {meta ? <Badge variant="outline">{meta.page_count} page(s)</Badge> : null}
            {meta && meta.ocr_pages.length > 0 ? (
              <Badge variant="warning">OCR pages: {meta.ocr_pages.join(", ")}</Badge>
            ) : null}
            {isPdf ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={!resolvedPdfUrl}
                onClick={() => setFullscreenOpen(true)}
                className="h-7 rounded-full px-2.5 text-[11px]"
              >
                <Maximize2 className="h-3 w-3" />
                View Full Screen
              </Button>
            ) : null}
          </div>
        </div>
        <CardDescription>
          {(document.file_size_bytes / 1024).toFixed(1)} KB • {meta?.char_count ?? 0} extracted chars
        </CardDescription>
      </CardHeader>
      <CardContent className="flex-1">
        {meta && meta.warnings.length > 0 ? (
          <div className="mb-3 rounded-2xl border border-amber-500/25 bg-amber-500/[0.1] p-2.5 text-xs text-amber-900 backdrop-blur-sm dark:border-amber-400/25 dark:bg-amber-400/10 dark:text-amber-200">
            {meta.warnings.join(" ")}
          </div>
        ) : null}

        {isPdf ? (
          resolvedPdfUrl ? (
            <>
              <iframe
                title="Uploaded Resume PDF Preview"
                src={resolvedPdfUrl}
                className="h-[640px] w-full rounded-2xl border border-border/70 bg-white/50 dark:bg-black/20"
              />
              <PdfViewerModal
                open={fullscreenOpen}
                onClose={() => setFullscreenOpen(false)}
                title={document.original_filename}
                subtitle={`${(document.file_size_bytes / 1024).toFixed(1)} KB • ${meta?.page_count ?? 1} page(s)`}
                pdfUrl={resolvedPdfUrl}
              />
            </>
          ) : (
            <div className="glass-subtle flex h-[640px] items-center justify-center rounded-2xl text-xs text-muted-foreground">
              Loading PDF preview...
            </div>
          )
        ) : (
          <pre className="glass-subtle h-[640px] overflow-auto whitespace-pre-wrap rounded-2xl p-4 font-mono text-xs leading-relaxed text-foreground">
            {textPreview}
          </pre>
        )}
      </CardContent>
    </Card>
  );
}
