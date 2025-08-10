from application.use_cases.base_use_case import BaseUseCase
from dtos.response import FileMetaResponseDTO
from domain.exceptions import (
    BadRequestError,
    ResourceNotFoundError,
)
from bson import ObjectId
from domain.repositories.file_repository import IFileRepository


class GetFileMetaUseCase(BaseUseCase):
    def __init__(self, repo: IFileRepository):
        super().__init__()
        self.repo = repo

    async def execute(self, file_id: str) -> FileMetaResponseDTO:  # type: ignore[override]
        try:
            ObjectId(file_id)  # validate format
        except Exception as e:  # invalid id
            raise BadRequestError("file_id inválido") from e
        entity = await self.repo.get_by_id(file_id)
        if not entity:
            raise ResourceNotFoundError("Archivo no encontrado")
        return FileMetaResponseDTO(
            id=entity.file_id,
            filename=entity.original_filename or entity.filename,
            content_type=entity.content_type,
            type_file=entity.type_file,
            converted=entity.converted,
            original_extension=entity.source_extension,
            extracted_available=bool(entity.extracted_text),
            extracted_at=(
                entity.extracted_at.isoformat() if entity.extracted_at else None
            ),
        )
