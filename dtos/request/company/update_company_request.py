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
    # Opcionalmente el cliente puede adjuntar valores de scoring ya calculados
    risk_score: Optional[float] = None
    risk_level: Optional[str] = None
    confidence_score: Optional[float] = None
    confidence_level: Optional[str] = None
    social_reputation_score: Optional[float] = None
    social_reputation_label: Optional[str] = None

__all__ = ["UpdateCompanyRequest"]
