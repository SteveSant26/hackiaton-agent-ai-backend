from __future__ import annotations
from abc import abstractmethod
from domain.entities.scenario_simulation import ScenarioSimulationEntity
from .base_repository import IBaseRepository
from application.common import BaseFilterParams
from .common import ModelType

class IScenarioSimulationRepository(IBaseRepository[ScenarioSimulationEntity, BaseFilterParams, ModelType]):
    @abstractmethod
    async def get_for_application(self, application_id: str) -> list[ScenarioSimulationEntity]: ...
