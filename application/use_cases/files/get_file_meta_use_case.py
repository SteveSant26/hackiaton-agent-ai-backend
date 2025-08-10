from application.use_cases.base_use_case import BaseUseCase
from dtos.response import FileMetaResponseDTO
from domain.exceptions import (
    BadRequestError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from bson import ObjectId
import infrastructure.db.beanie_state as beanie_state
from infrastructure.db.beanie_models.file_document import FileDocument


class GetFileMetaUseCase(BaseUseCase):
    async def execute(self, file_id: str) -> FileMetaResponseDTO:  # type: ignore[override]
        try:
            oid = ObjectId(file_id)
        except Exception as e:  # invalid id
            raise BadRequestError("file_id inválido") from e
        if not beanie_state.beanie_initialized:
            raise ServiceUnavailableError("Metadata no disponible")
        doc = await FileDocument.find_one({"file_id": oid})
        if not doc:
            raise ResourceNotFoundError("Archivo no encontrado")
        return FileMetaResponseDTO(
            id=str(doc.file_id),
            filename=doc.original_filename or doc.filename,
            content_type=doc.content_type,
            type_file=doc.type_file,
            converted=getattr(doc, "converted", False),
            original_extension=getattr(doc, "source_extension", None),
            extracted_available=bool(getattr(doc, "extracted_text", None)),
            extracted_at=(
                doc.extracted_at.isoformat() if doc.extracted_at is not None else None
            ),
        )
