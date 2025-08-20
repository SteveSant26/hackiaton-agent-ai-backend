"""Dependencias para servicios de generación de gráficos."""

from fastapi import Depends
from application.services.chart_generation_service import ChartGenerationService
from application.services.file_upload_service import FileUploadService
from infrastructure.dependencies.use_cases.file_use_cases import get_file_upload_service


def get_chart_generation_service(
    file_upload_service: FileUploadService = Depends(get_file_upload_service)
) -> ChartGenerationService:
    """Crea una instancia del servicio de generación de gráficos."""
    return ChartGenerationService(file_upload_service=file_upload_service)


__all__ = ["get_chart_generation_service"]
