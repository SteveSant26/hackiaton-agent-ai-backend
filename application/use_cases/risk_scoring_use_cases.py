from application.services.risk_scoring_service import RiskScoringService
from dtos.request.risk_scoring_request import (
    RiskScoringRequestDTO,
    RiskSimulationRequestDTO,
)
from dtos.response.risk_scoring_response import (
    RiskScoringResponseDTO,
    RiskSimulationResponseDTO,
)


class ComputeRiskScoreUseCase:
    def __init__(self, service: RiskScoringService):
        self.service = service

    def execute(self, req: RiskScoringRequestDTO) -> RiskScoringResponseDTO:
        s, level, limit, reason = self.service.compute_score(
            monthly_revenue=req.monthly_revenue,
            monthly_expenses=req.monthly_expenses,
            cash_on_hand=req.cash_on_hand,
            assets=req.assets,
            liabilities=req.liabilities,
            digital_presence_score=req.digital_presence_score,
            social_sentiment_score=req.social_sentiment_score,
            supplier_refs_score=req.supplier_refs_score,
            payment_history_score=req.payment_history_score,
        )
        return RiskScoringResponseDTO(
            score=round(s, 4),
            risk_level=level,
            recommended_credit_limit=round(limit, 2),
            rationale=reason,
        )


class SimulateRiskUseCase:
    def __init__(self, service: RiskScoringService):
        self.service = service

    def execute(self, req: RiskSimulationRequestDTO) -> RiskSimulationResponseDTO:
        s0, _, _, _ = self.service.compute_score(
            monthly_revenue=req.monthly_revenue,
            monthly_expenses=req.monthly_expenses,
            cash_on_hand=req.cash_on_hand,
            assets=req.assets,
            liabilities=req.liabilities,
            digital_presence_score=req.digital_presence_score,
            social_sentiment_score=req.social_sentiment_score,
            supplier_refs_score=req.supplier_refs_score,
            payment_history_score=req.payment_history_score,
        )

        s1, level1, limit1, reason1 = self.service.simulate(
            monthly_revenue=req.monthly_revenue,
            monthly_expenses=req.monthly_expenses,
            cash_on_hand=req.cash_on_hand,
            assets=req.assets,
            liabilities=req.liabilities,
            delta_revenue_pct=req.delta_revenue_pct,
            delta_expenses_pct=req.delta_expenses_pct,
            delta_sentiment=req.delta_sentiment,
            digital_presence_score=req.digital_presence_score,
            social_sentiment_score=req.social_sentiment_score,
            supplier_refs_score=req.supplier_refs_score,
            payment_history_score=req.payment_history_score,
        )

        return RiskSimulationResponseDTO(
            score=round(s1, 4),
            risk_level=level1,
            recommended_credit_limit=round(limit1, 2),
            rationale=reason1,
            delta_score=round(s1 - s0, 4),
            notes="Simulación aplicada",
        )
