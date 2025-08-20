from __future__ import annotations

from application.services.risk_scoring_service import RiskScoringService

_singleton_risk: RiskScoringService | None = None


def get_risk_scoring_service() -> RiskScoringService:
    global _singleton_risk
    if _singleton_risk is None:
        _singleton_risk = RiskScoringService()
    return _singleton_risk


__all__ = ["get_risk_scoring_service"]
