from __future__ import annotations

import asyncio

from beanie.exceptions import CollectionWasNotInitialized
from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

import infrastructure.db.beanie_state as beanie_state
from application.services.file_upload_service import FileUploadService
from infrastructure.core import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client
from infrastructure.dependencies.services.file_upload_service import \
    get_file_upload_service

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


@file_router.get("/{file_id}")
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
    try:
        oid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="file_id inválido")

    # Prefer Beanie metadata if initialized
    if beanie_state.beanie_initialized:
        try:
            doc = await FileDocument.find_one({"file_id": oid})
            if doc:
                return {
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
        except Exception:
            # fall back to GridFS below on any issue
            pass

    # Fallback: read metadata from GridFS
    try:
        bucket = await _get_bucket()
        grid_out = await bucket.open_download_stream(oid)
    except Exception:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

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

    return {
        "id": file_id,
        "url": f"{settings.app_settings.base_url}/files/{file_id}",
        "filename": filename,
        "content_type": content_type,
        "type_file": type_file,
        "converted": False,
        "source_extension": None,
        "extracted_available": False,
    }


@file_router.post("/", summary="Upload file (image/pdf/office -> PDF)")
async def upload_file(
    upload: UploadFile = File(...),
    subfolder: str = Form(""),
    service: FileUploadService = Depends(get_file_upload_service),
):
    """Upload a file to GridFS.

    Supported input extensions now include images (.jpg, .jpeg, .png, .gif, .webp), PDFs and
    office/text documents (.doc, .docx, .xls, .xlsx, .ppt, .pptx, .odt, .ods, .odp, .txt).
    Non-image documents are converted to PDF when possible (LibreOffice/unoconv or docx2pdf) so
    the agent can process them uniformly. Metadata field 'type_file' will be 'pdf' for converted
    documents. Field 'converted_to_pdf' is stored internally (not returned yet) for auditing.
    """
    try:
        result = await service.execute(upload, subfolder)
        stored_ct = result.get("content_type") or ""
        # Determine type_file based on stored (post-conversion) content type
        if stored_ct == "application/pdf":
            type_file = "pdf"
        elif stored_ct.startswith("image/"):
            type_file = "image"
        else:
            type_file = "document"

        return {
            "id": result.get("id"),
            "url": result.get("url"),
            "filename": result.get("original_filename") or upload.filename,
            "content_type": stored_ct,
            "type_file": type_file,
            "converted": result.get("converted", False),
            "original_extension": (
                (upload.filename or "").split(".")[-1].lower()
                if upload.filename
                else None
            ),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@file_router.get(
    "/", summary="List files", description="List uploaded files with optional filtering"
)
async def list_files(
    type_file: str | None = None,
    subfolder: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    query = {}
    if type_file in {"image", "pdf", "document"}:
        query["type_file"] = type_file
    if subfolder:
        query["subfolder"] = subfolder

    if not beanie_state.beanie_initialized:
        return {
            "total": 0,
            "items": [],
            "note": "metadata unavailable (DB not initialized)",
        }

    try:
        items = await FileDocument.find(query).skip(offset).limit(limit).to_list()
        total = await FileDocument.find(query).count()
        return {
            "total": total,
            "items": [
                {
                    "id": str(i.file_id),
                    "url": i.url,
                    "filename": i.original_filename or i.filename,
                    "content_type": i.content_type,
                    "type_file": i.type_file,
                    "converted": getattr(i, "converted", False),
                    "source_extension": getattr(i, "source_extension", None),
                    "extracted_available": bool(getattr(i, "extracted_text", None)),
                }
                for i in items
            ],
        }
    except CollectionWasNotInitialized:
        return {
            "total": 0,
            "items": [],
            "note": "metadata unavailable (DB not initialized)",
        }
    except Exception:
        return {"total": 0, "items": []}


@file_router.get("/{file_id}/meta", summary="File metadata + extraction cache status")
async def get_file_meta(file_id: str):
    try:
        oid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="file_id inválido")
    if not beanie_state.beanie_initialized:
        raise HTTPException(status_code=503, detail="Metadata no disponible")
    doc = await FileDocument.find_one({"file_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    return {
        "id": str(doc.file_id),
        "filename": doc.original_filename or doc.filename,
        "content_type": doc.content_type,
        "type_file": doc.type_file,
        "converted": getattr(doc, "converted", False),
        "original_extension": getattr(doc, "source_extension", None),
        "extracted_available": bool(getattr(doc, "extracted_text", None)),
        "extracted_at": (
            doc.extracted_at.isoformat() if getattr(doc, "extracted_at", None) else None
        ),
    }
