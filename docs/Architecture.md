# Arquitectura General del Proyecto

> Proyecto: Backend API (FastAPI + Beanie + Clean/Hexagonal Layered Approach)  
> Propósito: Autenticación, Gestión de Usuarios/Archivos y Evaluación Inteligente de Riesgo Financiero para PYMEs.

---

## 1. Visión General

La aplicación sigue un estilo de arquitectura en capas (inspirada en Clean / Hexagonal Architecture) con separación clara entre dominio, aplicación, infraestructura y capa de entrega (API). Se prioriza:

- Aislamiento del Dominio respecto a frameworks.
- Casos de uso explícitos (Application Layer) que orquestan la lógica.
- Repositorios abstractos en `domain` e implementaciones concretas en `infrastructure`.
- Mapeadores para desacoplar entidades de documentos de persistencia y de DTOs expuestos.
- Configuración modular y observable (logging estructurado, middlewares, health info implícita).

```
┌──────────────────────────────┐
│          API (FastAPI)       │  ← Entrega (Routers, Schemas HTTP)
└──────────────┬───────────────┘
               │ llama Casos de Uso
┌──────────────▼───────────────┐
│      Application Layer       │  ← Use Cases, DTO Mappers, Services (LLM, etc.)
└──────────────┬───────────────┘
               │ opera con Entidades / Interfaces
┌──────────────▼───────────────┐
│          Domain Layer        │  ← Entidades, Repos/interfaces, Excepciones
└──────────────┬───────────────┘
               │ implementaciones concretas
┌──────────────▼───────────────┐
│     Infrastructure Layer     │  ← Beanie ODM, DB, Scrapers, Security, Mappers
└──────────────────────────────┘
```

---

## 2. Estructura de Carpetas (Resumen)

| Carpeta           | Rol Principal                                                                                                                          |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `api/`            | Routers HTTP, dependencias de entrada, validaciones Pydantic para requests/responses.                                                  |
| `application/`    | Casos de uso, servicios de aplicación, mapeadores (DTO y persistencia), lógica transversal (mixins, filtros, paginación, prompts LLM). |
| `domain/`         | Entidades del negocio, interfaces (repositorios, servicios), excepciones de dominio.                                                   |
| `infrastructure/` | Implementaciones técnicas (Beanie models, repositorios concretos, scraping, logging, middlewares, settings).                           |
| `dtos/`           | Modelos Pydantic expuestos (request/response) desacoplados de entidades.                                                               |
| `app_setup/`      | Bootstrapping modular (configurador, middlewares, routers, lifespan, handlers).                                                        |
| `data/`           | Almacenamiento auxiliar (documentos, vector store, etc.).                                                                              |
| `logs/`           | Salida de logging rotativa/estructurada (si se configura).                                                                             |

---

## 3. Capas y Responsabilidades

### Dominio (`domain/`)

- Entidades puras (p.ej. `Company`, `AppInfo`, `User`).
- Interfaces: repositorios (`IUserRepository`, `ICompanyRepository`), servicios (p.ej. `financial_ratio_calculator`).
- Excepciones semánticas del negocio.
- Sin dependencias hacia frameworks.

### Aplicación (`application/`)

- Orquestadores: Casos de Uso (`use_cases/*`). Ej: `GetCompanyByRucUseCase`.
- Servicios de aplicación (ej: `risk_analysis_service` que integra LLM + prompts).
- Mappers:
  - Persistence Mappers: Documento ODM ↔ Entidad.
  - DTO Mappers: Entidad ↔ DTO exposición HTTP.
- Infra transversal: paginación (`pagination.py`), ordenamiento (`sort.py`), filtros base, mixins de logging.

### Infraestructura (`infrastructure/`)

- Persistencia Mongo con Beanie (`db/beanie_models`, `db/repositories`).
- Inicialización ODM (`beanie_init`).
- Scrapers / Integraciones externas (`scrappers/*`, ej. Supercias).
- Seguridad y configuración (`core/settings_config.py`, `specific_settings/*`).
- Middlewares (`infrastructure/middleware`), Logging (`infrastructure/logging`).

### Entrega / API (`api/http`)

- Rutas agrupadas por contexto: auth, users, files, risk analysis, companies (si añadida), etc.
- Dependencias para inyección de parámetros de consulta (paginación, filtros, sort).
- Convertir requests en Input para casos de uso y devolver DTOs.

### Bootstrapping (`app_setup/`)

- `AppConfigurator` crea y configura la app FastAPI (middlewares, handlers, routers, lifespan).
- `lifespan.py` inicializa Beanie y tracking de startup/shutdown.
- `middlewares.py`, `exception_handlers.py`, `routers.py`: composición modular.

---

## 4. Flujo de Petición HTTP (Ejemplo Paginado Companies)

```
Cliente HTTP → Router (/companies) → Dependencias (pagination, filters, sort)
  → Caso de Uso (GetCompaniesPaginatedUseCase)
    → Repositorio (ICompanyRepository → BeanieCompanyRepository)
      → Beanie Query (CompanyDocument) en Mongo
    ← Entidades Company
  → Mapper Entidad→DTO
← Respuesta JSON (lista de CompanyResponseDTO)
```

## 5. Flujo Scraping + Upsert (GET /companies/{ruc})

```
Request → company_routes.get_company_by_ruc
  → UseCase GetCompanyByRucUseCase
    → Scraper (SuperciasScraper) obtiene datos externos
    → Construye CompanyEntity
    → repository.save() (upsert por tax_id)
      → Busca documento existente por tax_id
      → Actualiza o Inserta (Beanie)
    → Mapper Entidad→DTO
← DTO final
```

## 6. Ciclo de Inicialización (Startup)

1. `main.py` instancia `AppConfigurator`.
2. `create_app()`:
   - Genera FastAPI base (condiciona docs según entorno).
   - Configura Middlewares (CORS, Logging, Proxy, TrustedHosts en prod).
   - Registra manejadores de excepciones.
   - Incluye routers (con métricas de registro).
3. `lifespan` async context: inicializa Beanie ODM (Mongo). Continúa aún si falla (degradación controlada).
4. Logging de éxito con componentes configurados.

## 7. Configuración y Settings

- `infrastructure/core/settings_config.py` carga `AppSettings`, `DatabaseSettings`, `JWTSettings`, `StorageSettings`, `AgentSettings` vía `load_from_env` (pattern 12-factor).
- `AppSettings` controla toggles de debug, environment, CORS, hosts confiables.
- Uso mediante `settings.app_settings` etc.

## 8. Persistencia (Mongo + Beanie)

- Documentos ODM: p.ej. `CompanyDocument` define colección y campos.
- Repositorios concretos implementan interfaces de dominio (ej. `BeanieCompanyRepository`).
- Operaciones típicas: paginación (`skip/limit` + count), filtros regex multi-campo, sort dinámico.
- Upsert manual por campo de negocio (RUC / tax_id) antes de insertar.

## 9. Mapeadores

| Tipo               | Ubicación                                                          | Propósito                    |
| ------------------ | ------------------------------------------------------------------ | ---------------------------- |
| Persistence Mapper | `application/mappers/persistence/*`                                | Documento ↔ Entidad dominio. |
| DTO Mapper         | `application/mappers/*` (ej. `company/company_response_mapper.py`) | Entidad ↔ DTO HTTP.          |

Ventajas: Evita fuga de detalles de DB hacia capas superiores y mantiene DTOs estables ante cambios internos.

## 10. Casos de Uso

- Heredan de abstracciones base (`BaseUseCase`, `BasePaginatedUseCase`).
- Reciben dependencias (repos, servicios externos, mappers) vía inyección (providers en `infrastructure/dependencies`).
- Encapsulan reglas, no filtran frameworks.

## 11. Servicios de Dominio vs Servicios de Aplicación

- Servicios de Dominio: (potencial) lógica pura reutilizable sin side-effects.
- Servicios de Aplicación: integran LLMs, scrapers, almacenamiento de archivos, etc. (ej. `risk_analysis_service`).

## 12. LLM / Análisis de Riesgo Financiero

- Prompts definidos en `application/prompts/*`.
- `risk_analysis_service` orquesta la llamada al modelo usando los prompts y datos financieros subidos (PDF/Excel → parsing → features → prompt).
- Resultados pueden derivar en scoring / clasificación devuelta al cliente vía rutas de análisis.

## 13. Manejo de Errores

- `api/http/common/exception_handler.py` centraliza mapping:
  - `DomainException` → respuesta semántica.
  - `RequestValidationError` → 422 estructurado.
  - Errores Mongo/Beanie (`DuplicateKeyError`, `PyMongoError`).
  - Fallback genérico.
- Registro estructurado + emojis para rápida inspección en logs.

## 14. Middlewares

| Middleware                     | Función                                         |
| ------------------------------ | ----------------------------------------------- |
| `SimpleProxyHeadersMiddleware` | Normaliza encabezados detrás de proxy inverso.  |
| `CORSMiddleware`               | Control de orígenes; configurable por entorno.  |
| `LoggingMiddleware`            | Traza request/response (latencia, correlación). |
| `TrustedHostMiddleware`        | Seguridad host header en producción.            |

## 15. Seguridad

- JWT Settings (tokens, expiración) en `infrastructure/core/specific_settings/jwt_settings.py` (no mostrado aquí pero patrón similar).
- CORS restringible por entorno.
- Hosts de confianza sólo en producción.
- Posible futura extensión: rate limiting, CSP headers, firma de respuestas.

## 16. Logging

- Config global en `infrastructure/logging`.
- Mixins (`LoggingMixin`) para acceso homogéneo a logger.
- Mensajes uniformes y contextualizados (componentes configurados, tiempos, errores críticos).

## 17. Scrapers / Integraciones Externas

- Cada scraper implementa interface clara (ej. `ICompanyDataSource` si se formaliza) para obtener datos de fuentes oficiales (Supercias, etc.).
- Lógica de parsing aislada de casos de uso; los casos de uso sólo conocen la interface.

## 18. Subida y Gestión de Archivos

- `file_upload_service` + `mongo_gridfs_storage_service` (GridFS) para almacenamiento de documentos.
- Facilita ingestión posterior para análisis LLM y extracción de ratios financieros.

## 19. Flujo de Análisis de Riesgo (Simplificado)

```
Upload Docs → Almacenamiento (GridFS) → Extracción / Parsing (pandas, pdfplumber)
  → Normalización Datos Financieros → risk_analysis_service (Prompt + LLM)
    → Resultado estructurado (score, insights) → DTO respuesta
```

## 20. Extender el Sistema (Ejemplo: Nuevo Módulo "Invoices")

1. Dominio: crear `domain/entities/invoice.py` y `domain/repositories/invoice_repository.py`.
2. Infrastructure: documento Beanie y repo concreto.
3. Application:
   - Persistence mapper Document↔Entity.
   - DTOs (request/response) en `dtos/`.
   - DTO mapper.
   - Casos de uso (list, create, etc.).
4. Dependencies: providers para repo, mappers, use cases.
5. API: router `api/http/routes/invoice_routes.py` y registrar en `api/http/routes/__init__.py`.
6. Tests: unitarios para mapper, repo y casos de uso.

## 21. Convenciones y Buenas Prácticas

- Entidades de dominio: sin dependencias de frameworks.
- Repositorios: no retornar documentos ODM directamente; siempre mapear a entidades.
- DTOs: sólo en capa de API; no reutilizar entidades para respuesta.
- Casos de Uso: funciones pequeñas, orquestación, sin lógica de parsing de bajo nivel.
- Validación: usar Pydantic en requests; validaciones de negocio en dominio.
- Logging: incluir contexto (IDs, operación, duraciones). Evitar prints.
- Errores: lanzar excepciones de dominio para problemas de negocio; dejar infra traducir técnicas.
- Nombres: inglés para código técnico, español permitido en documentación (consistencia > rigidez).

## 22. Métricas y Observabilidad (Futuro)

Sugerido:

- Middleware para métricas Prometheus (latencias, códigos HTTP).
- Trazas distribuidas (OpenTelemetry) para scraping + LLM.
- Métricas de uso de tokens LLM y cacheo de prompts.

## 23. Testing (Recomendado)

| Tipo        | Enfoque                                                    |
| ----------- | ---------------------------------------------------------- |
| Unit        | Mappers, repos (mock DB / Beanie in-memory), casos de uso. |
| Integration | Rutas HTTP usando `TestClient` + DB temporal.              |
| Contract    | Validar estructura de respuestas OpenAPI (schemathesis).   |
| Performance | Carga de endpoints críticos (análisis riesgo).             |

## 24. Mejoras Futuras Propuestas

- Cacheo de resultados de scraping por RUC con TTL.
- Índices Mongo para campos de búsqueda (tax_id, business_name, created_at).
- Circuit breaker para fuentes externas.
- Rate limiting por IP / API Key.
- Sistema de eventos (Domain Events) para disparar análisis tras subida de documentos.
- Feature flags para activar flujos experimentales de análisis.

## 25. Resumen Ejecutivo

Esta arquitectura permite escalar funcionalidades (nuevos dominios, integraciones LLM, flujos de análisis) manteniendo bajo acoplamiento y alta cohesión. El uso de mapeadores y casos de uso clarifica los límites y reduce el riesgo de fuga de detalles técnicos a capas superiores. La modularización de configuración y middlewares facilita adaptar el despliegue a distintos entornos (dev/prod) sin reescribir lógica.

---

## 26. Glosario Rápido

| Término              | Significado                                                          |
| -------------------- | -------------------------------------------------------------------- |
| Entidad              | Modelo de negocio puro.                                              |
| Documento (Document) | Representación persistida en Mongo/Beanie.                           |
| DTO                  | Objeto de transferencia para la API.                                 |
| Caso de Uso          | Orquestador de una acción atómica de aplicación.                     |
| Mapper               | Conversión entre representaciones (Entidad↔DTO / Entidad↔Documento). |
| Lifespan             | Contexto async de startup/shutdown en FastAPI.                       |

---

¿Dudas o necesitas diagrama adicional (por ejemplo para autenticación o flujo LLM)? Pídelo y lo añadimos.
