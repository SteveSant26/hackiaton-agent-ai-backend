from typing import Annotated

from fastapi import Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from application.services.risk_scoring_service import RiskScoringService
from infrastructure.db.connection import get_mongo_db
from infrastructure.db.repositories.risk_weights_repository import (
    MongoRiskWeightsRepository,
)


async def get_scoring_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_mongo_db)],
) -> RiskScoringService:
    repo = MongoRiskWeightsRepository(db)
    weights_cfg = await repo.get_active()
    weights = weights_cfg.apply() if weights_cfg else None
    # impute_missing False para exigir datos completos en cálculos on-the-fly
    return RiskScoringService(weights=weights, impute_missing=False)
