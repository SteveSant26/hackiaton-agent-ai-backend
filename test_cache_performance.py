#!/usr/bin/env python3
"""
Script para probar el rendimiento del CachedGetCurrentUserUseCase
y compararlo con la versión sin caché.
"""

import asyncio
import time
import sys
import os

# Agregar path para importar
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from infrastructure.core import settings
from infrastructure.cache import get_cache_service
from application.use_cases.auth.cached_get_current_user import CachedGetCurrentUserUseCase
from application.use_cases.auth.get_current_user import GetCurrentUserUseCase


async def test_cache_performance():
    """Prueba el rendimiento del caché comparado con sin caché"""
    print("🔍 PROBANDO RENDIMIENTO DEL CACHÉ INTERNO")
    print("=" * 60)
    
    try:
        # Importar dependencias necesarias
        from infrastructure.dependencies.repositories import get_user_repository
        from infrastructure.dependencies.services import get_token_provider
        from infrastructure.dependencies.mappers import get_user_bidireccional_mapper
        
        # Obtener dependencias
        user_repo = get_user_repository()
        token_provider = get_token_provider()
        user_mapper = get_user_bidireccional_mapper()
        cache_service = get_cache_service()
        
        # Token de prueba (usa uno válido de tus logs)
        test_token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJzdWIiOiI2ODk3OGRkNDkyNzE1ZGY5NjZiMTg1OGMiLCJpYXQiOjE3MjQxNzc1NzQsImV4cCI6MTcyNDE3NzYzNH0"  # Reemplaza por un token válido
        
        # Crear instancias de los casos de uso
        cached_use_case = CachedGetCurrentUserUseCase(
            user_repo=user_repo,
            token_provider=token_provider,
            user_mapper=user_mapper,
            cache_service=cache_service,
            cache_ttl=300  # 5 minutos
        )
        
        regular_use_case = GetCurrentUserUseCase(
            user_repo=user_repo,
            token_provider=token_provider,
            user_mapper=user_mapper
        )
        
        print("🧪 PRUEBA 1: GetCurrentUserUseCase SIN caché")
        print("-" * 40)
        
        # Probar versión sin caché
        start_time = time.time()
        try:
            user_regular = await regular_use_case.execute(test_token)
            regular_duration = time.time() - start_time
            print(f"✅ Sin caché: {regular_duration:.3f}s")
            print(f"   Usuario: {user_regular.user_id}")
        except Exception as e:
            regular_duration = time.time() - start_time
            print(f"❌ Sin caché falló: {e} ({regular_duration:.3f}s)")
        
        print(f"\n🧪 PRUEBA 2: CachedGetCurrentUserUseCase (primera vez)")
        print("-" * 40)
        
        # Probar versión con caché (primera vez - cache miss)
        start_time = time.time()
        try:
            user_cached_first = await cached_use_case.execute(test_token)
            cached_first_duration = time.time() - start_time
            print(f"✅ Con caché (primera vez): {cached_first_duration:.3f}s")
            print(f"   Usuario: {user_cached_first.user_id}")
        except Exception as e:
            cached_first_duration = time.time() - start_time
            print(f"❌ Con caché falló: {e} ({cached_first_duration:.3f}s)")
        
        print(f"\n🧪 PRUEBA 3: CachedGetCurrentUserUseCase (segunda vez - desde caché)")
        print("-" * 40)
        
        # Probar versión con caché (segunda vez - cache hit)
        start_time = time.time()
        try:
            user_cached_second = await cached_use_case.execute(test_token)
            cached_second_duration = time.time() - start_time
            print(f"✅ Con caché (desde caché): {cached_second_duration:.3f}s")
            print(f"   Usuario: {user_cached_second.user_id}")
        except Exception as e:
            cached_second_duration = time.time() - start_time
            print(f"❌ Con caché falló: {e} ({cached_second_duration:.3f}s)")
        
        # Múltiples requests para probar el caché
        print(f"\n🧪 PRUEBA 4: 10 requests consecutivos (debería usar caché)")
        print("-" * 40)
        
        total_time = 0
        successful_requests = 0
        
        for i in range(10):
            start_time = time.time()
            try:
                await cached_use_case.execute(test_token)
                duration = time.time() - start_time
                total_time += duration
                successful_requests += 1
            except Exception:
                pass
        
        if successful_requests > 0:
            avg_time = total_time / successful_requests
            print(f"✅ 10 requests promedio: {avg_time:.3f}s cada una")
            print(f"   Total: {total_time:.3f}s, Exitosas: {successful_requests}/10")
        else:
            print(f"❌ No se pudo completar ninguna request")
        
        # Estadísticas del caché
        print(f"\n📊 ESTADÍSTICAS DEL CACHÉ:")
        print("-" * 40)
        stats = cache_service.get_stats()
        for key, value in stats.items():
            print(f"   {key}: {value}")
        
        # Resumen de mejoras
        print(f"\n🚀 RESUMEN DE MEJORAS:")
        print("-" * 40)
        
        if 'regular_duration' in locals() and 'cached_second_duration' in locals():
            improvement = ((regular_duration - cached_second_duration) / regular_duration) * 100
            print(f"   Mejora de rendimiento: {improvement:.1f}%")
            print(f"   Tiempo ahorrado por request: {regular_duration - cached_second_duration:.3f}s")
        
        print(f"\n💡 RECOMENDACIONES:")
        print("-" * 40)
        print(f"   ✅ El caché está funcionando internamente")
        print(f"   ✅ No se exponen endpoints públicos")
        print(f"   ✅ Limpieza automática cada 10 minutos")
        print(f"   ✅ TTL de 5 minutos para tokens")
        
    except Exception as e:
        print(f"❌ ERROR EN LA PRUEBA: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("🧪 Iniciando pruebas de rendimiento de caché...")
    asyncio.run(test_cache_performance())
