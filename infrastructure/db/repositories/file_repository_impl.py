from __future__ import annotations

from typing import List, Optional, Tuple
import datetime

from beanie import PydanticObjectId
from beanie.odm.enums import (
    SortDirection,
)
from application.common import PaginationParams, SortParams
from application.common.base_filter import (
    BaseFilterParams,
)  # placeholder (not used yet)
from application.mappers.persistence.file_persistence_mapper import (
    FilePersistenceMapper,
)
from domain.entities.file_entity import FileEntity
from domain.repositories.file_repository import IFileRepository
from infrastructure.db.beanie_models.file_document import FileDocument
from beanie.exceptions import CollectionWasNotInitialized


class FileRepositoryImpl(IFileRepository):
    def __init__(self, mapper: Optional[FilePersistenceMapper] = None):
        self.mapper = mapper or FilePersistenceMapper()

    async def save(self, entity: FileEntity) -> FileEntity:
        doc = self.mapper.to_document(entity)
        await doc.save()
        return self.mapper.to_entity(doc)

    async def get_by_id(self, entity_id: str) -> Optional[FileEntity]:
        doc = await FileDocument.find_one(
            FileDocument.file_id == PydanticObjectId(entity_id)
        )
        return self.mapper.to_entity(doc) if doc else None

    # Backwards compatibility alias required by interface
    async def get_file_by_id(self, entity_id: str) -> Optional[FileEntity]:  # type: ignore[override]
        return await self.get_by_id(entity_id)

    async def delete(self, entity_id: str) -> None:
        doc = await FileDocument.find_one(
            FileDocument.file_id == PydanticObjectId(entity_id)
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
        # Do NOT require session_id to exist so legacy files (without a session linkage)
        # are still listed in admin views. Specific session-scoped listings already filter by session_id.

        cursor = FileDocument.find(effective_query)
        total = await cursor.count()
        # Sorting
        if sort_params and sort_params.sort_by:
            sort_field = sort_params.sort_by
            direction: SortDirection = (
                SortDirection.DESCENDING
                if (sort_params.sort_order or "desc") == "desc"
                else SortDirection.ASCENDING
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

    async def get_paginated(
        self,
        pagination: PaginationParams,
        filters: Optional[BaseFilterParams] = None,  # unused for now
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[FileEntity], int]:  # type: ignore[override]
        """Generic paginated fetch to satisfy base repository.

        Since we don't have a rich filtering object yet, we delegate to list_files
        without owner/type filters. Future: apply filters mapping -> query.
        """
        return await self.list_files(pagination, sort_params=sort_params)

    async def update(self, entity_id: str, entity: FileEntity) -> FileEntity:  # type: ignore[override]
        """Update mutable fields of a file metadata document.

        Only updates fields present in FileEntity while preserving created_at.
        """
        doc = await FileDocument.find_one(
            FileDocument.file_id == PydanticObjectId(entity_id)
        )
        if not doc:
            # If not exists create new document using provided entity
            return await self.save(entity)

        # Update fields (avoid overwriting immutable ids)
        doc.filename = entity.filename
        doc.owner_id = PydanticObjectId(entity.owner_id)  # type: ignore[arg-type]
        doc.session_id = entity.session_id  # type: ignore[assignment]
        doc.original_filename = entity.original_filename
        doc.url = entity.url
        doc.content_type = entity.content_type
        doc.type_file = entity.type_file  # type: ignore[assignment]
        doc.subfolder = entity.subfolder
        doc.size = entity.size
        doc.bucket = entity.bucket
        doc.source_extension = entity.source_extension
        doc.converted = entity.converted
        doc.extracted_text = entity.extracted_text
        doc.extracted_at = entity.extracted_at
        await doc.save()
        return self.mapper.to_entity(doc)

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

    async def count_all(self) -> int:  # type: ignore[override]
        try:
            return int(await FileDocument.find({}).count())
        except CollectionWasNotInitialized:
            return 0

    async def list_created_since(self, since: datetime.datetime):  # type: ignore[override]
        try:
            docs = await FileDocument.find({"created_at": {"$gte": since}}).to_list()
        except CollectionWasNotInitialized:
            return []
        # Defensive mapping (skip invalid legacy docs)
        entities: List[FileEntity] = []
        for d in docs:
            try:
                entities.append(self.mapper.to_entity(d))
            except Exception:  # pragma: no cover
                continue
        return entities
