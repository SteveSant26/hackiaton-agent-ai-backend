from pydantic import BaseModel, Field
from typing import List, Optional, Dict


class CompanyEntity(BaseModel):
    tax_id: str
    business_name: str
    legal_status: Optional[str]
    ciiu: Optional[str]
    company_type: Optional[str]
    incorporation_date: Optional[str]
    address: Optional[str]
    representatives: List[Dict] = Field(default_factory=list)
    source_url: Optional[str]

