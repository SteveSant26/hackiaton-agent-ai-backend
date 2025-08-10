from application.use_cases.base_use_case import BaseUseCase
from application.services.file_upload_service import FileUploadService
from dtos.response import FileUploadResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO


class UploadFileUseCase(BaseUseCase):
    """Encapsula la subida de archivo y devuelve un DTO estandarizado."""

    def __init__(self, service: FileUploadService):
        super().__init__()
        self.service = service

    async def execute(
        self, current_user: UserBaseResponseDTO, upload, subfolder: str
    ) -> FileUploadResponseDTO:
        result = await self.service.execute(current_user, upload, subfolder)
        self.logger.debug("[UploadFileUseCase] raw_result=%s", result)
        type_file = result.get("type_file") or "document"

        dto = FileUploadResponseDTO(
            id=str(result.get("id")) if result.get("id") else "",
            url=result.get("url") or "",
            filename=result.get("filename") or upload.filename or "",
            original_filename=result.get("original_filename") or upload.filename or "",
            content_type=result.get("content_type") or "application/octet-stream",
            type_file=type_file,
            original_extension=(
                (upload.filename or "").split(".")[-1].lower()
                if upload.filename and "." in upload.filename
                else None
            ),
            converted=bool(result.get("converted", False)),
            width=result.get("width"),
            height=result.get("height"),
            sha256=result.get("sha256"),
            size=result.get("size"),
            bucket=result.get("bucket"),
        )
        self.logger.info(
            "[UploadFileUseCase] uploaded id=%s type=%s converted=%s size=%s",  # noqa: E501
            dto.id,
            dto.type_file,
            dto.converted,
            dto.size,
        )
        return dto
