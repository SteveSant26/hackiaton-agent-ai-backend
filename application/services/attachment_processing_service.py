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
)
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
        # Legacy GridFS bucket (used only when no binary_storage is injected)
        self._bucket = None  # type: ignore[assignment]
        # Registro ordenado de handlers; el último es fallback binario
        self._handlers = [
            get_pdf_handler(),
            get_docx_handler(),
            get_image_handler(),
            get_pptx_handler(),
            get_xlsx_handler(),
            get_binary_fallback_handler(),
        ]

    async def process(self, file_ids: List[str]) -> Tuple[List[Tuple[str, str]], List[Dict[str, Any]]]:  # type: ignore[override]
        self.logger.info(
            f"Starting attachment processing for {len(file_ids)} files: {file_ids}"
        )
        text_blocks: List[Tuple[str, str]] = []
        image_parts: List[Dict[str, Any]] = []

        for fid in file_ids:
            try:
                self.logger.debug(f"Processing file: {fid}")
                t_block, imgs = await self._process_single(fid)
                if t_block:
                    text_blocks.append((fid, t_block))
                    self.logger.debug(
                        f"Extracted text from file {fid}: {len(t_block)} characters"
                    )
                if imgs:
                    image_parts.extend(imgs)
                    self.logger.debug(
                        f"Extracted {len(imgs)} image parts from file {fid}"
                    )
            except Exception as e:  # pragma: no cover
                self.logger.error(f"Failed to process file {fid}: {e}")
                text_blocks.append((fid, f"[Archivo {fid} no procesado: {e}]"))

        self.logger.info(
            f"Attachment processing completed: {len(text_blocks)} text blocks, {len(image_parts)} image parts"
        )
        return text_blocks, image_parts

    async def _process_single(self, fid: str) -> Tuple[str, List[Dict[str, Any]]]:
        self.logger.debug(f"Starting single file processing for: {fid}")

        meta_obj = await self._maybe_file_doc(fid)
        data, meta = await self._fetch_file_bytes(fid)
        filename = meta.get("original_filename") or meta.get("filename") or fid
        content_type = (
            meta_obj.content_type
            if meta_obj is not None
            else meta.get("content_type", "application/octet-stream")
        )

        self.logger.debug(
            f"File {fid} metadata: filename='{filename}', content_type='{content_type}', size={len(data)} bytes"
        )

        handler = self._select_handler(filename, content_type)
        self.logger.debug(f"Selected handler for {fid}: {handler.__class__.__name__}")

        # Intentar devolver cache existente
        cached = await self._maybe_return_cache(meta_obj, handler, filename)
        if cached is not None:
            self.logger.debug(f"Returning cached content for file {fid}")
            return cached, []

        self.logger.debug(f"Processing file {fid} with handler (no cache available)")
        display_text, image_parts, raw_cache = await handler.handle(
            meta_obj, filename, content_type, data
        )

        await self._persist_cache_if_needed(meta_obj, raw_cache)
        self.logger.debug(
            f"Single file processing completed for {fid}: text_length={len(display_text)}, images={len(image_parts)}"
        )
        return display_text, image_parts

    async def _maybe_return_cache(
        self, meta_obj: Any, handler: IFileHandler, filename: str
    ) -> str | None:
        if not meta_obj:
            self.logger.debug(
                f"No metadata object available for cache check: {filename}"
            )
            return None

        cached_text = getattr(meta_obj, "extracted_text", None)
        if isinstance(cached_text, str) and cached_text:
            self.logger.debug(
                f"Found cached text for {filename}: {len(cached_text)} characters"
            )
            try:
                formatted = handler.format_cache(filename, cached_text)
                self.logger.debug(
                    f"Successfully formatted cached content for {filename}"
                )
                return formatted
            except Exception as e:  # pragma: no cover
                self.logger.warning(
                    f"Failed to format cached content for {filename}: {e}"
                )
                return None

        self.logger.debug(f"No cached text available for {filename}")
        return None

    async def _persist_cache_if_needed(
        self, meta_obj: Any, raw_cache: str | None
    ) -> None:
        if not (
            raw_cache and meta_obj and not getattr(meta_obj, "extracted_text", None)
        ):
            self.logger.debug("Skipping cache persistence: conditions not met")
            return

        try:
            self.logger.debug(
                f"Persisting extracted text cache: {len(raw_cache)} characters"
            )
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
                self.logger.debug(
                    f"Cache persisted via repository for file {meta_obj.file_id}"
                )
            else:
                setattr(meta_obj, "extracted_text", raw_cache)
                setattr(meta_obj, "extracted_at", extracted_at)
                if hasattr(meta_obj, "save"):
                    await meta_obj.save()  # type: ignore[func-returns-value]
                    self.logger.debug("Cache persisted via document save method")

        except Exception as e:  # pragma: no cover
            self.logger.error(f"Failed to persist cache: {e}")

    def _select_handler(self, filename: str, content_type: str) -> IFileHandler:
        self.logger.debug(
            f"Selecting handler for file '{filename}' with content type '{content_type}'"
        )

        for h in self._handlers:
            try:
                if h.can_handle(filename, content_type):
                    self.logger.debug(
                        f"Handler {h.__class__.__name__} can handle file '{filename}'"
                    )
                    return h
            except Exception as e:  # pragma: no cover
                self.logger.warning(
                    f"Error checking if handler {h.__class__.__name__} can handle '{filename}': {e}"
                )
                continue

        fallback = self._handlers[-1]
        self.logger.debug(
            f"Using fallback handler {fallback.__class__.__name__} for file '{filename}'"
        )
        return fallback

    async def _legacy_bucket(self) -> AsyncIOMotorGridFSBucket:
        """Mantiene compatibilidad si no se inyecta binary_storage (evitar ruptura)."""
        if self._bucket is None:
            self.logger.debug("Creating legacy GridFS bucket connection")
            from infrastructure.db.connection import _build_mongo_client

            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
            self.logger.debug("Legacy GridFS bucket created successfully")
        return self._bucket

    async def _fetch_file_bytes(self, fid: str) -> Tuple[bytes, dict]:
        """Obtiene bytes + metadata vía storage abstraction; fallback a GridFS directo."""
        self.logger.debug(f"Fetching file bytes for ID: {fid}")

        if self._storage is not None:
            self.logger.debug(f"Using binary storage service for file {fid}")
            data, metadata = await self._storage.fetch(fid)
            self.logger.debug(
                f"Retrieved {len(data)} bytes via binary storage for file {fid}"
            )
            return data, metadata

        # Fallback legacy
        self.logger.debug(f"Using legacy GridFS fallback for file {fid}")
        bucket = await self._legacy_bucket()
        grid_out = await bucket.open_download_stream(ObjectId(fid))
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", fid))
        self.logger.debug(
            f"Retrieved {len(data)} bytes via legacy GridFS for file {fid}"
        )
        return data, metadata

    async def _maybe_file_doc(self, fid: str) -> FileEntity | FileDocument | None:
        """Obtiene metadata mediante repositorio (preferido) o documento legado.

        Prioriza FileEntity para reducir acoplamiento. Solo recurre a FileDocument
        si no hay repositorio o Beanie aún no está inicializado.
        """
        self.logger.debug(f"Attempting to fetch file metadata for ID: {fid}")

        try:
            if self._file_repo is not None:
                entity = await self._file_repo.get_file_by_id(fid)  # type: ignore[arg-type]
                if entity:
                    self.logger.debug(f"Successfully retrieved file entity for {fid}")
                    return entity
                else:
                    self.logger.debug(f"No file entity found for {fid}")
            else:
                self.logger.debug(f"No file repository available for {fid}")
        except Exception as e:  # pragma: no cover
            self.logger.warning(f"Error fetching file document for ID {fid}: {e}")

        return None
