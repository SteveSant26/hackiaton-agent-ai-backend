from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class UpdateCompanyRequest(BaseModel):
    """Campos opcionales para actualizar información de empresa por RUC.

    Solo los campos presentes (no None) serán aplicados.
    """

    business_name: Optional[str] = None
    legal_status: Optional[str] = None
    ciiu: Optional[str] = None
    company_type: Optional[str] = None
    incorporation_date: Optional[str] = None
    address: Optional[str] = None
    representatives: Optional[List[Dict]] = Field(default=None, description="Lista de representantes (estructura libre)")
    representative: Optional[str] = None
    source_url: Optional[str] = None
    additional: Optional[Dict] = Field(
        default=None, description="Bloque 'additional' tal cual, se normaliza en entidad"
    )

__all__ = ["UpdateCompanyRequest"]
