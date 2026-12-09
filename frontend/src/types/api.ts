export type WorkflowStage =
  | "created"
  | "uploaded"
  | "parsed"
  | "analyzed"
  | "scored"
  | "feedback"
  | "jd_matched"
  | "rewritten"
  | "exported"
  | "evaluated";

export interface ApiErrorDetail {
  code: string;
  message: string;
  retryable: boolean;
  details: Record<string, unknown>;
}

export interface ApiErrorEnvelope {
  error: ApiErrorDetail;
}

export interface SystemCapabilities {
  tesseract_available: boolean;
  weasyprint_available: boolean;
  spacy_model_loaded: boolean;
}

export interface GeminiStatus {
  api_key_configured: boolean;
  provider: string;
  default_model: string;
  task_models: Record<string, string>;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  app_version: string;
  database_connected: boolean;
  foreign_keys_enabled: boolean;
  gemini: GeminiStatus;
  capabilities: SystemCapabilities;
}

export interface AuthUser {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthSessionResponse {
  user: AuthUser;
  access_token: string;
  token_type: string;
  csrf_token: string;
  expires_at: string;
}

export interface AuthMeResponse {
  user: AuthUser;
  csrf_token: string;
}

export interface SignedUrlResponse {
  pdf_preview_url: string;
  pdf_download_url: string;
  markdown_download_url: string;
  docx_download_url?: string | null;
  expires_in_seconds: number;
}

export interface Project {
  id: string;
  owner_id?: string;
  title: string;
  target_role: string | null;
  target_seniority: string | null;
  current_stage: WorkflowStage;
  is_analysis_stale: boolean;
  is_score_stale: boolean;
  privacy_acknowledged_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectListResponse {
  projects: Project[];
  total: number;
}

export interface ProjectCreatePayload {
  title: string;
  target_role?: string | null;
  target_seniority?: string | null;
}

export interface ProjectUpdatePayload {
  title?: string;
  target_role?: string | null;
  target_seniority?: string | null;
}

export interface TaskModelInfo {
  task: string;
  model: string;
  is_override: boolean;
  temperature: number;
}

export interface ModelRegistryResponse {
  is_admin_view?: boolean;
  api_key_configured: boolean;
  user_api_key_configured?: boolean;
  user_api_key_hint?: string | null;
  user_api_key_updated_at?: string | null;
  server_api_key_configured?: boolean;
  active_key_source?: "user" | "server" | "none";
  provider: string;
  default_model?: string | null;
  timeout_seconds?: number | null;
  max_retries?: number | null;
  tasks: TaskModelInfo[];
  gemini_api_key_configured?: boolean;
  gemini_user_key_configured?: boolean;
  gemini_user_key_hint?: string | null;
  gemini_active_source?: "user" | "server" | "none";
  nemotron_api_key_configured?: boolean;
  nemotron_user_key_configured?: boolean;
  nemotron_user_key_hint?: string | null;
  nemotron_active_source?: "user" | "server" | "none";
}

export interface GeminiTestResponse {
  success: boolean;
  model_tested: string;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  message: string;
}

export interface AIProviderTestResponse {
  success: boolean;
  provider: string;
  model_tested: string;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  message: string;
}

export interface UserNemotronKeyRequest {
  api_key: string;
}

export interface ContactInfo {
  full_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  linkedin: string | null;
  github: string | null;
  portfolio: string | null;
  other_links: string[];
}

export interface ExperienceItem {
  id: string;
  company: string | null;
  job_title: string | null;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  location: string | null;
  responsibilities: string[];
  achievements: string[];
  technologies: string[];
}

export interface SkillCategory {
  name: string;
  items: string[];
}

export interface SkillsSection {
  categories: SkillCategory[];
  uncategorized: string[];
}

export interface ProjectItem {
  id: string;
  name: string;
  role: string | null;
  date_range: string | null;
  description: string | null;
  highlights: string[];
  technologies: string[];
  url: string | null;
}

export interface EducationItem {
  id: string;
  institution: string;
  degree: string | null;
  field_of_study: string | null;
  start_date: string | null;
  end_date: string | null;
  gpa: string | null;
  highlights: string[];
}

export interface CertificationItem {
  name: string;
  issuer: string | null;
  date: string | null;
  credential_id: string | null;
}

export interface PublicationItem {
  title: string;
  venue: string | null;
  date: string | null;
  url: string | null;
}

export interface AdditionalSection {
  title: string;
  items: string[];
}

export interface ParsedResume {
  contact: ContactInfo;
  professional_summary: string | null;
  experience: ExperienceItem[];
  skills: SkillsSection;
  projects: ProjectItem[];
  education: EducationItem[];
  certifications: CertificationItem[];
  achievements: string[];
  publications: PublicationItem[];
  additional_sections: AdditionalSection[];
}

export interface ProcessingMetadata {
  page_count: number;
  ocr_pages: number[];
  page_sources: Record<string, string>;
  extraction_method: string;
  warnings: string[];
  char_count: number;
  ai_normalized?: boolean;
}

export interface ResumeDocument {
  id: string;
  project_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  extraction_method: string | null;
  extracted_text: string | null;
  parsed_json: ParsedResume | null;
  enriched_profile_json: ParsedResume | null;
  extraction_status: string;
  processing_metadata: ProcessingMetadata | null;
  created_at: string;
  updated_at: string;
}

export interface TextPreviewResponse {
  preview_type: "text" | "markdown";
  filename: string;
  mime_type: string;
  content: string;
}

export interface BulletFlag {
  item_id: string;
  quote: string;
  detail: string;
}

export interface DetectedGap {
  from_date: string;
  to_date: string;
  duration_months: number;
  note: string;
}

export interface DeterministicSignals {
  word_count: number;
  section_completeness: Record<string, boolean>;
  total_bullets: number;
  bullets_per_role: Record<string, number>;
  avg_bullet_word_length: number;
  quantified_bullet_count: number;
  quantified_bullet_ratio: number;
  weak_verb_matches: BulletFlag[];
  first_person_pronouns: BulletFlag[];
  passive_voice_bullets: BulletFlag[];
  repeated_starter_verbs: Record<string, number>;
  near_duplicate_bullets: BulletFlag[];
  date_formats_detected: string[];
  date_format_consistent: boolean;
  detected_gaps: DetectedGap[];
  avg_sentence_complexity_words: number;
  nlp_entities: string[];
  nlp_mode: "spacy_en_core_web_sm" | "fallback";
}

export interface CandidateProfile {
  headline: string;
  inferred_seniority: "junior" | "mid" | "senior" | "staff_plus" | "executive";
  primary_domain: string;
  positioning_summary: string;
}

export interface ExperienceSummary {
  total_years_estimate: number;
  career_progression_notes: string;
  detected_gaps: DetectedGap[];
}

export interface TechnicalCompetencies {
  core_skills: string[];
  supporting_tools: string[];
  skills_mentioned_in_experience_only: string[];
  skills_listed_without_experience_evidence: string[];
}

export interface AnalysisStrength {
  id: string;
  section: string;
  item_id: string;
  quote: string;
  title: string;
  explanation: string;
}

export interface AnalysisWeakness {
  id: string;
  section: string;
  item_id: string;
  quote: string;
  issue_type: string;
  severity: "high" | "medium" | "low";
  problem: string;
  recommendation: string;
}

export interface MissingInformationItem {
  id: string;
  section: string;
  item_id: string;
  quote: string | null;
  missing_detail: string;
  why_it_matters: string;
}

export interface ImprovementOpportunity {
  id: string;
  priority: "high" | "medium" | "low";
  section: string;
  summary: string;
}

export interface ResumeAnalysisReport {
  candidate_profile: CandidateProfile;
  experience_summary: ExperienceSummary;
  technical_competencies: TechnicalCompetencies;
  strengths: AnalysisStrength[];
  weaknesses: AnalysisWeakness[];
  missing_information: MissingInformationItem[];
  improvement_opportunities: ImprovementOpportunity[];
}

export interface ResumeAnalysis {
  id: string;
  project_id: string;
  document_id: string;
  deterministic_signals: DeterministicSignals;
  analysis: ResumeAnalysisReport;
  model_used: string | null;
  is_stale: boolean;
  created_at: string;
  updated_at: string;
}

export type CanonicalCategoryKey =
  | "ats_compatibility"
  | "professional_summary"
  | "work_experience"
  | "technical_skills"
  | "achievements_impact"
  | "formatting_readability"
  | "grammar_language"
  | "career_progression"
  | "overall_competitiveness";

export interface CategoryScore {
  key: CanonicalCategoryKey;
  name: string;
  score: number;
  max_score: number;
  deterministic_score: number;
  ai_score: number;
  reason: string;
  evidence: string[];
  recommendations: string[];
}

export interface ReviewerPerspective {
  summary: string;
  top_findings: string[];
}

export interface ReviewerPerspectives {
  ats_specialist: ReviewerPerspective;
  technical_recruiter: ReviewerPerspective;
  hiring_manager: ReviewerPerspective;
}

export interface PriorityImprovement {
  priority: "high" | "medium" | "low";
  category_key: CanonicalCategoryKey;
  action: string;
}

export interface ResumeScoreReport {
  overall_score: number;
  max_possible_score: number;
  categories: CategoryScore[];
  reviewer_perspectives: ReviewerPerspectives;
  strengths: string[];
  critical_weaknesses: string[];
  recruiter_concerns: string[];
  priority_improvements: PriorityImprovement[];
}

export interface ResumeScore {
  id: string;
  project_id: string;
  version_id: string | null;
  evaluation_target: string;
  overall_score: number;
  report: ResumeScoreReport;
  is_stale: boolean;
  created_at: string;
  updated_at: string;
}

export type QuestionStatus = "pending" | "answered" | "skipped";
export type ProposalStatus = "pending" | "approved" | "rejected" | "modified";

export interface FeedbackQuestion {
  id: string;
  batch_number: number;
  section: string;
  target_item_id: string;
  quoted_statement: string;
  question: string;
  why_it_matters: string;
  answer: string | null;
  status: QuestionStatus;
}

export interface ImprovementProposal {
  id: string;
  section: string;
  target_item_id: string;
  original_content: string;
  problem: string;
  recommended_content: string;
  user_modified_content: string | null;
  required_information: string[];
  grounded_in_question_ids: string[];
  priority: "high" | "medium" | "low";
  status: ProposalStatus;
}

export interface ResumeFeedback {
  id: string;
  project_id: string;
  questions: FeedbackQuestion[];
  proposals: ImprovementProposal[];
  current_batch: number;
  status: string;
  enriched_profile: ParsedResume | null;
  created_at: string;
  updated_at: string;
}

export interface QuestionAnswerInput {
  id: string;
  answer: string | null;
  status: QuestionStatus;
}

export interface ProposalDecisionInput {
  id: string;
  status: ProposalStatus;
  user_modified_content: string | null;
}

export type AlignmentCategoryKey =
  | "required_skills"
  | "experience_fit"
  | "preferred_terminology"
  | "education_certifications";

export type RequirementMatchStatus =
  | "strong_match"
  | "partial_match"
  | "not_demonstrated"
  | "explicitly_missing";

export interface ParsedJobDescription {
  job_title: string;
  company: string | null;
  seniority_level: string | null;
  required_skills: string[];
  preferred_skills: string[];
  technologies: string[];
  experience_requirements: string[];
  responsibilities: string[];
  industry_terminology: string[];
  education_certifications: string[];
}

export interface AlignmentCategoryScore {
  key: AlignmentCategoryKey;
  name: string;
  score: number;
  max_score: number;
  explanation: string;
}

export interface RequirementMatch {
  id: string;
  requirement: string;
  category: AlignmentCategoryKey;
  importance: "required" | "preferred";
  status: RequirementMatchStatus;
  evidence: string[];
  recommendation: string | null;
}

export interface UnmentionedSkillConfirmation {
  requirement_id: string;
  requirement: string;
  decision: "confirmed" | "leave_as_gap";
  user_context: string | null;
}

export interface JobAlignmentReport {
  overall_alignment_score: number;
  categories: AlignmentCategoryScore[];
  requirement_matches: RequirementMatch[];
  keyword_placement_suggestions: string[];
  experience_prioritization: string[];
  genuine_gaps: string[];
  skill_confirmations: UnmentionedSkillConfirmation[];
}

export interface JobDescription {
  id: string;
  project_id: string;
  title: string;
  company: string | null;
  raw_text: string;
  source_type: string;
  parsed_requirements: ParsedJobDescription | null;
  alignment_report: JobAlignmentReport | null;
  alignment_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface JobDescriptionListResponse {
  jobs: JobDescription[];
  total: number;
}

export type ApprovalStatus = "draft" | "approved";

export type RegenerableSection =
  | "professional_summary"
  | "skills"
  | "experience"
  | "projects"
  | "education"
  | "certifications"
  | "achievements";

export interface ChangeSummaryItem {
  section: string;
  item_id: string;
  original_content: string;
  revised_content: string;
  reason: string;
  improvement_achieved: string;
}

export interface ResumeVersion {
  id: string;
  project_id: string;
  version_number: number;
  job_description_id: string | null;
  parent_version_id: string | null;
  structured_json: ParsedResume;
  markdown_content: string;
  change_summary: ChangeSummaryItem[];
  approval_status: ApprovalStatus;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResumeVersionListResponse {
  versions: ResumeVersion[];
  total: number;
}

export type TemplateId =
  | "classic_professional"
  | "modern_technical"
  | "executive_professional"
  | "software_engineer"
  | "tech_lead"
  | "product_manager"
  | "data_analyst"
  | "fresher_entry"
  | "experienced_pro";

export type SectionKey =
  | "summary"
  | "experience"
  | "projects"
  | "education"
  | "skills"
  | "certifications"
  | "achievements"
  | "publications";

export type PageSize = "letter" | "a4";

export type QAStatus = "passed" | "warn" | "failed";

export interface TemplateInfo {
  id: TemplateId;
  name: string;
  description: string;
  ats_safe_default: boolean;
  recommended_for: string;
}

export interface TemplateListResponse {
  templates: TemplateInfo[];
}

export interface ExportPreviewResponse {
  html_content: string;
  plain_text_preview?: string;
  template_id: TemplateId;
  page_size: PageSize;
  ats_mode: boolean;
}

export interface PDFQualityReport {
  page_count: number;
  page_size_expected: PageSize;
  page_dimensions_ok: boolean;
  selectable_text: boolean;
  word_recall_ratio: number;
  missing_headings: string[];
  embedded_fonts: string[];
  fonts_embedded_ok: boolean;
  clipped_blocks_count: number;
  overlapping_blocks_count: number;
  sparse_last_page: boolean;
  last_page_fill_ratio: number;
  warnings: string[];
  errors: string[];
}

export interface GeneratedDocument {
  id: string;
  project_id: string;
  version_id: string;
  template_id: TemplateId;
  page_size: PageSize;
  ats_mode: boolean;
  qa_status: QAStatus;
  qa_report: PDFQualityReport | null;
  created_at: string;
  updated_at: string;
}

export interface GeneratedDocumentListResponse {
  exports: GeneratedDocument[];
  total: number;
}

export interface CategoryComparisonItem {
  key: CanonicalCategoryKey;
  name: string;
  max_score: number;
  original_score: number | null;
  final_score: number;
  delta: number | null;
  original_reason: string | null;
  final_reason: string;
  final_evidence: string[];
  final_recommendations: string[];
}

export interface JDAlignmentComparison {
  job_description_id: string;
  job_title: string;
  company: string | null;
  original_alignment_score: number | null;
  final_alignment_score: number;
  delta: number | null;
  final_report: JobAlignmentReport;
}

export interface PDFLayoutDiagnostics {
  export_id: string;
  template_id: string;
  page_size: string;
  qa_status: string;
  page_count: number;
  extraction_method: string;
  extracted_char_count: number;
  word_recall_ratio: number | null;
  fonts_embedded_ok: boolean | null;
  clipped_blocks_count: number;
  overlapping_blocks_count: number;
  sparse_last_page: boolean;
  warnings: string[];
  errors: string[];
}

export interface FinalEvaluationItem {
  id: string;
  project_id: string;
  version_id: string | null;
  version_number: number | null;
  overall_score: number;
  original_overall_score: number | null;
  overall_delta: number | null;
  category_comparisons: CategoryComparisonItem[];
  final_report: ResumeScoreReport;
  pdf_layout_diagnostics: PDFLayoutDiagnostics;
  jd_alignment: JDAlignmentComparison | null;
  disclaimer: string;
  created_at: string;
}

export interface FinalEvaluationListResponse {
  evaluations: FinalEvaluationItem[];
  total: number;
}
