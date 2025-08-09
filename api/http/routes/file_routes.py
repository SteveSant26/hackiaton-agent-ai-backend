from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from infrastructure.db.connection import _build_mongo_client
import asyncio

from infrastructure.core import settings
from infrastructure.dependencies.services.file_upload_service import (
    get_file_upload_service,
)
from application.services.file_upload_service import FileUploadService
from infrastructure.db.beanie_models.file_document import FileDocument
from beanie.exceptions import CollectionWasNotInitialized
import infrastructure.db.beanie_state as beanie_state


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
                    "url": doc.url or f"{settings.app_settings.base_url}/files/{file_id}",
                    "filename": doc.original_filename or doc.filename,
                    "content_type": doc.content_type,
                    "type_file": doc.type_file,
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
        # Guess from extension as a last resort
        low = str(filename).lower()
        type_file = "pdf" if low.endswith(".pdf") else "image"

    return {
        "id": file_id,
        "url": f"{settings.app_settings.base_url}/files/{file_id}",
        "filename": filename,
        "content_type": content_type,
        "type_file": type_file,
    }


@file_router.post("/", summary="Upload image or PDF")
async def upload_file(
    upload: UploadFile = File(...),
    subfolder: str = Form("") ,
    service: FileUploadService = Depends(get_file_upload_service),
):
    """Upload an image or PDF to GridFS and return its public URL and metadata."""
    try:
        result = await service.execute(upload, subfolder)

        # Determine type_file from content type
        content_type = upload.content_type or ""
        if content_type == "application/pdf":
            type_file = "pdf"
        elif content_type.startswith("image/"):
            type_file = "image"
        else:
            # Fallback based on extension
            name = (upload.filename or "").lower()
            type_file = "pdf" if name.endswith(".pdf") else "image"

        return {
            "id": result.get("id"),
            "url": result.get("url"),
            "filename": upload.filename,
            "content_type": result.get("content_type", content_type),
            "type_file": type_file,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@file_router.get("/", summary="List files", description="List uploaded files with optional filtering")
async def list_files(
    type_file: str | None = None,
    subfolder: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    query = {}
    if type_file in {"image", "pdf"}:
        query["type_file"] = type_file
    if subfolder:
        query["subfolder"] = subfolder

    if not beanie_state.beanie_initialized:
        return {"total": 0, "items": [], "note": "metadata unavailable (DB not initialized)"}

    try:
        items = await FileDocument.find(query).skip(offset).limit(limit).to_list()
        total = await FileDocument.find(query).count()
        return {
            "total": total,
            "items": [
                {
                    # Match expected shape: use GridFS id and original filename
                    "id": str(i.file_id),
                    "url": i.url,
                    "filename": i.original_filename or i.filename,
                    "content_type": i.content_type,
                    "type_file": i.type_file,
                }
                for i in items
            ],
        }
    except CollectionWasNotInitialized:
        # Beanie ODM wasn't initialized (e.g., DB not reachable). Return empty list gracefully.
        return {"total": 0, "items": [], "note": "metadata unavailable (DB not initialized)"}
    except Exception:
        # Any unexpected error: also avoid crashing the API surface
        return {"total": 0, "items": []}
