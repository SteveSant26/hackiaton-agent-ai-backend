from __future__ import annotations

from typing import Dict, List, Optional

from beanie import Indexed
from pydantic import Field

from .time_stamp_mixin import TimeStampMixin


class CompanyDocument(TimeStampMixin):
    tax_id: str = Indexed(unique=True)  # Garantiza upsert rápido por RUC
    business_name: str
    legal_status: Optional[str] = None
    ciiu: Optional[str] = None
    company_type: Optional[str] = None
    incorporation_date: Optional[str] = None
    address: Optional[str] = None
    representatives: List[Dict] = Field(default_factory=list)
    representative: Optional[str] = None
    source_url: Optional[str] = None
    # Guardamos el JSON de additional sin normalizar para flexibilidad futura.
    additional: Optional[Dict] = None
    fetched_at: Optional[str] = None

    class Settings:
        name = "companies"
