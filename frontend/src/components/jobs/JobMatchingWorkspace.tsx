import * as React from "react";
import { Briefcase, FileUp, Play, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type {
  JobDescription,
  RequirementMatchStatus,
  UnmentionedSkillConfirmation,
} from "@/types/api";

interface JobMatchingWorkspaceProps {
  jobs: JobDescription[];
  busy: boolean;
  onCreatePastedJob: (payload: {
    title: string | null;
    company: string | null;
    raw_text: string;
  }) => Promise<JobDescription | null>;
  onUploadJobFile: (file: File, title: string | null, company: string | null) => Promise<JobDescription | null>;
  onAnalyzeJob: (jobId: string) => void;
  onSaveConfirmations: (jobId: string, confirmations: UnmentionedSkillConfirmation[]) => void;
  onDeleteJob: (jobId: string) => void;
}

const STATUS_BADGE_MAP: Record<
  RequirementMatchStatus,
  { label: string; variant: "success" | "warning" | "secondary" | "destructive" }
> = {
  strong_match: { label: "Strong Match", variant: "success" },
  partial_match: { label: "Partial Match", variant: "warning" },
  not_demonstrated: { label: "Not Demonstrated", variant: "secondary" },
  explicitly_missing: { label: "Explicitly Missing", variant: "destructive" },
};

export function JobMatchingWorkspace({
  jobs,
  busy,
  onCreatePastedJob,
  onUploadJobFile,
  onAnalyzeJob,
  onSaveConfirmations,
  onDeleteJob,
}: JobMatchingWorkspaceProps) {
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const [selectedJobId, setSelectedJobId] = React.useState<string | null>(jobs[0]?.id ?? null);
  const [title, setTitle] = React.useState("");
  const [company, setCompany] = React.useState("");
  const [rawText, setRawText] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState<RequirementMatchStatus | "all">("all");
  const [confirmationDrafts, setConfirmationDrafts] = React.useState<
    Record<string, UnmentionedSkillConfirmation>
  >({});

  React.useEffect(() => {
    if (!selectedJobId && jobs.length > 0) {
      setSelectedJobId(jobs[0].id);
    } else if (selectedJobId && !jobs.some((j) => j.id === selectedJobId)) {
      setSelectedJobId(jobs[0]?.id ?? null);
    }
  }, [jobs, selectedJobId]);

  const selectedJob = React.useMemo(
    () => jobs.find((j) => j.id === selectedJobId) ?? jobs[0] ?? null,
    [jobs, selectedJobId]
  );

  React.useEffect(() => {
    if (!selectedJob?.alignment_report) {
      setConfirmationDrafts({});
      return;
    }
    const map: Record<string, UnmentionedSkillConfirmation> = {};
    for (const req of selectedJob.alignment_report.requirement_matches) {
      if (req.status === "not_demonstrated") {
        const existing = selectedJob.alignment_report.skill_confirmations.find(
          (c) => c.requirement_id === req.id
        );
        map[req.id] = existing ?? {
          requirement_id: req.id,
          requirement: req.requirement,
          decision: "leave_as_gap",
          user_context: null,
        };
      }
    }
    setConfirmationDrafts(map);
  }, [selectedJob]);

  const handlePasteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (rawText.trim().length < 20) return;
    const created = await onCreatePastedJob({
      title: title.trim() || null,
      company: company.trim() || null,
      raw_text: rawText.trim(),
    });
    if (created) {
      setSelectedJobId(created.id);
      setTitle("");
      setCompany("");
      setRawText("");
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const created = await onUploadJobFile(file, title.trim() || null, company.trim() || null);
    if (created) {
      setSelectedJobId(created.id);
      setTitle("");
      setCompany("");
    }
  };

  const report = selectedJob?.alignment_report ?? null;
  const filteredMatches = React.useMemo(() => {
    if (!report) return [];
    if (statusFilter === "all") return report.requirement_matches;
    return report.requirement_matches.filter((m) => m.status === statusFilter);
  }, [report, statusFilter]);

  const unmentionedReqs = React.useMemo(
    () => report?.requirement_matches.filter((m) => m.status === "not_demonstrated") ?? [],
    [report]
  );

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Briefcase className="h-4 w-4 text-primary" />
                Target Job Description Matching (Optional)
              </CardTitle>
              <CardDescription className="mt-1">
                Paste or upload target job descriptions to evaluate verified alignment. Your general
                resume remains strictly separate.
              </CardDescription>
            </div>
            <Badge variant="outline">Optional Stage</Badge>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <form onSubmit={handlePasteSubmit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                aria-label="Job Title"
                placeholder="Job Title (optional)"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
              <Input
                aria-label="Company Name"
                placeholder="Company (optional)"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
              />
            </div>
            <textarea
              rows={4}
              aria-label="Job Description Text"
              placeholder="Paste target job description here (minimum 20 characters)..."
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              className="glass-field w-full rounded-xl p-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" size="sm" disabled={busy || rawText.trim().length < 20}>
                <Plus className="h-3.5 w-3.5" />
                Add Pasted JD
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                aria-label="Upload job description file"
                className="hidden"
                onChange={handleFileChange}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => fileInputRef.current?.click()}
              >
                <FileUp className="h-3.5 w-3.5" />
                Upload JD File (PDF/DOCX/TXT/MD)
              </Button>
            </div>
          </form>

          {jobs.length > 0 ? (
            <div className="flex flex-wrap gap-2 border-t pt-4">
              {jobs.map((job) => (
                <div
                  key={job.id}
                  className={cn(
                    "flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs transition-colors",
                    selectedJob?.id === job.id
                      ? "border-primary/60 bg-primary/10 text-primary"
                      : "glass-subtle text-muted-foreground hover:text-foreground"
                  )}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedJobId(job.id)}
                    className="font-medium text-foreground hover:underline"
                  >
                    {job.title}
                    {job.company ? ` @ ${job.company}` : ""}
                  </button>
                  {job.alignment_score !== null ? (
                    <Badge variant="success">{job.alignment_score}/100</Badge>
                  ) : (
                    <Badge variant="secondary">Unmatched</Badge>
                  )}
                  <button
                    type="button"
                    aria-label={`Delete job ${job.title}`}
                    disabled={busy}
                    onClick={() => onDeleteJob(job.id)}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {selectedJob ? (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-base">
                {selectedJob.title}
                {selectedJob.company ? ` — ${selectedJob.company}` : ""}
              </CardTitle>
              <CardDescription className="mt-0.5 text-xs">
                Source: {selectedJob.source_type} • Alignment measures documented evidence fit, not
                interview probability.
              </CardDescription>
            </div>
            <Button size="sm" disabled={busy} onClick={() => onAnalyzeJob(selectedJob.id)}>
              <Play className="h-3.5 w-3.5" />
              {busy ? "Matching..." : report ? "Re-run JD Match" : "Analyze & Match JD"}
            </Button>
          </CardHeader>

          {report ? (
            <CardContent className="space-y-6 text-xs">
              <div className="grid gap-4 md:grid-cols-5">
                <div className="flex flex-col items-center justify-center rounded-md border bg-muted/20 p-4 text-center">
                  <span className="text-xs text-muted-foreground">Job Alignment Score</span>
                  <span className="mt-1 text-3xl font-bold text-primary">
                    {report.overall_alignment_score}
                  </span>
                  <span className="text-[11px] text-muted-foreground">/ 100</span>
                </div>
                <div className="grid gap-2.5 sm:grid-cols-2 md:col-span-4">
                  {report.categories.map((cat) => (
                    <div key={cat.key} className="rounded-md border p-3">
                      <div className="flex items-center justify-between font-medium">
                        <span>{cat.name}</span>
                        <span className="font-mono">
                          {cat.score}/{cat.max_score}
                        </span>
                      </div>
                      <p className="mt-1 text-muted-foreground">{cat.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Requirement Matches */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-foreground">
                    Requirement Breakdown ({filteredMatches.length})
                  </h3>
                  <div className="flex flex-wrap gap-1">
                    {(
                      ["all", "strong_match", "partial_match", "not_demonstrated", "explicitly_missing"] as const
                    ).map((st) => (
                      <Button
                        key={st}
                        type="button"
                        size="sm"
                        variant={statusFilter === st ? "default" : "outline"}
                        onClick={() => setStatusFilter(st)}
                      >
                        {st === "all" ? "All" : STATUS_BADGE_MAP[st].label}
                      </Button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  {filteredMatches.map((req) => {
                    const badge = STATUS_BADGE_MAP[req.status];
                    return (
                      <div key={req.id} className="rounded-md border p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">{req.requirement}</span>
                          <div className="flex items-center gap-1.5">
                            <Badge variant="outline">{req.importance}</Badge>
                            <Badge variant={badge.variant}>{badge.label}</Badge>
                          </div>
                        </div>
                        {req.evidence.length > 0 ? (
                          <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-muted-foreground">
                            {req.evidence.map((ev, i) => (
                              <li key={i}>{ev}</li>
                            ))}
                          </ul>
                        ) : null}
                        {req.recommendation ? (
                          <p className="mt-1 text-primary">{req.recommendation}</p>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Unmentioned Skill Confirmation */}
              {unmentionedReqs.length > 0 ? (
                <div className="space-y-3 rounded-md border border-blue-200 bg-blue-50/40 p-4 dark:border-blue-900/70 dark:bg-blue-950/30">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-foreground">
                        Confirm Unmentioned Skills (Pre-Rewrite Check)
                      </h3>
                      <p className="text-muted-foreground">
                        Only confirm requirements you genuinely have experience with. Unconfirmed
                        items stay excluded.
                      </p>
                    </div>
                    <Button
                      size="sm"
                      disabled={busy}
                      onClick={() =>
                        onSaveConfirmations(selectedJob.id, Object.values(confirmationDrafts))
                      }
                    >
                      Save Confirmations
                    </Button>
                  </div>

                  {unmentionedReqs.map((req) => {
                    const draft = confirmationDrafts[req.id] ?? {
                      requirement_id: req.id,
                      requirement: req.requirement,
                      decision: "leave_as_gap" as const,
                      user_context: null,
                    };
                    return (
                      <div key={req.id} className="space-y-2 rounded border bg-card p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-foreground">{req.requirement}</span>
                          <div className="flex gap-1.5">
                            <Button
                              size="sm"
                              variant={draft.decision === "confirmed" ? "default" : "outline"}
                              onClick={() =>
                                setConfirmationDrafts((prev) => ({
                                  ...prev,
                                  [req.id]: { ...draft, decision: "confirmed" },
                                }))
                              }
                            >
                              I have this experience
                            </Button>
                            <Button
                              size="sm"
                              variant={draft.decision === "leave_as_gap" ? "secondary" : "outline"}
                              onClick={() =>
                                setConfirmationDrafts((prev) => ({
                                  ...prev,
                                  [req.id]: {
                                    ...draft,
                                    decision: "leave_as_gap",
                                    user_context: null,
                                  },
                                }))
                              }
                            >
                              Leave as gap
                            </Button>
                          </div>
                        </div>
                        {draft.decision === "confirmed" ? (
                          <Input
                            aria-label={`Context for ${req.requirement}`}
                            placeholder="Explain where and how you used this skill..."
                            value={draft.user_context ?? ""}
                            onChange={(e) =>
                              setConfirmationDrafts((prev) => ({
                                ...prev,
                                [req.id]: { ...draft, user_context: e.target.value },
                              }))
                            }
                          />
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              ) : null}
            </CardContent>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
