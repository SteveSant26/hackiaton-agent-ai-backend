from contextlib import asynccontextmanager

from fastapi import FastAPI

from infrastructure.db.beanie_init import init_beanie_odm
from infrastructure.db.beanie_state import set_beanie_initialized
from infrastructure.logging import get_logger

# Configurar logger
logger = get_logger("lifespan")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events para FastAPI"""
    # Startup
    logger.info("🚀 Starting application...")

    # Inicializar Beanie (MongoDB ODM)
    try:
        await init_beanie_odm()
        logger.info("✅ Beanie ODM initialized")
        set_beanie_initialized(True)
    except Exception as e:
        logger.error(f"❌ Error initializing Beanie ODM: {str(e)}")
        logger.warning("⚠️ Application will continue without Beanie initialization")
        set_beanie_initialized(False)

    yield

    # Shutdown
    logger.info("👋 Shutting down application...")
