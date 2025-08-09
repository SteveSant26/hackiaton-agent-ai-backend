from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class CompanyResponseDTO(BaseModel):
    tax_id: str
    business_name: str
    legal_status: Optional[str] = None
    ciiu: Optional[str] = None
    company_type: Optional[str] = None
    incorporation_date: Optional[str] = None
    address: Optional[str] = None
    representatives: List[Dict] = Field(default_factory=list)
    source_url: Optional[str] = None
