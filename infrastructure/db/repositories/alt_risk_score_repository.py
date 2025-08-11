from __future__ import annotations
from typing import Optional
from beanie import SortDirection
from domain.entities.alt_risk_score import AltRiskScoreEntity
from domain.repositories.score_repository import IScoreRepository
from infrastructure.db.beanie_models.alt_risk_score_document import AltRiskScoreDocument
from application.mappers.persistence import AltRiskScorePersistenceMapper



class BeanieAltRiskScoreRepository(IScoreRepository):
    def __init__(self, mapper: AltRiskScorePersistenceMapper | None = None):
        self._mapper = mapper or AltRiskScorePersistenceMapper()

    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = AltRiskScoreDocument.find({}).sort(("created_at", SortDirection.DESCENDING))
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[AltRiskScoreEntity]:
        doc = await AltRiskScoreDocument.get(entity_id)
        return self._mapper.to_entity(doc) if doc else None

    async def save(self, entity: AltRiskScoreEntity) -> AltRiskScoreEntity:
        doc = self._mapper.to_document(entity)
        await doc.insert()
        return self._mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await AltRiskScoreDocument.get(entity_id)
        if doc:
            await doc.delete()

    async def update(self, entity_id: str, entity: AltRiskScoreEntity) -> AltRiskScoreEntity:
        doc = await AltRiskScoreDocument.get(entity_id)
        if not doc:
            return await self.save(entity)
        doc.score = entity.score
        doc.risk_class = entity.risk_class
        doc.recommended_credit_limit = entity.recommended_credit_limit
        doc.dimension_breakdown = entity.dimension_breakdown
        doc.driver_contributions = [c.model_dump() for c in entity.driver_contributions]
        doc.missing_variables = entity.missing_variables
        await doc.save()
        return self._mapper.to_entity(doc)

    async def get_last_for_company(self, tax_id: str) -> AltRiskScoreEntity | None:
        doc = (
            await AltRiskScoreDocument.find({"tax_id": tax_id})
            .sort(("created_at", SortDirection.DESCENDING))
            .first_or_none()
        )
        return self._mapper.to_entity(doc) if doc else None
