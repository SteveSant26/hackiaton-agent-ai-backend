from application.use_cases.base_use_case import BaseUseCase
from domain.entities.file_entity import FileEntity
from domain.interfaces import IFile
from domain.repositories.file_repository import IFileRepository
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.core import settings
from infrastructure.db.repositories.file_repository_impl import FileRepositoryImpl

from .mongo_gridfs_storage_service import UploadMongoGridFSStorageService


class FileUploadService(BaseUseCase):
    """Servicio para manejar la subida de archivos"""

    storage_service: UploadMongoGridFSStorageService

    def __init__(self, file_repository: IFileRepository | None = None):
        super().__init__()
        self.app_settings = settings.app_settings
        repo = file_repository or FileRepositoryImpl()
        # Inicializar servicio de almacenamiento en MongoDB GridFS con repo
        self.storage_service = UploadMongoGridFSStorageService(file_repository=repo)

    async def execute(
        self, session_id, current_user: UserBaseResponseDTO, file: IFile, subfolder: str
    ) -> FileEntity:
        """Sube un archivo y retorna metadata enriquecida.

        Soporta tipos listados y desconocidos (se almacenan como binario). Devuelve
        un FileEntity con: file_id, url, content_type, filename, original_filename,
        converted, type_file, size, bucket, source_extension, width, height, sha256.
        """
        return await self.storage_service.execute(
            session_id, current_user, file, subfolder
        )

    async def delete_file(self, file_url: str) -> bool:
        """Elimina cualquier archivo del storage (no solo imágenes)."""
        return await self.storage_service.delete_file(file_url)

    def get_upload_directory(self) -> str:
        """Retorna información del bucket de GridFS"""
        return f"MongoDB GridFS Bucket: {self.storage_service.bucket_name}"

    def get_storage_info(self) -> dict:
        """Retorna información del storage configurado"""
        return {
            "type": "MongoDB GridFS",
            "bucket_info": self.storage_service.get_bucket_info(),
        }
