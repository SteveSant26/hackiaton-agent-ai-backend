from __future__ import annotations

from typing import List

from application.use_cases.base_use_case import BaseUseCase
from application.mappers.dto.file_dto_mapper import FileDTOMapper
from domain.repositories.file_repository import IFileRepository
from dtos.response import FilePublicResponseDTO


class ListSessionFilesUseCase(BaseUseCase):
    """Obtiene todos los archivos asociados a los mensajes de una sesión.

    Estrategia:
    1. Se listan los mensajes (repository agente) limitando a un máximo (defensa) si el repo no pagina.
    2. Se extraen todos los file_ids únicos en orden de aparición.
    3. Se consultan sólo los archivos que pertenecen al usuario (file repo list_by_ids).
    4. Se devuelven como FilePublicResponseDTO.
    """

    def __init__(
        self,
        file_repository: IFileRepository,
        dto_mapper: FileDTOMapper,
    ) -> None:
        super().__init__()
        self.file_repository = file_repository
        self.dto_mapper = dto_mapper

    async def execute(
        self, *, user_id: str, session_id: str
    ) -> List[FilePublicResponseDTO]:  # type: ignore[override]
        self.logger.info(
            "[ListSessionFilesUseCase] start user_id=%s session_id=%s",
            user_id,
            session_id,
        )
        # Intento rápido: leer por sessions ya denormalizado
        entities = await self.file_repository.list_by_session(user_id, session_id)  # type: ignore[attr-defined]

        print()
        print()
        print()
        print()
        print(entities)

        return self.dto_mapper.to_public_dto_lists(entities)


__all__ = ["ListSessionFilesUseCase"]
