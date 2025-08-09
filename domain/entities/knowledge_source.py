from pydantic import BaseModel, Field
from typing import List, Optional, Dict


class KnowledgeSourceEntity(BaseModel):
    tax_id: str
    period: Optional[int]
    doc_type: str  # "financial_statement" | "minutes" | "note"
    chunk_text: str
    source_url: Optional[str]
    hash: Optional[str]
