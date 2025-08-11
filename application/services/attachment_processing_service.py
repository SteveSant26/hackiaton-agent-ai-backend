from __future__ import annotations

import datetime
from typing import Any, Dict, List, Tuple

from bson import ObjectId
from motor.motor_asyncio import (
    AsyncIOMotorGridFSBucket,
)

from application.mixins.logging_mixin import LoggingMixin
import infrastructure.db.beanie_state as beanie_state
from domain.interfaces.attachment_processing_service import IAttachmentProcessingService
from domain.interfaces.file_handler import IFileHandler
from domain.entities.file_entity import FileEntity
from domain.repositories.file_repository import IFileRepository
from domain.interfaces.file_binary_storage import IFileBinaryStorage
from infrastructure.core.settings_config import settings
from infrastructure.db.beanie_models.file_document import (
    FileDocument,
)  # legacy fallback
from infrastructure.dependencies.handlers.file_handlers import (
    get_pdf_handler,
    get_docx_handler,
    get_image_handler,
    get_pptx_handler,
    get_xlsx_handler,
    get_binary_fallback_handler,
)


class AttachmentProcessingService(LoggingMixin, IAttachmentProcessingService):
    """Extrae texto e imágenes de archivos usando repositorio + storage abstraction.

    Acceso directo a GridFS/Beanie queda encapsulado detrás de IFileBinaryStorage e IFileRepository.
    """

    def __init__(
        self,
        *,
        file_repository: IFileRepository | None = None,
        binary_storage: IFileBinaryStorage | None = None,
    ) -> None:
        super().__init__()
        self._file_repo = file_repository
        self._storage = binary_storage
        self._bucket: AsyncIOMotorGridFSBucket | None = (
            None  # backwards compat (deprecated)
        )
        # Registro ordenado de handlers; el último es fallback binario
        self._handlers: list[IFileHandler] = [
            get_pdf_handler(),
            get_docx_handler(),
            get_image_handler(),
            get_pptx_handler(),
            get_xlsx_handler(),
            get_binary_fallback_handler(),
        ]

    async def process(self, file_ids: List[str]) -> Tuple[List[Tuple[str, str]], List[Dict[str, Any]]]:  # type: ignore[override]
        text_blocks: List[Tuple[str, str]] = []
        image_parts: List[Dict[str, Any]] = []
        for fid in file_ids:
            try:
                t_block, imgs = await self._process_single(fid)
                if t_block:
                    text_blocks.append((fid, t_block))
                image_parts.extend(imgs)
            except Exception as e:  # pragma: no cover
                text_blocks.append((fid, f"[Archivo {fid} no procesado: {e}]"))
        return text_blocks, image_parts

    async def _process_single(self, fid: str) -> Tuple[str, List[Dict[str, Any]]]:
        meta_obj = await self._maybe_file_doc(fid)
        data, meta = await self._fetch_file_bytes(fid)
        filename = meta.get("original_filename") or meta.get("filename") or fid
        content_type = (
            meta_obj.content_type
            if meta_obj is not None
            else meta.get("content_type", "application/octet-stream")
        )
        handler = self._select_handler(filename, content_type)
        # Intentar devolver cache existente
        cached = await self._maybe_return_cache(meta_obj, handler, filename)
        if cached is not None:
            return cached, []
        display_text, image_parts, raw_cache = await handler.handle(
            meta_obj, filename, content_type, data
        )
        await self._persist_cache_if_needed(meta_obj, raw_cache)
        return display_text, image_parts

    async def _maybe_return_cache(
        self, meta_obj: Any, handler: IFileHandler, filename: str
    ) -> str | None:
        if not meta_obj:
            return None
        cached_text = getattr(meta_obj, "extracted_text", None)
        if isinstance(cached_text, str) and cached_text:
            try:
                return handler.format_cache(filename, cached_text)
            except Exception:  # pragma: no cover
                return None
        return None

    async def _persist_cache_if_needed(
        self, meta_obj: Any, raw_cache: str | None
    ) -> None:
        if not (
            raw_cache and meta_obj and not getattr(meta_obj, "extracted_text", None)
        ):
            return
        try:
            extracted_at = datetime.datetime.now(datetime.timezone.utc)
            if isinstance(meta_obj, FileEntity) and self._file_repo is not None:
                updated = FileEntity(
                    **{
                        **meta_obj.__dict__,
                        "extracted_text": raw_cache,
                        "extracted_at": extracted_at,
                    }
                )
                await self._file_repo.update(meta_obj.file_id, updated)  # type: ignore[arg-type]
            else:
                setattr(meta_obj, "extracted_text", raw_cache)
                setattr(meta_obj, "extracted_at", extracted_at)
                if hasattr(meta_obj, "save"):
                    await meta_obj.save()  # type: ignore[func-returns-value]
        except Exception:  # pragma: no cover
            pass

    def _select_handler(self, filename: str, content_type: str) -> IFileHandler:
        for h in self._handlers:
            try:
                if h.can_handle(filename, content_type):
                    return h
            except Exception:  # pragma: no cover
                continue
        return self._handlers[-1]

    async def _legacy_bucket(self) -> AsyncIOMotorGridFSBucket:
        """Mantiene compatibilidad si no se inyecta binary_storage (evitar ruptura)."""
        if self._bucket is None:
            from infrastructure.db.connection import _build_mongo_client

            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
        return self._bucket

    async def _fetch_file_bytes(self, fid: str) -> Tuple[bytes, dict]:
        """Obtiene bytes + metadata vía storage abstraction; fallback a GridFS directo."""
        if self._storage is not None:
            return await self._storage.fetch(fid)
        # Fallback legacy
        bucket = await self._legacy_bucket()
        grid_out = await bucket.open_download_stream(ObjectId(fid))
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", fid))
        return data, metadata

    async def _maybe_file_doc(self, fid: str) -> FileEntity | FileDocument | None:
        """Obtiene metadata mediante repositorio (preferido) o documento legado.

        Prioriza FileEntity para reducir acoplamiento. Solo recurre a FileDocument
        si no hay repositorio o Beanie aún no está inicializado.
        """
        try:
            entity = await self._file_repo.get_file_by_id(fid)  # type: ignore[arg-type]
            if entity:
                return entity
        except Exception as e:  # pragma: no cover
            self.logger.warning(f"Error fetching file document for ID {fid}: {e}")
            return None
