from __future__ import annotations

from abc import abstractmethod

from domain.entities.alt_risk_score import AltRiskScoreEntity
from .base_repository import IBaseRepository
from application.common import BaseFilterParams
from .common import ModelType


class IScoreRepository(IBaseRepository[AltRiskScoreEntity, BaseFilterParams, ModelType]):
    @abstractmethod
    async def get_last_for_company(self, tax_id: str) -> AltRiskScoreEntity | None: ...
