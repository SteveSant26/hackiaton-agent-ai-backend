# hackiaton-agent-ai-backend

Backend FastAPI para autenticación, gestión de archivos y análisis / scoring de riesgo financiero para PYMEs ecuatorianas (incluye scraping Supercias + RAG + LLM).

## Quick start
1. Crear/llenar envs en `infrastructure/core/envs/.app.env`, `.db.env`, `.jwt.env`, `.storage.env`, `.agent.env` siguiendo los modelos de `AppSettings`, etc.
2. Instalar dependencias:
	```bash
	pip install -r requirements.txt
	```
3. Levantar API (dev):
	```bash
	python main.py
	```
4. (Opcional) Ejecutar scraper aislado:
	```bash
	python index.py
	```

## Capas (Clean Architecture)
| Capa | Descripción |
|------|-------------|
| domain | Entidades y contratos (sin frameworks) |
| application | Casos de uso y servicios orquestadores (risk scoring, RAG, conversión docs) |
| infrastructure | Persistencia (Mongo/Beanie), scrapers, logging, settings |
| api | Routers FastAPI y dependencias HTTP |

Ver detalles ampliados en `ARCHITECTURE.md`.

## Cambios recientes de calidad
- Eliminado `domain.interfaces.base_use_case` duplicado (evita dependencia inversa domain→application).
- Unificada interfaz `IRetriever` (eliminado archivo mal nombrado `retirever.py`).
- Refactor de `MongoGridFSStorageService` (menor complejidad, constantes centralizadas).
- Interfaz `IRiskScoringService` ahora expone método async opcional `compute_with_enrichment` para reducir `hasattr` en casos de uso.

## Endpoints clave (resumen)
- Auth: login / register / me
- Files: subida (GridFS) y eliminación
- Risk: scoring y análisis contextual (RAG)
- Companies: scraping + upsert por RUC

## Próximos pasos sugeridos
- Añadir tests unitarios (mappers, use cases, servicios críticos)
- Incorporar métricas Prometheus y tracing OpenTelemetry
- Estrategia de feature flags para experimentos de prompts/ponderaciones

Para más detalles consulte `ARCHITECTURE.md`.