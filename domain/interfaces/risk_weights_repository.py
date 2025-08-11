from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Protocol, Optional

from dataclasses import dataclass

# Forward reference style minimal DTO (duplicated conceptually from infra but lightweight)
@dataclass
class RiskWeightsConfigDTO:
    name: str
    weights: dict

class IRiskWeightsRepository(ABC):
    """Contract for fetching active risk weights configuration."""

    @abstractmethod
    async def get_active(self) -> Optional[object]:  # returns domain/infra specific config with apply()
        raise NotImplementedError

__all__ = ["IRiskWeightsRepository", "RiskWeightsConfigDTO"]
