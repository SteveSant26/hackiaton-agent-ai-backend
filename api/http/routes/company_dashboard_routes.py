from __future__ import annotations
from fastapi import APIRouter, Depends, Query
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from infrastructure.dependencies.repositories.database_repos import (
    get_alt_risk_score_repository,
    get_financial_statement_repository,
    get_company_repository,
)
from infrastructure.dependencies.use_cases.risk_use_cases import get_scoring_service
from application.services.risk_scoring_service import RiskScoringService


def get_dashboard_use_case(
    scoring: RiskScoringService = Depends(get_scoring_service),
) -> GetDashboardDataUseCase:
    """Factory de use case con RiskScoringService inyectado.

    Si no existe un score persistido, permitirá cálculo on-the-fly con escenarios.
    """
    return GetDashboardDataUseCase(
        score_repo=get_alt_risk_score_repository(),
        fin_repo=get_financial_statement_repository(),
        company_repo=get_company_repository(),
        risk_scoring_service=scoring,
    )


dashboard_router = APIRouter(prefix="/companies", tags=["Dashboard"])


@dashboard_router.get("/{tax_id}/dashboard")
async def get_company_dashboard(
    tax_id: str,
    recalc: bool = Query(
        False,
        description="Forzar recálculo del score incluso si ya existe uno persistido",
    ),
    uc: GetDashboardDataUseCase = Depends(get_dashboard_use_case),
):
    return await uc.execute(tax_id, recalc=recalc)
