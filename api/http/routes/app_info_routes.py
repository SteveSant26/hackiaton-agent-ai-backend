from fastapi import APIRouter, Depends

from application.use_cases.get_app_info_use_case import GetAppInfoUseCase
from dtos.response.app_info_response import AppInfoResponseDTO
from infrastructure.dependencies.use_cases.app_info_use_cases import (
    get_app_info_use_case,
)
from infrastructure.logging import get_logger

logger = get_logger("routes.app_info")
app_info_router = APIRouter(prefix="/app-info", tags=["App Info"])


@app_info_router.get(
    "/",
    response_model=AppInfoResponseDTO,
    summary="Obtener información de la aplicación",
)
async def get_app_info(
    use_case: GetAppInfoUseCase = Depends(get_app_info_use_case),
) -> AppInfoResponseDTO:
    """Devuelve metadatos básicos de despliegue y versión de la aplicación."""
    logger.info("[GET /app-info] request received")
    result = await use_case.execute()
    logger.debug("[GET /app-info] returning: %s", result.model_dump())
    return result
