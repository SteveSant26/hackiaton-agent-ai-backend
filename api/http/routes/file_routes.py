from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket

from infrastructure.db.config import get_mongo_uri
from infrastructure.core import settings
from infrastructure.dependencies.services.file_upload_service import (
    get_file_upload_service,
)
from application.services.file_upload_service import FileUploadService
from infrastructure.db.beanie_models.file_document import FileDocument
from beanie.exceptions import CollectionWasNotInitialized


file_router = APIRouter(prefix="/files", tags=["files"])

# Reusar un cliente/bucket a nivel de módulo
_client = AsyncIOMotorClient(get_mongo_uri())
_db = _client[settings.database_settings.mongo_db_name]
_bucket = AsyncIOMotorGridFSBucket(_db, bucket_name="fs")


@file_router.get("/{file_id}")
async def get_file(file_id: str):
    try:
        oid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="file_id inválido")

    try:
        grid_out = await _bucket.open_download_stream(oid)
    except Exception:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    # Determinar content-type y nombre
    metadata = getattr(grid_out, "metadata", None) or {}
    content_type = metadata.get("content_type", "application/octet-stream")
    filename = getattr(grid_out, "filename", file_id)

    async def file_iterator():
        while True:
            chunk = await grid_out.readchunk()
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
        url = await service.execute(upload, subfolder)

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
            "url": url,
            "filename": upload.filename,
            "content_type": content_type,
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
