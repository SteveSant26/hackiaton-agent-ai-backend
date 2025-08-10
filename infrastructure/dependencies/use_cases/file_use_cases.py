from fastapi import Depends

from application.services.file_upload_service import FileUploadService
from application.use_cases.files.get_file_meta_use_case import \
    GetFileMetaUseCase
from application.use_cases.files.get_file_public_use_case import \
    GetFilePublicUseCase
from application.use_cases.files.list_files_use_case import ListFilesUseCase
from application.use_cases.files.upload_file_use_case import UploadFileUseCase
from infrastructure.dependencies.services.file_upload_service import \
    get_file_upload_service
from infrastructure.repositories.file_repository_impl import FileRepositoryImpl


def get_file_repository() -> FileRepositoryImpl:
    return FileRepositoryImpl()


def get_list_files_use_case(
    repo: FileRepositoryImpl = Depends(get_file_repository),
) -> ListFilesUseCase:
    return ListFilesUseCase(repo)


def get_file_meta_use_case(
    repo: FileRepositoryImpl = Depends(get_file_repository),
) -> GetFileMetaUseCase:
    return GetFileMetaUseCase(repo)


def get_file_public_use_case(
    repo: FileRepositoryImpl = Depends(get_file_repository),
) -> GetFilePublicUseCase:
    return GetFilePublicUseCase(repo)


def get_upload_file_use_case(
    service: FileUploadService = Depends(get_file_upload_service),
) -> UploadFileUseCase:
    return UploadFileUseCase(service)


__all__ = [
    "get_file_repository",
    "get_list_files_use_case",
    "get_file_meta_use_case",
    "get_file_public_use_case",
    "get_upload_file_use_case",
]
