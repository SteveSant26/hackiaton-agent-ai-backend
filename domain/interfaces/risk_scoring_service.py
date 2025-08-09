from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class IRiskScoringService(ABC):
    """Abstract risk scoring contract to satisfy dependency inversion."""

    @abstractmethod
    def compute(self, payload: Dict[str, Any]) -> Dict[str, Any]:  # pragma: no cover
        raise NotImplementedError
