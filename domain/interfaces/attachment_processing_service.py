from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Tuple, Dict, Any


class IAttachmentProcessingService(ABC):
    """Procesa adjuntos (GridFS) y devuelve bloques de texto e imágenes listos para LLM.

    Return:
      text_blocks: lista de tuples (file_id, texto_extraido)
      image_parts: lista de partes con dicts tipo OpenAI vision ({"type":"image_url", ...})
    """

    @abstractmethod
    async def process(
        self, file_ids: List[str]
    ) -> Tuple[
        List[Tuple[str, str]], List[Dict[str, Any]]
    ]:  # pragma: no cover - interface
        raise NotImplementedError
