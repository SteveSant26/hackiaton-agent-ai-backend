from __future__ import annotations
from fastapi import APIRouter, Depends
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from infrastructure.dependencies.repositories.database_repos import (
    get_alt_risk_score_repository,
    get_financial_statement_repository,
    get_company_repository,
)


def get_dashboard_use_case() -> GetDashboardDataUseCase:
    return GetDashboardDataUseCase(
        score_repo=get_alt_risk_score_repository(),
        fin_repo=get_financial_statement_repository(),
        company_repo=get_company_repository(),
    )


dashboard_router = APIRouter(prefix="/companies", tags=["Dashboard"])


@dashboard_router.get("/{tax_id}/dashboard")
async def get_company_dashboard(
    tax_id: str, uc: GetDashboardDataUseCase = Depends(get_dashboard_use_case)
):
    return await uc.execute(tax_id)
