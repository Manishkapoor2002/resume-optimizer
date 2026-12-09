import * as React from "react";
import {
  CheckCircle2,
  FileEdit,
  GitBranch,
  History,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type {
  JobDescription,
  ParsedResume,
  RegenerableSection,
  ResumeVersion,
} from "@/types/api";

interface ResumeRewriteWorkspaceProps {
  versions: ResumeVersion[];
  jobs: JobDescription[];
  busy: boolean;
  onGenerateRewrite: (jobDescriptionId: string | null) => void;
  onSaveMarkdown: (versionId: string, markdown: string) => Promise<void>;
  onSaveStructured: (versionId: string, structured: ParsedResume) => Promise<void>;
  onRegenerateSection: (versionId: string, section: RegenerableSection) => void;
  onRestoreVersion: (versionId: string) => void;
  onApproveVersion: (versionId: string) => void;
}

const REGEN_SECTIONS: { value: RegenerableSection; label: string }[] = [
  { value: "professional_summary", label: "Professional Summary" },
  { value: "skills", label: "Technical Skills" },
  { value: "experience", label: "Experience" },
  { value: "projects", label: "Projects" },
  { value: "education", label: "Education" },
  { value: "certifications", label: "Certifications" },
  { value: "achievements", label: "Achievements" },
];

function renderInlineMarkdownLinks(text: string): React.ReactNode {
  const linkPattern = /\[([^\]]+)\]\(((?:https?:\/\/|mailto:)[^)\s]+)\)/g;
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null = linkPattern.exec(text);
  while (match !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    nodes.push(
      <a
        key={`${match.index}-${match[2]}`}
        href={match[2]}
        target="_blank"
        rel="noopener noreferrer"
        className="text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
      >
        {match[1]}
      </a>
    );
    lastIndex = match.index + match[0].length;
    match = linkPattern.exec(text);
  }
  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes.length > 0 ? nodes : text;
}

function SafeMarkdownPreview({ content }: { content: string }) {
  const lines = content.split("\n");
  return (
    <div className="space-y-1.5 text-xs leading-relaxed text-foreground">
      {lines.map((raw, idx) => {
        const line = raw.trim();
        if (!line) return <div key={idx} className="h-1.5" />;
        if (line.startsWith("# ")) {
          return (
            <h1 key={idx} className="text-lg font-bold text-foreground">
              {line.slice(2)}
            </h1>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h2 key={idx} className="mt-3 border-b pb-0.5 text-sm font-semibold text-primary">
              {line.slice(3)}
            </h2>
          );
        }
        if (line.startsWith("### ")) {
          return (
            <h3 key={idx} className="mt-2 font-semibold text-foreground">
              {line.slice(4)}
            </h3>
          );
        }
        if (line.startsWith("- ")) {
          return (
            <p key={idx} className="pl-3">
              • {renderInlineMarkdownLinks(line.slice(2))}
            </p>
          );
        }
        return (
          <p key={idx} className="text-muted-foreground">
            {renderInlineMarkdownLinks(line)}
          </p>
        );
      })}
    </div>
  );
}

export function ResumeRewriteWorkspace({
  versions,
  jobs,
  busy,
  onGenerateRewrite,
  onSaveMarkdown,
  onSaveStructured,
  onRegenerateSection,
  onRestoreVersion,
  onApproveVersion,
}: ResumeRewriteWorkspaceProps) {
  const [selectedJobId, setSelectedJobId] = React.useState<string>("");
  const [selectedVersionId, setSelectedVersionId] = React.useState<string | null>(
    versions[0]?.id ?? null
  );

  const mostRecentVersion = React.useMemo(
    () => [...versions].sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())[0],
    [versions]
  );

  const formatUpdatedAt = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);
    if (diffMins < 1) return "just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };
  const [editorMode, setEditorMode] = React.useState<"markdown" | "structured">("markdown");
  const [markdownDraft, setMarkdownDraft] = React.useState("");
  const [structuredDraft, setStructuredDraft] = React.useState<ParsedResume | null>(null);
  const [regenSection, setRegenSection] =
    React.useState<RegenerableSection>("professional_summary");

  React.useEffect(() => {
    if (versions.length === 0) {
      setSelectedVersionId(null);
      return;
    }
    if (!selectedVersionId || !versions.some((v) => v.id === selectedVersionId)) {
      // Prefer most recent version when no selection exists
      const mostRecent = [...versions].sort(
        (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
      )[0];
      setSelectedVersionId(mostRecent?.id ?? versions[0].id);
    }
  }, [versions, selectedVersionId]);

  const activeVersion = React.useMemo(
    () => versions.find((v) => v.id === selectedVersionId) ?? versions[0] ?? null,
    [versions, selectedVersionId]
  );

  React.useEffect(() => {
    if (!activeVersion) {
      setMarkdownDraft("");
      setStructuredDraft(null);
      return;
    }
    setMarkdownDraft(activeVersion.markdown_content);
    setStructuredDraft(activeVersion.structured_json);
  }, [activeVersion]);

  const getJobLabel = (jobId: string | null): string => {
    if (!jobId) return "General";
    const job = jobs.find((j) => j.id === jobId);
    return job ? `Tailored: ${job.title}` : "Tailored";
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <FileEdit className="h-4 w-4 text-primary" />
              Complete Resume Rewriting & Editor
            </CardTitle>
            <CardDescription className="mt-1">
              Generate a cohesive general or job-tailored resume, edit in synchronized Markdown or
              structured mode, and approve before PDF export.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Target Resume Mode"
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(e.target.value)}
              className="glass-field h-10 rounded-xl px-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
            >
              <option value="">General Resume (No Job Target)</option>
              {jobs.map((job) => (
                <option key={job.id} value={job.id}>
                  Tailored for: {job.title}
                </option>
              ))}
            </select>
            <Button
              size="sm"
              disabled={busy}
              onClick={() => onGenerateRewrite(selectedJobId || null)}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy ? "Generating..." : "Generate Rewritten Resume"}
            </Button>
          </div>
        </CardHeader>

        {versions.length > 0 ? (
          <CardContent className="flex flex-wrap items-center gap-2 border-t pt-4">
            <span className="flex items-center gap-1 text-xs font-medium text-muted-foreground">
              <History className="h-3.5 w-3.5" /> Versions:
            </span>
            {versions.map((ver) => {
              const isMostRecent = mostRecentVersion?.id === ver.id;
              const isEdited = isMostRecent && ver.approval_status === "draft";
              return (
                <button
                  key={ver.id}
                  type="button"
                  onClick={() => setSelectedVersionId(ver.id)}
                  className={cn(
                    "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs transition-colors",
                    activeVersion?.id === ver.id
                      ? "border-primary/60 bg-primary/10 font-medium text-primary"
                      : "glass-subtle text-muted-foreground hover:text-foreground"
                  )}
                >
                  <span>v{ver.version_number}</span>
                  <Badge variant="outline" className="text-[10px]">
                    {getJobLabel(ver.job_description_id)}
                  </Badge>
                  <Badge
                    variant={ver.approval_status === "approved" ? "success" : "warning"}
                    className="text-[10px] capitalize"
                  >
                    {ver.approval_status}
                  </Badge>
                  {isEdited && (
                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium">
                      ● Edited {formatUpdatedAt(ver.updated_at)}
                    </span>
                  )}
                </button>
              );
            })}
          </CardContent>
        ) : null}
      </Card>

      {activeVersion && structuredDraft ? (
        <>
          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant={editorMode === "markdown" ? "default" : "outline"}
                  onClick={() => setEditorMode("markdown")}
                >
                  Markdown Editor
                </Button>
                <Button
                  size="sm"
                  variant={editorMode === "structured" ? "default" : "outline"}
                  onClick={() => setEditorMode("structured")}
                >
                  Structured Fields
                </Button>
                <div className="flex items-center gap-1.5 pl-2">
                  <select
                    aria-label="Section to regenerate"
                    value={regenSection}
                    onChange={(e) => setRegenSection(e.target.value as RegenerableSection)}
                    className="glass-field h-8 rounded-xl px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                  >
                    {REGEN_SECTIONS.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => onRegenerateSection(activeVersion.id, regenSection)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Regenerate Section
                  </Button>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => onRestoreVersion(activeVersion.id)}
                >
                  <GitBranch className="h-3.5 w-3.5" />
                  Restore as New Draft
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() =>
                    editorMode === "markdown"
                      ? void onSaveMarkdown(activeVersion.id, markdownDraft)
                      : void onSaveStructured(activeVersion.id, structuredDraft)
                  }
                >
                  <Save className="h-3.5 w-3.5" />
                  Save Edits
                </Button>
                <Button
                  size="sm"
                  disabled={busy || activeVersion.approval_status === "approved"}
                  onClick={() => onApproveVersion(activeVersion.id)}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {activeVersion.approval_status === "approved"
                    ? "Approved for PDF"
                    : "Approve Resume for PDF Export"}
                </Button>
              </div>
            </CardHeader>

            <CardContent>
              {editorMode === "markdown" ? (
                <div className="grid gap-4 lg:grid-cols-2">
                  <div>
                    <label
                      htmlFor="rewrite-markdown-editor"
                      className="mb-1.5 block text-xs font-semibold text-foreground"
                    >
                      Editable Canonical Markdown
                    </label>
                    <textarea
                      id="rewrite-markdown-editor"
                      aria-label="Editable Canonical Markdown"
                      rows={20}
                      value={markdownDraft}
                      onChange={(e) => setMarkdownDraft(e.target.value)}
                      className="glass-field w-full rounded-2xl p-3.5 font-mono text-xs leading-relaxed text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                    />
                  </div>
                  <div className="glass-subtle rounded-2xl p-4">
                    <p className="mb-2 text-xs font-semibold text-foreground">Live Preview</p>
                    <div className="max-h-[420px] overflow-auto">
                      <SafeMarkdownPreview content={markdownDraft} />
                    </div>
                  </div>
                </div>
              ) : (
                <div className="space-y-4 text-xs">
                  <div>
                    <label htmlFor="rewrite-summary" className="mb-1 block font-semibold">
                      Professional Summary
                    </label>
                    <textarea
                      id="rewrite-summary"
                      rows={3}
                      value={structuredDraft.professional_summary ?? ""}
                      onChange={(e) =>
                        setStructuredDraft({
                          ...structuredDraft,
                          professional_summary: e.target.value || null,
                        })
                      }
                      className="w-full rounded-md border border-input bg-card p-2.5 text-xs"
                    />
                  </div>
                  <div className="space-y-2">
                    <p className="font-semibold">Experience</p>
                    {structuredDraft.experience.map((exp, idx) => (
                      <div key={exp.id} className="space-y-2 rounded border bg-muted/20 p-3">
                        <div className="grid gap-2 sm:grid-cols-2">
                          <Input
                            value={exp.job_title ?? ""}
                            placeholder="Job Title"
                            onChange={(e) =>
                              setStructuredDraft({
                                ...structuredDraft,
                                experience: structuredDraft.experience.map((item, i) =>
                                  i === idx ? { ...item, job_title: e.target.value || null } : item
                                ),
                              })
                            }
                          />
                          <Input
                            value={exp.company ?? ""}
                            placeholder="Company"
                            onChange={(e) =>
                              setStructuredDraft({
                                ...structuredDraft,
                                experience: structuredDraft.experience.map((item, i) =>
                                  i === idx ? { ...item, company: e.target.value || null } : item
                                ),
                              })
                            }
                          />
                        </div>
                        <textarea
                          rows={3}
                          value={[...exp.responsibilities, ...exp.achievements].join("\n")}
                          onChange={(e) =>
                            setStructuredDraft({
                              ...structuredDraft,
                              experience: structuredDraft.experience.map((item, i) =>
                                i === idx
                                  ? {
                                      ...item,
                                      responsibilities: e.target.value
                                        .split("\n")
                                        .map((s) => s.trim())
                                        .filter(Boolean),
                                      achievements: [],
                                    }
                                  : item
                              ),
                            })
                          }
                          className="w-full rounded-md border border-input bg-card p-2 text-xs"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Change Summary */}
          {activeVersion.change_summary.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Change Summary ({activeVersion.change_summary.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {activeVersion.change_summary.map((chg, idx) => (
                  <div key={idx} className="space-y-2 rounded-md border p-3">
                    <div className="flex items-center justify-between">
                      <Badge variant="outline">
                        {chg.section} • {chg.item_id}
                      </Badge>
                      <span className="text-emerald-700 dark:text-emerald-300">{chg.improvement_achieved}</span>
                    </div>
                    <div className="grid gap-2 md:grid-cols-2">
                      <div className="rounded bg-muted/40 p-2">
                        <span className="font-semibold text-muted-foreground">Original: </span>
                        {chg.original_content}
                      </div>
                      <div className="rounded bg-emerald-50/50 p-2 dark:bg-emerald-950/35">
                        <span className="font-semibold text-emerald-800 dark:text-emerald-300">Revised: </span>
                        {chg.revised_content}
                      </div>
                    </div>
                    <p className="text-muted-foreground">
                      <strong>Reason:</strong> {chg.reason}
                    </p>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
