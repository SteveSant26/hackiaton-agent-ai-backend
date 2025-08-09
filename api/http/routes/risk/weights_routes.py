from typing import Dict

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from domain.entities.risk_weights import RiskWeightsConfig
from infrastructure.db.connection import get_mongo_db
from infrastructure.mongo.risk_weights_repository import \
    MongoRiskWeightsRepository

# NOTE: Tag unified to 'risk' so all risk endpoints group together
weights_router = APIRouter(prefix="/risk/weights", tags=["risk"])


class UpdateWeightsRequest(BaseModel):
    version: int = Field(default=1, ge=1)
    weights: Dict[str, float]


@weights_router.get("/active")
async def get_active_weights(db: AsyncIOMotorDatabase = Depends(get_mongo_db)):
    repo = MongoRiskWeightsRepository(db)
    cfg = await repo.get_active()
    if not cfg:
        return {"message": "No hay configuración activa", "weights": None}
    return cfg.model_dump()


@weights_router.post("/upsert")
async def upsert_weights(
    req: UpdateWeightsRequest, db: AsyncIOMotorDatabase = Depends(get_mongo_db)
):
    repo = MongoRiskWeightsRepository(db)
    cfg = RiskWeightsConfig(id="default", version=req.version, weights=req.weights)
    stored = await repo.upsert(cfg)
    return {"status": "ok", "weights": stored.model_dump()}
