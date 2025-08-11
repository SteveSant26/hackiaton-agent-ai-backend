from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Tuple, Dict, Any


class IFileBinaryStorage(ABC):
    """Abstracción para obtener bytes y metadata de un archivo binario (e.g. GridFS).

    Permite desacoplar servicios de procesamiento de la tecnología de almacenamiento.
    """

    @abstractmethod
    async def fetch(
        self, file_id: str
    ) -> Tuple[bytes, Dict[str, Any]]:  # pragma: no cover
        """Retorna (bytes, metadata). Lanza excepción si no existe."""
        raise NotImplementedError
