from __future__ import annotations

from typing import Dict

from pydantic import BaseModel, Field


class SocialReputationRequest(BaseModel):
    """
    Request para procesar la reputación digital de una empresa.
    """
    
    company_tax_id: str = Field(..., description="RUC de la empresa")
    social_handles: Dict[str, str] = Field(
        ...,
        description="Mapa de plataforma -> handle/identificador"
    )


__all__ = ["SocialReputationRequest"]
