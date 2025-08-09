from pathlib import Path
from typing import Optional

from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces import IFile
from infrastructure.core import settings

from .mongo_gridfs_storage_service import MongoGridFSStorageService


class FileUploadService(BaseUseCase):
    """Servicio para manejar la subida de archivos"""

    storage_service: MongoGridFSStorageService

    def __init__(self):
        super().__init__()
        self.app_settings = settings.app_settings
        # Inicializar servicio de almacenamiento en MongoDB GridFS
        self.storage_service = MongoGridFSStorageService()

    async def execute(self, file: IFile, subfolder: str) -> dict:
        """
        Sube un archivo (imagen o PDF) y retorna la URL pública

        Args:
            file: Archivo a subir
            subfolder: Subcarpeta donde guardar el archivo

        Returns:
            URL pública del archivo subido
        """
        # Utilizar MongoDB GridFS
        return await self.storage_service.execute(file, subfolder)

    def _get_file_extension(self, filename: Optional[str]) -> str:
        """Obtiene la extensión del archivo"""
        if not filename:
            return ".jpg"  # Extensión por defecto

        return Path(filename).suffix.lower()

    async def delete_image(self, image_url: str) -> bool:
        """
        Elimina un archivo de GridFS

            Args:
                image_url: URL de la imagen a eliminar

            Returns:
                True si se eliminó exitosamente, False en caso contrario
        """
        # Utilizar MongoDB GridFS
        return await self.storage_service.delete_image(image_url)

    def get_upload_directory(self) -> str:
        """Retorna información del bucket de GridFS"""
        return f"MongoDB GridFS Bucket: {self.storage_service.bucket_name}"

    def get_storage_info(self) -> dict:
        """Retorna información del storage configurado"""
        return {
            "type": "MongoDB GridFS",
            "bucket_info": self.storage_service.get_bucket_info(),
        }
