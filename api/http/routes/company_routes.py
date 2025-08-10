from fastapi import APIRouter, Depends, Request

from api.http.common.filters.specific_filters import get_company_filter_params
from api.http.common.pagination import get_pagination_params
from api.http.common.sort import get_sort_params
from api.http.common.response_utils import create_paginated_response
from dtos.common import PaginatedResponseDTO
from application.use_cases.company.get_companies_paginated import (
    GetCompaniesPaginatedUseCase,
)
from application.use_cases.company.get_company_by_ruc import (
    GetCompanyByRucUseCase,
)
from dtos.response.company.company_response_dto import CompanyResponseDTO
from infrastructure.dependencies.use_cases.company_use_cases import (
    get_companies_paginated_use_case,
    get_company_by_ruc_use_case,
)
from infrastructure.logging import get_logger

logger = get_logger("routes.company")
company_router = APIRouter(prefix="/companies", tags=["companies"])


@company_router.get(
    "/",
    response_model=PaginatedResponseDTO[CompanyResponseDTO],
    summary="Listar compañías paginadas",
)
async def list_companies(
    request: Request,
    pagination=Depends(get_pagination_params),
    filters=Depends(get_company_filter_params),
    sort=Depends(get_sort_params),
    use_case: GetCompaniesPaginatedUseCase = Depends(get_companies_paginated_use_case),
) -> PaginatedResponseDTO[CompanyResponseDTO]:
    """Devuelve una lista paginada/filtrada de compañías."""
    logger.info(
        "[GET /companies] pagination=%s filters=%s sort=%s",
        pagination,
        filters,
        sort,
    )
    items, total = await use_case.execute(pagination, filters, sort)
    logger.debug("[GET /companies] returning %s of %s", len(items), total)
    return create_paginated_response(
        items=items, total_count=total, pagination=pagination, request=request
    )


@company_router.get(
    "/{ruc}",
    response_model=CompanyResponseDTO,
    summary="Obtener compañía por RUC (upsert si scraping)",
)
async def get_company_by_ruc(
    ruc: str,
    use_case: GetCompanyByRucUseCase = Depends(get_company_by_ruc_use_case),
) -> CompanyResponseDTO:
    """Obtiene (y si es necesario crea/actualiza) la compañía correspondiente al RUC."""
    logger.info("[GET /companies/%s] request", ruc)
    result = await use_case.execute(ruc)
    logger.debug("[GET /companies/%s] result id=%s", ruc, getattr(result, "id", None))
    return result
