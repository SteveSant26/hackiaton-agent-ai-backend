"""
Servicio de caché en memoria para optimizar el rendimiento del GetCurrentUserUseCase.
En producción se recomienda usar Redis, pero esto funciona para desarrollo.
"""

import asyncio
import json
import time
from typing import Dict, Optional, Any
from infrastructure.logging import get_logger


class InMemoryCacheService:
    """Servicio de caché en memoria con TTL para desarrollo"""

    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._logger = get_logger(__name__)

    async def get(self, key: str) -> Optional[str]:
        """Obtener valor del caché"""
        try:
            if key not in self._cache:
                return None

            entry = self._cache[key]
            expires_at = entry.get("expires_at")

            # Verificar si expiró
            if expires_at and time.time() > expires_at:
                del self._cache[key]
                return None

            value = entry.get("value")
            self._logger.debug(f"Cache HIT: {key}")
            return value

        except Exception as e:
            self._logger.warning(f"Cache get error for key {key}: {e}")
            return None

    async def setex(self, key: str, ttl: int, value: str) -> None:
        """Guardar valor en caché con TTL"""
        try:
            expires_at = time.time() + ttl
            self._cache[key] = {
                "value": value,
                "expires_at": expires_at,
                "created_at": time.time(),
            }
            self._logger.debug(f"Cache SET: {key} (TTL: {ttl}s)")

            # Limpiar entradas expiradas ocasionalmente
            await self._cleanup_expired()

        except Exception as e:
            self._logger.warning(f"Cache set error for key {key}: {e}")

    async def delete(self, key: str) -> None:
        """Eliminar entrada del caché"""
        try:
            if key in self._cache:
                del self._cache[key]
                self._logger.debug(f"Cache DEL: {key}")
        except Exception as e:
            self._logger.warning(f"Cache delete error for key {key}: {e}")

    async def clear(self) -> None:
        """Limpiar todo el caché"""
        try:
            self._cache.clear()
            self._logger.info("Cache cleared")
        except Exception as e:
            self._logger.warning(f"Cache clear error: {e}")

    async def _cleanup_expired(self) -> None:
        """Limpiar entradas expiradas"""
        try:
            current_time = time.time()
            expired_keys = []

            for key, entry in self._cache.items():
                expires_at = entry.get("expires_at")
                if expires_at and current_time > expires_at:
                    expired_keys.append(key)

            for key in expired_keys:
                del self._cache[key]

            if expired_keys:
                self._logger.debug(
                    f"Cleaned up {len(expired_keys)} expired cache entries"
                )

        except Exception as e:
            self._logger.warning(f"Cache cleanup error: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """Obtener estadísticas del caché"""
        try:
            current_time = time.time()
            total_entries = len(self._cache)
            expired_entries = 0

            for entry in self._cache.values():
                expires_at = entry.get("expires_at")
                if expires_at and current_time > expires_at:
                    expired_entries += 1

            return {
                "total_entries": total_entries,
                "active_entries": total_entries - expired_entries,
                "expired_entries": expired_entries,
                "cache_size_mb": len(str(self._cache)) / 1024 / 1024,
            }
        except Exception:
            return {"error": "Could not get stats"}


# Instancia global del servicio de caché
_cache_service_instance: Optional[InMemoryCacheService] = None


def get_cache_service() -> InMemoryCacheService:
    """Obtener instancia singleton del servicio de caché"""
    global _cache_service_instance

    if _cache_service_instance is None:
        _cache_service_instance = InMemoryCacheService()

    return _cache_service_instance
