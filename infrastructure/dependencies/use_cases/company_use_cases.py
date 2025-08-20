from fastapi import Depends

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.company import (
    GetCompaniesPaginatedUseCase,
    GetCompanyByRucUseCase,
    UpdateCompanyByRucUseCase,
)
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.dependencies.mappers import get_company_mapper
from infrastructure.dependencies.repositories import (
    get_company_repository,
)
from infrastructure.dependencies.factories.multi_company_data_source import (
    build_multi_source_company_data_source,
)
from infrastructure.dependencies.services.risk_scoring_services import (
    get_risk_scoring_service,
)
from infrastructure.dependencies.services.scoring_services import (
    get_simple_risk_scoring_service,
)


def get_companies_paginated_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompaniesPaginatedUseCase:
    return GetCompaniesPaginatedUseCase(company_repo, company_mapper)


def get_company_by_ruc_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompanyByRucUseCase:
    """Devuelve use case GetCompanyByRuc usando fuente combinada (Supercias + SRI)."""
    ds = build_multi_source_company_data_source()
    return GetCompanyByRucUseCase(
        company_repo=company_repo,
        data_source=ds,
    risk_scoring=get_risk_scoring_service(),
        company_mapper=company_mapper,
    )


def get_update_company_by_ruc_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> UpdateCompanyByRucUseCase:
    return UpdateCompanyByRucUseCase(company_repo=company_repo, company_mapper=company_mapper)


__all__ = [
    "get_companies_paginated_use_case",
    "get_company_by_ruc_use_case",
    "get_update_company_by_ruc_use_case",
]
