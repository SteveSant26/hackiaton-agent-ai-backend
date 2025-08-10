from __future__ import annotations
from typing import List, Optional, Tuple

from beanie import PydanticObjectId
from domain.entities.file_entity import FileEntity
from domain.repositories.file_repository import IFileRepository
from application.common import PaginationParams, SortParams
from infrastructure.db.beanie_models.file_document import FileDocument
from application.mappers.persistence.file_persistence_mapper import (
    FilePersistenceMapper,
)


class FileRepositoryImpl(IFileRepository):
    def __init__(self, mapper: Optional[FilePersistenceMapper] = None):
        self.mapper = mapper or FilePersistenceMapper()

    async def save(self, entity: FileEntity) -> FileEntity:
        doc = self.mapper.to_document(entity)
        await doc.save()
        return self.mapper.to_entity(doc)

    async def get_by_id(self, file_id: str) -> Optional[FileEntity]:
        doc = await FileDocument.find_one(
            FileDocument.file_id == PydanticObjectId(file_id)
        )
        return self.mapper.to_entity(doc) if doc else None

    async def delete(self, file_id: str) -> None:
        doc = await FileDocument.find_one(
            FileDocument.file_id == PydanticObjectId(file_id)
        )
        if doc:
            await doc.delete()

    async def list_files(
        self,
        pagination: PaginationParams,
        *,
        owner_id: Optional[str] = None,
        subfolder: Optional[str] = None,
        type_file: Optional[str] = None,
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[FileEntity], int]:
        query = {}
        if owner_id:
            query["owner_id"] = PydanticObjectId(owner_id)
        if subfolder:
            query["subfolder"] = subfolder
        if type_file in {"image", "pdf", "document"}:
            query["type_file"] = type_file
        cursor = FileDocument.find(query)
        total = await cursor.count()
        # Sorting
        if sort_params and sort_params.sort_by:
            sort_field = sort_params.sort_by
            # Beanie expects ('field', 1 | -1) inside list for multiple or tuple for single with proper SortDirection
            from beanie.odm.enums import (
                SortDirection,
            )  # lazy import to avoid top-level dependency

            direction: SortDirection = (
                -1 if (sort_params.sort_order or "desc") == "desc" else 1  # type: ignore[assignment]
            )
            cursor = cursor.sort([(sort_field, direction)])
        # Pagination
        cursor = cursor.skip(pagination.offset).limit(pagination.limit)
        docs = await cursor.to_list()
        return [self.mapper.to_entity(d) for d in docs], total
