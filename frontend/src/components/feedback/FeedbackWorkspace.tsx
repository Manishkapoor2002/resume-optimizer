import * as React from "react";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Edit3,
  MessageSquarePlus,
  SkipForward,
  Sparkles,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  FeedbackQuestion,
  ImprovementProposal,
  ProposalDecisionInput,
  QuestionAnswerInput,
  ResumeFeedback,
} from "@/types/api";

interface FeedbackWorkspaceProps {
  feedback: ResumeFeedback | null;
  busy: boolean;
  onGenerateQuestions: (followUp: boolean) => void;
  onSaveAnswers: (answers: QuestionAnswerInput[], thenGenerateProposals?: boolean) => void;
  onGenerateProposals: () => void;
  onSaveDecisions: (decisions: ProposalDecisionInput[]) => void;
}

export function FeedbackWorkspace({
  feedback,
  busy,
  onGenerateQuestions,
  onSaveAnswers,
  onGenerateProposals,
  onSaveDecisions,
}: FeedbackWorkspaceProps) {
  const [questionDrafts, setQuestionDrafts] = React.useState<FeedbackQuestion[]>([]);
  const [proposalDrafts, setProposalDrafts] = React.useState<ImprovementProposal[]>([]);
  const [editingProposalId, setEditingProposalId] = React.useState<string | null>(null);
  const [showEnrichedProfile, setShowEnrichedProfile] = React.useState(false);

  React.useEffect(() => {
    setQuestionDrafts(feedback?.questions ?? []);
    setProposalDrafts(feedback?.proposals ?? []);
  }, [feedback]);

  const updateQuestion = (id: string, patch: Partial<FeedbackQuestion>) => {
    setQuestionDrafts((prev) => prev.map((q) => (q.id === id ? { ...q, ...patch } : q)));
  };

  const updateProposal = (id: string, patch: Partial<ImprovementProposal>) => {
    setProposalDrafts((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)));
  };

  const toAnswerInputs = (): QuestionAnswerInput[] =>
    questionDrafts.map((q) => {
      const hasAnswer = Boolean(q.answer && q.answer.trim());
      const resolvedStatus =
        q.status === "skipped" ? "skipped" : hasAnswer ? "answered" : "pending";
      return {
        id: q.id,
        answer: resolvedStatus === "answered" ? q.answer!.trim() : null,
        status: resolvedStatus,
      };
    });

  const toDecisionInputs = (): ProposalDecisionInput[] =>
    proposalDrafts.map((p) => ({
      id: p.id,
      status: p.status,
      user_modified_content:
        p.status === "modified" ? (p.user_modified_content ?? p.recommended_content) : null,
    }));

  const counts = React.useMemo(() => {
    return proposalDrafts.reduce(
      (acc, p) => {
        acc[p.status] += 1;
        return acc;
      },
      { approved: 0, modified: 0, rejected: 0, pending: 0 }
    );
  }, [proposalDrafts]);

  return (
    <div className="space-y-6">
      {/* Step A: Guided Q&A */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <MessageSquarePlus className="h-4 w-4 text-primary" />
              Interactive Resume Consultant
            </CardTitle>
            <CardDescription className="mt-1">
              Answer targeted questions about missing context (or skip any question), then review
              improvement proposals.
            </CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => onGenerateQuestions(Boolean(feedback && feedback.questions.length > 0))}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {feedback && feedback.questions.length > 0
                ? "Ask Follow-up Questions"
                : "Generate Questions"}
            </Button>
            {questionDrafts.length === 0 ? (
              <Button size="sm" disabled={busy} onClick={onGenerateProposals}>
                Skip Q&A & Generate Proposals
              </Button>
            ) : null}
          </div>
        </CardHeader>

        {questionDrafts.length > 0 ? (
          <CardContent className="space-y-4">
            {questionDrafts.map((q) => (
              <div key={q.id} className="glass-subtle space-y-2.5 rounded-2xl p-4 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">Batch {q.batch_number}</Badge>
                    <span className="text-xs text-muted-foreground">
                      {q.section} • {q.target_item_id}
                    </span>
                  </div>
                  <Badge
                    variant={
                      q.status === "answered"
                        ? "success"
                        : q.status === "skipped"
                          ? "secondary"
                          : "warning"
                    }
                    className="capitalize"
                  >
                    {q.status}
                  </Badge>
                </div>

                {q.quoted_statement ? (
                  <blockquote className="border-l-2 border-primary/40 pl-2 text-xs italic text-muted-foreground">
                    “{q.quoted_statement}”
                  </blockquote>
                ) : null}

                <p className="font-medium text-foreground">{q.question}</p>
                <p className="text-xs text-muted-foreground">{q.why_it_matters}</p>

                <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                  <textarea
                    rows={2}
                    aria-label={`Answer for ${q.id}`}
                    placeholder="Provide verified details (optional—or click Skip)..."
                    disabled={q.status === "skipped" || busy}
                    value={q.answer ?? ""}
                    onChange={(e) =>
                      updateQuestion(q.id, {
                        answer: e.target.value,
                        status: e.target.value.trim() ? "answered" : "pending",
                      })
                    }
                    className="glass-field w-full rounded-xl p-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20 disabled:opacity-60"
                  />
                  <Button
                    type="button"
                    variant={q.status === "skipped" ? "secondary" : "outline"}
                    size="sm"
                    disabled={busy}
                    onClick={() =>
                      updateQuestion(q.id, {
                        status: q.status === "skipped" ? "pending" : "skipped",
                        answer: q.status === "skipped" ? q.answer : null,
                      })
                    }
                  >
                    <SkipForward className="h-3.5 w-3.5" />
                    {q.status === "skipped" ? "Unskip" : "Skip"}
                  </Button>
                </div>
              </div>
            ))}

            <div className="flex flex-wrap justify-end gap-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => onSaveAnswers(toAnswerInputs(), false)}
              >
                Save Answers
              </Button>
              <Button
                size="sm"
                disabled={busy}
                onClick={() => onSaveAnswers(toAnswerInputs(), true)}
              >
                Save & Generate Proposals
              </Button>
            </div>
          </CardContent>
        ) : null}
      </Card>

      {/* Step B: Proposal Review */}
      {proposalDrafts.length > 0 ? (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="text-base">Improvement Proposals</CardTitle>
              <CardDescription className="mt-1">
                {counts.approved} approved • {counts.modified} modified • {counts.rejected} rejected
                {" • "}
                {counts.pending} pending
              </CardDescription>
            </div>
            <Button size="sm" disabled={busy} onClick={() => onSaveDecisions(toDecisionInputs())}>
              Save Proposal Decisions
            </Button>
          </CardHeader>

          <CardContent className="space-y-4">
            {proposalDrafts.map((prop) => {
              const isEditing = editingProposalId === prop.id || prop.status === "modified";
              return (
                <div key={prop.id} className="space-y-3 rounded-md border p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge
                        variant={prop.priority === "high" ? "destructive" : "secondary"}
                        className="uppercase"
                      >
                        {prop.priority}
                      </Badge>
                      <span className="text-muted-foreground">
                        {prop.section} • {prop.target_item_id}
                      </span>
                    </div>
                    <Badge
                      variant={
                        prop.status === "approved" || prop.status === "modified"
                          ? "success"
                          : prop.status === "rejected"
                            ? "destructive"
                            : "warning"
                      }
                      className="capitalize"
                    >
                      {prop.status}
                    </Badge>
                  </div>

                  <p className="text-muted-foreground">
                    <strong>Problem:</strong> {prop.problem}
                  </p>

                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="glass-subtle rounded-2xl p-3.5">
                      <p className="mb-1 font-semibold text-muted-foreground">Original</p>
                      <p className="text-foreground">{prop.original_content}</p>
                    </div>
                    <div className="rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.08] p-3.5 backdrop-blur-sm dark:border-emerald-400/20 dark:bg-emerald-500/[0.1]">
                      <p className="mb-1 font-semibold text-emerald-800 dark:text-emerald-300">Recommended</p>
                      <p className="text-foreground">{prop.recommended_content}</p>
                    </div>
                  </div>

                  {isEditing ? (
                    <div>
                      <label
                        htmlFor={`modify-${prop.id}`}
                        className="mb-1 block font-semibold text-foreground"
                      >
                        Your Modified Version
                      </label>
                      <textarea
                        id={`modify-${prop.id}`}
                        rows={2}
                        value={prop.user_modified_content ?? prop.recommended_content}
                        onChange={(e) =>
                          updateProposal(prop.id, {
                            status: "modified",
                            user_modified_content: e.target.value,
                          })
                        }
                        className="glass-field w-full rounded-xl p-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                      />
                    </div>
                  ) : null}

                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant={prop.status === "approved" ? "default" : "outline"}
                      disabled={busy}
                      onClick={() => {
                        setEditingProposalId(null);
                        updateProposal(prop.id, {
                          status: "approved",
                          user_modified_content: null,
                        });
                      }}
                    >
                      <Check className="h-3.5 w-3.5" />
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant={prop.status === "modified" ? "default" : "outline"}
                      disabled={busy}
                      onClick={() => {
                        setEditingProposalId(prop.id);
                        updateProposal(prop.id, {
                          status: "modified",
                          user_modified_content:
                            prop.user_modified_content ?? prop.recommended_content,
                        });
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Modify
                    </Button>
                    <Button
                      size="sm"
                      variant={prop.status === "rejected" ? "destructive" : "outline"}
                      disabled={busy}
                      onClick={() => {
                        setEditingProposalId(null);
                        updateProposal(prop.id, {
                          status: "rejected",
                          user_modified_content: null,
                        });
                      }}
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject
                    </Button>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      ) : null}

      {/* Updated Enriched Profile Preview */}
      {feedback?.enriched_profile ? (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between py-4">
            <div>
              <CardTitle className="text-sm">Enriched Candidate Profile</CardTitle>
              <CardDescription className="text-xs">
                Verified Q&A facts merged separately from your untouched original parsed resume.
              </CardDescription>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowEnrichedProfile((prev) => !prev)}
            >
              {showEnrichedProfile ? (
                <>
                  <ChevronUp className="h-4 w-4" /> Hide
                </>
              ) : (
                <>
                  <ChevronDown className="h-4 w-4" /> View Profile
                </>
              )}
            </Button>
          </CardHeader>
          {showEnrichedProfile ? (
            <CardContent className="space-y-3 text-xs">
              {feedback.enriched_profile.professional_summary ? (
                <div>
                  <p className="font-semibold text-foreground">Summary</p>
                  <p className="mt-0.5 text-muted-foreground">
                    {feedback.enriched_profile.professional_summary}
                  </p>
                </div>
              ) : null}
              {feedback.enriched_profile.experience.map((exp) => (
                <div key={exp.id} className="rounded border bg-muted/20 p-2.5">
                  <p className="font-semibold">
                    {exp.job_title} {exp.company ? `— ${exp.company}` : ""}
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-muted-foreground">
                    {[...exp.responsibilities, ...exp.achievements].map((bullet, idx) => (
                      <li key={idx}>{bullet}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </CardContent>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
