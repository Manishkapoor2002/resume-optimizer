"""Deterministic checks for protected facts in generated resume content."""

import json
import re
from collections.abc import Iterable
from typing import Any

from app.core.errors import ConflictError
from app.schemas.document import ParsedResume
from app.services.resume_formatting import normalize_resume_for_export


def validate_rewrite_facts(
    source: ParsedResume, candidate: ParsedResume, evidence: Iterable[str] = ()
) -> None:
    """Reject changed identity fields and unsupported skills or numeric claims.

    This is a deterministic guard, not a proof of semantic equivalence of prose.
    User-approved evidence may support new skills and metrics, but employment and
    education identities must first be corrected in the verified profile.
    """
    original = normalize_resume_for_export(source).model_dump()
    rewritten = normalize_resume_for_export(candidate).model_dump()
    protected = {
        "experience": ("company", "job_title", "start_date", "end_date", "is_current"),
        "education": ("institution", "degree", "field_of_study", "start_date", "end_date", "gpa"),
        "projects": ("name", "role", "date_range", "url"),
        "certifications": ("name", "issuer", "date", "credential_id"),
        "publications": ("title", "venue", "date", "url"),
    }

    def fail() -> None:
        raise ConflictError(
            "AI rewrite changed or introduced unverified facts. "
            "Review the verified profile and retry.",
            code="REWRITE_UNVERIFIED_FACTS",
            retryable=True,
        )

    for section, fields in protected.items():

        def identities(data: dict[str, Any]) -> list[str]:
            return sorted(
                json.dumps({field: row[field] for field in fields}, sort_keys=True)
                for row in data[section]
            )

        if identities(original) != identities(rewritten):
            fail()

    # Do not include identifiers/contact data as evidence for achievement metrics.
    def prose(data: dict[str, Any]) -> str:
        filtered = {key: value for key, value in data.items() if key != "contact"}
        return json.dumps(filtered, ensure_ascii=False)

    support = (prose(original) + " " + " ".join(evidence)).casefold()
    numeric = re.compile(r"(?<![\w])\d+(?:[.,]\d+)*(?:%|[kKmMbB])?")
    if set(numeric.findall(prose(rewritten).casefold())) - set(numeric.findall(support)):
        fail()
    skills = rewritten["skills"]["uncategorized"] + [
        item for group in rewritten["skills"]["categories"] for item in group["items"]
    ]
    skills += [
        item
        for section in ("experience", "projects")
        for row in rewritten[section]
        for item in row["technologies"]
    ]
    for skill in skills:
        if not re.search(r"(?<!\w)" + re.escape(skill.casefold()) + r"(?!\w)", support):
            fail()
