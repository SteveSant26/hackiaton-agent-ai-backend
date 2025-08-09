from __future__ import annotations

import asyncio
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from domain.entities.risk_weights import RiskWeightsConfig
from domain.interfaces.risk_weights_repository import IRiskWeightsRepository

COLLECTION_NAME = "risk_weights"


class MongoRiskWeightsRepository(IRiskWeightsRepository):
    def __init__(self, db: AsyncIOMotorDatabase):
        self._col = db[COLLECTION_NAME]
        # ensure index
        # (fire and forget; optional await outside if needed)
        try:
            asyncio.get_running_loop().create_task(
                self._col.create_index("id", unique=True)
            )
        except RuntimeError:
            # No loop running (sync context); ignore, index will be auto-created later
            pass

    async def get_active(self) -> Optional[RiskWeightsConfig]:
        doc = await self._col.find_one({"id": "default"})
        if not doc:
            return None
        return RiskWeightsConfig.model_validate(doc)

    async def upsert(self, cfg: RiskWeightsConfig) -> RiskWeightsConfig:
        await self._col.update_one(
            {"id": cfg.id}, {"$set": cfg.model_dump()}, upsert=True
        )
        return cfg
