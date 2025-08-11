from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field
from domain.enums import CreditApplicationStatus


class CreditApplicationEntity(BaseModel):
    """Solicitud de crédito principal.

    Mantiene datos declarativos iniciales; resultados derivados se guardan aparte.
    """

    id: str = Field(..., description="Application identifier (UUID)")
    tax_id: str = Field(..., description="Company tax id (RUC / ID)")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: str = Field(default=CreditApplicationStatus.SUBMITTED)
    submitted_files_ids: List[str] = Field(
        default_factory=list, description="IDs en el storage para archivos PDF/Excel crudos"
    )
    social_handle: Optional[str] = None
    references_raw: List[dict] = Field(default_factory=list)
    notes: Optional[str] = None
