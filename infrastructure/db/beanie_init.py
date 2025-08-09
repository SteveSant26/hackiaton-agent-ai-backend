from __future__ import annotations
from typing import cast

from beanie import init_beanie


from motor.motor_asyncio import AsyncIOMotorClient

from .config import get_mongo_uri
from .beanie_models import AppInfoDocument, UserDocument
from infrastructure.core import settings


async def init_beanie_odm(*, client: AsyncIOMotorClient | None = None) -> None:
    """Initialize Beanie with our Motor client and document models."""
    if client is None:
        client = AsyncIOMotorClient(get_mongo_uri())
    db_name = settings.database_settings.mongo_db_name
    db = client[db_name]

    await init_beanie(
        database=db,  # type: ignore
        document_models=[UserDocument, AppInfoDocument],
    )
