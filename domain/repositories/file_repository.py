from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from domain.entities.file_entity import FileEntity
from application.common import PaginationParams, SortParams


class IFileRepository(ABC):
    @abstractmethod
    async def save(self, entity: FileEntity) -> FileEntity: ...

    @abstractmethod
    async def get_by_id(self, file_id: str) -> Optional[FileEntity]: ...

    @abstractmethod
    async def delete(self, file_id: str) -> None: ...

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
