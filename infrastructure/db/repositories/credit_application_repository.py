from __future__ import annotations
from typing import Optional
from beanie import SortDirection
from domain.entities.credit_application import CreditApplicationEntity
from domain.repositories.credit_application_repository import ICreditApplicationRepository
from infrastructure.db.beanie_models.credit_application_document import CreditApplicationDocument

class BeanieCreditApplicationRepository(ICreditApplicationRepository):
    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = CreditApplicationDocument.find({}).sort(("created_at", SortDirection.DESCENDING))
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._to_entity(d) for d in docs], total
    async def get_by_id(self, entity_id: str) -> Optional[CreditApplicationEntity]:
        doc = await CreditApplicationDocument.get(entity_id)
        return self._to_entity(doc) if doc else None
    async def save(self, entity: CreditApplicationEntity) -> CreditApplicationEntity:
        doc = self._to_doc(entity)
        await doc.insert()
        return self._to_entity(doc)
    async def delete(self, entity_id: str) -> None:
        doc = await CreditApplicationDocument.get(entity_id)
        if doc:
            await doc.delete()
    async def update(self, entity_id: str, entity: CreditApplicationEntity) -> CreditApplicationEntity:
        doc = await CreditApplicationDocument.get(entity_id)
        if not doc:
            return await self.save(entity)
        doc.tax_id = entity.tax_id
        doc.status = entity.status
        doc.submitted_files_ids = entity.submitted_files_ids
        doc.social_handle = entity.social_handle
        doc.references_raw = entity.references_raw
        doc.notes = entity.notes
        await doc.save()
        return self._to_entity(doc)
    async def get_by_tax_id(self, tax_id: str) -> list[CreditApplicationEntity]:
        docs = await CreditApplicationDocument.find({"tax_id": tax_id}).to_list()
        return [self._to_entity(d) for d in docs]
    async def update_status(self, application_id: str, status: str) -> None:
        doc = await CreditApplicationDocument.get(application_id)
        if doc:
            doc.status = status
            await doc.save()
    def _to_entity(self, doc: CreditApplicationDocument) -> CreditApplicationEntity:
        return CreditApplicationEntity(
            id=str(doc.id),
            tax_id=doc.tax_id,
            status=doc.status,
            submitted_files_ids=doc.submitted_files_ids,
            social_handle=doc.social_handle,
            references_raw=doc.references_raw,
            notes=doc.notes,
        )
    def _to_doc(self, entity: CreditApplicationEntity) -> CreditApplicationDocument:
        return CreditApplicationDocument(
            id=entity.id,
            tax_id=entity.tax_id,
            status=entity.status,
            submitted_files_ids=entity.submitted_files_ids,
            social_handle=entity.social_handle,
            references_raw=entity.references_raw,
            notes=entity.notes,
        )
