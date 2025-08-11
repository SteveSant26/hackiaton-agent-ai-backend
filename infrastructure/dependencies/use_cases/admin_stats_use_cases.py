from __future__ import annotations

from fastapi import Depends

from application.use_cases.admin.get_admin_stats_use_case import GetAdminStatsUseCase
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from application.use_cases.generate_company_insights import (
    GenerateCompanyInsightsUseCase,
)
from domain.repositories.admin_stats_repository import IAdminStatsRepository
from infrastructure.dependencies.repositories.database_repos import (
    get_alt_risk_score_repository,
    get_company_repository,
    get_financial_statement_repository,
)
from infrastructure.dependencies.use_cases.risk_use_cases import get_scoring_service
from infrastructure.dependencies.llm import get_llm_factory
from ..repositories.admin_stats_repo import get_admin_stats_repository


def get_admin_stats_use_case(
    repo: IAdminStatsRepository = Depends(get_admin_stats_repository),
) -> GetAdminStatsUseCase:
    return GetAdminStatsUseCase(repo)


def get_dashboard_use_case(
    scoring_service = Depends(get_scoring_service),  # type: ignore
):
    return GetDashboardDataUseCase(
        score_repo=get_alt_risk_score_repository(),
        fin_repo=get_financial_statement_repository(),
        company_repo=get_company_repository(),
        risk_scoring_service=scoring_service,
    )


def get_generate_company_insights_use_case() -> GenerateCompanyInsightsUseCase:
    factory = get_llm_factory()
    return GenerateCompanyInsightsUseCase(factory)


__all__ = [
    "get_admin_stats_use_case",
    "get_dashboard_use_case",
    "get_generate_company_insights_use_case",
]
