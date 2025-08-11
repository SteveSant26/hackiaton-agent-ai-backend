from __future__ import annotations

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.file_entity import FileEntity
from dtos.response import (
    FileMetaResponseDTO,
    FilePublicResponseDTO,
    FileUploadResponseDTO,
)


class FileDTOMapper(LoggingMixin):
    def to_upload_dto(self, entity: FileEntity) -> FileUploadResponseDTO:
        return FileUploadResponseDTO(
            id=entity.file_id,
            url=entity.url,
            filename=entity.filename,
            original_filename=entity.original_filename,
            content_type=entity.content_type,
            type_file=entity.type_file,
            converted=entity.converted,
            original_extension=entity.source_extension,
            width=entity.width,
            height=entity.height,
            sha256=entity.sha256,
            size=entity.size,
            bucket=entity.bucket,
        )

    def to_upload_dto_lists(
        self, entities: list[FileEntity]
    ) -> list[FileUploadResponseDTO]:
        return [self.to_upload_dto(e) for e in entities]

    def to_public_dto(self, entity: FileEntity) -> FilePublicResponseDTO:
        return FilePublicResponseDTO(
            id=entity.file_id,
            url=entity.url,
            filename=entity.original_filename or entity.filename,
            content_type=entity.content_type,
            type_file=entity.type_file,
            converted=entity.converted,
            source_extension=entity.source_extension,
            extracted_available=bool(entity.extracted_text),
            owner_id=getattr(entity, "owner_id", None),
            session_id=getattr(entity, "session_id", None),
        )

    def to_public_dto_lists(
        self, entities: list[FileEntity]
    ) -> list[FilePublicResponseDTO]:
        return [self.to_public_dto(e) for e in entities]

    def to_meta_dto(self, entity: FileEntity) -> FileMetaResponseDTO:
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

    def to_meta_dto_lists(
        self, entities: list[FileEntity]
    ) -> list[FileMetaResponseDTO]:
        return [self.to_meta_dto(e) for e in entities]


__all__ = ["FileDTOMapper"]
