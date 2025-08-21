import logging
from typing import AsyncIterator, Optional

import certifi
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.server_api import ServerApi

from infrastructure.core import settings
from .config import get_mongo_uri

_mongo_client: Optional[AsyncIOMotorClient] = None


def _build_mongo_client() -> AsyncIOMotorClient:
    uri = get_mongo_uri()
    ds = settings.database_settings
    app = settings.app_settings
    logger = logging.getLogger(__name__)

    if ds.mongo_force_local:
        logger.warning(
            "Forcing local MongoDB connection per settings (MONGO_FORCE_LOCAL=true)"
        )
        return AsyncIOMotorClient(ds.mongo_fallback_uri)

    # --- TLS / CA bundle ---
    # Usa certifi SIEMPRE en Cloud para evitar depender del sistema
    tls_ca_file = (
        ds.mongo_tls_ca_file or (certifi.where() if ds.mongo_use_certifi else None)
    ) or certifi.where()
    logger.info(f"Mongo: usando tlsCAFile={tls_ca_file}")

    # No uses 'insecure' en prod
    allow_insecure = ds.mongo_tls_allow_invalid_certificates or app.is_development()
    if allow_insecure and app.is_production():
        allow_insecure = False
        logger.warning("Mongo: ignorando tlsAllowInvalid* en producción")

    client_kwargs = {
        "server_api": ServerApi("1"),
        "tls": True,  # explícito, aunque sea mongodb+srv
        "tlsCAFile": tls_ca_file,
        "serverSelectionTimeoutMS": 10000,  # reducido de 30s a 10s
        "connectTimeoutMS": 10000,  # reducido de 30s a 10s
        "socketTimeoutMS": 10000,   # timeout para operaciones
        "maxPoolSize": 20,          # pool de conexiones más grande
        "minPoolSize": 5,           # mantener conexiones mínimas
        "maxIdleTimeMS": 30000,     # mantener conexiones idle 30s
        "retryWrites": True,
    }

    if allow_insecure:
        client_kwargs["tlsAllowInvalidCertificates"] = True
        client_kwargs["tlsAllowInvalidHostnames"] = True
        logger.warning("Mongo: tlsAllowInvalid* habilitado (solo dev).")

    try:
        client = AsyncIOMotorClient(uri, **client_kwargs)
        return client
    except Exception as e:
        if ds.mongo_force_local or (app.is_development() and ds.mongo_fallback_local):
            logger.warning(
                f"Mongo primary connection failed ({e}); fallback local={ds.mongo_fallback_uri}"
            )
            return AsyncIOMotorClient(ds.mongo_fallback_uri)
        raise


def get_mongo_client() -> AsyncIOMotorClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = _build_mongo_client()
    return _mongo_client


async def get_mongo_db() -> AsyncIterator[AsyncIOMotorDatabase]:
    client = get_mongo_client()
    db_name = settings.database_settings.mongo_db_name
    yield client[db_name]
