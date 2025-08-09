from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class RiskAnalysisRAGRequest(BaseModel):
    text: str
    ruc: Optional[str] = None
