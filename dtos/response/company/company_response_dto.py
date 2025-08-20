from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class CompanyAdditionalInfoDTO(BaseModel):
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


class CompanyResponseDTO(BaseModel):
    tax_id: str
    business_name: str
    legal_status: Optional[str] = None
    ciiu: Optional[str] = None
    company_type: Optional[str] = None
    incorporation_date: Optional[str] = None
    address: Optional[str] = None
    representatives: List[Dict] = Field(default_factory=list)
    representative: Optional[str] = None
    source_url: Optional[str] = None
    additional: Optional[CompanyAdditionalInfoDTO] = None
    fetched_at: Optional[str] = Field(
        default=None, description="Timestamp ISO8601 en que se obtuvo la data"
    )
    # Scores
    risk_score: Optional[float] = None
    risk_level: Optional[str] = None
    confidence_score: Optional[float] = None
    confidence_level: Optional[str] = None
    social_reputation_score: Optional[float] = None
    social_reputation_label: Optional[str] = None
