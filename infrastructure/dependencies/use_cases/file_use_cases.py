from fastapi import Depends

from application.services.file_upload_service import FileUploadService
from application.use_cases.files.get_file_meta_use_case import GetFileMetaUseCase
from application.use_cases.files.get_file_public_use_case import GetFilePublicUseCase
from application.use_cases.files.list_files_use_case import ListFilesUseCase
from application.use_cases.files.upload_file_use_case import UploadFileUseCase
from infrastructure.dependencies.services.file_upload_service import (
    get_file_upload_service,
)


def get_list_files_use_case() -> ListFilesUseCase:
    return ListFilesUseCase()


def get_file_meta_use_case() -> GetFileMetaUseCase:
    return GetFileMetaUseCase()


def get_file_public_use_case() -> GetFilePublicUseCase:
    return GetFilePublicUseCase()


def get_upload_file_use_case(
    service: FileUploadService = Depends(get_file_upload_service),
) -> UploadFileUseCase:
    return UploadFileUseCase(service)


__all__ = [
    "get_list_files_use_case",
    "get_file_meta_use_case",
    "get_file_public_use_case",
    "get_upload_file_use_case",
]
