from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from domain.entities.risk_weights import RiskWeightsConfig


class IRiskWeightsRepository(ABC):
    @abstractmethod
    async def get_active(self) -> Optional[RiskWeightsConfig]:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    async def upsert(
        self, cfg: RiskWeightsConfig
    ) -> RiskWeightsConfig:  # pragma: no cover
        raise NotImplementedError
