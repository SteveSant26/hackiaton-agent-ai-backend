from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from application.use_cases.files import (
    GetFileMetaUseCase,
    ListFilesUseCase,
    UploadFileUseCase,
    GetFilePublicUseCase,
)
from dtos.response import FilePublicResponseDTO, FileMetaResponseDTO


from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from infrastructure.dependencies.use_cases.file_use_cases import (
    get_list_files_use_case,
    get_file_meta_use_case,
    get_upload_file_use_case,
    get_file_public_use_case,
)
from infrastructure.logging import get_logger

logger = get_logger("routes.file")
file_router = APIRouter(prefix="/files", tags=["files"])


@file_router.get(
    "/{file_id}",
    summary="Obtener archivo (solo metadata)",
    description="Devuelve metadata y URL de acceso del archivo (usa caso de uso público).",
    response_model=FilePublicResponseDTO,
)
async def get_file(
    file_id: str, use_case: GetFilePublicUseCase = Depends(get_file_public_use_case)
):
    logger.info("[GET /files/%s] request", file_id)
    dto = await use_case.execute(file_id)
    logger.debug(
        "[GET /files/%s] type=%s extracted_available=%s",
        file_id,
        dto.type_file,
        dto.extracted_available,
    )
    return dto


@file_router.post(
    "/",
    summary="Subir archivo (normaliza a PDF cuando aplica)",
    description="Carga un archivo a GridFS, convierte a PDF documentos soportados y retorna metadata básica.",
)
async def upload_file(
    upload: UploadFile = File(...),
    subfolder: str = Form(""),
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: UploadFileUseCase = Depends(get_upload_file_use_case),
):
    """Upload a file to GridFS.

    Supported input extensions now include images (.jpg, .jpeg, .png, .gif, .webp), PDFs and
    office/text documents (.doc, .docx, .xls, .xlsx, .ppt, .pptx, .odt, .ods, .odp, .txt).
    Non-image documents are converted to PDF when possible (LibreOffice/unoconv or docx2pdf) so
    the agent can process them uniformly. Metadata field 'type_file' will be 'pdf' for converted
    documents. Field 'converted_to_pdf' is stored internally (not returned yet) for auditing.
    """
    logger.info(
        "[POST /files] upload filename=%s content_type=%s subfolder=%s",
        upload.filename,
        upload.content_type,
        subfolder,
    )
    result = await use_case.execute(current_user, upload, subfolder)
    logger.debug("[POST /files] stored id=%s converted=%s", result.id, result.converted)
    return result


@file_router.get(
    "/",
    summary="Listar archivos",
    description="Lista archivos subidos con filtros opcionales de tipo y subcarpeta.",
)
async def list_files(
    type_file: str | None = None,
    subfolder: str | None = None,
    limit: int = 20,
    offset: int = 0,
    use_case: ListFilesUseCase = Depends(get_list_files_use_case),
):
    result = await use_case.execute(type_file, subfolder, limit, offset)
    logger.debug(
        "[GET /files] returning %s items (total=%s)",
        len(result.get("items", [])),
        result.get("total"),
    )
    return result


@file_router.get(
    "/{file_id}/meta",
    summary="Metadata detallada de archivo",
    description="Incluye banderas de conversión y estado de extracción de texto.",
    response_model=FileMetaResponseDTO,
)
async def get_file_meta(
    file_id: str, use_case: GetFileMetaUseCase = Depends(get_file_meta_use_case)
):
    logger.info("[GET /files/%s/meta] request", file_id)
    dto = await use_case.execute(file_id)
    logger.debug(
        "[GET /files/%s/meta] converted=%s extracted_available=%s",
        file_id,
        dto.converted,
        dto.extracted_available,
    )
    return dto
