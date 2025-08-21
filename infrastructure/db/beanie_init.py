from __future__ import annotations

import logging

from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient

from infrastructure.core import settings

from .beanie_models import (
    AppInfoDocument,
    FileDocument,
    UserDocument,
    AgentMessageDocument,
    AgentSessionDocument,
    CompanyDocument,
    CreditApplicationDocument,
    FinancialStatementDocument,
    AltRiskScoreDocument,
    ScenarioSimulationDocument,
    SocialFootprintDocument,
)
from .connection import _build_mongo_client


async def init_beanie_odm(*, client: AsyncIOMotorClient | None = None) -> None:
    """Initialize Beanie with our Motor client and document models."""
    logger = logging.getLogger(__name__)
    if client is None:
        client = _build_mongo_client()
        # Preflight connectivity: try a quick ping; on failure in dev, fallback to local
        try:
            await client.admin.command("ping")
        except Exception as e:
            if (
                settings.app_settings.is_development()
                and settings.database_settings.mongo_fallback_local
            ):
                logger.warning(
                    f"MongoDB ping failed on primary client ({e}); attempting fallback to local mongodb://127.0.0.1:27017"
                )
                from motor.motor_asyncio import AsyncIOMotorClient as _MC

                client = _MC(settings.database_settings.mongo_fallback_uri)
                try:
                    await client.admin.command("ping")
                    logger.info("Connected to local MongoDB successfully (fallback)")
                except Exception as ee:
                    logger.warning(
                        f"Local MongoDB fallback also failed ({ee}); proceeding without Beanie initialization"
                    )
                    # Re-raise to let caller decide how to handle (lifespan already degrades gracefully)
                    raise
    db_name = settings.database_settings.mongo_db_name
    db = client[db_name]

    await init_beanie(
        database=db,  # type: ignore
        document_models=[
            UserDocument,
            AppInfoDocument,
            FileDocument,
            CompanyDocument,
            AgentSessionDocument,
            AgentMessageDocument,
            CreditApplicationDocument,
            FinancialStatementDocument,
            AltRiskScoreDocument,
            ScenarioSimulationDocument,
            SocialFootprintDocument,
        ],
    )
