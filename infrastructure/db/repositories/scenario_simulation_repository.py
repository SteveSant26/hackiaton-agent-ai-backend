from __future__ import annotations
from typing import Optional
from beanie import SortDirection
from domain.entities.scenario_simulation import ScenarioSimulationEntity
from domain.repositories.scenario_simulation_repository import (
    IScenarioSimulationRepository,
)
from infrastructure.db.beanie_models.scenario_simulation_document import (
    ScenarioSimulationDocument,
)
from application.mappers.persistence import ScenarioSimulationPersistenceMapper


class BeanieScenarioSimulationRepository(IScenarioSimulationRepository):
    def __init__(self, mapper: ScenarioSimulationPersistenceMapper | None = None):
        self._mapper = mapper or ScenarioSimulationPersistenceMapper()

    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = ScenarioSimulationDocument.find({}).sort(
            ("created_at", SortDirection.DESCENDING)
        )
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[ScenarioSimulationEntity]:
        doc = await ScenarioSimulationDocument.get(entity_id)
        return self._mapper.to_entity(doc) if doc else None

    async def save(self, entity: ScenarioSimulationEntity) -> ScenarioSimulationEntity:
        doc = self._mapper.to_document(entity)
        await doc.insert()
        return self._mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await ScenarioSimulationDocument.get(entity_id)
        if doc:
            await doc.delete()

    async def update(
        self, entity_id: str, entity: ScenarioSimulationEntity
    ) -> ScenarioSimulationEntity:
        doc = await ScenarioSimulationDocument.get(entity_id)
        if not doc:
            return await self.save(entity)
        for f in [
            "tax_id",
            "application_id",
            "name",
            "deltas",
            "new_score",
            "new_risk_class",
            "score_delta",
            "recommended_credit_limit",
        ]:
            setattr(doc, f, getattr(entity, f))
        await doc.save()
        return self._mapper.to_entity(doc)

    async def get_for_application(
        self, application_id: str
    ) -> list[ScenarioSimulationEntity]:
        docs = await ScenarioSimulationDocument.find(
            {"application_id": application_id}
        ).to_list()
        return [self._mapper.to_entity(d) for d in docs]
