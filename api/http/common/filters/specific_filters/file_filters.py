from typing import Optional

from pydantic import Field

from ..base_filter import BaseFilterParams
from ..filter_dependency_factory import build_filter_dependency


class FileFilterParams(BaseFilterParams):
    """Filtros específicos para archivos"""

    type_file: Optional[str] = Field(
        None, description="Filtrar por tipo de archivo: image|pdf|document"
    )
    subfolder: Optional[str] = Field(None, description="Filtrar por subcarpeta")

    def apply_type_file(self, query, model, value):  # pragma: no cover - passthrough
        # Delegamos al repositorio/servicio; aquí solo validación básica
        if value in {"image", "pdf", "document"}:
            return query, {"type_file": value}
        return query, {}

    def apply_subfolder(self, query, model, value):  # pragma: no cover
        if value:
            return query, {"subfolder": value}
        return query, {}


get_file_filter_params = build_filter_dependency(FileFilterParams)
