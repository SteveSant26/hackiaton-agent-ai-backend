from __future__ import annotations

import datetime
from typing import Literal, Optional, ClassVar, List

from beanie import PydanticObjectId
from pydantic import ConfigDict

from .time_stamp_mixin import TimeStampMixin


class FileDocument(TimeStampMixin):
    """Metadata for files stored in GridFS.

    We keep a reference to the GridFS file (file_id), basic metadata and a
    computed type_file to distinguish images vs pdfs.
    """

    # Allow ObjectId-like values via PydanticObjectId wrapper
    file_id: PydanticObjectId
    filename: str  # stored name in GridFS
    owner_id: PydanticObjectId
    session_id: str
    original_filename: str
    url: str  # public URL served by the API
    content_type: str
    type_file: Literal["image", "pdf", "document"]
    subfolder: Optional[str] = None
    size: Optional[int] = None
    bucket: str = "fs"
    # Nuevos metadatos
    source_extension: Optional[str] = None  # extensión original antes de conversión
    converted: bool = False  # si se convirtió a PDF
    extracted_text: Optional[str] = None  # cache de texto extraído (truncado)
    extracted_at: Optional[datetime.datetime] = None

    class Settings:
        """Beanie collection settings for FileDocument."""

        name = "files"
        indexes = ["url", "type_file", "subfolder", "session_id"]

    # Pydantic v2 model configuration
    model_config = ConfigDict(arbitrary_types_allowed=True)
