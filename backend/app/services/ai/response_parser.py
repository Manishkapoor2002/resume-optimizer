"""Server-side JSON extraction and Pydantic validation for AI responses."""

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.errors import OpenRouterMalformedResponseError

ModelT = TypeVar("ModelT", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL | re.IGNORECASE)


def extract_json_text(raw_content: str) -> str:
    """Strip markdown code fences or surrounding prose to locate JSON payload."""
    stripped = raw_content.strip()
    if not stripped:
        raise OpenRouterMalformedResponseError("AI returned an empty response.")

    fence_match = _CODE_FENCE_RE.match(stripped)
    if fence_match:
        return fence_match.group(1).strip()

    first_brace = stripped.find("{")
    first_bracket = stripped.find("[")
    candidates = [idx for idx in (first_brace, first_bracket) if idx != -1]
    if not candidates:
        raise OpenRouterMalformedResponseError(
            "AI response did not contain a JSON object or array."
        )

    start = min(candidates)
    end_char = "}" if stripped[start] == "{" else "]"
    end = stripped.rfind(end_char)
    if end == -1 or end < start:
        raise OpenRouterMalformedResponseError("AI response contained truncated JSON.")

    return stripped[start : end + 1]


def parse_json_response(raw_content: str) -> dict[str, object] | list[object]:
    """Parse JSON from raw AI response text."""
    json_text = extract_json_text(raw_content)
    try:
        parsed = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise OpenRouterMalformedResponseError(f"AI returned invalid JSON: {exc.msg}.") from exc
    if not isinstance(parsed, (dict, list)):
        raise OpenRouterMalformedResponseError("AI JSON root must be an object or array.")
    return parsed


def validate_model_response(raw_content: str, schema: type[ModelT]) -> ModelT:
    """Extract JSON from AI text and validate strictly against a Pydantic schema."""
    parsed = parse_json_response(raw_content)
    try:
        return schema.model_validate(parsed)
    except ValidationError as exc:
        raise OpenRouterMalformedResponseError(
            f"AI JSON failed schema validation ({schema.__name__}): {exc.error_count()} errors."
        ) from exc
