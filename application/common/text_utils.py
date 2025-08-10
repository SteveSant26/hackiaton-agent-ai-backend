from __future__ import annotations

TRUNCATION_SUFFIX = "\n...[texto recortado]"


def truncate_snippet(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + TRUNCATION_SUFFIX


__all__ = ["truncate_snippet", "TRUNCATION_SUFFIX"]
