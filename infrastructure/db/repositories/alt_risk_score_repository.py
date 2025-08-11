from __future__ import annotations
from beanie.odm.fields import PydanticObjectId

from typing import Optional
from beanie import PydanticObjectId, SortDirection
from domain.entities.alt_risk_score import AltRiskScoreEntity, DriverContribution
from domain.repositories.score_repository import IScoreRepository
from infrastructure.db.beanie_models.alt_risk_score_document import AltRiskScoreDocument


class BeanieAltRiskScoreRepository(IScoreRepository):
    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = AltRiskScoreDocument.find({}).sort(
            ("created_at", SortDirection.DESCENDING)
        )
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[AltRiskScoreEntity]:
        doc = await AltRiskScoreDocument.get(entity_id)
        return self._to_entity(doc) if doc else None

    async def save(self, entity: AltRiskScoreEntity) -> AltRiskScoreEntity:
        doc = self._to_doc(entity)
        await doc.insert()
        return self._to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await AltRiskScoreDocument.get(entity_id)
        if doc:
            await doc.delete()

    async def update(
        self, entity_id: str, entity: AltRiskScoreEntity
    ) -> AltRiskScoreEntity:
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
        return self._to_entity(doc)

    async def get_last_for_company(self, tax_id: str) -> AltRiskScoreEntity | None:
        doc = (
            await AltRiskScoreDocument.find({"tax_id": tax_id})
            .sort(("created_at", SortDirection.DESCENDING))
            .first_or_none()
        )
        return self._to_entity(doc) if doc else None

    def _to_entity(self, d: AltRiskScoreDocument) -> AltRiskScoreEntity:
        return AltRiskScoreEntity(
            id=str(d.id),
            tax_id=d.tax_id,
            application_id=d.application_id,
            score=d.score,
            risk_class=d.risk_class,
            recommended_credit_limit=d.recommended_credit_limit,
            dimension_breakdown=d.dimension_breakdown,
            driver_contributions=[
                DriverContribution(**c) for c in d.driver_contributions
            ],
            missing_variables=d.missing_variables,
        )


    def _to_doc(self, e: AltRiskScoreEntity) -> AltRiskScoreDocument:
        return AltRiskScoreDocument(
            id=PydanticObjectId(e.id) if e.id else None,
            tax_id=e.tax_id,
            application_id=e.application_id,
            score=e.score,
            risk_class=e.risk_class,
            recommended_credit_limit=e.recommended_credit_limit,
            dimension_breakdown=e.dimension_breakdown,
            driver_contributions=[c.model_dump() for c in e.driver_contributions],
            missing_variables=e.missing_variables,
        )
