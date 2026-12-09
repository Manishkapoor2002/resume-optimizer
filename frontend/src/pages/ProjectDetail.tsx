import * as React from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, RefreshCw, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { AnalysisDashboard } from "@/components/analysis/AnalysisDashboard";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { PrivacyDisclosureModal } from "@/components/common/PrivacyDisclosureModal";
import { FeedbackWorkspace } from "@/components/feedback/FeedbackWorkspace";
import { FinalEvaluationDashboard } from "@/components/evaluation/FinalEvaluationDashboard";
import { ExportWorkspace } from "@/components/export/ExportWorkspace";
import { JobMatchingWorkspace } from "@/components/jobs/JobMatchingWorkspace";
import {
  WORKSPACE_SECTIONS,
  defaultSectionForStage,
  type AuditSubTab,
  type TailorSubTab,
  type WorkspaceSectionId,
} from "@/components/projects/workflowSections";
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
import { cn } from "@/lib/utils";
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
  SectionKey,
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
  const [previewPlainText, setPreviewPlainText] = React.useState<string | null>(null);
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
  const [activeSection, setActiveSection] = React.useState<WorkspaceSectionId>("resume");
  const [auditSubTab, setAuditSubTab] = React.useState<AuditSubTab>("analysis");
  const [tailorSubTab, setTailorSubTab] = React.useState<TailorSubTab>("feedback");

  const openSection = React.useCallback((nextSection: WorkspaceSectionId) => {
    setShowReplaceUpload(false);
    setActiveSection(nextSection);
    try {
      if (typeof window !== "undefined" && typeof window.scrollTo === "function") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } catch {
      // Ignore unimplemented scrollTo in test environments
    }
  }, []);

  const handleSelectStepperTarget = React.useCallback(
    (target: WorkspaceSectionId | "upload") => {
      if (target === "upload") {
        setShowReplaceUpload(true);
        return;
      }
      openSection(target);
    },
    [openSection]
  );

  const loadWorkspace = React.useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const [
        projResult,
        docResult,
        analysisResult,
        scoreResult,
        feedbackResult,
        jobsResult,
        versionsResult,
        templatesResult,
        exportsResult,
        evaluationsResult,
      ] = await Promise.allSettled([
        apiClient.getProject(projectId),
        apiClient.getResume(projectId),
        apiClient.getAnalysis(projectId),
        apiClient.getScore(projectId),
        apiClient.getFeedback(projectId),
        apiClient.listJobs(projectId),
        apiClient.listVersions(projectId),
        apiClient.listExportTemplates(),
        apiClient.listExports(projectId),
        apiClient.listFinalEvaluations(projectId),
      ]);

      if (projResult.status === "rejected") {
        throw projResult.reason;
      }
      const projData = projResult.value;
      setProject(projData);
      setActiveSection(defaultSectionForStage(projData.current_stage));
      if (projData.current_stage === "scored") {
        setAuditSubTab("scoring");
      } else if (projData.current_stage === "analyzed") {
        setAuditSubTab("analysis");
      }
      if (projData.current_stage === "jd_matched") {
        setTailorSubTab("jobs");
      } else if (projData.current_stage === "feedback") {
        setTailorSubTab("feedback");
      }

      const unwrapOptional = <T,>(
        res: PromiseSettledResult<T>,
        notFoundCodes: string[]
      ): T | null => {
        if (res.status === "fulfilled") return res.value;
        if (res.reason instanceof ApiClientError && notFoundCodes.includes(res.reason.code)) {
          return null;
        }
        throw res.reason;
      };

      setDocument(unwrapOptional(docResult, ["DOCUMENT_NOT_FOUND"]));
      setAnalysis(unwrapOptional(analysisResult, ["ANALYSIS_NOT_FOUND"]));
      setScore(unwrapOptional(scoreResult, ["SCORE_NOT_FOUND"]));
      setFeedback(unwrapOptional(feedbackResult, ["FEEDBACK_NOT_FOUND", "DOCUMENT_NOT_FOUND"]));

      if (jobsResult.status === "rejected") throw jobsResult.reason;
      setJobs(jobsResult.value.jobs);

      if (versionsResult.status === "rejected") throw versionsResult.reason;
      setVersions(versionsResult.value.versions);

      if (templatesResult.status === "rejected") throw templatesResult.reason;
      setTemplates(templatesResult.value.templates);

      if (exportsResult.status === "rejected") throw exportsResult.reason;
      setExportsList(exportsResult.value.exports);

      if (evaluationsResult.status === "rejected") throw evaluationsResult.reason;
      setEvaluations(evaluationsResult.value.evaluations);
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
    setActiveSection("resume");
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
    sectionOrder,
  }: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
    sectionOrder?: SectionKey[];
  }) => {
    if (!project) return;
    setActionError(null);
    try {
      const resp = await apiClient.previewExportHtml(project.id, {
        version_id: versionId,
        template_id: templateId,
        page_size: pageSize,
        ats_mode: atsMode,
        section_order: sectionOrder,
      });
      setPreviewHtml(resp.html_content);
      setPreviewPlainText(resp.plain_text_preview ?? null);
    } catch (err) {
      setActionError(toApiError(err, "EXPORT_PREVIEW_FAILED", "Failed to render HTML preview."));
    }
  };

  const handleGeneratePdfExport = async ({
    versionId,
    templateId,
    pageSize,
    atsMode,
    sectionOrder,
  }: {
    versionId: string;
    templateId: TemplateId;
    pageSize: PageSize;
    atsMode: boolean;
    sectionOrder?: SectionKey[];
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
        section_order: sectionOrder,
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

  const currentSectionIndex = WORKSPACE_SECTIONS.findIndex((s) => s.id === activeSection);
  const safeSectionIndex = currentSectionIndex >= 0 ? currentSectionIndex : 0;
  const currentSection = WORKSPACE_SECTIONS[safeSectionIndex];
  const prevSection = safeSectionIndex > 0 ? WORKSPACE_SECTIONS[safeSectionIndex - 1] : null;
  const nextSection =
    safeSectionIndex < WORKSPACE_SECTIONS.length - 1
      ? WORKSPACE_SECTIONS[safeSectionIndex + 1]
      : null;

  const hasApprovedVersion = versions.some((v) => v.approval_status === "approved");
  const hasDraftOnly = versions.length > 0 && !hasApprovedVersion;
  const completedPhases: Partial<Record<WorkspaceSectionId, boolean>> = {
    resume: Boolean(document?.parsed_json),
    audit: Boolean(analysis) && Boolean(score),
    tailor: Boolean(feedback) || jobs.some((j) => j.alignment_score !== null),
    rewrite: hasApprovedVersion,
    export: exportsList.length > 0,
  };

  const phaseGuidance: Record<WorkspaceSectionId, string> = {
    resume: "Verify your extracted resume details or normalize with AI before running the audit.",
    audit:
      !analysis
        ? "Run Analysis first to inspect gaps and strengths, then switch to ATS Score."
        : !score
          ? "Analysis complete — switch to ATS Score to get your deterministic + rubric score."
          : "Audit complete. Continue to Tailor to improve weak spots or match a job.",
    tailor:
      "Answer AI feedback questions to strengthen your bullets, or optionally match a target job description.",
    rewrite:
      versions.length === 0
        ? "Generate your rewritten resume version, edit if needed, then approve it for export."
        : hasDraftOnly
          ? "Review your latest draft and click Approve Resume for PDF Export to unlock PDF generation."
          : "Version approved! Continue to Export to pick an ATS template and download your PDF.",
    export:
      "Pick an ATS-safe template, customize section order, preview Visual & ATS Text, and run Final Verification.",
  };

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
        hasDraftOnly={hasDraftOnly}
        rewriteBusy={rewriteBusy}
        activeSection={showReplaceUpload || !document ? "upload" : activeSection}
        hasDocument={Boolean(document?.parsed_json)}
        completedPhases={completedPhases}
        onSelectSection={handleSelectStepperTarget}
      />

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
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-900 backdrop-blur-md motion-safe:animate-fade-up dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-200"
        >
          <span>{saveMessage}</span>
          {document?.parsed_json && !showReplaceUpload && nextSection ? (
            <Button
              size="sm"
              variant="outline"
              disabled={rewriteBusy && currentSection.id === "rewrite"}
              onClick={() => openSection(nextSection.id)}
              className="h-7 px-3 text-xs"
            >
              {currentSection.nextCta}
              <ArrowRight className="h-3 w-3" />
            </Button>
          ) : null}
        </div>
      ) : null}

      {!document || !document.parsed_json || showReplaceUpload ? (
        <section aria-label="Upload Resume" className="motion-safe:animate-fade-up">
          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Upload Resume</CardTitle>
                <CardDescription>
                  Upload your existing resume to extract text and review its structured fields.
                </CardDescription>
              </div>
              {showReplaceUpload && document?.parsed_json ? (
                <Button variant="outline" size="sm" onClick={() => setShowReplaceUpload(false)}>
                  Back to {currentSection.label}
                </Button>
              ) : null}
            </CardHeader>
            <CardContent>
              <ResumeUploadZone projectId={project.id} onUploaded={handleUploaded} />
            </CardContent>
          </Card>
        </section>
      ) : (
        <section
          key={activeSection}
          aria-label={currentSection.label}
          className="space-y-6 motion-safe:animate-fade-up"
        >
          <div className="glass-subtle flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border/60 px-4 py-2.5 text-xs text-muted-foreground">
            <span>
              <strong className="font-semibold text-foreground">
                {currentSection.stepNumber}. {currentSection.label}:
              </strong>{" "}
              {phaseGuidance[activeSection]}
            </span>
          </div>

          {activeSection === "resume" ? (
            <div id="review-workspace" className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-5 lg:sticky lg:top-20 lg:self-start">
                <ResumePreviewPane projectId={project.id} document={document} />
              </div>
              <div className="lg:col-span-7">
                <ParsedResumeEditor
                  initialData={document.parsed_json}
                  aiNormalized={Boolean(document.processing_metadata?.ai_normalized)}
                  saving={savingParsed}
                  parsingAi={parsingAi}
                  onSave={handleSaveParsed}
                  onRunAiParse={() =>
                    requirePrivacyThen({ type: "parse" }, () => executeAiParse(project.id))
                  }
                />
              </div>
            </div>
          ) : null}

          {activeSection === "audit" ? (
            <div id="audit-workspace" className="space-y-4">
              <div
                role="tablist"
                aria-label="Audit views"
                className="glass-surface inline-flex flex-wrap items-center gap-1 rounded-full p-1"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={auditSubTab === "analysis"}
                  onClick={() => setAuditSubTab("analysis")}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors",
                    auditSubTab === "analysis"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <span>Findings & Analysis</span>
                  {analysis ? (
                    <CheckCircle2 className="h-3 w-3 opacity-85" />
                  ) : null}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={auditSubTab === "scoring"}
                  onClick={() => setAuditSubTab("scoring")}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors",
                    auditSubTab === "scoring"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <span>ATS Score</span>
                  {score ? (
                    <span className="font-mono text-[10px] opacity-85">
                      ({Math.round(score.overall_score)}/100)
                    </span>
                  ) : null}
                </button>
              </div>

              {auditSubTab === "analysis" ? (
                <div id="analysis-workspace">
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
              ) : (
                <div id="scoring-workspace">
                  <ScoringDashboard
                    score={score}
                    running={runningScoring}
                    onRunScoring={() =>
                      requirePrivacyThen({ type: "scoring" }, () => executeScoring(project.id))
                    }
                  />
                </div>
              )}
            </div>
          ) : null}

          {activeSection === "tailor" ? (
            <div id="tailor-workspace" className="space-y-4">
              <div
                role="tablist"
                aria-label="Tailor views"
                className="glass-surface inline-flex flex-wrap items-center gap-1 rounded-full p-1"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={tailorSubTab === "feedback"}
                  onClick={() => setTailorSubTab("feedback")}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors",
                    tailorSubTab === "feedback"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <span>AI Feedback & Q&A</span>
                  {feedback ? <CheckCircle2 className="h-3 w-3 opacity-85" /> : null}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={tailorSubTab === "jobs"}
                  onClick={() => setTailorSubTab("jobs")}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors",
                    tailorSubTab === "jobs"
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <span>Job Match</span>
                  <span className="text-[10px] opacity-75">(Optional)</span>
                </button>
              </div>

              {tailorSubTab === "feedback" ? (
                <div id="feedback-workspace">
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
              ) : (
                <div id="jobs-workspace">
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
              )}
            </div>
          ) : null}

          {activeSection === "rewrite" ? (
            <div id="rewrite-workspace">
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
          ) : null}

          {activeSection === "export" ? (
            <div id="export-workspace" className="space-y-6">
              <ExportWorkspace
                projectId={project.id}
                versions={versions}
                templates={templates}
                exportsList={exportsList}
                busy={exportBusy}
                previewHtml={previewHtml}
                previewPlainText={previewPlainText}
                onPreviewHtml={handlePreviewExportHtml}
                onGeneratePdf={handleGeneratePdfExport}
                onGoToRewrite={() => openSection("rewrite")}
                onApproveVersion={handleApproveVersion}
              />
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
                onReturnToRewriting={() => openSection("rewrite")}
                onAdjustTemplate={() => openSection("export")}
              />
            </div>
          ) : null}

          {/* Section Step Progression Bar */}
          <div className="glass-surface flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
            <div className="flex items-center gap-2">
              {prevSection ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => openSection(prevSection.id)}
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Previous: {prevSection.label}
                </Button>
              ) : (
                <span className="text-xs font-medium text-muted-foreground">
                  Step {safeSectionIndex + 1} of {WORKSPACE_SECTIONS.length} — {currentSection.label}
                </span>
              )}
            </div>

            {prevSection ? (
              <span className="hidden text-xs font-medium text-muted-foreground sm:inline">
                Step {safeSectionIndex + 1} of {WORKSPACE_SECTIONS.length} — {currentSection.label}
              </span>
            ) : null}

            <div className="flex flex-wrap items-center gap-2">
              {nextSection && currentSection.nextCta ? (
                <Button
                  disabled={rewriteBusy && currentSection.id === "rewrite"}
                  onClick={() => openSection(nextSection.id)}
                >
                  {currentSection.nextCta}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              ) : null}
            </div>
          </div>
        </section>
      )}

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
