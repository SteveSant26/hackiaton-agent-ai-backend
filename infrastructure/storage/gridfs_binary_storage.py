from __future__ import annotations

from typing import Tuple, Dict, Any
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from domain.interfaces.file_binary_storage import IFileBinaryStorage
from infrastructure.core.settings_config import settings
from infrastructure.db.connection import _build_mongo_client


class GridFSBinaryStorage(IFileBinaryStorage):
    def __init__(self, bucket_name: str = "fs"):
        self._bucket_name = bucket_name
        self._bucket: AsyncIOMotorGridFSBucket | None = None

    async def _bucket_lazy(self) -> AsyncIOMotorGridFSBucket:
        if self._bucket is None:
            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name=self._bucket_name)
        return self._bucket

    async def fetch(self, file_id: str) -> Tuple[bytes, Dict[str, Any]]:  # type: ignore[override]
        bucket = await self._bucket_lazy()
        grid_out = await bucket.open_download_stream(ObjectId(file_id))
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", file_id))
        return data, metadata


__all__ = ["GridFSBinaryStorage"]
