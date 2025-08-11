from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from application.use_cases.admin.get_admin_stats_use_case import GetAdminStatsUseCase
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from application.use_cases.generate_company_insights import (
    GenerateCompanyInsightsUseCase,
)
from dtos.response.admin_stats_response import AdminStatsResponseDTO
from infrastructure.dependencies.use_cases.admin_stats_use_cases import (
    get_admin_stats_use_case,
    get_dashboard_use_case,
    get_generate_company_insights_use_case,
)
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)


from domain.enums.user_roles import UserRole
from dtos.response.user import UserBaseResponseDTO

stats_router = APIRouter(prefix="/admin/stats", tags=["Stats"])


@stats_router.get("/overview", response_model=AdminStatsResponseDTO)
async def get_overview(
    _user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: GetAdminStatsUseCase = Depends(get_admin_stats_use_case),
    days: int = Query(30, ge=1, le=365, description="Days window for time series"),
) -> AdminStatsResponseDTO:
    role = getattr(_user, "role", None)
    if role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    return await use_case.execute(days=days)


@stats_router.get("/company/{tax_id}/")
async def get_company_dashboard(
    tax_id: str,
    recalc_score: bool = Query(
        False, description="Recalcular score alternativo on-the-fly si no existe"
    ),
    uc: GetDashboardDataUseCase = Depends(get_dashboard_use_case),
    insights_uc: GenerateCompanyInsightsUseCase = Depends(
        get_generate_company_insights_use_case
    ),
):
    """Dashboard detallado de la compañía con insights de IA SIEMPRE incluidos.

    Nota: Se eliminó el parámetro include_llm para garantizar que los clientes siempre
    reciban la clave 'llm_insights'. Si la generación LLM falla, se devuelve None o
    un mensaje mínimo manejado por el use case.
    """
    dashboard = await uc.execute(tax_id, recalc=recalc_score)
    dashboard.setdefault("scenarios", [])
    # Siempre generar insights LLM (robusto a fallos internos -> None)
    insights = await insights_uc.execute(dashboard)
    dashboard["llm_insights"] = insights
    return dashboard


