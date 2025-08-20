from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SocialReputationResponse(BaseModel):
    """
    Response del procesamiento de reputación digital.
    """
    
    success: bool = Field(..., description="Si el procesamiento fue exitoso")
    company_tax_id: str = Field(..., description="RUC de la empresa procesada")
    
    # Resultados de reputación
    reputation_score: float = Field(..., description="Score de reputación digital (0.0-1.0)")
    reputation_label: str = Field(..., description="Etiqueta de reputación (Excelente, Buena, Regular, Baja)")
    
    # Métricas del proceso
    platforms_processed: List[str] = Field(default_factory=list, description="Plataformas procesadas exitosamente")
    footprints_processed: int = Field(default=0, description="Total de footprints procesados")
    successful_footprints: int = Field(default=0, description="Footprints exitosos")
    company_updated: bool = Field(default=False, description="Si se actualizó la empresa")
    
    # Detalles adicionales
    details: Optional[Dict[str, Any]] = Field(default=None, description="Detalles adicionales del procesamiento")
    
    # En caso de error
    error_message: Optional[str] = Field(default=None, description="Mensaje de error si success=False")


__all__ = ["SocialReputationResponse"]
