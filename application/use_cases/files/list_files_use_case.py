from __future__ import annotations

from typing import List, Tuple

from application.use_cases.base_use_case import BaseUseCase
import infrastructure.db.beanie_state as beanie_state
from infrastructure.db.beanie_models.file_document import FileDocument
from application.common import PaginationParams, SortParams
from dtos.response import FilePublicResponseDTO


class ListFilesUseCase(BaseUseCase):
    async def execute(
        self,
        pagination: PaginationParams,
        filters,
        sort_params: SortParams,
    ) -> Tuple[List[FilePublicResponseDTO], int]:
        if not beanie_state.beanie_initialized:
            return [], 0

        # Construcción de query basada en filtros
        query: dict = {}
        if getattr(filters, "type_file", None) in {"image", "pdf", "document"}:
            query["type_file"] = filters.type_file
        if getattr(filters, "subfolder", None):
            query["subfolder"] = filters.subfolder

        # Ordenamiento básico por fecha de creación descendente por defecto
        sort_expr = [(-1,)]  # placeholder to avoid empty; Beanie usa field names
        try:
            if sort_params.sort_by:
                direction = -1 if getattr(sort_params, "sort_order", "asc") == "desc" else 1
                sort_expr = [(sort_params.sort_by, direction)]
            else:
                sort_expr = [("created_at", -1)]
        except Exception:
            sort_expr = [("created_at", -1)]

        cursor = FileDocument.find(query)
        # aplicar sort
        for field, direction in sort_expr:
            try:
                cursor = cursor.sort((field, direction))
            except Exception:
                pass

        total = await FileDocument.find(query).count()
        docs = (
            await cursor.skip(pagination.offset).limit(pagination.limit).to_list()
        )

        items: List[FilePublicResponseDTO] = [
            FilePublicResponseDTO(
                id=str(d.file_id),
                url=d.url,
                filename=d.original_filename or d.filename,
                content_type=d.content_type,
                type_file=d.type_file,
                converted=getattr(d, "converted", False),
                source_extension=getattr(d, "source_extension", None),
                extracted_available=bool(getattr(d, "extracted_text", None)),
            )
            for d in docs
        ]

        return items, total
