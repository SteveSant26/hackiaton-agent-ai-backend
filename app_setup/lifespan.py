from contextlib import asynccontextmanager
import asyncio

from fastapi import FastAPI

from infrastructure.db.beanie_init import init_beanie_odm
from infrastructure.db.beanie_state import set_beanie_initialized
from infrastructure.db.connection import get_mongo_client
from infrastructure.cache import get_cache_service
from infrastructure.logging import get_logger

# Configurar logger
logger = get_logger("lifespan")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events para FastAPI"""
    cleanup_task = None
    
    # Startup
    logger.info("🚀 Starting application...")

    try:
        # Pre-calentar conexión MongoDB para evitar cold starts
        logger.info("🔥 Pre-warming MongoDB connection...")
        client = get_mongo_client()
        await client.admin.command('ping')
        logger.info("✅ MongoDB connection pre-warmed")
        
        # Inicializar caché interno
        logger.info("💾 Initializing internal cache service...")
        cache_service = get_cache_service()
        logger.info("✅ Internal cache service initialized")
        
        # Inicializar Beanie ODM
        await init_beanie_odm()
        logger.info("✅ Beanie ODM initialized")
        set_beanie_initialized(True)
        
        # Iniciar limpieza periódica del caché (cada 10 minutos)
        cleanup_task = asyncio.create_task(_periodic_cache_cleanup())
        logger.info("🔄 Cache cleanup task started")
        
    except Exception as e:
        logger.error(f"❌ Error initializing application: {str(e)}")
        logger.warning("⚠️ Application will continue with limited functionality")
        set_beanie_initialized(False)

    yield

    # Shutdown
    logger.info("🛑 Shutting down application...")
    
    # Cancelar tareas de limpieza
    if cleanup_task is not None:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            logger.info("✅ Cleanup task cancelled")
            pass


async def _periodic_cache_cleanup():
    """Limpieza periódica del caché para evitar acumulación de memoria"""
    cache_service = get_cache_service()
    
    while True:
        try:
            # Esperar 10 minutos
            await asyncio.sleep(600)  # 600 segundos = 10 minutos
            
            # Ejecutar limpieza interna
            await cache_service._cleanup_expired()
            logger.debug("🧹 Periodic cache cleanup completed")
            
        except asyncio.CancelledError:
            logger.info("🛑 Cache cleanup task cancelled")
            raise  # Re-raise CancelledError
        except Exception as e:
            logger.warning(f"⚠️ Error in periodic cache cleanup: {e}")
            # Continuar con el siguiente ciclo

    # Shutdown
    logger.info("👋 Shutting down application...")
