from __future__ import annotations
"""Providers para servicios de scoring."""
from application.services.alt_scoring_service import AltScoringService
from application.services.risk_scoring_service import RiskScoringService

_singleton_alt: AltScoringService | None = None
_singleton_simple_risk: RiskScoringService | None = None

def get_alt_scoring_service() -> AltScoringService:
    global _singleton_alt
    if _singleton_alt is None:
        _singleton_alt = AltScoringService()
    return _singleton_alt

def get_simple_risk_scoring_service() -> RiskScoringService:
    global _singleton_simple_risk
    if _singleton_simple_risk is None:
        _singleton_simple_risk = RiskScoringService()
    return _singleton_simple_risk

__all__ = ["get_alt_scoring_service", "get_simple_risk_scoring_service"]
