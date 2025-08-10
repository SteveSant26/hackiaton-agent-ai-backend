from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class IFileHandler(ABC):
    """Contrato para handlers de tipos de archivo individuales.

    Cada handler decide si puede manejar el archivo (can_handle) y luego
    devuelve:
      - display_text: texto listo para enviar al LLM (incluye etiquetas)
      - image_parts: lista de partes vision (puede estar vacía)
      - raw_text_for_cache: texto crudo (sin truncar) que vale la pena cachear
        en la entidad FileDocument (o None si no aplica)
    """

    @abstractmethod
    def can_handle(
        self, filename: str, content_type: str
    ) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    @abstractmethod
    async def handle(
        self,
        file_doc: Any,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Tuple[
        str, List[Dict[str, Any]], Optional[str]
    ]:  # pragma: no cover - interface
        raise NotImplementedError

    def format_cache(self, filename: str, cached_text: str) -> str:
        """Formatea la respuesta cuando ya hay texto cacheado."""
        return f"{filename} (cache)\n" + cached_text
