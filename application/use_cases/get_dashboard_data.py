from __future__ import annotations
"""GetDashboardDataUseCase

Compone datos para el dashboard: último score, últimos estados financieros, resumen de contribuciones y faltantes.
Para MVP no calcula comparativos sectoriales reales: deja placeholders para futura extensión.
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.score_repository import IScoreRepository
from domain.repositories.financial_statement_repository import IFinancialStatementRepository
from domain.repositories.company_repository import ICompanyRepository


class GetDashboardDataUseCase(BaseUseCase[str, dict]):
    def __init__(
        self,
        score_repo: IScoreRepository,
        fin_repo: IFinancialStatementRepository,
        company_repo: ICompanyRepository,
    ):
        super().__init__()
        self.score_repo = score_repo
        self.fin_repo = fin_repo
        self.company_repo = company_repo

    async def execute(self, tax_id: str) -> dict:
        if not tax_id:
            raise ValueError("tax_id requerido")
        company = await self.company_repo.get_by_id(tax_id)  # type: ignore[attr-defined]
        last_score = await self.score_repo.get_last_for_company(tax_id)
        financials = await self.fin_repo.get_latest(tax_id, limit=2)
        score_payload = last_score.model_dump() if last_score else None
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
        }


__all__ = ["GetDashboardDataUseCase"]
