from __future__ import annotations

from typing import List, Tuple

from application.use_cases.base_use_case import BaseUseCase
from application.common import PaginationParams, SortParams
from dtos.response import FilePublicResponseDTO
from domain.repositories.file_repository import IFileRepository
from typing import Optional


class ListFilesUseCase(BaseUseCase):
    def __init__(self, repo: IFileRepository):
        super().__init__()
        self.repo = repo

    async def execute(
        self,
        pagination: PaginationParams,
        filters,
        sort_params: SortParams,
    ) -> Tuple[List[FilePublicResponseDTO], int]:
        type_file: Optional[str] = None
        if getattr(filters, "type_file", None) in {"image", "pdf", "document"}:
            type_file = filters.type_file
        subfolder = getattr(filters, "subfolder", None)

        entities, total = await self.repo.list_files(
            pagination,
            subfolder=subfolder,
            type_file=type_file,
            sort_params=sort_params,
        )

        items: List[FilePublicResponseDTO] = [
            FilePublicResponseDTO(
                id=e.file_id,
                url=e.url,
                filename=e.original_filename or e.filename,
                content_type=e.content_type,
                type_file=e.type_file,
                converted=e.converted,
                source_extension=e.source_extension,
                extracted_available=bool(e.extracted_text),
            )
            for e in entities
        ]
        return items, total
