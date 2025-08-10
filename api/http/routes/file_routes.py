from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from api.http.common import (
    PaginationParams,
    SortParams,
    get_pagination_params,
    get_sort_params,
)
from api.http.common.filters.specific_filters import (
    FileFilterParams,
    get_file_filter_params,
)
from api.http.common.response_utils import create_paginated_response
from application.use_cases.files import (
    GetFileMetaUseCase,
    GetFilePublicUseCase,
    ListFilesUseCase,
    ListSessionFilesUseCase,
    UploadFileUseCase,
)
from dtos.common import PaginatedResponseDTO
from dtos.response import FileMetaResponseDTO, FilePublicResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.core import settings
from infrastructure.db.connection import _build_mongo_client
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from infrastructure.dependencies.use_cases.file_use_cases import (
    get_file_meta_use_case,
    get_list_files_use_case,
    get_list_session_files_use_case,
    get_upload_file_use_case,
)
from infrastructure.logging import get_logger

logger = get_logger("routes.file")
file_router = APIRouter(prefix="/files", tags=["files"])


@file_router.get(
    "/{file_id}",
    summary="Descargar/visualizar archivo",
    description=(
        "Devuelve el contenido del archivo desde GridFS con su Content-Type. "
        "Use `download=true` para forzar descarga. Para metadata, use /files/{id}/meta."
    ),
)
async def get_file(
    file_id: str,
    request: Request,
    download: bool | None = None,
):
    """Stream del archivo almacenado en GridFS.

    - Content-Disposition: inline por defecto; attachment si download=true.
    - Content-Type desde metadata; fallback a application/octet-stream.
    """
    # Conexión a GridFS (reutiliza settings y conexión del proyecto)
    try:
        client = _build_mongo_client()
        db = client[settings.database_settings.mongo_db_name]

        bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
        grid_out = await bucket.open_download_stream(ObjectId(file_id))
    except Exception as e:
        logger.warning("[GET /files/%s] not found: %s", file_id, e)
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    # Metadata y headers
    metadata = getattr(grid_out, "metadata", {}) or {}
    content_type = metadata.get("content_type", "application/octet-stream")
    filename = metadata.get("original_filename") or getattr(
        grid_out, "filename", file_id
    )
    content_length = getattr(grid_out, "length", None)

    # Generador asíncrono por chunks
    async def file_iterator():
        try:
            CHUNK = 1024 * 1024
            while True:
                chunk = await grid_out.read(CHUNK)
                if not chunk:
                    break
                yield chunk
        finally:
            try:
                grid_out.close()
            except Exception:
                pass

    headers = {}
    disp_type = "attachment" if download else "inline"
    headers["Content-Disposition"] = f'{disp_type}; filename="{filename}"'
    if content_length is not None:
        headers["Content-Length"] = str(content_length)

    return StreamingResponse(file_iterator(), media_type=content_type, headers=headers)


@file_router.post(
    "/",
    summary="Subir archivo (normaliza a PDF cuando aplica)",
    description="Carga un archivo a GridFS, convierte a PDF documentos soportados y retorna metadata básica.",
)
async def upload_file(
    session_id: str,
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
    result = await use_case.execute(session_id, current_user, upload, subfolder)
    logger.debug("[POST /files] stored id=%s converted=%s", result.id, result.converted)
    return result


@file_router.get(
    "/",
    response_model=PaginatedResponseDTO[FilePublicResponseDTO],
    summary="Listar archivos (paginación estilo usuarios)",
)
async def list_files(
    request: Request,
    pagination: PaginationParams = Depends(get_pagination_params),
    sort_params: SortParams = Depends(get_sort_params),
    filters: FileFilterParams = Depends(get_file_filter_params),
    use_case: ListFilesUseCase = Depends(get_list_files_use_case),
) -> PaginatedResponseDTO[FilePublicResponseDTO]:
    items, total = await use_case.execute(pagination, filters, sort_params)
    logger.debug("[GET /files] returning %s items (total=%s)", len(items), total)
    return create_paginated_response(
        items=items, total_count=total, pagination=pagination, request=request
    )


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


@file_router.get(
    "/session/{session_id}",
    summary="Listar archivos adjuntos de una sesión",
    response_model=list[FilePublicResponseDTO],
    description=(
        "Devuelve todos los archivos (únicos) que han sido adjuntados en los mensajes de la sesión en orden de primera aparición."
    ),
)
async def list_session_files(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: ListSessionFilesUseCase = Depends(get_list_session_files_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[GET /files/session/%s] user_id=%s",
        session_id,
        user_id,
    )
    items = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[GET /files/session/%s] returning %s items",
        session_id,
        len(items),
    )
    return items
