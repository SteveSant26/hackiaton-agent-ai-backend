from fastapi import APIRouter, Depends

from api.http.common.filters.base_filter import get_base_filter_params
from api.http.common.pagination import get_pagination_params
from api.http.common.sort import get_sort_params
from application.use_cases.company.get_companies_paginated import (
    GetCompaniesPaginatedUseCase,
)
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from dtos.response.company.company_response_dto import CompanyResponseDTO
from infrastructure.dependencies.use_cases.company_use_cases import (
    get_company_by_ruc_use_case,
    get_companies_paginated_use_case,
)


company_router = APIRouter(prefix="/companies", tags=["Companies"])


@company_router.get("/", response_model=list[CompanyResponseDTO])
async def list_companies(
    use_case: GetCompaniesPaginatedUseCase = Depends(get_companies_paginated_use_case),
    pagination=Depends(get_pagination_params),
    filters=Depends(get_base_filter_params),
    sort=Depends(get_sort_params),
):
    items, _ = await use_case.execute(pagination, filters, sort)
    return items


@company_router.get("/{ruc}", response_model=CompanyResponseDTO)
async def get_company_by_ruc(
    ruc: str,
    use_case: GetCompanyByRucUseCase = Depends(get_company_by_ruc_use_case),
):
    return await use_case.execute(ruc)
