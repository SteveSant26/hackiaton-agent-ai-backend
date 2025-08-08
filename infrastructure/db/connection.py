from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from typing import AsyncIterator

from .config import get_mongo_uri
from infrastructure.core import settings

_mongo_client: AsyncIOMotorClient | None = None


def get_mongo_client() -> AsyncIOMotorClient:
    """Singleton Mongo client for the process."""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = AsyncIOMotorClient(get_mongo_uri())
    return _mongo_client


async def get_mongo_db() -> AsyncIterator[AsyncIOMotorDatabase]:
    """FastAPI dependency: yields the configured Mongo database."""
    client = get_mongo_client()
    db_name = settings.database_settings.mongo_db_name
    yield client[db_name]
