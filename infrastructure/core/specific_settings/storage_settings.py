from typing import Optional

from .base_settings_config import BaseSettingsConfig


class StorageSettings(BaseSettingsConfig):
    """Configuración para Google Cloud Storage"""

    # Storage configuration
    storage_public_url_base: Optional[str] = None
    storage_max_file_size: int = 10 * 1024 * 1024  # 10MB
    storage_allowed_extensions: list[str] = [
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".webp",
        ".pdf",
        # Office / documentos convertibles a PDF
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
    ]
