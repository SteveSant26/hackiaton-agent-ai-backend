from __future__ import annotations

from typing import List, Optional, Tuple

from beanie import PydanticObjectId
from beanie.odm.enums import (
    SortDirection,
)
from application.common import PaginationParams, SortParams
from application.mappers.persistence.file_persistence_mapper import (
    FilePersistenceMapper,
)
from domain.entities.file_entity import FileEntity
from domain.repositories.file_repository import IFileRepository
from infrastructure.db.beanie_models.file_document import FileDocument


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
        # Base query
        query: dict = {}
        if owner_id:
            query["owner_id"] = PydanticObjectId(owner_id)
        if subfolder:
            query["subfolder"] = subfolder
        if type_file in {"image", "pdf", "document"}:
            query["type_file"] = type_file
        # Safety: ensure we only fetch documents that match the new schema
        # (older/legacy docs might be missing required fields like owner_id/session_id).
        effective_query = dict(query)
        if "owner_id" not in effective_query:
            effective_query["owner_id"] = {"$exists": True}
        if "session_id" not in effective_query:
            effective_query["session_id"] = {"$exists": True}

        cursor = FileDocument.find(effective_query)
        total = await cursor.count()
        # Sorting
        if sort_params and sort_params.sort_by:
            sort_field = sort_params.sort_by
            direction: SortDirection = (
                -1 if (sort_params.sort_order or "desc") == "desc" else 1  # type: ignore[assignment]
            )
            cursor = cursor.sort([(sort_field, direction)])
        # Pagination
        cursor = cursor.skip(pagination.offset).limit(pagination.limit)
        docs = await cursor.to_list()
        # Defensive mapping: skip any document that still fails validation/mapping
        entities: List[FileEntity] = []
        for d in docs:
            try:
                entities.append(self.mapper.to_entity(d))
            except Exception:  # pragma: no cover - unexpected legacy/dirty doc
                continue
        return entities, total

    async def list_by_ids(self, owner_id: str, file_ids: List[str]) -> List[FileEntity]:
        if not file_ids:
            return []
        # Convert valid ids preserving order
        valid_ids = []
        for fid in file_ids:
            try:
                oid = PydanticObjectId(fid)
            except Exception:
                continue
            valid_ids.append(oid)
        if not valid_ids:
            return []
        docs = await FileDocument.find(
            {
                "file_id": {"$in": valid_ids},
                "owner_id": PydanticObjectId(owner_id),
            }
        ).to_list()
        entities = self.mapper.to_entities(docs)
        # Order according to input sequence
        order_index = {fid: i for i, fid in enumerate(file_ids)}
        entities.sort(key=lambda e: order_index.get(str(e.file_id), 0))  # type: ignore[attr-defined]
        return entities

    async def list_by_session(self, owner_id: str, session_id: str) -> List[FileEntity]:

        docs = await FileDocument.find(
            {"owner_id": PydanticObjectId(owner_id), "session_id": session_id}
        ).to_list()
        return self.mapper.to_entities(docs)
