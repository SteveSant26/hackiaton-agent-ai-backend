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
from infrastructure.db.beanie_state import beanie_initialized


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
    try:
        oid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="file_id inválido")

    try:
        bucket = await _get_bucket()
        grid_out = await bucket.open_download_stream(oid)
    except Exception:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    # Determinar content-type y nombre
    metadata = getattr(grid_out, "metadata", None) or {}
    content_type = metadata.get("content_type", "application/octet-stream")
    filename = getattr(grid_out, "filename", file_id)

    async def file_iterator():
        # Stream in reasonable chunks until EOF
        chunk_size = 1024 * 256  # 256KB
        while True:
            # grid_out.read may be async; in older variants, readchunk existed
            try:
                chunk = await grid_out.read(chunk_size)
            except TypeError:
                # Fallback if read isn't awaitable in this env
                chunk = grid_out.read(chunk_size)
            if not chunk:
                break
            yield chunk

    headers = {
        "Content-Disposition": f'inline; filename="{filename}"',
    }
    length = getattr(grid_out, "length", None)
    if isinstance(length, int):
        headers["Content-Length"] = str(length)

    return StreamingResponse(file_iterator(), media_type=content_type, headers=headers)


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

    if not beanie_initialized:
        return {"total": 0, "items": [], "note": "metadata unavailable (DB not initialized)"}

    try:
        items = await FileDocument.find(query).skip(offset).limit(limit).to_list()
        total = await FileDocument.find(query).count()
        return {
            "total": total,
            "items": [
                {
                    "id": str(i.id),
                    "url": i.url,
                    "filename": i.filename,
                    "original_filename": i.original_filename,
                    "type_file": i.type_file,
                    "content_type": i.content_type,
                    "subfolder": i.subfolder,
                    "size": i.size,
                    "created_at": getattr(i, "created_at", None),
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
