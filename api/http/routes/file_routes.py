from __future__ import annotations

import asyncio

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, UploadFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

import infrastructure.db.beanie_state as beanie_state
from application.use_cases.files import (
    GetFileMetaUseCase,
    ListFilesUseCase,
    UploadFileUseCase,
)
from domain.exceptions import (
    BadRequestError,
    ResourceNotFoundError,
)
from infrastructure.core import settings
from infrastructure.db.beanie_models import FileDocument
from infrastructure.db.connection import _build_mongo_client

from infrastructure.dependencies.use_cases.file_use_cases import (
    get_list_files_use_case,
    get_file_meta_use_case,
    get_upload_file_use_case,
)
from infrastructure.logging import get_logger

logger = get_logger("routes.file")
file_router = APIRouter(prefix="/files", tags=["files"])

# Reusar un cliente/bucket a nivel de módulo
_client = _build_mongo_client()
_db = _client[settings.database_settings.mongo_db_name]
_bucket: AsyncIOMotorGridFSBucket | None = None


async def _get_bucket() -> AsyncIOMotorGridFSBucket:
    global _bucket
    if _bucket is None:
        # ensure we are inside an event loop
        await asyncio.sleep(0)
        _bucket = AsyncIOMotorGridFSBucket(_db, bucket_name="fs")
    return _bucket


@file_router.get(
    "/{file_id}",
    summary="Obtener archivo (solo metadata)",
    description="Devuelve metadata y URL de acceso del archivo, o busca en GridFS si no hay metadata Beanie.",
)
async def get_file(file_id: str):
    """Return file metadata for the given file_id.

    Shape:
    {
      "id": str,
      "url": str,
      "filename": str,
      "content_type": str,
      "type_file": "image"|"pdf"
    }
    """
    logger.info("[GET /files/%s] request", file_id)
    try:
        oid = ObjectId(file_id)
    except Exception as e:  # invalid id format
        raise BadRequestError("file_id inválido") from e

    # Prefer Beanie metadata if initialized
    if beanie_state.beanie_initialized:
        try:
            doc = await FileDocument.find_one({"file_id": oid})
            if doc:
                payload = {
                    "id": str(doc.file_id),
                    "url": doc.url
                    or f"{settings.app_settings.base_url}/files/{file_id}",
                    "filename": doc.original_filename or doc.filename,
                    "content_type": doc.content_type,
                    "type_file": doc.type_file,
                    "converted": getattr(doc, "converted", False),
                    "source_extension": getattr(doc, "source_extension", None),
                    "extracted_available": bool(getattr(doc, "extracted_text", None)),
                }
                logger.debug("[GET /files/%s] metadata hit (beanie)", file_id)
                return payload
        except Exception:
            # fall back to GridFS below on any issue
            pass

    # Fallback: read metadata from GridFS
    try:
        bucket = await _get_bucket()
        grid_out = await bucket.open_download_stream(oid)
    except Exception as e:
        raise ResourceNotFoundError("Archivo no encontrado") from e

    metadata = getattr(grid_out, "metadata", None) or {}
    content_type = metadata.get("content_type", "application/octet-stream")
    orig_name = metadata.get("original_filename")
    filename = orig_name or getattr(grid_out, "filename", file_id)

    if content_type == "application/pdf":
        type_file = "pdf"
    elif content_type.startswith("image/"):
        type_file = "image"
    else:
        type_file = "document"

    response = {
        "id": file_id,
        "url": f"{settings.app_settings.base_url}/files/{file_id}",
        "filename": filename,
        "content_type": content_type,
        "type_file": type_file,
        "converted": False,
        "source_extension": None,
        "extracted_available": False,
    }
    logger.debug("[GET /files/%s] metadata fallback (gridfs)", file_id)
    return response


@file_router.post(
    "/",
    summary="Subir archivo (normaliza a PDF cuando aplica)",
    description="Carga un archivo a GridFS, convierte a PDF documentos soportados y retorna metadata básica.",
)
async def upload_file(
    upload: UploadFile = File(...),
    subfolder: str = Form(""),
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
    result = await use_case.execute(upload, subfolder)
    logger.debug(
        "[POST /files] stored id=%s converted=%s", result["id"], result.get("converted")
    )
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
)
async def get_file_meta(
    file_id: str, use_case: GetFileMetaUseCase = Depends(get_file_meta_use_case)
):
    logger.info("[GET /files/%s/meta] request", file_id)
    payload = await use_case.execute(file_id)
    logger.debug(
        "[GET /files/%s/meta] converted=%s extracted_available=%s",
        file_id,
        payload.get("converted"),
        payload.get("extracted_available"),
    )
    return payload
