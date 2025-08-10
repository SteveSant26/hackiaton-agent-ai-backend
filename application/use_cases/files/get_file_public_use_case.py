from __future__ import annotations

import asyncio
from typing import Any, Dict

from bson import ObjectId

from application.use_cases.base_use_case import BaseUseCase
from domain.exceptions import BadRequestError, ResourceNotFoundError
from domain.repositories.file_repository import IFileRepository
from dtos.response.file_public_response import FilePublicResponseDTO
from infrastructure.core import settings
from infrastructure.db.connection import _build_mongo_client


class GetFilePublicUseCase(BaseUseCase[str, FilePublicResponseDTO]):
    """Obtiene metadata pública de un archivo.

    Reglas:
    - Prioriza metadata persistida (Beanie) si está disponible.
    - Si no existe (o beanie no inicializado), hace fallback a GridFS metadata.
    - Normaliza campos y determina type_file (image|pdf|document).
    """

    def __init__(self, repo: IFileRepository) -> None:
        super().__init__()
        self.repo = repo
        self._client = _build_mongo_client()
        self._db = self._client[settings.database_settings.mongo_db_name]
        self._bucket = None

    async def _get_bucket(self):
        if self._bucket is None:
            # asegurar loop
            await asyncio.sleep(0)
            from motor.motor_asyncio import AsyncIOMotorGridFSBucket

            self._bucket = AsyncIOMotorGridFSBucket(self._db, bucket_name="fs")
        return self._bucket

    async def execute(self, file_id: str) -> FilePublicResponseDTO:  # type: ignore[override]
        oid = self._parse_id(file_id)
        # Intento con repositorio (metadata persistida)
        try:
            entity = await self.repo.get_by_id(file_id)
            if entity:
                return FilePublicResponseDTO(
                    id=entity.file_id,
                    url=entity.url
                    or f"{settings.app_settings.base_url}/files/{entity.file_id}",
                    filename=entity.original_filename or entity.filename,
                    content_type=entity.content_type,
                    type_file=entity.type_file,
                    converted=entity.converted,
                    source_extension=entity.source_extension,
                    extracted_available=bool(entity.extracted_text),
                    owner_id=getattr(entity, "owner_id", None),
                    session_id=getattr(entity, "session_id", None),
                )
        except Exception:
            pass  # fallback a GridFS
        # Fallback GridFS
        return await self._from_gridfs(file_id, oid)

    # ---- helpers ---- #
    def _parse_id(self, file_id: str) -> ObjectId:
        try:
            return ObjectId(file_id)
        except Exception as e:
            raise BadRequestError("file_id inválido") from e

    # _from_beanie removed (now handled via repository entity)

    async def _from_gridfs(self, file_id: str, oid: ObjectId) -> FilePublicResponseDTO:
        try:
            bucket = await self._get_bucket()
            grid_out = await bucket.open_download_stream(oid)
        except Exception as e:
            raise ResourceNotFoundError("Archivo no encontrado") from e
        metadata = getattr(grid_out, "metadata", None) or {}
        content_type = metadata.get("content_type", "application/octet-stream")
        orig_name = metadata.get("original_filename")
        filename = orig_name or getattr(grid_out, "filename", file_id)
        type_file = self._infer_type(content_type)
        return FilePublicResponseDTO(
            id=file_id,
            url=f"{settings.app_settings.base_url}/files/{file_id}",
            filename=filename,
            content_type=content_type,
            type_file=type_file,
            converted=False,
            source_extension=None,
            extracted_available=False,
            owner_id=None,
            session_id=None,
        )

    def _infer_type(self, content_type: str) -> str:
        if content_type == "application/pdf":
            return "pdf"
        if content_type.startswith("image/"):
            return "image"
        return "document"


__all__ = ["GetFilePublicUseCase"]
