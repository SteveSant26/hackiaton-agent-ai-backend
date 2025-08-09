from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Dict, Literal, Optional

from beanie import PydanticObjectId
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from application.mixins.logging_mixin import LoggingMixin
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces import IFile
from domain.interfaces.document_converter import IDocumentConverter
from infrastructure.core import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client

from .document_conversion_service import (DocumentConversionError,
                                          DocumentConversionService)

OFFICE_CONVERTIBLE_EXTENSIONS = {
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".txt",
}

CONTENT_TYPES: Dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".pdf": "application/pdf",  # see APPLICATION_PDF const
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".txt": "text/plain",
}
APPLICATION_PDF = "application/pdf"


class MongoGridFSStorageService(BaseUseCase, LoggingMixin):
    """Servicio para manejar la subida de archivos usando MongoDB GridFS"""

    def __init__(
        self,
        bucket_name: Optional[str] = None,
        *,
        converter: IDocumentConverter | None = None,
    ):
        super().__init__()
        # Configuración
        self.storage_settings = settings.storage_settings
        self.app_settings = settings.app_settings
        # Cliente Mongo (lazy bucket)
        self.client = _build_mongo_client()
        db_name = settings.database_settings.mongo_db_name
        self.db = self.client[db_name]
        self.bucket_name = bucket_name or "fs"
        # type: Optional[AsyncIOMotorGridFSBucket]
        self.bucket = None
        # Conversor de documentos (office -> pdf) - permite inyección
        self.doc_converter = converter or DocumentConversionService()

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        """Ensure GridFS bucket is created within an active event loop."""
        if self.bucket is None:
            # Ensure there's a running loop (will raise if not)
            asyncio.get_running_loop()
            self.bucket = AsyncIOMotorGridFSBucket(
                self.db, bucket_name=self.bucket_name
            )
        return self.bucket

    async def execute(self, file: IFile, subfolder: str) -> dict:  # type: ignore[override]
        """Sube un archivo a GridFS y retorna metadata mínima y URL pública."""
        try:
            self._validate_file(file)
            upload_ctx = await self._prepare_upload(file)
            metadata = upload_ctx["metadata"]

            bucket = await self._get_bucket()
            file_id = await bucket.upload_from_stream(
                upload_ctx["filename"], upload_ctx["content"], metadata=metadata
            )

            await self._verify_persisted(file_id)
            public_url = f"{self.app_settings.base_url}/files/{file_id}"
            await self._persist_metadata_document(
                file, file_id, upload_ctx, public_url, subfolder
            )

            self.logger.info(f"Archivo subido exitosamente a GridFS: {public_url}")
            return {
                "id": str(file_id),
                "url": public_url,
                "content_type": metadata["content_type"],
                "filename": upload_ctx["filename"],
                "original_filename": file.filename or upload_ctx["filename"],
                "converted": upload_ctx["converted"],
            }
        except Exception as e:  # pragma: no cover - errores inesperados
            self.logger.error(f"Error al subir archivo a GridFS: {e}")
            raise RuntimeError(f"Error al subir archivo: {e}")

    async def _prepare_upload(self, file: IFile) -> dict:
        original_extension = self._get_file_extension(file.filename)
        unique_base = str(uuid.uuid4())
        unique_filename = f"{unique_base}{original_extension}"
        content = await file.read()
        converted = False
        if (
            original_extension not in {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp"}
            and original_extension in OFFICE_CONVERTIBLE_EXTENSIONS
        ):
            try:
                pdf_bytes = self.doc_converter.to_pdf(
                    content, file.filename or unique_filename
                )
                if pdf_bytes and pdf_bytes != content:
                    content = pdf_bytes
                    converted = True
                    original_extension = ".pdf"
                    unique_filename = f"{unique_base}.pdf"
            except DocumentConversionError as ce:
                self.logger.warning(
                    f"Conversión a PDF no disponible/falló ({file.filename}): {ce}. Se guarda original."
                )
            except Exception as ce2:  # pragma: no cover
                self.logger.warning(
                    f"Error inesperado al convertir {file.filename}: {ce2}. Se guarda original."
                )
        return {
            "filename": unique_filename,
            "content": content,
            "converted": converted,
            "extension": original_extension,
            "metadata": {
                "original_filename": file.filename,
                "content_type": self._get_content_type(original_extension),
                "converted_to_pdf": converted,
            },
        }

    async def _verify_persisted(self, file_id) -> None:
        try:
            files_coll = self.db[f"{self.bucket_name}.files"]
            doc = await files_coll.find_one({"_id": file_id})
            if not doc:
                raise RuntimeError("Documento no encontrado después de subir a GridFS")
        except Exception as verify_err:
            raise RuntimeError(
                f"El archivo no pudo verificarse en GridFS: {verify_err}"
            )

    async def _persist_metadata_document(
        self, file: IFile, file_id, upload_ctx: dict, public_url: str, subfolder: str
    ) -> None:
        try:
            await FileDocument(
                file_id=PydanticObjectId(str(file_id)),
                filename=upload_ctx["filename"],
                original_filename=file.filename or upload_ctx["filename"],
                url=public_url,
                content_type=upload_ctx["metadata"]["content_type"],
                type_file=self._infer_type_file(
                    upload_ctx["metadata"]["content_type"],
                    converted=upload_ctx["converted"],
                ),
                subfolder=subfolder,
                size=(
                    len(upload_ctx["content"])
                    if hasattr(upload_ctx["content"], "__len__")
                    else None
                ),
                bucket=self.bucket_name,
                source_extension=self._get_file_extension(file.filename),
                converted=upload_ctx["converted"],
            ).insert()
        except Exception as m_err:  # pragma: no cover - no bloquear flujo
            self.logger.warning(f"No se pudo guardar metadata de archivo: {m_err}")

    async def delete_image(self, image_url: str) -> bool:
        """Elimina un archivo de GridFS a partir de su URL pública."""
        try:
            file_id = self._extract_file_id_from_url(image_url)
            if not file_id:
                self.logger.warning(
                    f"No se pudo extraer file_id de la URL: {image_url}"
                )
                return False

            bucket = await self._get_bucket()
            await bucket.delete(ObjectId(file_id))
            self.logger.info(f"Archivo eliminado exitosamente de GridFS: {image_url}")
            return True
        except Exception as e:
            self.logger.error(f"Error al eliminar archivo de GridFS: {str(e)}")
            return False

    def _validate_file(self, file: IFile) -> None:
        if not file.filename:
            raise ValueError("El archivo debe tener un nombre")

        file_extension = self._get_file_extension(file.filename)
        allowed_extensions = set(self.storage_settings.storage_allowed_extensions)
        # Asegurar que los convertibles estén aceptados aunque la config antigua no se haya refrescado
        effective_allowed = allowed_extensions.union(OFFICE_CONVERTIBLE_EXTENSIONS)
        if file_extension not in effective_allowed:
            raise ValueError(
                f"Extensión de archivo no permitida: {file_extension}. "
                f"Extensiones permitidas/convertibles: {', '.join(sorted(effective_allowed))}"
            )

    def _get_file_extension(self, filename: Optional[str]) -> str:
        if not filename:
            return ".jpg"
        return Path(filename).suffix.lower()

    def _get_content_type(self, file_extension: str) -> str:
        return CONTENT_TYPES.get(file_extension, "application/octet-stream")

    def _extract_file_id_from_url(self, url: str) -> Optional[str]:
        try:
            # La ruta esperada es .../files/<file_id>
            parts = url.rstrip("/").split("/")
            return parts[-1] if parts else None
        except Exception:
            return None

    def get_bucket_info(self) -> dict:
        try:
            return {
                "db": self.db.name,
                "bucket_name": self.bucket_name,
            }
        except Exception as e:
            self.logger.error(f"Error obteniendo información de GridFS: {e}")
            return {"error": str(e)}

    def _infer_type_file(
        self, content_type: str, *, converted: bool | None = None
    ) -> Literal["image", "pdf", "document"]:
        if content_type == APPLICATION_PDF or (
            converted is True and content_type == APPLICATION_PDF
        ):
            return "pdf"
        if content_type.startswith("image/"):
            return "image"
        return "document"
