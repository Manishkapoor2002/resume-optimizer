import type {
  ApiErrorDetail,
  ApiErrorEnvelope,
  AuthMeResponse,
  AuthSessionResponse,
  ExportPreviewResponse,
  FinalEvaluationItem,
  FinalEvaluationListResponse,
  GeminiTestResponse,
  GeneratedDocument,
  GeneratedDocumentListResponse,
  HealthResponse,
  JobDescription,
  JobDescriptionListResponse,
  ModelRegistryResponse,
  PageSize,
  ParsedResume,
  Project,
  ProjectCreatePayload,
  ProjectListResponse,
  ProjectUpdatePayload,
  ProposalDecisionInput,
  QuestionAnswerInput,
  RegenerableSection,
  ResumeAnalysis,
  ResumeDocument,
  ResumeFeedback,
  ResumeScore,
  ResumeVersion,
  ResumeVersionListResponse,
  SectionKey,
  SignedUrlResponse,
  TemplateId,
  TemplateListResponse,
  TextPreviewResponse,
  UnmentionedSkillConfirmation,
  AIProviderTestResponse,
} from "@/types/api";

const RAW_API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
const API_BASE = RAW_API_BASE
  ? RAW_API_BASE.endsWith("/api/v1")
    ? RAW_API_BASE
    : `${RAW_API_BASE}/api/v1`
  : "/api/v1";
const API_ORIGIN = RAW_API_BASE ? RAW_API_BASE.replace(/\/api\/v1$/, "") : "";
const IS_CROSS_ORIGIN = /^https?:\/\//i.test(API_BASE);
const CSRF_COOKIE_NAME = "ro_csrf_token";
const ACCESS_TOKEN_STORAGE_KEY = "ro_access_token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let csrfTokenMemory: string | null = null;
let accessTokenMemory: string | null = null;
let onUnauthorizedHandler: (() => void) | null = null;

function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const encodedName = `${name}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(encodedName)) {
      return decodeURIComponent(trimmed.slice(encodedName.length));
    }
  }
  return null;
}

export function setCsrfToken(token: string | null): void {
  csrfTokenMemory = token;
}

export function getCsrfToken(): string | null {
  return csrfTokenMemory ?? readCookie(CSRF_COOKIE_NAME);
}

export function setAccessToken(token: string | null): void {
  accessTokenMemory = token;
  if (typeof window === "undefined" || !IS_CROSS_ORIGIN) {
    return;
  }
  try {
    if (token) {
      window.sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted environments.
  }
}

export function getAccessToken(): string | null {
  if (accessTokenMemory) {
    return accessTokenMemory;
  }
  if (typeof window === "undefined" || !IS_CROSS_ORIGIN) {
    return null;
  }
  try {
    return window.sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function buildAuthHeaders(method: string): Record<string, string> {
  const headers: Record<string, string> = {};
  const bearer = getAccessToken();
  if (bearer) {
    headers.Authorization = `Bearer ${bearer}`;
  }
  if (MUTATING_METHODS.has(method.toUpperCase())) {
    const csrf = getCsrfToken();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }
  return headers;
}

function resolveApiUrl(pathOrUrl: string): string {
  if (/^https?:\/\//i.test(pathOrUrl)) {
    return pathOrUrl;
  }
  if (API_ORIGIN && pathOrUrl.startsWith("/")) {
    return `${API_ORIGIN}${pathOrUrl}`;
  }
  return pathOrUrl;
}

export function registerUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler;
}

export class ApiClientError extends Error {
  readonly code: string;
  readonly retryable: boolean;
  readonly status: number;
  readonly details: Record<string, unknown>;

  constructor(detail: ApiErrorDetail, status: number) {
    super(detail.message);
    this.name = "ApiClientError";
    this.code = detail.code;
    this.retryable = detail.retryable;
    this.status = status;
    this.details = detail.details ?? {};
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const authHeaders = buildAuthHeaders(method);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...authHeaders,
        ...(init?.headers ?? {}),
      },
      ...init,
    });
  } catch {
    throw new ApiClientError(
      {
        code: "NETWORK_ERROR",
        message: "Unable to reach the backend server. Verify the API service is running and reachable.",
        retryable: true,
        details: {},
      },
      0
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const data: unknown = isJson ? await response.json() : null;

  if (!response.ok) {
    if (
      response.status === 401 &&
      !path.startsWith("/auth/login") &&
      !path.startsWith("/auth/register")
    ) {
      setCsrfToken(null);
      setAccessToken(null);
      onUnauthorizedHandler?.();
    }
    if (
      data &&
      typeof data === "object" &&
      "error" in data &&
      typeof (data as ApiErrorEnvelope).error?.message === "string"
    ) {
      throw new ApiClientError((data as ApiErrorEnvelope).error, response.status);
    }
    throw new ApiClientError(
      {
        code: `HTTP_${response.status}`,
        message: `Request failed with status ${response.status}.`,
        retryable: response.status >= 500 || response.status === 429,
        details: {},
      },
      response.status
    );
  }

  return data as T;
}

export const apiClient = {
  isCrossOrigin(): boolean {
    return IS_CROSS_ORIGIN;
  },

  async register(payload: {
    email: string;
    full_name: string;
    password: string;
  }): Promise<AuthSessionResponse> {
    const res = await request<AuthSessionResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setCsrfToken(res.csrf_token);
    setAccessToken(IS_CROSS_ORIGIN ? res.access_token : null);
    return res;
  },

  async login(payload: { email: string; password: string }): Promise<AuthSessionResponse> {
    const res = await request<AuthSessionResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setCsrfToken(res.csrf_token);
    setAccessToken(IS_CROSS_ORIGIN ? res.access_token : null);
    return res;
  },

  async logout(): Promise<void> {
    try {
      await request<void>("/auth/logout", {
        method: "POST",
      });
    } finally {
      setCsrfToken(null);
      setAccessToken(null);
    }
  },

  async getMe(): Promise<AuthMeResponse> {
    const res = await request<AuthMeResponse>("/auth/me");
    setCsrfToken(res.csrf_token);
    return res;
  },

  forgotPassword(email: string): Promise<{ message: string }> {
    return request<{ message: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },

  resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
    return request<{ message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  },

  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/health");
  },

  listProjects(): Promise<ProjectListResponse> {
    return request<ProjectListResponse>("/projects");
  },

  getProject(projectId: string): Promise<Project> {
    return request<Project>(`/projects/${projectId}`);
  },

  createProject(payload: ProjectCreatePayload): Promise<Project> {
    return request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateProject(projectId: string, payload: ProjectUpdatePayload): Promise<Project> {
    return request<Project>(`/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  acknowledgePrivacy(projectId: string): Promise<Project> {
    return request<Project>(`/projects/${projectId}/acknowledge-privacy`, {
      method: "POST",
    });
  },

  deleteProject(projectId: string): Promise<void> {
    return request<void>(`/projects/${projectId}`, {
      method: "DELETE",
    });
  },

  getModelRegistry(): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/models");
  },

  saveGeminiKey(apiKey: string): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/gemini-key", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    });
  },

  deleteGeminiKey(): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/gemini-key", {
      method: "DELETE",
    });
  },

  testGemini(model?: string): Promise<GeminiTestResponse> {
    return request<GeminiTestResponse>("/settings/test-gemini", {
      method: "POST",
      body: JSON.stringify(model ? { model } : {}),
    });
  },

  testConnection(provider: "gemini" | "nemotron", model?: string): Promise<AIProviderTestResponse> {
    return request<AIProviderTestResponse>("/settings/test-connection", {
      method: "POST",
      body: JSON.stringify({ provider, model }),
    });
  },

  saveNemotronKey(apiKey: string): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/nemotron-key", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    });
  },

  deleteNemotronKey(): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/nemotron-key", {
      method: "DELETE",
    });
  },

  updateDefaultProvider(provider: "gemini" | "nemotron"): Promise<ModelRegistryResponse> {
    return request<ModelRegistryResponse>("/settings/default-provider", {
      method: "PUT",
      body: JSON.stringify({ provider }),
    });
  },

  uploadResume(
    projectId: string,
    file: File,
    onProgress?: (percent: number) => void
  ): Promise<ResumeDocument> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/projects/${projectId}/resume/upload`);
      xhr.withCredentials = true;
      for (const [header, value] of Object.entries(buildAuthHeaders("POST"))) {
        xhr.setRequestHeader(header, value);
      }

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        let parsed: unknown = null;
        try {
          parsed = xhr.responseText ? JSON.parse(xhr.responseText) : null;
        } catch {
          parsed = null;
        }

        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as ResumeDocument);
          return;
        }

        if (
          parsed &&
          typeof parsed === "object" &&
          "error" in parsed &&
          typeof (parsed as ApiErrorEnvelope).error?.message === "string"
        ) {
          reject(new ApiClientError((parsed as ApiErrorEnvelope).error, xhr.status));
          return;
        }

        reject(
          new ApiClientError(
            {
              code: `HTTP_${xhr.status}`,
              message: `Upload failed with status ${xhr.status}.`,
              retryable: xhr.status >= 500,
              details: {},
            },
            xhr.status
          )
        );
      };

      xhr.onerror = () => {
        reject(
          new ApiClientError(
            {
              code: "NETWORK_ERROR",
              message: "Network error while uploading resume.",
              retryable: true,
              details: {},
            },
            0
          )
        );
      };

      const formData = new FormData();
      formData.append("file", file);
      xhr.send(formData);
    });
  },

  getResume(projectId: string): Promise<ResumeDocument> {
    return request<ResumeDocument>(`/projects/${projectId}/resume`);
  },

  parseResume(projectId: string, useAi = true): Promise<ResumeDocument> {
    return request<ResumeDocument>(`/projects/${projectId}/resume/parse`, {
      method: "POST",
      body: JSON.stringify({ use_ai: useAi }),
    });
  },

  updateParsedResume(projectId: string, parsedJson: ParsedResume): Promise<ResumeDocument> {
    return request<ResumeDocument>(`/projects/${projectId}/resume/parsed`, {
      method: "PUT",
      body: JSON.stringify({ parsed_json: parsedJson }),
    });
  },

  getResumeTextPreview(projectId: string): Promise<TextPreviewResponse> {
    return request<TextPreviewResponse>(`/projects/${projectId}/resume/preview`);
  },

  getResumePreviewUrl(projectId: string): string {
    return `${API_BASE}/projects/${projectId}/resume/preview`;
  },

  runAnalysis(
    projectId: string,
    payload?: { target_role?: string | null; target_seniority?: string | null }
  ): Promise<ResumeAnalysis> {
    return request<ResumeAnalysis>(`/projects/${projectId}/analysis`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    });
  },

  getAnalysis(projectId: string): Promise<ResumeAnalysis> {
    return request<ResumeAnalysis>(`/projects/${projectId}/analysis`);
  },

  runScoring(projectId: string): Promise<ResumeScore> {
    return request<ResumeScore>(`/projects/${projectId}/score`, {
      method: "POST",
    });
  },

  getScore(projectId: string): Promise<ResumeScore> {
    return request<ResumeScore>(`/projects/${projectId}/score`);
  },

  getFeedback(projectId: string): Promise<ResumeFeedback> {
    return request<ResumeFeedback>(`/projects/${projectId}/feedback`);
  },

  generateFeedbackQuestions(projectId: string, followUp = false): Promise<ResumeFeedback> {
    return request<ResumeFeedback>(`/projects/${projectId}/feedback/questions`, {
      method: "POST",
      body: JSON.stringify({ follow_up: followUp }),
    });
  },

  saveFeedbackAnswers(
    projectId: string,
    answers: QuestionAnswerInput[]
  ): Promise<ResumeFeedback> {
    return request<ResumeFeedback>(`/projects/${projectId}/feedback/answers`, {
      method: "PUT",
      body: JSON.stringify({ answers }),
    });
  },

  generateFeedbackProposals(projectId: string): Promise<ResumeFeedback> {
    return request<ResumeFeedback>(`/projects/${projectId}/feedback/proposals`, {
      method: "POST",
    });
  },

  saveProposalDecisions(
    projectId: string,
    decisions: ProposalDecisionInput[]
  ): Promise<ResumeFeedback> {
    return request<ResumeFeedback>(`/projects/${projectId}/feedback/proposals`, {
      method: "PUT",
      body: JSON.stringify({ decisions }),
    });
  },

  listJobs(projectId: string): Promise<JobDescriptionListResponse> {
    return request<JobDescriptionListResponse>(`/projects/${projectId}/jobs`);
  },

  createPastedJob(
    projectId: string,
    payload: { title?: string | null; company?: string | null; raw_text: string }
  ): Promise<JobDescription> {
    return request<JobDescription>(`/projects/${projectId}/jobs`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async uploadJobFile(
    projectId: string,
    file: File,
    title?: string | null,
    company?: string | null
  ): Promise<JobDescription> {
    const formData = new FormData();
    formData.append("file", file);
    if (title) formData.append("title", title);
    if (company) formData.append("company", company);

    const response = await fetch(`${API_BASE}/projects/${projectId}/jobs/upload`, {
      method: "POST",
      credentials: "include",
      headers: buildAuthHeaders("POST"),
      body: formData,
    });
    const data: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401) {
        setCsrfToken(null);
        setAccessToken(null);
        onUnauthorizedHandler?.();
      }
      if (
        data &&
        typeof data === "object" &&
        "error" in data &&
        typeof (data as ApiErrorEnvelope).error?.message === "string"
      ) {
        throw new ApiClientError((data as ApiErrorEnvelope).error, response.status);
      }
      throw new ApiClientError(
        {
          code: `HTTP_${response.status}`,
          message: `JD upload failed (${response.status}).`,
          retryable: response.status >= 500,
          details: {},
        },
        response.status
      );
    }
    return data as JobDescription;
  },

  analyzeJob(projectId: string, jobId: string): Promise<JobDescription> {
    return request<JobDescription>(`/projects/${projectId}/jobs/${jobId}/analyze`, {
      method: "POST",
    });
  },

  saveJobConfirmations(
    projectId: string,
    jobId: string,
    confirmations: UnmentionedSkillConfirmation[]
  ): Promise<JobDescription> {
    return request<JobDescription>(`/projects/${projectId}/jobs/${jobId}/confirmations`, {
      method: "PUT",
      body: JSON.stringify({ confirmations }),
    });
  },

  deleteJob(projectId: string, jobId: string): Promise<void> {
    return request<void>(`/projects/${projectId}/jobs/${jobId}`, {
      method: "DELETE",
    });
  },

  listVersions(projectId: string): Promise<ResumeVersionListResponse> {
    return request<ResumeVersionListResponse>(`/projects/${projectId}/versions`);
  },

  generateRewrite(
    projectId: string,
    payload: { job_description_id: string | null; include_pending_proposals?: boolean }
  ): Promise<ResumeVersion> {
    return request<ResumeVersion>(`/projects/${projectId}/versions/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateVersionContent(
    projectId: string,
    versionId: string,
    payload:
      | { mode: "structured"; structured_json: ParsedResume }
      | { mode: "markdown"; markdown_content: string }
  ): Promise<ResumeVersion> {
    return request<ResumeVersion>(`/projects/${projectId}/versions/${versionId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  regenerateVersionSection(
    projectId: string,
    versionId: string,
    payload: { section: RegenerableSection; item_id?: string | null; instructions?: string | null }
  ): Promise<ResumeVersion> {
    return request<ResumeVersion>(
      `/projects/${projectId}/versions/${versionId}/regenerate-section`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  restoreVersion(projectId: string, versionId: string): Promise<ResumeVersion> {
    return request<ResumeVersion>(`/projects/${projectId}/versions/${versionId}/restore`, {
      method: "POST",
    });
  },

  approveVersion(projectId: string, versionId: string): Promise<ResumeVersion> {
    return request<ResumeVersion>(`/projects/${projectId}/versions/${versionId}/approve`, {
      method: "POST",
    });
  },

  listExportTemplates(): Promise<TemplateListResponse> {
    return request<TemplateListResponse>("/exports/templates");
  },

  listExports(projectId: string): Promise<GeneratedDocumentListResponse> {
    return request<GeneratedDocumentListResponse>(`/projects/${projectId}/exports`);
  },

  previewExportHtml(
    projectId: string,
    payload: {
      version_id: string;
      template_id: TemplateId;
      page_size: PageSize;
      ats_mode: boolean;
      section_order?: SectionKey[];
    }
  ): Promise<ExportPreviewResponse> {
    return request<ExportPreviewResponse>(`/projects/${projectId}/exports/preview`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  generatePdfExport(
    projectId: string,
    payload: {
      version_id: string;
      template_id: TemplateId;
      page_size: PageSize;
      ats_mode: boolean;
      section_order?: SectionKey[];
    }
  ): Promise<GeneratedDocument> {
    return request<GeneratedDocument>(`/projects/${projectId}/exports/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async createSignedExportUrls(projectId: string, exportId: string): Promise<SignedUrlResponse> {
    const urls = await request<SignedUrlResponse>(
      `/projects/${projectId}/exports/${exportId}/signed-url`,
      {
        method: "POST",
      }
    );
    return {
      ...urls,
      pdf_preview_url: resolveApiUrl(urls.pdf_preview_url),
      pdf_download_url: resolveApiUrl(urls.pdf_download_url),
      markdown_download_url: resolveApiUrl(urls.markdown_download_url),
      docx_download_url: urls.docx_download_url
        ? resolveApiUrl(urls.docx_download_url)
        : urls.docx_download_url,
    };
  },

  async fetchBlobUrl(url: string): Promise<string> {
    const response = await fetch(resolveApiUrl(url), {
      credentials: "include",
      headers: buildAuthHeaders("GET"),
    });
    if (!response.ok) {
      throw new ApiClientError(
        {
          code: `HTTP_${response.status}`,
          message: `Failed to load file (${response.status}).`,
          retryable: response.status >= 500,
          details: {},
        },
        response.status
      );
    }
    const blob = await response.blob();
    return URL.createObjectURL(blob);
  },

  async downloadFile(url: string, fallbackFilename: string): Promise<void> {
    const response = await fetch(resolveApiUrl(url), {
      credentials: "include",
      headers: buildAuthHeaders("GET"),
    });
    if (!response.ok) {
      throw new ApiClientError(
        {
          code: `HTTP_${response.status}`,
          message: `Download failed (${response.status}).`,
          retryable: response.status >= 500,
          details: {},
        },
        response.status
      );
    }
    const disposition = response.headers.get("content-disposition") ?? "";
    const match = disposition.match(/filename="?([^";\n]+)"?/i);
    const filename = match?.[1]?.trim() || fallbackFilename;
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  },

  getExportPdfUrl(projectId: string, exportId: string, download = false): string {
    const suffix = download ? "?download=true" : "";
    return `${API_BASE}/projects/${projectId}/exports/${exportId}/pdf${suffix}`;
  },

  getExportMarkdownUrl(projectId: string, exportId: string): string {
    return `${API_BASE}/projects/${projectId}/exports/${exportId}/markdown`;
  },

  getVersionMarkdownUrl(projectId: string, versionId: string): string {
    return `${API_BASE}/projects/${projectId}/exports/versions/${versionId}/markdown`;
  },

  getExportDocxUrl(projectId: string, exportId: string): string {
    return `${API_BASE}/projects/${projectId}/exports/${exportId}/docx`;
  },

  getVersionDocxUrl(
    projectId: string,
    versionId: string,
    templateId: TemplateId = "classic_professional",
    pageSize: PageSize = "letter"
  ): string {
    return `${API_BASE}/projects/${projectId}/exports/versions/${versionId}/docx?template_id=${templateId}&page_size=${pageSize}`;
  },

  listFinalEvaluations(projectId: string): Promise<FinalEvaluationListResponse> {
    return request<FinalEvaluationListResponse>(`/projects/${projectId}/evaluations`);
  },

  runFinalEvaluation(projectId: string, exportId: string): Promise<FinalEvaluationItem> {
    return request<FinalEvaluationItem>(`/projects/${projectId}/evaluations`, {
      method: "POST",
      body: JSON.stringify({ export_id: exportId }),
    });
  },
};
