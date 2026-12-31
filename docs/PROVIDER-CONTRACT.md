# Current AI provider contract

Gemini and NVIDIA Nemotron remain supported. This contract supersedes the original OpenRouter-only design in the phase documents and project instructions, as explicitly approved on 2026-12-31.

The centralized AIRouter resolves task models, user provider preferences, retries, validated structured responses, and usage records. Gemini uses google-genai; Nemotron uses the NVIDIA OpenAI-compatible HTTP endpoint. Neither requires OpenRouter.

Configuration uses GEMINI_API_KEY, GEMINI_DEFAULT_MODEL, GEMINI_TIMEOUT_SECONDS, GEMINI_MAX_RETRIES and GEMINI_<TASK>_MODEL; equivalent NEMOTRON_* settings configure Nemotron, including NEMOTRON_BASE_URL. Tasks include extraction, analysis, scoring, feedback, jd_matching, rewrite and evaluation. Consult backend/app/core/config.py for defaults and provider routing settings.

Keys remain backend-only; user keys are encrypted locally. Extracted text is sent to the selected external provider; original binaries remain local. Existing privacy acknowledgment and provider selection remain in effect.
