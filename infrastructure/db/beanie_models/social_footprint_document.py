from __future__ import annotations

from beanie import Document
from typing import Optional, Dict, Any


class SocialFootprintDocument(Document):
    """
    Documento MongoDB para persistir los resultados de scrappers de redes sociales.
    """
    
    platform: str  # facebook | instagram | linkedin | x
    identifier: str  # username | id | url consultada
    company_tax_id: Optional[str] = None  # RUC de la empresa asociada
    ok: bool = False  # True si la obtención fue exitosa
    error: Optional[str] = None  # not_found | auth | timeout | upstream | other
    data: Dict[str, Any] = {}  # payload específico del scraper
    fetched_at: str  # Timestamp ISO-8601 UTC
    
    class Settings:
        name = "social_footprints"
        indexes = [
            "platform",
            "identifier",
            "company_tax_id",
            "fetched_at",
            ("platform", "identifier"),
            ("company_tax_id", "platform"),
        ]


__all__ = ["SocialFootprintDocument"]
