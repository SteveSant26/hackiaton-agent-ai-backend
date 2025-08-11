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
- Modularización de scoring alternativo: nuevos casos de uso `IngestFinancialsUseCase`, `RunSocialScrapingUseCase`, `RunNLPExtractionUseCase`, `BuildFeatureVectorUseCase`, `GetDashboardDataUseCase`.

## Flujo E2E (Paso a Paso Scoring Alternativo)
1. Submit credit application: `SubmitCreditApplicationUseCase` (tax_id + archivos + social_handle + referencias)
2. Ingest financials: `IngestFinancialsUseCase` (parse PDFs/Excels → normaliza métricas y ratios)
3. Social scraping: `RunSocialScrapingUseCase` (snapshot reputación digital)
4. NLP extraction: `RunNLPExtractionUseCase` (sentimiento y temas → reputación normalizada 0..1)
5. Feature vector: `BuildFeatureVectorUseCase` (unifica finanzas + reputación + referencias + comportamiento + escenarios base, imputación y marcaje de faltantes)
6. Compute alt score: `ComputeAltScoreUseCase` (matriz ponderada transparente + clase riesgo + límite crédito recomendado)
7. Dashboard data: `GetDashboardDataUseCase` (compone score, contribuciones, últimos estados, faltantes, placeholders comparativos)
8. Simulate scenario: `SimulateScenarioUseCase` (aplica deltas y reporta variación de score/clase)

Cada caso de uso permanece pequeño y testeable; el pipeline completo puede orquestarse secuencialmente (o vía `ProcessCreditApplicationUseCase` legado) según necesidades.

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

## ¿Cómo alimentar a la IA con documentos?

No es necesario copiar archivos a `data/docs` (esa carpeta no se indexa automáticamente). La forma soportada es subirlos por la API y referenciarlos en el chat del agente.

Formatos soportados:
- Imágenes: `.jpg`, `.jpeg`, `.png`, `.gif`, `.webp` (OCR opcional si está instalado Tesseract)
- PDF: `.pdf`
- Documentos Office/OpenDocument: `.doc`, `.docx`, `.xls`, `.xlsx`, `.ppt`, `.pptx`, `.odt`, `.ods`, `.odp`
- Texto plano: `.txt`

Notas de conversión y extracción:
- Los documentos no-PDF se intentan convertir a PDF (LibreOffice/unoconv o docx2pdf si están disponibles). Si no es posible, el archivo se guarda tal cual.
- Se extrae texto de PDFs, DOCX, PPTX, XLSX. En imágenes se hace OCR si Tesseract/Pillow están instalados.
- El texto extraído se indexa en el vector store cuando envías un mensaje que referencia el/los archivo(s).

Pasos para usar documentos en el chat del agente:
1) Inicia la API y autentícate para obtener tu token (ver Quick start y endpoints de Auth).
2) Sube el archivo vía `POST /files` con `session_id` y el campo de formulario `upload` (multipart/form-data). Respuesta incluye `id` del archivo.
3) Envía un mensaje al agente con `POST /agent/message` incluyendo `file_ids: ["<id devuelto>"]`. El backend procesará e indexará el contenido para esa sesión y lo usará como contexto.

Tip: Puedes probar todo desde Swagger UI en `http://localhost:8000/docs`:
- Primero `POST /files` (subir)
- Luego `POST /agent/message` (enviar mensaje con `file_ids`)

¿Necesitas ingestión masiva desde una carpeta?
- Actualmente no hay un watcher de `data/docs`. Si lo necesitas, se puede añadir un script de ingestión por lotes que lea esa carpeta, extraiga texto con los mismos handlers y lo indexe por `session_id`.