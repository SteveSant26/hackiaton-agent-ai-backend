from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple
import datetime

from application.common import PaginationParams, SortParams
from application.common.base_filter import BaseFilterParams
from domain.entities.file_entity import FileEntity
from domain.repositories.base_repository import IBaseRepository
from .common import ModelType


class IFileRepository(IBaseRepository[FileEntity, BaseFilterParams, ModelType]):
    @abstractmethod
    async def save(self, entity: FileEntity) -> FileEntity: ...

    @abstractmethod
    async def get_by_id(self, entity_id: str) -> Optional[FileEntity]: ...

    @abstractmethod
    async def get_file_by_id(self, entity_id: str) -> FileEntity | None: ...

    @abstractmethod
    async def delete(self, entity_id: str) -> None: ...

    @abstractmethod
    async def list_files(
        self,
        pagination: PaginationParams,
        *,
        owner_id: Optional[str] = None,
        subfolder: Optional[str] = None,
        type_file: Optional[str] = None,
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[FileEntity], int]: ...

    @abstractmethod
    async def list_by_ids(self, owner_id: str, file_ids: List[str]) -> List[FileEntity]:
        """Devuelve los archivos pertenecientes al owner_id cuyos IDs estén en file_ids.

        Debe ignorar silenciosamente IDs inexistentes o que no pertenezcan al usuario.
        El orden recomendado es el mismo orden de aparición en file_ids (estabilidad
        de UX al mostrar adjuntos)."""
        ...
    @abstractmethod
    async def count_all(self) -> int: ...

    @abstractmethod
    async def list_created_since(self, since: datetime.datetime) -> List[FileEntity]: ...
