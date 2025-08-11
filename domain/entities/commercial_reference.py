from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class CommercialReferenceEntity(BaseModel):
    id: str
    tax_id: str
    name: str
    relationship: Optional[str] = None  # proveedor / cliente
    score: Optional[float] = None  # 0..1 normalizado (historial, recomendación)
    raw_details: dict | None = None
