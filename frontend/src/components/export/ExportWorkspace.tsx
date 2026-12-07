import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileCheck2,
  FileText,
  Maximize2,
  Printer,
  RefreshCw,
} from "lucide-react";
import { PdfViewerModal } from "@/components/common/PdfViewerModal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAuthenticatedMediaUrl } from "@/lib/useAuthenticatedMediaUrl";
import { cn } from "@/lib/utils";
import type {
  GeneratedDocument,
  PageSize,
  ResumeVersion,
  TemplateId,
  TemplateInfo,
} from "@/types/api";

interface ExportWorkspaceProps {
  projectId: string;
  versions: ResumeVersion[];
  templates: TemplateInfo[];
  exportsList: GeneratedDocument[];
  busy: boolean;
  previewHtml: string | null;
  onPreviewHtml: (params: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
  }) => void;
  onGeneratePdf: (params: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
  }) => void;
}

export function ExportWorkspace({
  projectId,
  versions,
  templates,
  exportsList,
  busy,
  previewHtml,
  onPreviewHtml,
  onGeneratePdf,
}: ExportWorkspaceProps) {
  const approvedVersions = React.useMemo(
    () => versions.filter((v) => v.approval_status === "approved"),
    [versions]
  );

  const defaultVersionId = approvedVersions[0]?.id ?? versions[0]?.id ?? "";
  const [selectedVersionId, setSelectedVersionId] = React.useState<string>(defaultVersionId);
  const [templateId, setTemplateId] = React.useState<TemplateId>("classic_professional");
  const [pageSize, setPageSize] = React.useState<PageSize>("letter");
  const [atsMode, setAtsMode] = React.useState<boolean>(true);
  const [selectedExportId, setSelectedExportId] = React.useState<string | null>(
    exportsList[0]?.id ?? null
  );
  const [fullscreenPdfOpen, setFullscreenPdfOpen] = React.useState(false);

  React.useEffect(() => {
    if (versions.length === 0) {
      setSelectedVersionId("");
      return;
    }
    if (!selectedVersionId || !versions.some((v) => v.id === selectedVersionId)) {
      setSelectedVersionId(approvedVersions[0]?.id ?? versions[0].id);
    }
  }, [versions, approvedVersions, selectedVersionId]);

  React.useEffect(() => {
    if (exportsList.length === 0) {
      setSelectedExportId(null);
      return;
    }
    if (!selectedExportId || !exportsList.some((e) => e.id === selectedExportId)) {
      setSelectedExportId(exportsList[0].id);
    }
  }, [exportsList, selectedExportId]);

  const activeVersion = versions.find((v) => v.id === selectedVersionId) ?? null;
  const activeExport =
    exportsList.find((e) => e.id === selectedExportId) ?? exportsList[0] ?? null;
  const activeExportPdfPreviewUrl = useAuthenticatedMediaUrl(
    activeExport ? apiClient.getExportPdfUrl(projectId, activeExport.id) : null,
    Boolean(activeExport)
  );

  const handleDownloadClick = (
    event: React.MouseEvent<HTMLAnchorElement>,
    url: string,
    fallbackFilename: string
  ) => {
    if (!apiClient.isCrossOrigin()) {
      return;
    }
    event.preventDefault();
    void apiClient.downloadFile(url, fallbackFilename);
  };

  const isApproved = activeVersion?.approval_status === "approved";

  const handleSelectTemplate = (id: TemplateId) => {
    setTemplateId(id);
    if (selectedVersionId) {
      onPreviewHtml({ versionId: selectedVersionId, templateId: id, pageSize, atsMode });
    }
  };

  const handlePageSizeChange = (nextSize: PageSize) => {
    setPageSize(nextSize);
    if (selectedVersionId) {
      onPreviewHtml({ versionId: selectedVersionId, templateId, pageSize: nextSize, atsMode });
    }
  };

  const handleAtsToggle = (nextAts: boolean) => {
    setAtsMode(nextAts);
    if (selectedVersionId) {
      onPreviewHtml({ versionId: selectedVersionId, templateId, pageSize, atsMode: nextAts });
    }
  };

  const handleVersionChange = (nextVerId: string) => {
    setSelectedVersionId(nextVerId);
    if (nextVerId) {
      onPreviewHtml({ versionId: nextVerId, templateId, pageSize, atsMode });
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Printer className="h-4 w-4 text-primary" />
              Resume Design & PDF Export
            </CardTitle>
            <CardDescription className="mt-1">
              Choose an ATS-ready template and page size, preview live layout, and export
              quality-checked PDF and Markdown files.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {activeVersion ? (
              <>
                <a
                  href={apiClient.getVersionDocxUrl(projectId, activeVersion.id, templateId, pageSize)}
                  download={`resume_v${activeVersion.version_number}.docx`}
                  onClick={(e) =>
                    handleDownloadClick(
                      e,
                      apiClient.getVersionDocxUrl(projectId, activeVersion.id, templateId, pageSize),
                      `resume_v${activeVersion.version_number}.docx`
                    )
                  }
                  className="glass-subtle inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-xs font-medium text-foreground transition-[transform,background-color] duration-150 ease-apple-spring hover:bg-white/80 active:scale-[0.97] dark:hover:bg-white/10"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download DOCX
                </a>
                <a
                  href={apiClient.getVersionMarkdownUrl(projectId, activeVersion.id)}
                  download={`resume_v${activeVersion.version_number}.md`}
                  onClick={(e) =>
                    handleDownloadClick(
                      e,
                      apiClient.getVersionMarkdownUrl(projectId, activeVersion.id),
                      `resume_v${activeVersion.version_number}.md`
                    )
                  }
                  className="glass-subtle inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-xs font-medium text-foreground transition-[transform,background-color] duration-150 ease-apple-spring hover:bg-white/80 active:scale-[0.97] dark:hover:bg-white/10"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download Markdown
                </a>
              </>
            ) : null}
            <Button
              size="sm"
              disabled={busy || !selectedVersionId || !isApproved}
              onClick={() =>
                selectedVersionId &&
                onGeneratePdf({
                  versionId: selectedVersionId,
                  templateId,
                  pageSize,
                  atsMode,
                })
              }
            >
              <FileCheck2 className="h-3.5 w-3.5" />
              {busy
                ? "Generating PDF..."
                : exportsList.length > 0
                  ? "Regenerate PDF"
                  : "Generate PDF"}
            </Button>
          </div>
        </CardHeader>

        <CardContent className="space-y-5">
          {versions.length === 0 ? (
            <p className="rounded-md border border-dashed p-4 text-xs text-muted-foreground">
              Generate and approve a rewritten resume version above before exporting a PDF.
            </p>
          ) : (
            <>
              {!isApproved ? (
                <div
                  role="status"
                  className="flex items-center gap-2 rounded-2xl border border-amber-500/25 bg-amber-500/[0.1] px-3.5 py-2.5 text-xs text-amber-900 backdrop-blur-md dark:border-amber-400/25 dark:bg-amber-400/10 dark:text-amber-200"
                >
                  <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                  <span>
                    Selected version v{activeVersion?.version_number} is a <strong>draft</strong>.
                    Click <strong>Approve Resume for PDF Export</strong> in the Rewriting Workspace
                    above to unlock PDF generation.
                  </span>
                </div>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="export-version-select"
                    className="mb-1.5 block text-xs font-semibold text-foreground"
                  >
                    Resume Version
                  </label>
                  <select
                    id="export-version-select"
                    aria-label="Resume Version"
                    value={selectedVersionId}
                    onChange={(e) => handleVersionChange(e.target.value)}
                    className="glass-field h-10 w-full rounded-xl px-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                  >
                    {versions.map((ver) => (
                      <option key={ver.id} value={ver.id}>
                        v{ver.version_number} ({ver.approval_status})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="export-page-size"
                    className="mb-1.5 block text-xs font-semibold text-foreground"
                  >
                    Page Size
                  </label>
                  <select
                    id="export-page-size"
                    aria-label="Page Size"
                    value={pageSize}
                    onChange={(e) => handlePageSizeChange(e.target.value as PageSize)}
                    className="glass-field h-10 w-full rounded-xl px-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                  >
                    <option value="letter">US Letter (8.5 × 11 in)</option>
                    <option value="a4">A4 (210 × 297 mm)</option>
                  </select>
                </div>

                <div className="flex items-end pb-1.5">
                  <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-foreground">
                    <input
                      type="checkbox"
                      aria-label="ATS-Safe Mode"
                      checked={atsMode}
                      onChange={(e) => handleAtsToggle(e.target.checked)}
                      className="h-4 w-4 rounded border-input"
                    />
                    <span>ATS-Safe Linear Layout Mode</span>
                  </label>
                </div>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold text-foreground">Select Template</p>
                <div className="grid gap-3 md:grid-cols-3">
                  {templates.map((tpl) => {
                    const selected = tpl.id === templateId;
                    return (
                      <button
                        key={tpl.id}
                        type="button"
                        onClick={() => handleSelectTemplate(tpl.id)}
                        className={cn(
                          "rounded-2xl border p-3.5 text-left transition-[transform,background-color,border-color,box-shadow] duration-200 ease-apple-spring active:scale-[0.99]",
                          selected
                            ? "border-primary/60 bg-primary/[0.08] ring-2 ring-primary/20 shadow-[inset_0_1px_0_rgba(255,255,255,0.5)] dark:bg-primary/15"
                            : "glass-subtle border-border/60 hover:border-primary/30 hover:bg-white/75 dark:hover:bg-white/[0.08]"
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-foreground">{tpl.name}</span>
                          {tpl.ats_safe_default ? (
                            <Badge variant="secondary" className="text-[10px]">
                              ATS-Safe
                            </Badge>
                          ) : null}
                        </div>
                        <p className="mt-1.5 text-[11px] leading-relaxed text-muted-foreground">
                          {tpl.description}
                        </p>
                        <p className="mt-2 text-[10px] text-primary">{tpl.recommended_for}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-4">
                <span className="text-xs text-muted-foreground">
                  Sandboxed HTML template preview uses auto-escaped structured content.
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy || !selectedVersionId}
                  onClick={() =>
                    selectedVersionId &&
                    onPreviewHtml({
                      versionId: selectedVersionId,
                      templateId,
                      pageSize,
                      atsMode,
                    })
                  }
                >
                  <Eye className="h-3.5 w-3.5" />
                  Refresh Template Preview
                </Button>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {previewHtml || activeExport ? (
        <div className="grid gap-6 lg:grid-cols-2">
          {previewHtml ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">HTML Template Preview</CardTitle>
                <CardDescription>
                  Sandboxed HTML layout ({templateId.replace(/_/g, " ")}, {pageSize.toUpperCase()})
                </CardDescription>
              </CardHeader>
              <CardContent>
                <iframe
                  title="HTML Template Preview"
                  sandbox=""
                  srcDoc={previewHtml}
                  className="h-[520px] w-full rounded-md border bg-white"
                />
              </CardContent>
            </Card>
          ) : null}

          {activeExport ? (
            <Card>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <FileText className="h-4 w-4 text-primary" />
                    Generated PDF & Quality Report
                  </CardTitle>
                  <CardDescription className="mt-1">
                    {activeExport.template_id.replace(/_/g, " ")} •{" "}
                    {activeExport.page_size.toUpperCase()}
                    {activeExport.ats_mode ? " • ATS-Safe" : ""}
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    variant={
                      activeExport.qa_status === "passed"
                        ? "success"
                        : activeExport.qa_status === "warn"
                          ? "warning"
                          : "destructive"
                    }
                    className="uppercase"
                  >
                    QA: {activeExport.qa_status}
                  </Badge>
                  <a
                    href={apiClient.getExportPdfUrl(projectId, activeExport.id, true)}
                    download
                    onClick={(e) =>
                      handleDownloadClick(
                        e,
                        apiClient.getExportPdfUrl(projectId, activeExport.id, true),
                        `resume_${activeExport.template_id}_${activeExport.page_size}.pdf`
                      )
                    }
                    className="inline-flex h-8 items-center gap-1.5 rounded-full bg-primary px-3.5 text-xs font-medium text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.28)] transition-[transform,filter] duration-150 ease-apple-spring hover:brightness-105 active:scale-[0.97]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download PDF
                  </a>
                  <a
                    href={apiClient.getExportDocxUrl(projectId, activeExport.id)}
                    download
                    onClick={(e) =>
                      handleDownloadClick(
                        e,
                        apiClient.getExportDocxUrl(projectId, activeExport.id),
                        `resume_${activeExport.template_id}_${activeExport.page_size}.docx`
                      )
                    }
                    className="glass-subtle inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-xs font-medium text-foreground transition-[transform,background-color] duration-150 ease-apple-spring hover:bg-white/80 active:scale-[0.97] dark:hover:bg-white/10"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download .docx
                  </a>
                  <a
                    href={apiClient.getExportMarkdownUrl(projectId, activeExport.id)}
                    download
                    onClick={(e) =>
                      handleDownloadClick(
                        e,
                        apiClient.getExportMarkdownUrl(projectId, activeExport.id),
                        `resume_${activeExport.template_id}.md`
                      )
                    }
                    className="glass-subtle inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-xs font-medium text-foreground transition-[transform,background-color] duration-150 ease-apple-spring hover:bg-white/80 active:scale-[0.97] dark:hover:bg-white/10"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download .md
                  </a>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                {exportsList.length > 1 ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {exportsList.map((exp, idx) => (
                      <button
                        key={exp.id}
                        type="button"
                        onClick={() => setSelectedExportId(exp.id)}
                        className={cn(
                          "rounded-full border px-3 py-1 text-[11px] transition-colors",
                          exp.id === activeExport.id
                            ? "border-primary/60 bg-primary/10 font-medium text-primary"
                            : "glass-subtle text-muted-foreground hover:text-foreground"
                        )}
                      >
                        Export #{exportsList.length - idx} ({exp.page_size.toUpperCase()})
                      </button>
                    ))}
                  </div>
                ) : null}

                {activeExport.qa_report ? (
                  <div className="glass-subtle space-y-2.5 rounded-2xl p-3.5 text-xs">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">
                        Pages: {activeExport.qa_report.page_count}
                      </Badge>
                      <Badge variant="outline">
                        Text Recall: {(activeExport.qa_report.word_recall_ratio * 100).toFixed(1)}%
                      </Badge>
                      <Badge variant="outline">
                        Fonts Embedded: {activeExport.qa_report.embedded_fonts.length}
                      </Badge>
                      <Badge variant="outline">
                        Overlaps: {activeExport.qa_report.overlapping_blocks_count}
                      </Badge>
                    </div>
                    {activeExport.qa_report.warnings.map((warn, idx) => (
                      <p key={idx} className="flex items-start gap-1.5 text-amber-800 dark:text-amber-300">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
                        <span>{warn}</span>
                      </p>
                    ))}
                    {activeExport.qa_report.errors.map((errMsg, idx) => (
                      <p key={idx} className="text-destructive">
                        {errMsg}
                      </p>
                    ))}
                    {activeExport.qa_report.warnings.length === 0 &&
                    activeExport.qa_report.errors.length === 0 ? (
                      <p className="flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        All automated PDF layout, font embedding, and completeness checks passed.
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {activeExportPdfPreviewUrl ? (
                  <iframe
                    title="Generated PDF Preview"
                    src={activeExportPdfPreviewUrl}
                    className="h-[420px] w-full rounded-2xl border border-border/70 bg-white/50 dark:bg-black/20"
                  />
                ) : (
                  <div className="glass-subtle flex h-[420px] items-center justify-center rounded-2xl text-xs text-muted-foreground">
                    Loading PDF preview...
                  </div>
                )}

                <div className="flex flex-wrap justify-end gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={!activeExportPdfPreviewUrl}
                    onClick={() => setFullscreenPdfOpen(true)}
                  >
                    <Maximize2 className="h-3.5 w-3.5" />
                    View Full Screen
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy || !selectedVersionId || !isApproved}
                    onClick={() =>
                      selectedVersionId &&
                      onGeneratePdf({
                        versionId: selectedVersionId,
                        templateId,
                        pageSize,
                        atsMode,
                      })
                    }
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Regenerate PDF
                  </Button>
                </div>

                {activeExportPdfPreviewUrl ? (
                  <PdfViewerModal
                    open={fullscreenPdfOpen}
                    onClose={() => setFullscreenPdfOpen(false)}
                    title="Generated PDF Preview"
                    subtitle={`${activeExport.template_id.replace(/_/g, " ")} • ${activeExport.page_size.toUpperCase()}`}
                    pdfUrl={activeExportPdfPreviewUrl}
                    downloadUrl={apiClient.getExportPdfUrl(projectId, activeExport.id, true)}
                    onDownloadClick={(e) =>
                      handleDownloadClick(
                        e,
                        apiClient.getExportPdfUrl(projectId, activeExport.id, true),
                        `resume_${activeExport.template_id}_${activeExport.page_size}.pdf`
                      )
                    }
                  />
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
