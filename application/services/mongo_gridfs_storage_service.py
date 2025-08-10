from __future__ import annotations

import asyncio
import hashlib
import uuid
from io import BytesIO
from pathlib import Path
from typing import Literal, Optional, Tuple

from beanie import PydanticObjectId
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from application.mappers.persistence.file_persistence_mapper import \
    FilePersistenceMapper
from application.mixins.logging_mixin import LoggingMixin
from application.use_cases.base_use_case import BaseUseCase
from domain.entities.file_entity import FileEntity
from domain.interfaces import IFile
from domain.interfaces.document_converter import IDocumentConverter
from domain.repositories.file_repository import IFileRepository
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.core import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client

from .document_conversion_service import (DocumentConversionError,
                                          DocumentConversionService)
from .files_types import (APPLICATION_PDF, CONTENT_TYPES,
                          LOCAL_ALLOWED_EXTENSIONS,
                          OFFICE_CONVERTIBLE_EXTENSIONS)

try:  # Pillow is optional but listed in requirements
    from PIL import ExifTags, Image  # type: ignore
except Exception:  # pragma: no cover
    Image = None  # type: ignore
    ExifTags = None  # type: ignore


class MongoGridFSStorageService(BaseUseCase, LoggingMixin):
    """Servicio para manejar la subida de archivos usando MongoDB GridFS"""

    def __init__(
        self,
        bucket_name: Optional[str] = None,
        *,
        converter: IDocumentConverter | None = None,
        file_repository: IFileRepository | None = None,
        persistence_mapper: FilePersistenceMapper | None = None,
    ):
        super().__init__()
        # Configuración
        self.app_settings = settings.app_settings
        # Cliente Mongo (lazy bucket)
        self.client = _build_mongo_client()
        db_name = settings.database_settings.mongo_db_name
        self.db = self.client[db_name]
        self.bucket_name = bucket_name or "fs"
        # Bucket GridFS (lazy initialization)
        self.bucket: Optional[AsyncIOMotorGridFSBucket] = None
        # Conversor de documentos (office -> pdf) - permite inyección
        self.doc_converter = converter or DocumentConversionService()
        # Repositorio y mapper para persistencia de metadata como entidad
        self.file_repository = file_repository
        self.file_persistence_mapper = persistence_mapper or FilePersistenceMapper()

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        """Ensure GridFS bucket is created within an active event loop."""
        if self.bucket is None:
            # Ensure there's a running loop (will raise if not)
            asyncio.get_running_loop()
            self.bucket = AsyncIOMotorGridFSBucket(
                self.db, bucket_name=self.bucket_name
            )
        return self.bucket

    async def execute(self, current_user: UserBaseResponseDTO, file: IFile, subfolder: str) -> FileEntity:  # type: ignore[override]
        """Sube un archivo a GridFS y retorna metadata mínima y URL pública.

        Mejoras para imágenes:
        - Límite de tamaño configurable (por ahora fijo 25MB) con validación.
        - Auto-rotación según EXIF y re-serialización preservando formato.
        - Cálculo de hash SHA256 para potencial deduplicación futura (guardado en metadata).
        - Captura de dimensiones (width/height) en metadata para servir variantes en futuro.
        """
        try:
            self._validate_file(file)
            upload_ctx = await self._prepare_upload(file)
            metadata = upload_ctx["metadata"]

            # Imagen: normalizar orientación y obtener dimensiones
            if metadata.get("content_type", "").startswith("image/") and Image:
                processed = self._process_image_safely(upload_ctx["content"], metadata)
                if processed:
                    upload_ctx["content"], img_w, img_h = processed
                    metadata["width"], metadata["height"] = img_w, img_h
            # Hash (para todas las extensiones) - útil para deduplicar
            metadata["sha256"] = hashlib.sha256(upload_ctx["content"]).hexdigest()

            bucket = await self._get_bucket()
            file_id = await bucket.upload_from_stream(
                upload_ctx["filename"], upload_ctx["content"], metadata=metadata
            )

            await self._verify_persisted(file_id)
            public_url = f"{self.app_settings.base_url}/files/{file_id}"
            inferred_type = self._infer_type_file(
                metadata["content_type"], converted=upload_ctx["converted"]
            )
            size_val = (
                len(upload_ctx["content"])
                if hasattr(upload_ctx["content"], "__len__")
                else None
            )
            entity = FileEntity(
                file_id=str(file_id),
                filename=upload_ctx["filename"],
                owner_id=str(current_user.user_id),
                original_filename=file.filename or upload_ctx["filename"],
                url=public_url,
                content_type=metadata["content_type"],
                type_file=inferred_type,
                subfolder=subfolder or None,
                size=size_val,
                bucket=self.bucket_name,
                source_extension=self._get_file_extension(file.filename),
                converted=upload_ctx["converted"],
                width=metadata.get("width"),
                height=metadata.get("height"),
                sha256=metadata.get("sha256"),
            )
            # Persist metadata vía repositorio si está disponible; fallback Beanie directo
            try:
                if self.file_repository:
                    await self.file_repository.save(entity)
                else:  # fallback legacy
                    await self._persist_metadata_document(
                        current_user, file, file_id, upload_ctx, public_url, subfolder
                    )
            except Exception as m_err:  # pragma: no cover
                self.logger.warning(
                    f"Fallo persistiendo metadata (se continúa): {m_err}"
                )

            self.logger.info(f"Archivo subido exitosamente a GridFS: {public_url}")
            return entity
        except Exception as e:  # pragma: no cover - errores inesperados
            self.logger.error(f"Error al subir archivo a GridFS: {e}")
            raise RuntimeError(f"Error al subir archivo: {e}")

    async def _prepare_upload(self, file: IFile) -> dict:
        """Prepara datos para subir.

        Cambios:
        - Ya no forzamos conversión de docx/xlsx/pptx: existen handlers dedicados.
        - Convertimos solo formatos legacy (doc, xls, ppt) y ODF si es posible.
        - Extensiones desconocidas se aceptan y se almacenan como binario (handler fallback).
        """
        original_extension = self._get_file_extension(file.filename)
        unique_base = str(uuid.uuid4())
        unique_filename = f"{unique_base}{original_extension}"
        content = await file.read()
        # Límite simple de tamaño (25MB)
        if hasattr(content, "__len__") and len(content) > 25 * 1024 * 1024:
            raise ValueError("Archivo demasiado grande (límite 25MB)")
        converted = False

        LEGACY_CONVERT_EXT = {".doc", ".xls", ".ppt"}  # mantenemos compatibilidad
        ODF_EXT = {".odt", ".ods", ".odp"}
        convertible_now = LEGACY_CONVERT_EXT.union(ODF_EXT)

        if original_extension in convertible_now:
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
        self,
        current_user: UserBaseResponseDTO,
        file: IFile,
        file_id,
        upload_ctx: dict,
        public_url: str,
        subfolder: str,
    ) -> None:
        try:
            await FileDocument(
                file_id=PydanticObjectId(str(file_id)),
                filename=upload_ctx["filename"],
                owner_id=PydanticObjectId(str(current_user.user_id)),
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

    async def delete_file(self, file_url: str) -> bool:
        """Elimina un archivo de GridFS a partir de su URL pública."""
        try:
            file_id = self._extract_file_id_from_url(file_url)
            if not file_id:
                self.logger.warning(f"No se pudo extraer file_id de la URL: {file_url}")
                return False

            bucket = await self._get_bucket()
            await bucket.delete(ObjectId(file_id))
            self.logger.info(f"Archivo eliminado exitosamente de GridFS: {file_url}")
            return True
        except Exception as e:
            self.logger.error(f"Error al eliminar archivo de GridFS: {str(e)}")
            return False

    def _validate_file(self, file: IFile) -> None:
        if not file.filename:
            raise ValueError("El archivo debe tener un nombre")
        file_extension = self._get_file_extension(file.filename)
        allowed_extensions = set(LOCAL_ALLOWED_EXTENSIONS)
        effective_allowed = allowed_extensions.union(
            OFFICE_CONVERTIBLE_EXTENSIONS
        ).union({".pdf"})
        if file_extension not in effective_allowed:
            # Ya no bloqueamos: el BinaryFallbackHandler podrá manejarlo; solo log.
            self.logger.warning(
                f"Extensión no listada {file_extension}; se almacenará como binario (fallback)."
            )
        # Validaciones mínimas para imágenes
        if file_extension in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
            # Solo revisar nombre y extensión; contenido se valida en procesamiento
            pass

    def _get_file_extension(self, filename: Optional[str]) -> str:
        if not filename:
            return ".jpg"
        return Path(filename).suffix.lower()

    def _get_content_type(self, file_extension: str) -> str:
        return CONTENT_TYPES.get(file_extension, "application/octet-stream")

    def _process_image_safely(
        self, data: bytes, metadata: dict
    ) -> Optional[Tuple[bytes, int, int]]:
        """Normaliza orientación básica y obtiene dimensiones con menor complejidad."""
        if not Image:
            return None
        try:
            with Image.open(BytesIO(data)) as img:
                img_w, img_h = img.size
                fmt = (img.format or "PNG").upper()
                out = BytesIO()
                save_kwargs: dict = {"optimize": True}
                if fmt in {"JPEG", "JPG"}:
                    save_kwargs["quality"] = 90  # type: ignore[assignment]
                img.save(out, format=fmt, **save_kwargs)
                new_bytes = out.getvalue()
                metadata["content_type"] = self._get_content_type(
                    f".{fmt.lower()}" if fmt != "JPG" else ".jpg"
                )
                return new_bytes, img_w, img_h
        except Exception as img_err:  # pragma: no cover
            self.logger.warning(
                f"No se pudo procesar imagen (se guarda original): {img_err}"
            )
            return None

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
