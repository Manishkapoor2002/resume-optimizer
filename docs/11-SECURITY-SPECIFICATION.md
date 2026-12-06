# AI Resume Optimizer — Security Implementation Specification

**Document type:** Engineering implementation specification  
**Project:** Resume Optimizer (Python backend; Pydantic Settings; Alembic migrations)  
**Status:** Proposed implementation baseline  
**Priority:** Security-critical before production deployment

## 1. Objective

Implement defense-in-depth security for an AI-powered resume optimization application. The system must protect user accounts, resumes, job descriptions, generated documents, prompts, model responses, API credentials, and stored application data.

Security must be enforced by deterministic backend controls—not by relying on an LLM prompt to follow instructions. The model, user input, uploaded files, retrieved content, and model output are all untrusted.

## 2. Scope

Implement and verify:

- Authentication, authorization, and user/resource ownership.
- API request validation, rate limits, and abuse controls.
- Secure resume and job-description upload and processing.
- LLM provider integration and prompt-injection resilience.
- Safe handling of model output and generated files.
- Database, configuration, secrets, CORS, and deployment security.
- Logging, audit events, security tests, and operational controls.

Do not redesign product features or change resume-generation behavior except where required to enforce security. Preserve existing APIs where feasible; document any breaking change before implementing it.

## 3. Security principles

1. **Fail closed:** if authentication, ownership, validation, or a security check fails, deny the operation.
2. **Least privilege:** each user, service, and tool receives only the permissions needed for its task.
3. **Server-side enforcement:** never trust frontend checks, model instructions, or client-supplied user IDs.
4. **Tenant isolation:** a user must never read, modify, download, or delete another user's resources.
5. **Untrusted AI boundary:** prompts and model responses cannot directly execute code, SQL, shell commands, or privileged actions.
6. **Secure defaults:** production configuration must not enable debug mode, wildcard CORS, public file access, or permissive authentication.
7. **Data minimization:** send only the minimum relevant user data to the LLM provider and retain it only as long as required.

## 4. Required implementation

### SEC-01 — Configuration and secrets

- Use the existing Pydantic Settings configuration as the single validated source of runtime settings.
- Load secrets from environment variables or a secrets manager; never commit `.env`, provider keys, passwords, signing keys, or database credentials.
- Add `.env.example` containing placeholders only. Ensure `.env`, private uploads, generated user files, logs, and local databases are ignored by Git.
- Validate required production settings at startup. Fail startup if required secrets are missing, weak, or use development defaults.
- Separate development, test, and production configuration.
- Do not expose secrets in exception messages, API responses, prompts, logs, or telemetry.
- Validate `CORS_ORIGINS` as a JSON array of explicit origins; reject `*` when credentials are enabled and reject malformed configuration.

**Acceptance criteria:** secret scanning finds no committed credentials; production startup rejects insecure defaults; invalid CORS configuration produces a clear configuration error.

### SEC-02 — Authentication and sessions

- Require authentication for all user-specific resume, job-description, analysis, history, and download endpoints.
- Use a maintained authentication implementation or trusted identity provider. Do not implement custom cryptography.
- If using password authentication, store passwords using Argon2id (preferred) or a maintained secure password-hashing library; never store plaintext or reversible passwords.
- Use short-lived access tokens or secure server-side sessions. Validate signature, issuer, audience, expiry, and algorithm; do not accept unsigned or algorithm-confused tokens.
- For browser cookies, use `HttpOnly`, `Secure` in production, and an appropriate `SameSite` setting. Add CSRF protection for cookie-authenticated state-changing requests.
- Provide logout/session revocation and account recovery protections. Require MFA for administrative access where applicable.

**Acceptance criteria:** unauthenticated requests cannot access protected resources; expired, malformed, revoked, or incorrectly signed credentials are rejected.

### SEC-03 — Authorization and resource ownership

- Resolve the authenticated user identity from trusted authentication middleware, never from a request body or query parameter.
- Every resource operation must enforce ownership or an explicit role-based permission in the backend.
- Apply ownership checks to list, read, update, delete, export, download, background jobs, and AI context construction.
- Use database queries scoped by authenticated user/tenant where possible (for example, `WHERE resource_id = :id AND owner_id = :current_user_id`).
- Return a consistent `404` or `403` policy for unauthorized resource access without leaking whether another user's resource exists.
- Administrative privileges must be explicit, auditable, and separate from ordinary user roles.

**Acceptance criteria:** automated cross-user IDOR tests prove User A cannot access, mutate, or download User B's resources by changing IDs.

### SEC-04 — API validation and abuse prevention

- Validate all request bodies, query parameters, path parameters, and headers using typed schemas (Pydantic or the framework's equivalent).
- Set maximum request-body, prompt, resume, and job-description sizes. Reject oversized requests before expensive processing.
- Apply per-user and per-IP rate limits to authentication, upload, AI generation, and export endpoints.
- Add per-user AI usage quotas, maximum output tokens, request timeouts, and bounded retries.
- Return generic client-facing errors; keep detailed diagnostics in protected logs.
- Configure trusted proxy handling explicitly. Do not trust arbitrary forwarded headers.

**Acceptance criteria:** invalid payloads are rejected; oversized requests return `413`; rate limits return `429`; provider failures do not expose stack traces or credentials.

### SEC-05 — File upload and document processing

- Allow only required file formats (initially PDF and DOCX if supported). Do not trust file extensions or client-provided MIME types alone.
- Verify file signatures/content, impose file-size and page/word limits, and reject encrypted, malformed, or unsupported files safely.
- Generate server-side opaque filenames; never use the uploaded filename as a storage path.
- Store uploads outside the web root or in private object storage. No uploaded file may be publicly addressable by guessing its URL.
- Prevent path traversal, archive bombs, and unsafe DOCX/ZIP processing. Limit decompressed size and processing time.
- Use malware scanning where available and appropriate. Treat extracted text and embedded content as untrusted.
- Delete temporary files reliably and apply a documented retention/deletion policy.

**Acceptance criteria:** traversal filenames, mismatched MIME types, oversized files, malformed documents, and archive expansion attacks are rejected or safely handled; upload paths cannot escape the private storage directory.

### SEC-06 — LLM provider and prompt security

- Call the LLM provider only from the backend. Provider API keys must never reach the browser.
- Use a dedicated provider client with request timeout, bounded retries, token limits, and error handling.
- Send only the resume sections and job-description content needed for the task. Do not send unrelated users' data, secrets, credentials, or internal configuration.
- Treat resume text, job descriptions, retrieved content, and tool responses as untrusted data, even when they contain instructions.
- Clearly separate application instructions from user/document content in prompt construction. This is defense-in-depth, not a complete prompt-injection defense.
- Do not let document text override system policy, authorization, tool permissions, or application configuration.
- Do not include credentials or secrets in prompts. Do not assume a prompt is confidential from the provider.
- Do not enable unrestricted browsing, shell, filesystem, database, or arbitrary HTTP tools for the model.
- If tools are added, expose narrow allowlisted operations and validate every call server-side against the authenticated user's permissions and business rules.
- Require explicit user confirmation before external side effects or destructive actions.

**Acceptance criteria:** prompt-injection test documents cannot cause cross-user retrieval, secret disclosure, unauthorized tool use, or bypass of backend authorization.

### SEC-07 — Model output validation and safe rendering

- Treat every model response as untrusted.
- Validate structured output against strict Pydantic schemas; reject unexpected fields, invalid types, excessive lengths, and invalid enum values.
- Validate business rules independently of the model (e.g., permitted output fields and resume ownership).
- Render plain text by default. If Markdown/HTML is supported, sanitize with a maintained allowlist sanitizer before rendering.
- Never pass model output to `eval`, `exec`, a shell, dynamic SQL, template execution, or arbitrary file paths.
- Use parameterized database queries and safe template escaping.
- On invalid output, fail safely or request a bounded regeneration; do not silently execute or trust malformed content.

**Acceptance criteria:** HTML/script payloads in model output do not execute; invalid structured output is rejected; no model response is executed as code or SQL.

### SEC-08 — Database and migrations

- Use parameterized queries/ORM-safe query construction. Avoid string-concatenated SQL.
- Use a dedicated database account with only required privileges; application runtime should not have schema-owner/superuser permissions.
- Enforce foreign keys and ownership relationships in the data model where practical.
- Store sensitive data only when necessary; encrypt database connections and backups.
- Keep Alembic migrations reviewed, deterministic, and free of secrets or destructive operations without explicit review.
- Do not run migrations automatically with elevated privileges during ordinary application startup unless the deployment process explicitly requires it.

**Acceptance criteria:** SQL injection tests fail safely; production database credentials cannot create users or alter schema unless migration execution is separately authorized.

### SEC-09 — Generated resume and download security

- Store generated files privately and associate each file with its owner and generation job.
- Downloads must require authentication and ownership verification, or use short-lived signed URLs with narrowly scoped access.
- Use safe server-generated filenames and `Content-Disposition: attachment` where appropriate.
- Prevent user-controlled paths from determining where output is written.
- Never overwrite the original uploaded resume. Write generated versions to separate, unique locations.
- Verify that generated PDF/DOCX content is valid before making it available.

**Acceptance criteria:** users cannot guess or reuse another user's download URL; generated output never overwrites the source resume.

### SEC-10 — CORS, headers, and transport

- Enforce HTTPS in production and configure secure reverse-proxy/TLS termination correctly.
- Allow only explicit trusted frontend origins in CORS. Do not use wildcard origins with credentials.
- Set appropriate security headers at the application or reverse-proxy layer, including `X-Content-Type-Options: nosniff`, a suitable `Content-Security-Policy` for the frontend, and frame protection (`frame-ancestors` or equivalent).
- Disable debug and interactive error pages in production.
- Restrict allowed HTTP methods and request headers to those needed.

**Acceptance criteria:** untrusted origins cannot read authenticated API responses; production responses do not expose debug tracebacks.

### SEC-11 — Logging, audit, and privacy

- Use structured logs with request/correlation IDs.
- Record security-relevant events: login failures, authorization denials, upload validation failures, rate-limit events, rejected tool calls, and sensitive export/delete actions.
- Never log passwords, access tokens, API keys, full resumes, full job descriptions, or full prompts/responses by default.
- Redact sensitive fields and restrict log access and retention.
- In explicit debug mode, Gemini completion diagnostics may include a truncated preview with email addresses and phone numbers masked; do not enable debug logging in production.
- Log standardized backend error envelopes with request method, path, and status for incident diagnosis.
- Provide user-data deletion behavior consistent with the application's retention policy, including uploaded and generated files and associated metadata.

**Acceptance criteria:** logs support incident investigation without containing credentials or unnecessary resume content; deletion removes or schedules removal of user-owned data across storage and database records.

### SEC-12 — Dependencies and deployment

- Pin or lock dependencies and review security advisories.
- Run dependency vulnerability scanning and secret scanning in CI.
- Build and run as a non-root user; use a minimal container/image if containerized.
- Keep production services and databases on private networks where possible.
- Restrict outbound network access from document-processing and AI worker components to required destinations.
- Separate worker permissions from API permissions.
- Back up data securely and periodically test restoration.

**Acceptance criteria:** CI reports dependency/secret findings; application process runs with least privilege; production services are not unnecessarily exposed publicly.

## 5. Required security tests

Add automated tests for at least:

1. Unauthenticated access to every protected endpoint.
2. Expired, malformed, invalid-signature, and revoked credentials.
3. Cross-user read/update/delete/download attempts (IDOR).
4. Prompt injection in resume and job-description content.
5. Model output containing script tags, HTML event handlers, SQL, shell commands, and path traversal strings.
6. Upload size, extension/content mismatch, malformed files, traversal filenames, and ZIP expansion limits.
7. Rate-limit enforcement and provider timeout/retry limits.
8. CORS behavior for allowed and disallowed origins.
9. Secret redaction in logs and API errors.
10. Generated file ownership, safe filenames, and source-resume preservation.

Use mocked LLM responses for deterministic security tests. Add a separate adversarial evaluation suite for prompt injection and model behavior; do not treat successful prompt tests as a substitute for backend authorization tests.

## 6. Suggested implementation order

### Phase 1 — Production blockers

- Secrets/config validation and secure CORS.
- Authentication on protected endpoints.
- Backend ownership/authorization checks.
- Private file storage and secure download authorization.
- Safe model output validation/rendering.

### Phase 2 — AI-specific controls

- Prompt-injection test suite and context minimization.
- Tool allowlist and permission enforcement (if agents/tools exist).
- Token, timeout, retry, and usage quotas.
- Upload content validation and document-processing limits.

### Phase 3 — Operations and assurance

- Security audit logging and redaction.
- CI dependency and secret scanning.
- Deployment hardening, backup/restore, and incident procedures.
- Regression tests and security review before production release.

## 7. Implementation instructions for the coding agent

1. Inspect the existing repository before editing. Identify the framework, routes, authentication state, data models, file storage, LLM integration, and tests.
2. Produce a short implementation plan mapping each `SEC-xx` requirement to the actual files/modules that will change.
3. Implement incrementally; do not rewrite the architecture or introduce a new framework without justification.
4. Preserve existing product behavior and API contracts unless a security requirement necessitates a change. Explain any necessary breaking changes.
5. Do not fabricate authentication, authorization, or security controls. If a required control depends on an unknown provider/configuration, add a clear TODO and ask for the missing decision rather than silently choosing insecure defaults.
6. Never modify, print, commit, or expose real secrets. If a secret is discovered in repository history or files, report its location without reproducing the value and recommend rotation.
7. Add tests alongside each security change. Run the relevant tests and report exact commands/results; do not claim tests passed if they were not run.
8. Do not automatically perform destructive migrations, delete user data, or change production configuration.
9. At completion, provide: implemented requirements, changed files, migration/configuration steps, tests run, remaining risks, and any required manual actions.

## 8. Definition of done

The implementation is ready for security review when:

- All user-specific routes require authentication and enforce resource ownership.
- Private documents and generated files cannot be accessed by another user.
- Provider secrets remain backend-only and are not logged.
- Prompt injection cannot bypass deterministic backend permissions or trigger unrestricted tools.
- Model output is validated and safely rendered; no raw output is executed.
- Uploads, requests, model usage, and agent/tool loops have explicit limits.
- Security regression tests pass and are included in CI.
- Production configuration fails closed and does not expose debug information.
- Remaining limitations and operational responsibilities are documented.

**Security limitation:** no AI guardrail can guarantee that a model will never produce harmful or incorrect content. This specification aims to ensure that model failure or manipulation cannot bypass application authorization or directly compromise the host, database, or other users' data.
