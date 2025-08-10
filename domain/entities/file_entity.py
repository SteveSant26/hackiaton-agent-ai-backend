from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Optional


@dataclass
class FileEntity:
    file_id: str
    filename: str
    owner_id: str
    session_id: str
    original_filename: str
    url: str
    content_type: str
    type_file: Literal["image", "pdf", "document"]
    subfolder: Optional[str] = None
    size: Optional[int] = None
    bucket: str = "fs"
    source_extension: Optional[str] = None
    converted: bool = False
    width: Optional[int] = None
    height: Optional[int] = None
    sha256: Optional[str] = None
    extracted_text: Optional[str] = None
    extracted_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
