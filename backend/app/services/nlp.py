"""Shared cached spaCy NLP loader to avoid duplicate model instances in memory."""

from functools import lru_cache
from typing import Any

import spacy

from app.core.config import settings


@lru_cache(maxsize=1)
def get_spacy_nlp() -> Any | None:
    """Load configured spaCy model once per process, returning None if unavailable."""
    try:
        return spacy.load(settings.spacy_model)
    except Exception:
        return None
