from __future__ import annotations

import datetime
from typing import Any, Dict, List, Tuple

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

import infrastructure.db.beanie_state as beanie_state
from domain.interfaces.attachment_processing_service import \
    IAttachmentProcessingService
from domain.interfaces.file_handler import IFileHandler
from infrastructure.core.settings_config import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client
from infrastructure.handlers.file_handlers import (BinaryFallbackHandler,
                                                   DocxFileHandler,
                                                   ImageFileHandler,
                                                   PDFHandler, PptxFileHandler,
                                                   XlsxFileHandler)


class AttachmentProcessingService(IAttachmentProcessingService):
    """Extrae texto e imágenes de archivos almacenados en GridFS."""

    def __init__(self) -> None:
        self._bucket: AsyncIOMotorGridFSBucket | None = None
        # Registro ordenado de handlers; el último es fallback binario
        self._handlers: list[IFileHandler] = [
            ImageFileHandler(),
            PDFHandler(),
            DocxFileHandler(),
            PptxFileHandler(),
            XlsxFileHandler(),
            BinaryFallbackHandler(),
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
        file_doc = await self._maybe_file_doc(fid)
        data, meta = await self._fetch_file_bytes(fid)
        filename = meta.get("original_filename") or meta.get("filename") or fid
        content_type = (
            file_doc.content_type
            if file_doc
            else meta.get("content_type", "application/octet-stream")
        )
        handler = self._select_handler(filename, content_type)
        # si ya hay cache y el handler lo puede formatear, devolvemos cache
        if file_doc:
            cached_text = getattr(file_doc, "extracted_text", None)
            if isinstance(cached_text, str) and cached_text:
                try:
                    return handler.format_cache(filename, cached_text), []
                except Exception:  # pragma: no cover
                    pass
        display_text, image_parts, raw_cache = await handler.handle(
            file_doc, filename, content_type, data
        )
        # Persist cache si el handler devolvió raw_cache explícito y aún no se guardó
        if raw_cache and file_doc and not getattr(file_doc, "extracted_text", None):
            try:
                file_doc.extracted_text = raw_cache
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:  # pragma: no cover
                pass
        return display_text, image_parts

    def _select_handler(self, filename: str, content_type: str) -> IFileHandler:
        for h in self._handlers:
            try:
                if h.can_handle(filename, content_type):
                    return h
            except Exception:  # pragma: no cover
                continue
        return self._handlers[-1]

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        if self._bucket is None:
            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
        return self._bucket

    async def _fetch_file_bytes(self, fid: str) -> Tuple[bytes, dict]:
        oid = ObjectId(fid)
        bucket = await self._get_bucket()
        grid_out = await bucket.open_download_stream(oid)
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", fid))
        return data, metadata

    async def _maybe_file_doc(self, fid: str) -> FileDocument | None:
        if not beanie_state.beanie_initialized:
            return None
        try:
            return await FileDocument.find_one({"file_id": ObjectId(fid)})
        except Exception:
            return None
