from typing import Annotated

from fastapi import Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from application.services.risk_scoring_service import RiskScoringService
from application.use_cases.risk_scoring_use_cases import (
    ComputeRiskScoreUseCase, SimulateRiskUseCase)
from domain.interfaces.retriever import IRetriever
from infrastructure.db.connection import get_mongo_db
from infrastructure.dependencies.services import get_rag_retriever
from infrastructure.mongo.risk_weights_repository import \
    MongoRiskWeightsRepository
from infrastructure.scrappers.supercias_scrapper import SuperciasScraper


async def get_scoring_service(
    retriever: Annotated[IRetriever, Depends(get_rag_retriever)],
    db: Annotated[AsyncIOMotorDatabase, Depends(get_mongo_db)],
) -> RiskScoringService:
    scraper = SuperciasScraper()
    repo = MongoRiskWeightsRepository(db)
    weights_cfg = await repo.get_active()
    weights = weights_cfg.apply() if weights_cfg else None
    return RiskScoringService(
        weights=weights, company_data_source=scraper, retriever=retriever
    )


def get_compute_risk_use_case(
    service: Annotated[RiskScoringService, Depends(get_scoring_service)]
) -> ComputeRiskScoreUseCase:
    return ComputeRiskScoreUseCase(service=service)


def get_simulate_risk_use_case(
    service: Annotated[RiskScoringService, Depends(get_scoring_service)]
) -> SimulateRiskUseCase:
    return SimulateRiskUseCase(service=service)
