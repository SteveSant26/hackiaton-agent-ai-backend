from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional


class IVectorAugmentationService(ABC):
    """Orquesta indexado y recuperación de contexto vectorial por sesión."""

    @abstractmethod
    async def index_text(
        self, session_id: str, file_id: str, text: str
    ) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    @abstractmethod
    async def retrieve(
        self, session_id: str, query: str
    ) -> Optional[str]:  # pragma: no cover - interface
        raise NotImplementedError
