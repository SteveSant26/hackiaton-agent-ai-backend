from application.use_cases.base_use_case import BaseUseCase
from application.services.file_upload_service import FileUploadService


class UploadFileUseCase(BaseUseCase):
    """Encapsula la subida de archivo y preparación de payload de respuesta."""

    def __init__(self, service: FileUploadService):
        super().__init__()
        self.service = service

    async def execute(
        self, upload, subfolder: str
    ) -> dict:  # upload: UploadFile compatible
        result = await self.service.execute(upload, subfolder)
        type_file = result.get("type_file") or "document"
        return {
            "id": result.get("id"),
            "url": result.get("url"),
            "filename": result.get("original_filename") or upload.filename,
            "content_type": result.get("content_type"),
            "type_file": type_file,
            "converted": result.get("converted", False),
            "original_extension": (
                (upload.filename or "").split(".")[-1].lower()
                if upload.filename
                else None
            ),
        }
