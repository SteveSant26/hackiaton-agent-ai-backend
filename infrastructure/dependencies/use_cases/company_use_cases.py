from fastapi import Depends

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.company.get_companies_paginated import (
    GetCompaniesPaginatedUseCase,
)
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.dependencies.mappers import get_company_mapper
from infrastructure.dependencies.repositories.database_repos import (
    get_company_repository,
)
from infrastructure.scrappers.supercias_scraper import SuperciasHttpScraper


def get_companies_paginated_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompaniesPaginatedUseCase:
    return GetCompaniesPaginatedUseCase(company_repo, company_mapper)


def get_company_by_ruc_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompanyByRucUseCase:
    return GetCompanyByRucUseCase(
        company_repo=company_repo,
        data_source=SuperciasHttpScraper(),
        company_mapper=company_mapper,
    )


__all__ = [
    "get_companies_paginated_use_case",
    "get_company_by_ruc_use_case",
]
