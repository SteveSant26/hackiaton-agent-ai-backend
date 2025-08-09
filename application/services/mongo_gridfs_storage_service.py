from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional
import inspect

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from infrastructure.db.connection import _build_mongo_client
import asyncio

from application.mixins.logging_mixin import LoggingMixin
from .document_conversion_service import DocumentConversionService, DocumentConversionError
from domain.interfaces import BaseUseCase, IFile
from infrastructure.core import settings
from infrastructure.db.beanie_models.file_document import FileDocument


OFFICE_CONVERTIBLE_EXTENSIONS = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".txt"}


class MongoGridFSStorageService(BaseUseCase, LoggingMixin):
    """Servicio para manejar la subida de archivos usando MongoDB GridFS"""

    def __init__(self, bucket_name: Optional[str] = None):
        super().__init__()
        # Configuración
        self.storage_settings = settings.storage_settings
        self.app_settings = settings.app_settings
        # Cliente Mongo (lazy bucket)
        self.client = _build_mongo_client()
        db_name = settings.database_settings.mongo_db_name
        self.db = self.client[db_name]
        self.bucket_name = bucket_name or "fs"
        self.bucket: AsyncIOMotorGridFSBucket | None = None
        # Conversor de documentos (office -> pdf)
        self.doc_converter = DocumentConversionService()

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        """Ensure GridFS bucket is created within an active event loop."""
        if self.bucket is None:
            # Ensure there's a running loop (will raise if not)
            asyncio.get_running_loop()
            self.bucket = AsyncIOMotorGridFSBucket(
                self.db, bucket_name=self.bucket_name
            )
        return self.bucket

    async def execute(self, file: IFile, subfolder: str) -> dict:
        """
        Sube un archivo a GridFS y retorna la URL pública servida por la app.

        Args:
            file: Archivo a subir
            subfolder: Subcarpeta lógica (guardada como metadata)

        Returns:
            URL pública del archivo subido (p.ej. https://host/files/<file_id>)
        """
        try:
            # Validar archivo
            self._validate_file(file)

            # Generar nombre único y obtener extensión
            original_extension = self._get_file_extension(file.filename)
            unique_base = str(uuid.uuid4())
            unique_filename = f"{unique_base}{original_extension}"
            content = await file.read()

            converted = False
            # Intentar conversión a PDF para tipos soportados (excepto imágenes y pdf ya)
            if original_extension not in {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp"} and original_extension in OFFICE_CONVERTIBLE_EXTENSIONS:
                try:
                    pdf_bytes = self.doc_converter.to_pdf(content, file.filename or unique_filename)
                    if pdf_bytes and pdf_bytes != content:
                        content = pdf_bytes
                        converted = True
                        original_extension = ".pdf"
                        unique_filename = f"{unique_base}.pdf"
                except DocumentConversionError as ce:
                    # Fallback: guardar original sin convertir
                    self.logger.warning(f"Conversión a PDF no disponible/falló ({file.filename}): {ce}. Se guarda original.")
                except Exception as ce2:  # pragma: no cover
                    self.logger.warning(f"Error inesperado al convertir {file.filename}: {ce2}. Se guarda original.")

            # Metadata útil
            metadata = {
                "original_filename": file.filename,
                "subfolder": subfolder,
                "content_type": self._get_content_type(original_extension),
                "converted_to_pdf": converted,
            }

            # Subir a GridFS
            bucket = await self._get_bucket()
            file_id = await bucket.upload_from_stream(unique_filename, content, metadata=metadata)

            # Verificar guardado consultando la colección de GridFS (.files)
            try:
                files_coll = self.db[f"{self.bucket_name}.files"]
                doc = await files_coll.find_one({"_id": file_id})
                if not doc:
                    raise RuntimeError("Documento no encontrado después de subir a GridFS")
            except Exception as verify_err:
                raise RuntimeError(
                    f"El archivo no pudo verificarse en GridFS: {verify_err}"
                )

            public_url = f"{self.app_settings.base_url}/files/{file_id}"

            # Persistir metadata en colección beanie
            try:
                await FileDocument(
                    file_id=ObjectId(str(file_id)),
                    filename=unique_filename,
                    original_filename=file.filename or unique_filename,
                    url=public_url,
                    content_type=metadata["content_type"],
                    type_file=self._infer_type_file(metadata["content_type"], converted=converted),
                    subfolder=subfolder,
                    size=len(content) if hasattr(content, "__len__") else None,
                    bucket=self.bucket_name,
                    source_extension=self._get_file_extension(file.filename),
                    converted=converted,
                ).insert()
            except Exception as m_err:
                # No bloquear la subida si falla la persistencia de metadata
                self.logger.warning(
                    f"No se pudo guardar metadata de archivo: {m_err}"
                )

            self.logger.info(f"Archivo subido exitosamente a GridFS: {public_url}")
            return {
                "id": str(file_id),
                "url": public_url,
                "content_type": metadata["content_type"],
                "filename": unique_filename,
                "original_filename": file.filename or unique_filename,
                "converted": converted,
            }

        except Exception as e:
            self.logger.error(f"Error al subir archivo a GridFS: {str(e)}")
            raise RuntimeError(f"Error al subir archivo: {str(e)}")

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
        content_types = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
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
        return content_types.get(file_extension, "application/octet-stream")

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

    def _infer_type_file(self, content_type: str, *, converted: bool | None = None) -> str:
        if content_type == "application/pdf" or (converted is True and content_type == "application/pdf"):
            return "pdf"
        if content_type.startswith("image/"):
            return "image"
        # Office / text no convertido => document
        office_tokens = [
            "officedocument",
            "msword",
            "ms-powerpoint",
            "ms-excel",
            "presentation",
            "sheet",
            "text/plain",
            "oasis.opendocument",
        ]
        if any(t in content_type for t in office_tokens):
            return "document"
        return "document"
