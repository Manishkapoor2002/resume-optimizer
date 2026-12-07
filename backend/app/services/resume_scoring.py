"""Hybrid deterministic + OpenRouter resume critic and scoring engine (Phases 4 & 9)."""

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import mask_contact_pii
from app.schemas.analysis import DeterministicSignals, ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.score import (
    CANONICAL_CATEGORIES,
    AIScoreRawOutput,
    CategoryScore,
    ResumeScoreReport,
)
from app.services.ai.model_config import AITask
from app.services.ai.prompts.scoring import (
    SCORING_SYSTEM_PROMPT,
    build_scoring_user_prompt,
)
from app.services.ai.router import AIRouter
from app.services.resume_analyzer import (
    compute_deterministic_signals,
    mask_parsed_resume_pii,
)

_PLACEHOLDER_RE = re.compile(r"\b(?:lorem\s+ipsum|tbd|todo|insert\s+here|xxx+)\b", re.IGNORECASE)


def compute_deterministic_subscores(
    parsed: ParsedResume,
    extracted_text: str,
    signals: DeterministicSignals,
    *,
    page_count: int = 1,
    extraction_method: str = "text",
) -> dict[str, tuple[int, list[str]]]:
    """Compute bounded deterministic sub-scores and evidence flags for ATS, Formatting, Grammar."""
    ats_score, ats_notes = _score_ats_deterministic(parsed, extracted_text, signals)
    fmt_score, fmt_notes = _score_formatting_deterministic(
        parsed,
        signals,
        page_count=page_count,
        extraction_method=extraction_method,
    )
    gram_score, gram_notes = _score_grammar_deterministic(extracted_text, signals)

    return {
        "ats_compatibility": (ats_score, ats_notes),
        "formatting_readability": (fmt_score, fmt_notes),
        "grammar_language": (gram_score, gram_notes),
    }


def _score_ats_deterministic(
    parsed: ParsedResume,
    extracted_text: str,
    signals: DeterministicSignals,
) -> tuple[int, list[str]]:
    score = 0
    notes: list[str] = []

    core_present = sum(
        1
        for key in ("experience", "skills", "education")
        if signals.section_completeness.get(key, False)
    )
    if core_present == 3:
        score += 2
        notes.append("All core ATS sections (Experience, Skills, Education) detected.")
    elif core_present == 2:
        score += 1
        notes.append("2 of 3 core ATS sections detected.")
    else:
        notes.append("Missing multiple core ATS sections (Experience, Skills, Education).")

    has_name = bool(parsed.contact.full_name)
    has_reach = bool(parsed.contact.email or parsed.contact.phone)
    if has_name and has_reach:
        score += 2
    elif has_name or has_reach:
        score += 1
        notes.append("Incomplete contact header (ensure name and email/phone are present).")
    else:
        notes.append("Missing standard contact header information.")

    if len(extracted_text.strip()) >= 150:
        score += 2
    elif len(extracted_text.strip()) > 0:
        score += 1
        notes.append("Extracted text is very brief (< 150 characters).")

    skill_count = len(parsed.skills.uncategorized) + sum(
        len(c.items) for c in parsed.skills.categories
    )
    if skill_count >= 3:
        score += 1
    else:
        notes.append("Dedicated technical skills list has fewer than 3 skills.")

    return min(score, 7), notes


def _score_formatting_deterministic(
    parsed: ParsedResume,
    signals: DeterministicSignals,
    *,
    page_count: int,
    extraction_method: str,
) -> tuple[int, list[str]]:
    score = 0
    notes: list[str] = []

    is_pdf = extraction_method in {
        "pymupdf",
        "pdfplumber",
        "pymupdf+pdfplumber",
        "ocr",
        "pymupdf+ocr",
    }
    if is_pdf:
        if page_count == 1:
            score += 2
            notes.append("PDF length is 1 page, meeting the strict single-page target.")
        elif page_count == 2:
            score += 1
            notes.append("PDF length is 2 pages; tighten content to fit a strict single page.")
        else:
            notes.append(f"PDF length ({page_count} pages) exceeds strict single-page target.")
    else:
        if 200 <= signals.word_count <= 700:
            score += 2
            notes.append(f"Word count ({signals.word_count}) fits single-page structural target.")
        elif 120 <= signals.word_count < 200 or 700 < signals.word_count <= 950:
            score += 1
            notes.append(
                f"Word count ({signals.word_count}) may spill past 1 page; target 200-700 words."
            )
        else:
            notes.append(f"Word count ({signals.word_count}) is outside 200-700 single-page range.")

    if signals.date_format_consistent:
        score += 1
    else:
        notes.append(f"Mixed date formats detected: {', '.join(signals.date_formats_detected)}.")

    all_bullets = [
        b
        for exp in parsed.experience
        for b in (*exp.responsibilities, *exp.achievements)
        if b.strip()
    ]
    long_bullets = [b for b in all_bullets if len(b.split()) > 55]
    if signals.total_bullets > 0 and signals.avg_bullet_word_length <= 32 and not long_bullets:
        score += 2
    elif signals.total_bullets > 0 and signals.avg_bullet_word_length <= 42:
        score += 1
        notes.append("Some bullets are verbose; aim for concise 1-2 line bullets.")
    else:
        notes.append("Bullet formatting needs tighter conciseness or lacks bulleted structure.")

    return min(score, 5), notes


def _score_grammar_deterministic(
    extracted_text: str,
    signals: DeterministicSignals,
) -> tuple[int, list[str]]:
    score = 0
    notes: list[str] = []

    if not signals.first_person_pronouns:
        score += 1
    else:
        notes.append(
            f"Detected {len(signals.first_person_pronouns)} bullet(s) using first-person pronouns."
        )

    has_placeholders = bool(_PLACEHOLDER_RE.search(extracted_text))
    passive_threshold = max(2, signals.total_bullets // 4)
    if not has_placeholders and len(signals.passive_voice_bullets) <= passive_threshold:
        score += 1
    else:
        if has_placeholders:
            notes.append("Placeholder text (e.g., TBD/TODO/Lorem Ipsum) detected.")
        if len(signals.passive_voice_bullets) > passive_threshold:
            notes.append("Frequent passive voice phrasing detected across bullets.")

    return min(score, 2), notes


async def score_resume(
    *,
    parsed: ParsedResume,
    extracted_text: str,
    signals: DeterministicSignals | None = None,
    analysis_report: ResumeAnalysisReport | None = None,
    target_role: str | None = None,
    target_seniority: str | None = None,
    page_count: int = 1,
    extraction_method: str = "text",
    task: AITask = AITask.SCORING,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> tuple[ResumeScoreReport, str]:
    """Run hybrid deterministic + OpenRouter critic scoring and enforce canonical math."""
    resolved_signals = signals or compute_deterministic_signals(parsed, extracted_text)
    det_subscores = compute_deterministic_subscores(
        parsed,
        extracted_text,
        resolved_signals,
        page_count=page_count,
        extraction_method=extraction_method,
    )

    det_context: dict[str, dict[str, Any]] = {
        spec.key: {
            "deterministic_score": det_subscores.get(spec.key, (0, []))[0],
            "deterministic_max": spec.deterministic_max,
            "ai_max": spec.ai_max,
            "notes": det_subscores.get(spec.key, (0, []))[1],
        }
        for spec in CANONICAL_CATEGORIES
    }

    masked_parsed = mask_parsed_resume_pii(parsed)
    masked_text = mask_contact_pii(extracted_text)

    raw_ai, completion = await ai_router.generate_structured(
        task=task,
        system_prompt=SCORING_SYSTEM_PROMPT,
        user_prompt=build_scoring_user_prompt(
            masked_parsed_resume=masked_parsed,
            masked_extracted_text=masked_text,
            deterministic_signals=resolved_signals.model_dump(),
            deterministic_subscores=det_context,
            analysis_report=analysis_report.model_dump() if analysis_report else None,
            target_role=target_role,
            target_seniority=target_seniority,
        ),
        response_schema=AIScoreRawOutput,
        db=db,
        project_id=project_id,
    )

    ai_by_key = {cat.key: cat for cat in raw_ai.categories}
    assembled_categories: list[CategoryScore] = []

    for spec in CANONICAL_CATEGORIES:
        ai_cat = ai_by_key[spec.key]
        det_score, det_notes = det_subscores.get(spec.key, (0, []))
        clamped_ai = max(0, min(ai_cat.ai_score, spec.ai_max))
        combined_evidence = list(ai_cat.evidence)
        for note in det_notes:
            if note not in combined_evidence:
                combined_evidence.append(note)

        assembled_categories.append(
            CategoryScore(
                key=spec.key,
                name=spec.name,
                score=det_score + clamped_ai,
                max_score=spec.max_score,
                deterministic_score=det_score,
                ai_score=clamped_ai,
                reason=ai_cat.reason,
                evidence=combined_evidence,
                recommendations=ai_cat.recommendations,
            )
        )

    report = ResumeScoreReport(
        overall_score=sum(cat.score for cat in assembled_categories),
        max_possible_score=100,
        categories=assembled_categories,
        reviewer_perspectives=raw_ai.reviewer_perspectives,
        strengths=raw_ai.strengths,
        critical_weaknesses=raw_ai.critical_weaknesses,
        recruiter_concerns=raw_ai.recruiter_concerns,
        priority_improvements=raw_ai.priority_improvements,
    )
    return report, completion.model
