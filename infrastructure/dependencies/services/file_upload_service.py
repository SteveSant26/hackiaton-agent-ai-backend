from application.services.file_upload_service import FileUploadService


def get_file_upload_service() -> FileUploadService:
    return FileUploadService()


__all__ = [
    "get_file_upload_service",
]
