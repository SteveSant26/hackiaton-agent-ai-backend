from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class CompanyAdditionalInfo(BaseModel):
    """Información adicional de la empresa proveniente del tab 'Información adicional'."""

    is_state_supplier: Optional[bool] = None
    offers_remittances: Optional[bool] = None
    sells_on_credit: Optional[bool] = None
    belongs_to_mv: Optional[bool] = None
    is_public_interest: Optional[bool] = None
    is_bic: Optional[bool] = None
    bic_since_year: Optional[str] = None
    bic_impact_areas: Optional[str] = None
    judicial_disposition: Optional[str] = None
    last_corp_update_at: Optional[str] = None
    is_foreign_domiciled: Optional[bool] = None


class CompanyEntity(BaseModel):
    tax_id: str
    business_name: str
    legal_status: Optional[str]
    ciiu: Optional[str]
    company_type: Optional[str]
    incorporation_date: Optional[str]
    address: Optional[str]
    # Lista previa (se conserva por retrocompatibilidad si en el futuro se parsean múltiples reps)
    representatives: List[Dict] = Field(default_factory=list)
    # Representante legal (campo singular nuevo que entrega el scraper)
    representative: Optional[str] = None
    source_url: Optional[str]
    # Información adicional estructurada
    # `additional` may be a typed CompanyAdditionalInfo or a raw dict produced
    # by scrapers. Allow both to preserve raw scraped payloads when they don't
    # fit the strict schema.
    additional: Optional[Union[CompanyAdditionalInfo, Dict[str, Any]]] = None
    # Momento en que se obtuvieron los datos (ISO8601) - viene como _fetched_at en el JSON cache.
    fetched_at: Optional[str] = None
    # Scores calculados o informados
    risk_score: Optional[float] = None
    risk_level: Optional[str] = (
        None  # p.ej.: "Riesgo Bajo|Medio|Alto" o "Bajo|Medio|Alto"
    )
    confidence_score: Optional[float] = None
    confidence_level: Optional[str] = None  # p.ej.: "Alta|Moderada|Baja"
    social_reputation_score: Optional[float] = None
    social_reputation_label: Optional[str] = None
