from __future__ import annotations

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.file_entity import FileEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.file_document import FileDocument


class FilePersistenceMapper(LoggingMixin, IPersistenceMapper[FileEntity, FileDocument]):
    def to_entity(self, doc: FileDocument) -> FileEntity:

        return FileEntity(
            file_id=str(doc.file_id),
            filename=doc.filename,
            owner_id=str(doc.owner_id),
            session_id=str(doc.session_id),
            original_filename=doc.original_filename,
            url=doc.url,
            content_type=doc.content_type,
            type_file=doc.type_file,
            subfolder=doc.subfolder,
            size=doc.size,
            bucket=doc.bucket,
            source_extension=doc.source_extension,
            converted=doc.converted,
            extracted_text=doc.extracted_text,
            extracted_at=doc.extracted_at,
            created_at=doc.created_at,
        )

    def to_document(self, entity: FileEntity) -> FileDocument:
        return FileDocument(
            file_id=entity.file_id,  # type: ignore[arg-type]
            filename=entity.filename,
            owner_id=entity.owner_id,  # type: ignore[arg-type]
            session_id=entity.session_id,  # type: ignore[arg-type]
            original_filename=entity.original_filename,
            url=entity.url,
            content_type=entity.content_type,
            type_file=entity.type_file,
            subfolder=entity.subfolder,
            size=entity.size,
            bucket=entity.bucket,
            source_extension=entity.source_extension,
            converted=entity.converted,
            extracted_text=entity.extracted_text,
            extracted_at=entity.extracted_at,
        )
