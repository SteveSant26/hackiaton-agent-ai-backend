from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field


class FinancialStatementInput(BaseModel):
    period: int
    sales: Optional[float] = None
    cash_flow: Optional[float] = None
    assets: Optional[float] = None
    liabilities: Optional[float] = None
    equity: Optional[float] = None
    operating_income: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    op_margin: Optional[float] = None


class IngestFinancialsRequest(BaseModel):
    statements: List[dict] = Field(
        default_factory=list, description="Lista de estados financieros parseados"
    )


class IngestFinancialsResponseItem(BaseModel):
    id: str
    period: int
    sales: Optional[float]
    cash_flow: Optional[float]
    assets: Optional[float]
    liabilities: Optional[float]
    equity: Optional[float]
    op_margin: Optional[float]
    liquidity_ratio: Optional[float]
    debt_ratio: Optional[float]
    income_volatility: Optional[float]


class SocialScrapeResponse(BaseModel):
    follower_count: int
    post_frequency_norm: float
    review_count_norm: float
    review_texts: List[str]


class NLPExtractionRequest(BaseModel):
    texts: List[str] = Field(default_factory=list)


class NLPExtractionResponse(BaseModel):
    raw_sentiment: float
    sentiment_norm: float
    topics: List[str]


class FeatureVectorBuildRequest(BaseModel):
    # Permite sobre-escribir/inyectar reputación, referencias o comportamiento si ya se tienen.
    reputation: Optional[dict] = None
    references: Optional[List[dict]] = None
    behavior: Optional[dict] = None
    social_snapshot: Optional[dict] = None
    nlp_result: Optional[dict] = None


class FeatureVectorBuildResponse(BaseModel):
    raw: dict
    filled: dict
    missing: List[str]


class ScoreRequest(BaseModel):
    feature_vector: dict


class ScoreResponse(BaseModel):
    score: float
    risk_class: str
    dimension_breakdown: dict
    drivers: List[dict]
    recommended_credit_limit: float


__all__ = [
    "IngestFinancialsRequest",
    "IngestFinancialsResponseItem",
    "SocialScrapeResponse",
    "NLPExtractionRequest",
    "NLPExtractionResponse",
    "FeatureVectorBuildRequest",
    "FeatureVectorBuildResponse",
    "ScoreRequest",
    "ScoreResponse",
]
