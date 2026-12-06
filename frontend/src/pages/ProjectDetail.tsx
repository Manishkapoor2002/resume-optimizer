import * as React from "react";
import { ArrowLeft, CheckCircle2, RefreshCw, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { AnalysisDashboard } from "@/components/analysis/AnalysisDashboard";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { PrivacyDisclosureModal } from "@/components/common/PrivacyDisclosureModal";
import { FeedbackWorkspace } from "@/components/feedback/FeedbackWorkspace";
import { FinalEvaluationDashboard } from "@/components/evaluation/FinalEvaluationDashboard";
import { ExportWorkspace } from "@/components/export/ExportWorkspace";
import { JobMatchingWorkspace } from "@/components/jobs/JobMatchingWorkspace";
import { WorkflowStepper } from "@/components/projects/WorkflowStepper";
import { ParsedResumeEditor } from "@/components/resumes/ParsedResumeEditor";
import { ResumePreviewPane } from "@/components/resumes/ResumePreviewPane";
import { ResumeUploadZone } from "@/components/resumes/ResumeUploadZone";
import { ResumeRewriteWorkspace } from "@/components/rewrite/ResumeRewriteWorkspace";
import { ScoringDashboard } from "@/components/scoring/ScoringDashboard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiClientError, apiClient } from "@/lib/api";
import type {
  FinalEvaluationItem,
  GeneratedDocument,
  JobDescription,
  PageSize,
  ParsedResume,
  Project,
  ProposalDecisionInput,
  QuestionAnswerInput,
  RegenerableSection,
  ResumeAnalysis,
  ResumeDocument,
  ResumeFeedback,
  ResumeScore,
  ResumeVersion,
  TemplateId,
  TemplateInfo,
  UnmentionedSkillConfirmation,
} from "@/types/api";

function toApiError(err: unknown, code: string, fallbackMessage: string): ApiClientError {
  if (err instanceof ApiClientError) return err;
  return new ApiClientError({ code, message: fallbackMessage, retryable: true, details: {} }, 0);
}

type PendingAIAction =
  | { type: "parse" }
  | { type: "analysis"; targetRole: string | null; targetSeniority: string | null }
  | { type: "scoring" }
  | { type: "feedback_questions"; followUp: boolean }
  | { type: "feedback_proposals" }
  | { type: "job_analyze"; jobId: string }
  | { type: "rewrite_generate"; jobDescriptionId: string | null }
  | { type: "rewrite_section"; versionId: string; section: RegenerableSection }
  | { type: "final_eval"; exportId: string };

export function ProjectDetail() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = React.useState<Project | null>(null);
  const [document, setDocument] = React.useState<ResumeDocument | null>(null);
  const [analysis, setAnalysis] = React.useState<ResumeAnalysis | null>(null);
  const [score, setScore] = React.useState<ResumeScore | null>(null);
  const [feedback, setFeedback] = React.useState<ResumeFeedback | null>(null);
  const [jobs, setJobs] = React.useState<JobDescription[]>([]);
  const [versions, setVersions] = React.useState<ResumeVersion[]>([]);
  const [templates, setTemplates] = React.useState<TemplateInfo[]>([]);
  const [exportsList, setExportsList] = React.useState<GeneratedDocument[]>([]);
  const [evaluations, setEvaluations] = React.useState<FinalEvaluationItem[]>([]);
  const [previewHtml, setPreviewHtml] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<ApiClientError | null>(null);
  const [actionError, setActionError] = React.useState<ApiClientError | null>(null);
  const [privacyOpen, setPrivacyOpen] = React.useState(false);
  const [pendingAction, setPendingAction] = React.useState<PendingAIAction | null>(null);
  const [acknowledging, setAcknowledging] = React.useState(false);
  const [parsingAi, setParsingAi] = React.useState(false);
  const [runningAnalysis, setRunningAnalysis] = React.useState(false);
  const [runningScoring, setRunningScoring] = React.useState(false);
  const [feedbackBusy, setFeedbackBusy] = React.useState(false);
  const [jobsBusy, setJobsBusy] = React.useState(false);
  const [rewriteBusy, setRewriteBusy] = React.useState(false);
  const [exportBusy, setExportBusy] = React.useState(false);
  const [evalBusy, setEvalBusy] = React.useState(false);
  const [savingParsed, setSavingParsed] = React.useState(false);
  const [saveMessage, setSaveMessage] = React.useState<string | null>(null);
  const [showReplaceUpload, setShowReplaceUpload] = React.useState(false);

  const loadWorkspace = React.useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const projData = await apiClient.getProject(projectId);
      setProject(projData);

      try {
        setDocument(await apiClient.getResume(projectId));
      } catch (docErr) {
        if (docErr instanceof ApiClientError && docErr.code === "DOCUMENT_NOT_FOUND") {
          setDocument(null);
        } else {
          throw docErr;
        }
      }

      try {
        setAnalysis(await apiClient.getAnalysis(projectId));
      } catch (analysisErr) {
        if (analysisErr instanceof ApiClientError && analysisErr.code === "ANALYSIS_NOT_FOUND") {
          setAnalysis(null);
        } else {
          throw analysisErr;
        }
      }

      try {
        setScore(await apiClient.getScore(projectId));
      } catch (scoreErr) {
        if (scoreErr instanceof ApiClientError && scoreErr.code === "SCORE_NOT_FOUND") {
          setScore(null);
        } else {
          throw scoreErr;
        }
      }

      try {
        setFeedback(await apiClient.getFeedback(projectId));
      } catch (fbErr) {
        if (
          fbErr instanceof ApiClientError &&
          (fbErr.code === "FEEDBACK_NOT_FOUND" || fbErr.code === "DOCUMENT_NOT_FOUND")
        ) {
          setFeedback(null);
        } else {
          throw fbErr;
        }
      }

      const jobsResp = await apiClient.listJobs(projectId);
      setJobs(jobsResp.jobs);

      const versionsResp = await apiClient.listVersions(projectId);
      setVersions(versionsResp.versions);

      const [templatesResp, exportsResp, evaluationsResp] = await Promise.all([
        apiClient.listExportTemplates(),
        apiClient.listExports(projectId),
        apiClient.listFinalEvaluations(projectId),
      ]);
      setTemplates(templatesResp.templates);
      setExportsList(exportsResp.exports);
      setEvaluations(evaluationsResp.evaluations);
    } catch (err) {
      setError(toApiError(err, "LOAD_FAILED", "Failed to load project."));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  React.useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const executeAiParse = async (projId: string) => {
    setParsingAi(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setDocument(await apiClient.parseResume(projId, true));
      setProject(await apiClient.getProject(projId));
      setSaveMessage("Resume structured via Gemini AI.");
    } catch (err) {
      setActionError(toApiError(err, "PARSE_FAILED", "AI extraction failed."));
    } finally {
      setParsingAi(false);
    }
  };

  const executeAnalysis = async (
    projId: string,
    targetRole: string | null,
    targetSeniority: string | null
  ) => {
    setRunningAnalysis(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setAnalysis(
        await apiClient.runAnalysis(projId, {
          target_role: targetRole,
          target_seniority: targetSeniority,
        })
      );
      const refreshedProj = await apiClient.getProject(projId);
      setProject(refreshedProj);
      if (refreshedProj.is_score_stale && score) {
        setScore({ ...score, is_stale: true });
      }
      setSaveMessage("Resume analysis completed.");
    } catch (err) {
      setActionError(toApiError(err, "ANALYSIS_FAILED", "Resume analysis failed."));
    } finally {
      setRunningAnalysis(false);
    }
  };

  const executeScoring = async (projId: string) => {
    setRunningScoring(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const result = await apiClient.runScoring(projId);
      setScore(result);
      setProject(await apiClient.getProject(projId));
      setSaveMessage(`Critic evaluation completed: ${result.overall_score}/100.`);
    } catch (err) {
      setActionError(toApiError(err, "SCORING_FAILED", "Resume scoring failed."));
    } finally {
      setRunningScoring(false);
    }
  };

  const executeFeedbackQuestions = async (projId: string, followUp: boolean) => {
    setFeedbackBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const fb = await apiClient.generateFeedbackQuestions(projId, followUp);
      setFeedback(fb);
      setProject(await apiClient.getProject(projId));
      setSaveMessage(`Generated batch ${fb.current_batch} feedback questions.`);
    } catch (err) {
      setActionError(toApiError(err, "FEEDBACK_FAILED", "Question generation failed."));
    } finally {
      setFeedbackBusy(false);
    }
  };

  const executeFeedbackProposals = async (projId: string) => {
    setFeedbackBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setFeedback(await apiClient.generateFeedbackProposals(projId));
      setProject(await apiClient.getProject(projId));
      setSaveMessage("Generated improvement proposals and updated enriched profile.");
    } catch (err) {
      setActionError(toApiError(err, "PROPOSALS_FAILED", "Proposal generation failed."));
    } finally {
      setFeedbackBusy(false);
    }
  };

  const executeJobAnalyze = async (projId: string, jobId: string) => {
    setJobsBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const updated = await apiClient.analyzeJob(projId, jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      setProject(await apiClient.getProject(projId));
      setSaveMessage(`Job alignment evaluated: ${updated.alignment_score ?? 0}/100.`);
    } catch (err) {
      setActionError(toApiError(err, "JD_MATCH_FAILED", "Job matching failed."));
    } finally {
      setJobsBusy(false);
    }
  };

  const executeRewriteGenerate = async (projId: string, jobDescriptionId: string | null) => {
    setRewriteBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const created = await apiClient.generateRewrite(projId, {
        job_description_id: jobDescriptionId,
      });
      setVersions((prev) => [created, ...prev]);
      setProject(await apiClient.getProject(projId));
      setSaveMessage(`Generated resume version v${created.version_number}.`);
    } catch (err) {
      setActionError(toApiError(err, "REWRITE_FAILED", "Resume rewriting failed."));
    } finally {
      setRewriteBusy(false);
    }
  };

  const executeSectionRegenerate = async (
    projId: string,
    versionId: string,
    section: RegenerableSection
  ) => {
    setRewriteBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const created = await apiClient.regenerateVersionSection(projId, versionId, { section });
      setVersions((prev) => [created, ...prev]);
      setSaveMessage(`Regenerated ${section} into v${created.version_number}.`);
    } catch (err) {
      setActionError(toApiError(err, "REGEN_FAILED", "Section regeneration failed."));
    } finally {
      setRewriteBusy(false);
    }
  };

  const executeFinalEvaluation = async (projId: string, exportId: string) => {
    setEvalBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const created = await apiClient.runFinalEvaluation(projId, exportId);
      setEvaluations((prev) => [created, ...prev]);
      setProject(await apiClient.getProject(projId));
      setSaveMessage(`Final PDF evaluation completed: ${created.overall_score}/100.`);
    } catch (err) {
      setActionError(toApiError(err, "FINAL_EVAL_FAILED", "Final PDF evaluation failed."));
    } finally {
      setEvalBusy(false);
    }
  };

  const requirePrivacyThen = (action: PendingAIAction, runner: () => Promise<void>) => {
    if (!project) return;
    if (!project.privacy_acknowledged_at) {
      setPendingAction(action);
      setPrivacyOpen(true);
      return;
    }
    void runner();
  };

  const handleAcknowledgePrivacy = async () => {
    if (!project) return;
    setAcknowledging(true);
    try {
      const updated = await apiClient.acknowledgePrivacy(project.id);
      setProject(updated);
      setPrivacyOpen(false);
      const next = pendingAction;
      setPendingAction(null);
      if (next?.type === "parse") await executeAiParse(updated.id);
      else if (next?.type === "analysis") {
        await executeAnalysis(updated.id, next.targetRole, next.targetSeniority);
      } else if (next?.type === "scoring") await executeScoring(updated.id);
      else if (next?.type === "feedback_questions") {
        await executeFeedbackQuestions(updated.id, next.followUp);
      } else if (next?.type === "feedback_proposals") {
        await executeFeedbackProposals(updated.id);
      } else if (next?.type === "job_analyze") {
        await executeJobAnalyze(updated.id, next.jobId);
      } else if (next?.type === "rewrite_generate") {
        await executeRewriteGenerate(updated.id, next.jobDescriptionId);
      } else if (next?.type === "rewrite_section") {
        await executeSectionRegenerate(updated.id, next.versionId, next.section);
      } else if (next?.type === "final_eval") {
        await executeFinalEvaluation(updated.id, next.exportId);
      }
    } catch (err) {
      setActionError(toApiError(err, "PRIVACY_ACK_FAILED", "Privacy acknowledgment failed."));
    } finally {
      setAcknowledging(false);
    }
  };

  const handleUploaded = async (doc: ResumeDocument) => {
    setDocument(doc);
    setShowReplaceUpload(false);
    setSaveMessage("Resume uploaded and initial text extracted.");
    if (project) {
      setProject(await apiClient.getProject(project.id));
    }
  };

  const handleSaveParsed = async (updated: ParsedResume) => {
    if (!project) return;
    setSavingParsed(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setDocument(await apiClient.updateParsedResume(project.id, updated));
      const refreshedProj = await apiClient.getProject(project.id);
      setProject(refreshedProj);
      if (refreshedProj.is_analysis_stale && analysis) {
        setAnalysis({ ...analysis, is_stale: true });
      }
      if (refreshedProj.is_score_stale && score) {
        setScore({ ...score, is_stale: true });
      }
      setSaveMessage("Extracted resume edits saved.");
    } catch (err) {
      setActionError(toApiError(err, "SAVE_FAILED", "Failed to save edits."));
    } finally {
      setSavingParsed(false);
    }
  };

  const handleSaveAnswers = async (
    answers: QuestionAnswerInput[],
    thenGenerateProposals = false
  ) => {
    if (!project) return;
    setFeedbackBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setFeedback(await apiClient.saveFeedbackAnswers(project.id, answers));
      if (thenGenerateProposals) {
        if (!project.privacy_acknowledged_at) {
          setPendingAction({ type: "feedback_proposals" });
          setPrivacyOpen(true);
          return;
        }
        setFeedback(await apiClient.generateFeedbackProposals(project.id));
        setProject(await apiClient.getProject(project.id));
        setSaveMessage("Answers saved and improvement proposals generated.");
      } else {
        setSaveMessage("Feedback answers saved.");
      }
    } catch (err) {
      setActionError(toApiError(err, "SAVE_ANSWERS_FAILED", "Failed to save answers."));
    } finally {
      setFeedbackBusy(false);
    }
  };

  const handleSaveProposalDecisions = async (decisions: ProposalDecisionInput[]) => {
    if (!project) return;
    setFeedbackBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      setFeedback(await apiClient.saveProposalDecisions(project.id, decisions));
      setSaveMessage("Proposal decisions saved.");
    } catch (err) {
      setActionError(toApiError(err, "DECISIONS_FAILED", "Failed to save decisions."));
    } finally {
      setFeedbackBusy(false);
    }
  };

  const handleCreatePastedJob = async (payload: {
    title: string | null;
    company: string | null;
    raw_text: string;
  }): Promise<JobDescription | null> => {
    if (!project) return null;
    setJobsBusy(true);
    setActionError(null);
    try {
      const created = await apiClient.createPastedJob(project.id, payload);
      setJobs((prev) => [created, ...prev]);
      return created;
    } catch (err) {
      setActionError(toApiError(err, "JD_CREATE_FAILED", "Failed to save JD."));
      return null;
    } finally {
      setJobsBusy(false);
    }
  };

  const handleUploadJobFile = async (
    file: File,
    title: string | null,
    company: string | null
  ): Promise<JobDescription | null> => {
    if (!project) return null;
    setJobsBusy(true);
    setActionError(null);
    try {
      const created = await apiClient.uploadJobFile(project.id, file, title, company);
      setJobs((prev) => [created, ...prev]);
      return created;
    } catch (err) {
      setActionError(toApiError(err, "JD_UPLOAD_FAILED", "Failed to upload JD."));
      return null;
    } finally {
      setJobsBusy(false);
    }
  };

  const handleSaveJobConfirmations = async (
    jobId: string,
    confirmations: UnmentionedSkillConfirmation[]
  ) => {
    if (!project) return;
    setJobsBusy(true);
    setActionError(null);
    try {
      const updated = await apiClient.saveJobConfirmations(project.id, jobId, confirmations);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      setSaveMessage("Saved skill confirmations for job tailoring.");
    } catch (err) {
      setActionError(toApiError(err, "JD_CONFIRM_FAILED", "Failed to save skill confirmations."));
    } finally {
      setJobsBusy(false);
    }
  };

  const handleDeleteJob = async (jobId: string) => {
    if (!project) return;
    setJobsBusy(true);
    setActionError(null);
    try {
      await apiClient.deleteJob(project.id, jobId);
      setJobs((prev) => prev.filter((j) => j.id !== jobId));
    } catch (err) {
      setActionError(toApiError(err, "JD_DELETE_FAILED", "Failed to delete JD."));
    } finally {
      setJobsBusy(false);
    }
  };

  const handleSaveVersionMarkdown = async (versionId: string, markdown: string) => {
    if (!project) return;
    setRewriteBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const updated = await apiClient.updateVersionContent(project.id, versionId, {
        mode: "markdown",
        markdown_content: markdown,
      });
      setVersions((prev) => prev.map((v) => (v.id === versionId ? updated : v)));
      setSaveMessage("Markdown edits synced and saved (approval reset to draft).");
    } catch (err) {
      setActionError(toApiError(err, "VERSION_SAVE_FAILED", "Failed to save Markdown."));
    } finally {
      setRewriteBusy(false);
    }
  };

  const handleSaveVersionStructured = async (versionId: string, structured: ParsedResume) => {
    if (!project) return;
    setRewriteBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const updated = await apiClient.updateVersionContent(project.id, versionId, {
        mode: "structured",
        structured_json: structured,
      });
      setVersions((prev) => prev.map((v) => (v.id === versionId ? updated : v)));
      setSaveMessage("Structured edits synced and saved (approval reset to draft).");
    } catch (err) {
      setActionError(toApiError(err, "VERSION_SAVE_FAILED", "Failed to save structured edits."));
    } finally {
      setRewriteBusy(false);
    }
  };

  const handleRestoreVersion = async (versionId: string) => {
    if (!project) return;
    setRewriteBusy(true);
    setActionError(null);
    try {
      const restored = await apiClient.restoreVersion(project.id, versionId);
      setVersions((prev) => [restored, ...prev]);
      setSaveMessage(`Restored as draft v${restored.version_number}.`);
    } catch (err) {
      setActionError(toApiError(err, "RESTORE_FAILED", "Failed to restore version."));
    } finally {
      setRewriteBusy(false);
    }
  };

  const handlePreviewExportHtml = async ({
    versionId,
    templateId,
    pageSize,
    atsMode,
  }: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
  }) => {
    if (!project) return;
    setActionError(null);
    try {
      const resp = await apiClient.previewExportHtml(project.id, {
        version_id: versionId,
        template_id: templateId,
        page_size: pageSize,
        ats_mode: atsMode,
      });
      setPreviewHtml(resp.html_content);
    } catch (err) {
      setActionError(toApiError(err, "EXPORT_PREVIEW_FAILED", "Failed to render HTML preview."));
    }
  };

  const handleGeneratePdfExport = async ({
    versionId,
    templateId,
    pageSize,
    atsMode,
  }: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
  }) => {
    if (!project) return;
    setExportBusy(true);
    setActionError(null);
    setSaveMessage(null);
    try {
      const created = await apiClient.generatePdfExport(project.id, {
        version_id: versionId,
        template_id: templateId,
        page_size: pageSize,
        ats_mode: atsMode,
      });
      setExportsList((prev) => [created, ...prev]);
      setProject(await apiClient.getProject(project.id));
      setSaveMessage(
        `Generated ${templateId.replace(/_/g, " ")} PDF (${pageSize.toUpperCase()}) — QA: ${created.qa_status.toUpperCase()}.`
      );
    } catch (err) {
      setActionError(toApiError(err, "PDF_EXPORT_FAILED", "Failed to generate PDF export."));
    } finally {
      setExportBusy(false);
    }
  };

  const handleApproveVersion = async (versionId: string) => {
    if (!project) return;
    setRewriteBusy(true);
    setActionError(null);
    try {
      const approved = await apiClient.approveVersion(project.id, versionId);
      setVersions((prev) => prev.map((v) => (v.id === versionId ? approved : v)));
      setSaveMessage(`Version v${approved.version_number} approved for PDF export.`);
      void handlePreviewExportHtml({
        versionId: approved.id,
        templateId: "classic_professional",
        pageSize: "letter",
        atsMode: true,
      });
    } catch (err) {
      setActionError(toApiError(err, "APPROVE_FAILED", "Failed to approve version."));
    } finally {
      setRewriteBusy(false);
    }
  };

  if (loading) {
    return <LoadingSpinner label="Loading workspace..." />;
  }

  if (error || !project) {
    return (
      <div className="space-y-4">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
          <ArrowLeft className="h-4 w-4" />
          Back to Projects
        </Link>
        <ErrorBanner
          code={error?.code}
          message={error?.message ?? "Project not found."}
          retryable={error?.retryable}
          onRetry={loadWorkspace}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6 motion-safe:animate-fade-up">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/"
            className="glass-subtle inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Projects
          </Link>
          <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight text-foreground">
            {project.title}
          </h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {project.target_role ? `Target role: ${project.target_role}` : "No target role specified"}
            {project.target_seniority ? ` • ${project.target_seniority}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {document ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowReplaceUpload((prev) => !prev)}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {showReplaceUpload ? "Cancel Replace" : "Upload New File"}
            </Button>
          ) : null}
          {project.privacy_acknowledged_at ? (
            <Badge variant="success" className="gap-1 px-3 py-1">
              <CheckCircle2 className="h-3.5 w-3.5" />
              AI Privacy Acknowledged
            </Badge>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setPrivacyOpen(true)}>
              <ShieldCheck className="h-4 w-4" />
              Review AI Data Disclosure
            </Button>
          )}
        </div>
      </div>

      <WorkflowStepper
        currentStage={project.current_stage}
        isAnalysisStale={project.is_analysis_stale}
        isScoreStale={project.is_score_stale}
      />

      {document && document.parsed_json ? (
        <nav
          aria-label="Workspace sections"
          className="glass-surface flex flex-wrap items-center gap-1.5 rounded-full px-3 py-2"
        >
          {[
            { id: "review-workspace", label: "Review" },
            { id: "analysis-workspace", label: "Analysis" },
            { id: "scoring-workspace", label: "Score" },
            { id: "feedback-workspace", label: "Feedback" },
            { id: "jobs-workspace", label: "Job Match" },
            { id: "rewrite-workspace", label: "Rewrite" },
            { id: "export-workspace", label: "Export PDF" },
            { id: "evaluation-workspace", label: "Final Eval" },
          ].map((section) => (
            <a
              key={section.id}
              href={`#${section.id}`}
              className="rounded-full px-3 py-1 text-xs font-medium text-muted-foreground transition-[background-color,color] duration-150 hover:bg-primary/10 hover:text-primary"
            >
              {section.label}
            </a>
          ))}
        </nav>
      ) : null}

      {actionError ? (
        <ErrorBanner
          code={actionError.code}
          message={actionError.message}
          retryable={actionError.retryable}
          onDismiss={() => setActionError(null)}
        />
      ) : null}

      {saveMessage ? (
        <div
          role="status"
          className="rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-900 backdrop-blur-md motion-safe:animate-fade-up dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
        >
          {saveMessage}
        </div>
      ) : null}

      {!document || showReplaceUpload ? (
        <Card>
          <CardHeader>
            <CardTitle>Upload Resume</CardTitle>
            <CardDescription>
              Upload your existing resume to extract text and review its structured fields.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ResumeUploadZone projectId={project.id} onUploaded={handleUploaded} />
          </CardContent>
        </Card>
      ) : null}

      {document && document.parsed_json ? (
        <>
          <div id="review-workspace" className="grid gap-6 scroll-mt-24 lg:grid-cols-2">
            <ResumePreviewPane projectId={project.id} document={document} />
            <ParsedResumeEditor
              initialData={document.parsed_json}
              aiNormalized={Boolean(document.processing_metadata?.ai_normalized)}
              saving={savingParsed}
              parsingAi={parsingAi}
              onSave={handleSaveParsed}
              onRunAiParse={() => requirePrivacyThen({ type: "parse" }, () => executeAiParse(project.id))}
            />
          </div>

          <div id="analysis-workspace" className="scroll-mt-24">
            <AnalysisDashboard
              analysis={analysis}
              initialTargetRole={project.target_role}
              initialTargetSeniority={project.target_seniority}
              running={runningAnalysis}
              onRunAnalysis={(targetRole, targetSeniority) =>
                requirePrivacyThen(
                  { type: "analysis", targetRole, targetSeniority },
                  () => executeAnalysis(project.id, targetRole, targetSeniority)
                )
              }
            />
          </div>

          <div id="scoring-workspace" className="scroll-mt-24">
            <ScoringDashboard
              score={score}
              running={runningScoring}
              onRunScoring={() =>
                requirePrivacyThen({ type: "scoring" }, () => executeScoring(project.id))
              }
            />
          </div>

          <div id="feedback-workspace" className="scroll-mt-24">
            <FeedbackWorkspace
              feedback={feedback}
              busy={feedbackBusy}
              onGenerateQuestions={(followUp) =>
                requirePrivacyThen(
                  { type: "feedback_questions", followUp },
                  () => executeFeedbackQuestions(project.id, followUp)
                )
              }
              onSaveAnswers={handleSaveAnswers}
              onGenerateProposals={() =>
                requirePrivacyThen(
                  { type: "feedback_proposals" },
                  () => executeFeedbackProposals(project.id)
                )
              }
              onSaveDecisions={handleSaveProposalDecisions}
            />
          </div>

          <div id="jobs-workspace" className="scroll-mt-24">
            <JobMatchingWorkspace
              jobs={jobs}
              busy={jobsBusy}
              onCreatePastedJob={handleCreatePastedJob}
              onUploadJobFile={handleUploadJobFile}
              onAnalyzeJob={(jobId) =>
                requirePrivacyThen(
                  { type: "job_analyze", jobId },
                  () => executeJobAnalyze(project.id, jobId)
                )
              }
              onSaveConfirmations={handleSaveJobConfirmations}
              onDeleteJob={handleDeleteJob}
            />
          </div>

          <div id="rewrite-workspace" className="scroll-mt-24">
            <ResumeRewriteWorkspace
              versions={versions}
              jobs={jobs}
              busy={rewriteBusy}
              onGenerateRewrite={(jobDescriptionId) =>
                requirePrivacyThen(
                  { type: "rewrite_generate", jobDescriptionId },
                  () => executeRewriteGenerate(project.id, jobDescriptionId)
                )
              }
              onSaveMarkdown={handleSaveVersionMarkdown}
              onSaveStructured={handleSaveVersionStructured}
              onRegenerateSection={(versionId, section) =>
                requirePrivacyThen(
                  { type: "rewrite_section", versionId, section },
                  () => executeSectionRegenerate(project.id, versionId, section)
                )
              }
              onRestoreVersion={handleRestoreVersion}
              onApproveVersion={handleApproveVersion}
            />
          </div>

          <div id="export-workspace" className="scroll-mt-24">
            <ExportWorkspace
              projectId={project.id}
              versions={versions}
              templates={templates}
              exportsList={exportsList}
              busy={exportBusy}
              previewHtml={previewHtml}
              onPreviewHtml={handlePreviewExportHtml}
              onGeneratePdf={handleGeneratePdfExport}
            />
          </div>

          <div id="evaluation-workspace" className="scroll-mt-24">
            <FinalEvaluationDashboard
              exportsList={exportsList}
              evaluations={evaluations}
              busy={evalBusy}
              onRunEvaluation={(exportId) =>
                requirePrivacyThen(
                  { type: "final_eval", exportId },
                  () => executeFinalEvaluation(project.id, exportId)
                )
              }
              onReturnToRewriting={() => {
                window.document
                  .getElementById("rewrite-workspace")
                  ?.scrollIntoView({ behavior: "smooth" });
              }}
              onAdjustTemplate={() => {
                window.document
                  .getElementById("export-workspace")
                  ?.scrollIntoView({ behavior: "smooth" });
              }}
            />
          </div>
        </>
      ) : null}

      <PrivacyDisclosureModal
        open={privacyOpen}
        onClose={() => {
          setPrivacyOpen(false);
          setPendingAction(null);
        }}
        onAcknowledge={handleAcknowledgePrivacy}
        submitting={acknowledging}
      />
    </div>
  );
}
