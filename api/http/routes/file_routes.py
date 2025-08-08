from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket

from infrastructure.db.config import get_mongo_uri
from infrastructure.core import settings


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
