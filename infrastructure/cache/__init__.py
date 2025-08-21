"""Inicializador del módulo de caché"""

from .memory_cache_service import get_cache_service, InMemoryCacheService

__all__ = ["get_cache_service", "InMemoryCacheService"]
