from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.server_api import ServerApi
import certifi
from typing import Optional
import ssl
from typing import AsyncIterator

from .config import get_mongo_uri
from infrastructure.core import settings
import logging

_mongo_client: Optional[AsyncIOMotorClient] = None


def _build_mongo_client() -> AsyncIOMotorClient:
    uri = get_mongo_uri()
    ds = settings.database_settings
    logger = logging.getLogger(__name__)

    if ds.mongo_force_local:
        logger.warning(
            "Forcing local MongoDB connection per settings (MONGO_FORCE_LOCAL=true)"
        )
        return AsyncIOMotorClient(ds.mongo_fallback_uri)

    tls_ca_file = None
    if ds.mongo_tls_ca_file:
        tls_ca_file = ds.mongo_tls_ca_file
    elif ds.mongo_use_certifi:
        tls_ca_file = certifi.where()

    kwargs = {}

    if tls_ca_file:
        kwargs["tlsCAFile"] = tls_ca_file

    insecure = (
        ds.mongo_tls_allow_invalid_certificates
        or settings.app_settings.is_development()
    )

    if insecure:
        kwargs["tlsAllowInvalidCertificates"] = True
        kwargs["tlsAllowInvalidHostnames"] = True

    try:
        return AsyncIOMotorClient(uri, server_api=ServerApi("1"), **kwargs)
    except Exception as e:
        if ds.mongo_force_local or (
            settings.app_settings.is_development() and ds.mongo_fallback_local
        ):
            logger.warning(
                f"Mongo primary connection failed ({e}); falling back to local MongoDB at {ds.mongo_fallback_uri}"
            )
            return AsyncIOMotorClient(ds.mongo_fallback_uri)
        raise


def get_mongo_client() -> AsyncIOMotorClient:
    """Singleton Mongo client for the process."""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = _build_mongo_client()
    return _mongo_client


async def get_mongo_db() -> AsyncIterator[AsyncIOMotorDatabase]:
    """FastAPI dependency: yields the configured Mongo database."""
    client = get_mongo_client()
    db_name = settings.database_settings.mongo_db_name
    yield client[db_name]
