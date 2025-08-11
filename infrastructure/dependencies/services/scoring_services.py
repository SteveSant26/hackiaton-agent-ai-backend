from __future__ import annotations
"""Providers para servicios de scoring."""
from application.services.alt_scoring_service import AltScoringService

_singleton_alt: AltScoringService | None = None

def get_alt_scoring_service() -> AltScoringService:
    global _singleton_alt
    if _singleton_alt is None:
        _singleton_alt = AltScoringService()
    return _singleton_alt

__all__ = ["get_alt_scoring_service"]
