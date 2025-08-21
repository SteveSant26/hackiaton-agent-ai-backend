"""Endpoints para monitorear el estado del caché"""

from fastapi import APIRouter, Depends
from typing import Dict, Any

from infrastructure.cache import get_cache_service, InMemoryCacheService
from infrastructure.logging import get_logger

logger = get_logger(__name__)

cache_router = APIRouter(prefix="/cache", tags=["Cache"])


@cache_router.get("/stats", summary="Estadísticas del caché")
async def get_cache_stats(
    cache_service: InMemoryCacheService = Depends(get_cache_service),
) -> Dict[str, Any]:
    """Obtener estadísticas del caché en memoria"""
    try:
        stats = cache_service.get_stats()
        logger.info(f"Cache stats requested: {stats}")
        return {
            "status": "success",
            "cache_stats": stats,
            "message": "Cache statistics retrieved successfully"
        }
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}")
        return {
            "status": "error",
            "message": str(e)
        }


@cache_router.delete("/clear", summary="Limpiar todo el caché")
async def clear_cache(
    cache_service: InMemoryCacheService = Depends(get_cache_service),
) -> Dict[str, str]:
    """Limpiar todo el caché en memoria"""
    try:
        await cache_service.clear()
        logger.info("Cache cleared manually")
        return {
            "status": "success",
            "message": "Cache cleared successfully"
        }
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        return {
            "status": "error",
            "message": str(e)
        }
