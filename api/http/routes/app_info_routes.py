from fastapi import APIRouter, Depends

from application.use_cases.get_app_info_use_case import GetAppInfoUseCase
from application.use_cases.update_app_info_use_case import UpdateAppInfoUseCase
from dtos.response.app_info_response import AppInfoResponseDTO
from infrastructure.dependencies.use_cases.app_info_use_cases import \
    get_app_info_use_case, get_update_app_info_use_case
from infrastructure.logging import get_logger
from dtos.request.app_info_request import UpdateAppInfoRequestDTO

app_info_router = APIRouter(prefix="/app-info", tags=["App Info"])
logger = get_logger("app_info_routes")


@app_info_router.get("/", response_model=AppInfoResponseDTO)
async def get_app_info(use_case: GetAppInfoUseCase = Depends(get_app_info_use_case)):
    """
    Obtener información de la aplicación
    """
    logger.info("Fetching app info")
    return await use_case.execute()


@app_info_router.put("/", response_model=AppInfoResponseDTO)
async def update_app_info(
    payload: UpdateAppInfoRequestDTO,
    use_case: UpdateAppInfoUseCase = Depends(get_update_app_info_use_case),
):
    """Actualizar información de la aplicación"""
    logger.info("Updating app info")
    return await use_case.execute(payload)
