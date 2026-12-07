"""Shared ATS-strict resume formatting helpers for Markdown, HTML/PDF, and DOCX makers."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.schemas.document import ContactInfo, ParsedResume

DATE_RANGE_SEP = " \u2013 "

CANONICAL_SECTION_TITLES: dict[str, str] = {
    "summary": "Professional Summary",
    "skills": "Skills",
    "experience": "Work Experience",
    "projects": "Projects",
    "education": "Education",
    "certifications": "Certifications",
    "achievements": "Achievements",
    "publications": "Publications",
}

_MONTH_ABBR: dict[int, str] = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}

_MONTH_NAME_TO_NUM: dict[str, int] = {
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


def _expand_year(raw_year: str) -> int:
    if len(raw_year) == 4:
        return int(raw_year)
    short = int(raw_year)
    return 2000 + short if short <= 49 else 1900 + short


def format_ats_date(raw: str | None) -> str | None:
    """Normalize parseable dates into consistent 'Mon YYYY' format (e.g., 'May 2023')."""
    val = (raw or "").strip()
    if not val:
        return None
    if val.lower() in {"present", "current", "now", "ongoing"}:
        return "Present"

    for pattern, year_idx, mon_idx in (
        (r"(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?", 1, 2),
        (r"(\d{1,2})[/-](\d{4})", 2, 1),
    ):
        match = re.fullmatch(pattern, val)
        if match:
            month = int(match.group(mon_idx))
            if 1 <= month <= 12:
                return f"{_MONTH_ABBR[month]} {int(match.group(year_idx))}"

    m_word = re.fullmatch(r"([A-Za-z]+)\.?\s+(?:'|\u2019)?(\d{2}|\d{4})", val)
    if m_word:
        month_num = _MONTH_NAME_TO_NUM.get(m_word.group(1).lower())
        if month_num is not None:
            return f"{_MONTH_ABBR[month_num]} {_expand_year(m_word.group(2))}"

    m_short_yr = re.fullmatch(r"(?:'|\u2019)(\d{2})", val)
    if m_short_yr:
        return str(_expand_year(m_short_yr.group(1)))

    return val


def format_ats_date_range(
    start: str | None,
    end: str | None,
    is_current: bool,
    *,
    separator: str = DATE_RANGE_SEP,
) -> str:
    """Format a standardized ATS date range such as 'May 2023 - Present'."""
    norm_start = format_ats_date(start) or ""
    norm_end = "Present" if is_current else (format_ats_date(end) or "")
    if norm_start and norm_end:
        return f"{norm_start}{separator}{norm_end}"
    return norm_start or norm_end


def format_freeform_date_range(raw: str | None) -> str | None:
    """Normalize a single freeform project date or range into canonical ATS formatting."""
    val = (raw or "").strip()
    if not val:
        return None
    parts = re.split(r"\s*(?:\u2013|\u2014|-|\bto\b)\s*", val, maxsplit=1)
    if len(parts) == 2 and parts[0] and parts[1]:
        left = format_ats_date(parts[0]) or parts[0]
        right = format_ats_date(parts[1]) or parts[1]
        return f"{left}{DATE_RANGE_SEP}{right}"
    return format_ats_date(val) or val


@dataclass(frozen=True)
class ContactLinkItem:
    """Structured contact item with optional validated hyperlink target."""

    label: str
    href: str | None = None


def sanitize_link_url(raw: str | None, *, allow_mailto: bool = False) -> str | None:
    """Return a safe http(s)/mailto href or None if empty/unsafe."""
    val = (raw or "").strip()
    if not val or any(ch.isspace() or ord(ch) < 32 for ch in val):
        return None
    lower = val.lower()
    if lower.startswith("mailto:"):
        if allow_mailto and "@" in val[7:]:
            return val
        return None
    if allow_mailto and "@" in val and "://" not in val and "/" not in val:
        return f"mailto:{val}"
    if "://" in val:
        parsed = urlsplit(val)
        if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
            return val
        return None
    if ":" in val.split("/", 1)[0]:
        return None
    candidate = f"https://{val}"
    parsed = urlsplit(candidate)
    if parsed.netloc and "." in parsed.netloc:
        return candidate
    return None


def format_link_label(raw: str) -> str:
    """Format a URL cleanly for resume display by stripping scheme/www/trailing slash."""
    cleaned = raw.strip()
    for prefix in ("mailto:", "https://", "http://"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    if cleaned.lower().startswith("www."):
        cleaned = cleaned[4:]
    return cleaned.rstrip("/")


_HOST_LABELS: tuple[tuple[str, str], ...] = (
    ("linkedin.com", "LinkedIn"),
    ("github.com", "GitHub"),
    ("learn.microsoft.com", "Microsoft Learn"),
    ("credly.com", "Credly"),
    ("leetcode.com", "LeetCode"),
    ("hackerrank.com", "HackerRank"),
    ("kaggle.com", "Kaggle"),
    ("medium.com", "Medium"),
    ("stackoverflow.com", "Stack Overflow"),
    ("scholar.google.com", "Google Scholar"),
    ("orcid.org", "ORCID"),
    ("behance.net", "Behance"),
    ("dribbble.com", "Dribbble"),
)


def _normalize_url_key(raw: str) -> str:
    """Return a canonical lowercase key for deduplicating URLs."""
    return format_link_label(raw).lower()


def friendly_link_label(raw: str, preferred: str | None = None) -> str:
    """Return a clean human-readable anchor label for a resume URL."""
    href = sanitize_link_url(raw)
    if not href:
        return raw.strip()
    host = (urlsplit(href).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    for domain, label in _HOST_LABELS:
        if host == domain or host.endswith(f".{domain}"):
            return label
    if preferred:
        return preferred
    return host or format_link_label(raw)


def format_contact_values(contact: ContactInfo) -> list[str]:
    """Return non-empty deduplicated contact display values in reading order."""
    return [entry.label for entry in format_contact_entries(contact)]


def format_contact_entries(contact: ContactInfo) -> list[ContactLinkItem]:
    """Return ordered, deduplicated contact items with validated clickable hrefs."""
    entries: list[ContactLinkItem] = []
    if contact.email and contact.email.strip():
        email_val = contact.email.strip()
        entries.append(
            ContactLinkItem(
                label=email_val,
                href=sanitize_link_url(email_val, allow_mailto=True),
            )
        )
    if contact.phone and contact.phone.strip():
        entries.append(ContactLinkItem(label=contact.phone.strip()))
    if contact.location and contact.location.strip():
        entries.append(ContactLinkItem(label=contact.location.strip()))

    seen_urls: set[str] = set()
    label_counts: dict[str, int] = {}
    link_candidates: list[tuple[str | None, str | None]] = [
        (contact.linkedin, "LinkedIn"),
        (contact.github, "GitHub"),
        (contact.portfolio, "Portfolio"),
        *((u, None) for u in contact.other_links),
    ]
    for url_val, preferred in link_candidates:
        if not url_val or not url_val.strip():
            continue
        raw = url_val.strip()
        key = _normalize_url_key(raw)
        if not key or key in seen_urls:
            continue
        seen_urls.add(key)
        href = sanitize_link_url(raw)
        base_label = friendly_link_label(raw, preferred=preferred) if href else raw
        count = label_counts.get(base_label, 0) + 1
        label_counts[base_label] = count
        display_label = base_label if count == 1 else f"{base_label} ({count})"
        entries.append(ContactLinkItem(label=display_label, href=href))
    return entries


def normalize_resume_for_export(resume: ParsedResume) -> ParsedResume:
    """Return a copy of ParsedResume with standardized dates for PDF/DOCX/MD rendering."""
    normalized = resume.model_copy(deep=True)
    for exp in normalized.experience:
        exp.start_date = format_ats_date(exp.start_date)
        exp.end_date = None if exp.is_current else format_ats_date(exp.end_date)
    for edu in normalized.education:
        edu.start_date = format_ats_date(edu.start_date)
        edu.end_date = format_ats_date(edu.end_date)
    for cert in normalized.certifications:
        cert.date = format_ats_date(cert.date)
    for pub in normalized.publications:
        pub.date = format_ats_date(pub.date)
    for proj in normalized.projects:
        if proj.date_range:
            proj.date_range = format_freeform_date_range(proj.date_range)
    return normalized
