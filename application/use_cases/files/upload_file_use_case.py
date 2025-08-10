from application.mappers.dto.file_dto_mapper import FileDTOMapper
from application.services.file_upload_service import FileUploadService
from application.use_cases.base_use_case import BaseUseCase
from dtos.response import FileUploadResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO


class UploadFileUseCase(BaseUseCase):
    """Encapsula la subida de archivo y devuelve un DTO estandarizado."""

    def __init__(self, service: FileUploadService, mapper: FileDTOMapper | None = None):
        super().__init__()
        self.service = service
        self.mapper = mapper or FileDTOMapper()

    async def execute(
        self, session_id, current_user: UserBaseResponseDTO, upload, subfolder: str
    ) -> FileUploadResponseDTO:
        entity = await self.service.execute(session_id, current_user, upload, subfolder)
        dto = self.mapper.to_upload_dto(entity)
        self.logger.info(
            "[UploadFileUseCase] uploaded id=%s type=%s converted=%s size=%s",
            dto.id,
            dto.type_file,
            dto.converted,
            dto.size,
        )
        return dto
