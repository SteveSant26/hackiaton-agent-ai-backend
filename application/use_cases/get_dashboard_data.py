from __future__ import annotations
"""GetDashboardDataUseCase

Compone datos para el dashboard: último score, últimos estados financieros, resumen de contribuciones y faltantes.
Para MVP no calcula comparativos sectoriales reales: deja placeholders para futura extensión.
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.score_repository import IScoreRepository
from domain.repositories.financial_statement_repository import IFinancialStatementRepository
from domain.repositories.company_repository import ICompanyRepository
from application.services.risk_scoring_service import RiskScoringService


class GetDashboardDataUseCase(BaseUseCase[str, dict]):
    def __init__(
        self,
        score_repo: IScoreRepository,
        fin_repo: IFinancialStatementRepository,
        company_repo: ICompanyRepository,
        risk_scoring_service: RiskScoringService | None = None,
    ):
        super().__init__()
        self.score_repo = score_repo
        self.fin_repo = fin_repo
        self.company_repo = company_repo
        self._risk_scoring_service = risk_scoring_service  # opcional (para on-the-fly)

    async def execute(self, tax_id: str, *, recalc: bool = False) -> dict:
        if not tax_id:
            raise ValueError("tax_id requerido")
        company = await self.company_repo.get_by_id(tax_id)  # type: ignore[attr-defined]
        last_score = None if recalc else await self.score_repo.get_last_for_company(tax_id)
        financials = await self.fin_repo.get_latest(tax_id, limit=2)
        score_payload = last_score.model_dump() if last_score else None
        scenarios: list[dict] = []
        # Si no hay score persistido y tenemos servicio de scoring, construimos payload mínimo
        if score_payload is None and self._risk_scoring_service:
            # Construcción muy básica: se podrían mapear variables reales más adelante.
            base_payload = {"company": {"tax_id": tax_id}}
            raw = self._risk_scoring_service.compute(base_payload)
            # Adaptar a shape persistido parcial
            score_payload = {
                "id": "on_the_fly",
                "tax_id": tax_id,
                "application_id": "n/a",
                "score": raw.get("final_score"),
                "risk_class": raw.get("risk_level"),
                "recommended_credit_limit": _derive_credit_limit(raw.get("final_score")),
                "dimension_breakdown": {d["variable"]: d["weighted_score"] for d in raw.get("details", [])},
                "driver_contributions": [],
                "missing_variables": raw.get("imputation", {}).get("variables", []),
            }
            scenarios = raw.get("scenarios", [])
        elif score_payload is not None:
            # Placeholder: escenarios requerirían recomputar usando RiskScoringService con variables originales
            scenarios = []
        contributions = []
        if score_payload:
            for dim, val in score_payload.get("dimension_breakdown", {}).items():
                contributions.append({"dimension": dim, "value": val})
        return {
            "company": company.model_dump() if company else {"tax_id": tax_id},
            "score": score_payload,
            "financials": [f.model_dump() for f in financials],
            "contributions": contributions,
            "sector_comparison": None,  # placeholder
            "missing_data": score_payload.get("missing_variables") if score_payload else [],
            "scenarios": scenarios,
        }


def _derive_credit_limit(score: float | None) -> float:
    if score is None:
        return 0.0
    # Regla heurística simple: límite = score normalizado * 100k USD
    return round(float(score) * 100_000, 2)


__all__ = ["GetDashboardDataUseCase"]
