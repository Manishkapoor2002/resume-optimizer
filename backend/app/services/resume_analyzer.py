"""Hybrid resume analysis combining deterministic rules, spaCy NLP, and OpenRouter AI."""

import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import spacy
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import mask_contact_pii
from app.schemas.analysis import (
    BulletFlag,
    DetectedGap,
    DeterministicSignals,
    ResumeAnalysisReport,
)
from app.schemas.document import ParsedResume
from app.services.ai.model_config import AITask
from app.services.ai.prompts.analysis import (
    ANALYSIS_SYSTEM_PROMPT,
    build_analysis_user_prompt,
)
from app.services.ai.router import AIRouter

_QUANTIFIED_RE = re.compile(
    r"(?:\$\s*\d+(?:[.,]\d+)?(?:\s*[kmbKMB])?)"
    r"|(?:\b\d+(?:[.,]\d+)?\s*(?:%|percent|x|ms|s|k|m|b|hrs?|hours?|days?|weeks?|months?|years?|users?|customers?|clients?|requests?|req/s|rps|qps|gb|mb|tb)\b)"
    r"|(?:\b\d{2,}\+?)",
    re.IGNORECASE,
)

_WEAK_PHRASES = (
    "worked on",
    "helped with",
    "helped to",
    "responsible for",
    "assisted with",
    "assisted in",
    "tasked with",
    "participated in",
    "duties included",
    "handled",
    "dealt with",
)

_FIRST_PERSON_RE = re.compile(r"\b(I|me|my|mine|myself)\b")
_PASSIVE_FALLBACK_RE = re.compile(r"\b(?:was|were|is|are|been)\s+[a-z]+ed\b", re.IGNORECASE)

_MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


@lru_cache(maxsize=1)
def _load_spacy_model() -> Any | None:
    """Load configured spaCy model once, returning None if unavailable."""
    try:
        return spacy.load(settings.spacy_model)
    except Exception:
        return None


def compute_deterministic_signals(
    parsed: ParsedResume,
    extracted_text: str,
) -> DeterministicSignals:
    """Compute rule-based and spaCy NLP signals from parsed resume and raw text."""
    word_count = len(extracted_text.split())
    section_completeness = {
        "contact": bool(parsed.contact.full_name or parsed.contact.email or parsed.contact.phone),
        "summary": bool(parsed.professional_summary and parsed.professional_summary.strip()),
        "experience": len(parsed.experience) > 0,
        "skills": bool(parsed.skills.categories or parsed.skills.uncategorized),
        "education": len(parsed.education) > 0,
    }

    bullets, bullets_per_role = _collect_bullets(parsed)
    total_bullets = len(bullets)
    bullet_word_counts = [len(text.split()) for _, text in bullets]
    avg_bullet_word_length = (
        round(sum(bullet_word_counts) / total_bullets, 1) if total_bullets else 0.0
    )

    quantified_count, weak_matches, pronoun_matches, repeated_starters = _analyze_bullet_patterns(
        bullets
    )
    quantified_ratio = round(quantified_count / total_bullets, 3) if total_bullets else 0.0
    near_duplicates = _find_near_duplicate_bullets(bullets)

    date_formats, date_consistent = _check_date_formats(parsed)
    detected_gaps = _detect_employment_gaps(parsed)

    nlp = _load_spacy_model()
    passive_bullets, avg_sentence_complexity, entities, nlp_mode = _run_nlp_checks(
        nlp=nlp,
        bullets=bullets,
        summary=parsed.professional_summary or "",
        extracted_text=extracted_text,
    )

    return DeterministicSignals(
        word_count=word_count,
        section_completeness=section_completeness,
        total_bullets=total_bullets,
        bullets_per_role=bullets_per_role,
        avg_bullet_word_length=avg_bullet_word_length,
        quantified_bullet_count=quantified_count,
        quantified_bullet_ratio=quantified_ratio,
        weak_verb_matches=weak_matches,
        first_person_pronouns=pronoun_matches,
        passive_voice_bullets=passive_bullets,
        repeated_starter_verbs=repeated_starters,
        near_duplicate_bullets=near_duplicates,
        date_formats_detected=date_formats,
        date_format_consistent=date_consistent,
        detected_gaps=detected_gaps,
        avg_sentence_complexity_words=avg_sentence_complexity,
        nlp_entities=entities,
        nlp_mode="spacy_en_core_web_sm" if nlp_mode else "fallback",
    )


def _collect_bullets(parsed: ParsedResume) -> tuple[list[tuple[str, str]], dict[str, int]]:
    bullets: list[tuple[str, str]] = []
    bullets_per_role: dict[str, int] = {}
    for exp in parsed.experience:
        role_bullets = [*exp.responsibilities, *exp.achievements]
        bullets_per_role[exp.id] = len(role_bullets)
        for bullet in role_bullets:
            if bullet.strip():
                bullets.append((exp.id, bullet.strip()))
    for proj in parsed.projects:
        for bullet in proj.highlights:
            if bullet.strip():
                bullets.append((proj.id, bullet.strip()))
    return bullets, bullets_per_role


def _analyze_bullet_patterns(
    bullets: list[tuple[str, str]],
) -> tuple[int, list[BulletFlag], list[BulletFlag], dict[str, int]]:
    quantified_count = 0
    weak_matches: list[BulletFlag] = []
    pronoun_matches: list[BulletFlag] = []
    starter_counts: dict[str, int] = {}

    for item_id, text in bullets:
        if _QUANTIFIED_RE.search(text):
            quantified_count += 1
        lower = text.lower()
        for phrase in _WEAK_PHRASES:
            if phrase in lower:
                weak_matches.append(
                    BulletFlag(item_id=item_id, quote=text, detail=f"Weak phrase: '{phrase}'")
                )
                break
        pronoun_match = _FIRST_PERSON_RE.search(text)
        if pronoun_match:
            pronoun_matches.append(
                BulletFlag(
                    item_id=item_id,
                    quote=text,
                    detail=f"First-person pronoun: '{pronoun_match.group(1)}'",
                )
            )
        words = re.findall(r"[a-zA-Z]+", lower)
        if words:
            starter_counts[words[0]] = starter_counts.get(words[0], 0) + 1

    repeated_starters = {verb: count for verb, count in starter_counts.items() if count >= 3}
    return quantified_count, weak_matches, pronoun_matches, repeated_starters


def _find_near_duplicate_bullets(bullets: list[tuple[str, str]]) -> list[BulletFlag]:
    duplicates: list[BulletFlag] = []
    tokenized = [
        (item_id, text, set(re.findall(r"[a-z0-9]+", text.lower()))) for item_id, text in bullets
    ]
    for i in range(len(tokenized)):
        id_a, text_a, set_a = tokenized[i]
        if len(set_a) < 4:
            continue
        for j in range(i + 1, len(tokenized)):
            id_b, text_b, set_b = tokenized[j]
            if len(set_b) < 4:
                continue
            union_len = len(set_a | set_b)
            if union_len == 0:
                continue
            similarity = len(set_a & set_b) / union_len
            if similarity >= 0.75:
                duplicates.append(
                    BulletFlag(
                        item_id=id_b,
                        quote=text_b,
                        detail=f"High similarity ({similarity:.0%}) with {id_a}: '{text_a}'",
                    )
                )
    return duplicates


def _classify_date_format(date_str: str | None) -> str | None:
    if not date_str:
        return None
    val = date_str.strip()
    if not val or val.lower() in {"present", "current", "now", "ongoing"}:
        return None
    if re.fullmatch(r"\d{4}-\d{2}", val):
        return "YYYY-MM"
    if re.fullmatch(r"\d{2}/\d{4}", val):
        return "MM/YYYY"
    if re.fullmatch(r"[A-Za-z]{3}\s+\d{4}", val):
        return "Mon YYYY"
    if re.fullmatch(r"[A-Za-z]{4,}\s+\d{4}", val):
        return "Month YYYY"
    if re.fullmatch(r"\d{4}", val):
        return "YYYY"
    return "Other"


def _check_date_formats(parsed: ParsedResume) -> tuple[list[str], bool]:
    formats: list[str] = []
    for exp in parsed.experience:
        for dt in (exp.start_date, exp.end_date):
            fmt = _classify_date_format(dt)
            if fmt and fmt not in formats:
                formats.append(fmt)
    for edu in parsed.education:
        for dt in (edu.start_date, edu.end_date):
            fmt = _classify_date_format(dt)
            if fmt and fmt not in formats:
                formats.append(fmt)
    return formats, len(formats) <= 1


def _parse_year_month(date_str: str | None, *, is_current: bool = False) -> tuple[int, int] | None:
    if is_current:
        now = datetime.now(UTC)
        return (now.year, now.month)
    if not date_str:
        return None
    val = date_str.strip()
    if val.lower() in {"present", "current", "now", "ongoing"}:
        now = datetime.now(UTC)
        return (now.year, now.month)

    m_iso = re.fullmatch(r"(\d{4})-(\d{1,2})", val)
    if m_iso:
        return int(m_iso.group(1)), max(1, min(12, int(m_iso.group(2))))

    m_slash = re.fullmatch(r"(\d{1,2})/(\d{4})", val)
    if m_slash:
        return int(m_slash.group(2)), max(1, min(12, int(m_slash.group(1))))

    m_mon = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", val)
    if m_mon:
        month = _MONTH_MAP.get(m_mon.group(1).lower())
        if month:
            return int(m_mon.group(2)), month

    m_year = re.fullmatch(r"(\d{4})", val)
    if m_year:
        return int(m_year.group(1)), 1

    return None


def _detect_employment_gaps(parsed: ParsedResume) -> list[DetectedGap]:
    intervals: list[tuple[int, int, str, str]] = []
    for exp in parsed.experience:
        start_ym = _parse_year_month(exp.start_date)
        end_ym = _parse_year_month(exp.end_date, is_current=exp.is_current)
        if start_ym and end_ym:
            start_months = start_ym[0] * 12 + start_ym[1]
            end_months = end_ym[0] * 12 + end_ym[1]
            if end_months >= start_months:
                intervals.append(
                    (
                        start_months,
                        end_months,
                        exp.start_date or "",
                        "Present" if exp.is_current else (exp.end_date or ""),
                    )
                )

    if len(intervals) < 2:
        return []

    intervals.sort(key=lambda item: item[0])
    gaps: list[DetectedGap] = []
    prev_end = intervals[0][1]
    prev_end_label = intervals[0][3]

    for start_m, end_m, start_label, end_label in intervals[1:]:
        gap_months = start_m - prev_end
        if gap_months > 3:
            gaps.append(
                DetectedGap(
                    from_date=prev_end_label,
                    to_date=start_label,
                    duration_months=gap_months,
                    note=f"Unexplained {gap_months}-month gap between roles.",
                )
            )
        if end_m > prev_end:
            prev_end = end_m
            prev_end_label = end_label

    return gaps


def _run_nlp_checks(
    *,
    nlp: Any | None,
    bullets: list[tuple[str, str]],
    summary: str,
    extracted_text: str,
) -> tuple[list[BulletFlag], float, list[str], bool]:
    passive_bullets: list[BulletFlag] = []
    sentence_lengths: list[int] = []
    entities: list[str] = []

    if nlp is None:
        for item_id, text in bullets:
            sentence_lengths.append(len(text.split()))
            if _PASSIVE_FALLBACK_RE.search(text):
                passive_bullets.append(
                    BulletFlag(item_id=item_id, quote=text, detail="Possible passive voice")
                )
        if summary.strip():
            sentence_lengths.append(len(summary.split()))
        avg_len = (
            round(sum(sentence_lengths) / len(sentence_lengths), 1) if sentence_lengths else 0.0
        )
        return passive_bullets, avg_len, entities, False

    for item_id, text in bullets:
        doc = nlp(text)
        sentence_lengths.append(len([t for t in doc if not t.is_punct and not t.is_space]))
        if any(tok.dep_ in {"auxpass", "nsubjpass"} for tok in doc):
            passive_bullets.append(
                BulletFlag(item_id=item_id, quote=text, detail="Passive voice detected (spaCy)")
            )

    if summary.strip():
        sum_doc = nlp(summary)
        for sent in sum_doc.sents:
            sentence_lengths.append(len([t for t in sent if not t.is_punct and not t.is_space]))

    full_doc = nlp(extracted_text[:20000])
    entities = _extract_spacy_entities(full_doc)
    avg_len = round(sum(sentence_lengths) / len(sentence_lengths), 1) if sentence_lengths else 0.0
    return passive_bullets, avg_len, entities, True


def _extract_spacy_entities(full_doc: Any) -> list[str]:
    entities: list[str] = []
    seen: set[str] = set()
    for ent in full_doc.ents:
        if ent.label_ not in {"ORG", "PRODUCT", "LANGUAGE"}:
            continue
        clean = ent.text.strip()
        if clean and clean.lower() not in seen and len(clean) <= 50:
            seen.add(clean.lower())
            entities.append(clean)
        if len(entities) >= 30:
            break
    return entities


def mask_parsed_resume_pii(parsed: ParsedResume) -> dict[str, Any]:
    """Return a copy of ParsedResume JSON with contact email/phone masked for external AI."""
    data = parsed.model_dump()
    contact = data.get("contact")
    if isinstance(contact, dict):
        if contact.get("email"):
            contact["email"] = "[EMAIL_REDACTED]"
        if contact.get("phone"):
            contact["phone"] = "[PHONE_REDACTED]"
    return data


async def analyze_resume(
    *,
    parsed: ParsedResume,
    extracted_text: str,
    target_role: str | None,
    target_seniority: str | None,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> tuple[DeterministicSignals, ResumeAnalysisReport, str]:
    """Run deterministic/NLP analysis followed by OpenRouter reasoning."""
    signals = compute_deterministic_signals(parsed, extracted_text)
    masked_parsed = mask_parsed_resume_pii(parsed)
    masked_text = mask_contact_pii(extracted_text)

    report, completion = await ai_router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt=ANALYSIS_SYSTEM_PROMPT,
        user_prompt=build_analysis_user_prompt(
            masked_parsed_resume=masked_parsed,
            masked_extracted_text=masked_text,
            deterministic_signals=signals.model_dump(),
            target_role=target_role,
            target_seniority=target_seniority,
        ),
        response_schema=ResumeAnalysisReport,
        db=db,
        project_id=project_id,
    )

    for idx, strength in enumerate(report.strengths, start=1):
        if not strength.id:
            strength.id = f"str_{idx}"
    for idx, weakness in enumerate(report.weaknesses, start=1):
        if not weakness.id:
            weakness.id = f"weak_{idx}"
    for idx, missing in enumerate(report.missing_information, start=1):
        if not missing.id:
            missing.id = f"miss_{idx}"
    for idx, opp in enumerate(report.improvement_opportunities, start=1):
        if not opp.id:
            opp.id = f"opp_{idx}"

    return signals, report, completion.model
