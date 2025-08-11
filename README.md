
# hackiaton-agent-ai-backend

Backend API para autenticación, gestión de usuarios y archivos, y evaluación inteligente de riesgo financiero para PYMEs ecuatorianas. Arquitectura basada en FastAPI, Beanie (MongoDB ODM), y principios Clean/Hexagonal. Incluye scraping de Supercias, análisis con LLM, RAG y pipeline de scoring alternativo.


## Quick start
1. Configura los archivos de entorno en `infrastructure/core/envs/` (`.app.env`, `.db.env`, `.jwt.env`, `.storage.env`, `.agent.env`) según los modelos de settings.
2. Instala dependencias:
	```bash
	pip install -r requirements.txt
	```
3. Ejecuta la API (modo desarrollo):
	```bash
	python main.py
	```
4. (Opcional) Ejecuta scrapers o pipelines específicos según necesidades.


## Arquitectura (Clean/Hexagonal)
| Capa             | Rol principal |
|------------------|---------------|
| **api/**         | Routers HTTP, validaciones y dependencias |
| **application/** | Casos de uso, servicios de aplicación, mapeadores, lógica transversal |
| **domain/**      | Entidades de negocio, interfaces, excepciones |
| **infrastructure/** | Persistencia (Beanie/Mongo), scrapers, logging, middlewares, settings |
| **dtos/**        | Modelos Pydantic para requests/responses |
| **app_setup/**   | Bootstrapping modular (config, middlewares, routers, handlers) |
| **data/**        | Almacenamiento auxiliar (docs, vector store, etc.) |
| **logs/**        | Salida de logging estructurada |

Ver detalles ampliados en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).


## Endpoints principales
- **Auth:** `/auth/login`, `/auth/register`, `/auth/me`
- **Users:** `/users` (CRUD, paginación, filtros)
- **Files:** `/files` (subida, descarga, eliminación, GridFS)
- **Companies:** `/companies` (listado, scraping y upsert por RUC)
- **Agent:** `/agent/message` (chat con LLM, RAG, referencia a archivos)
- **Risk/Scoring:** `/credit-applications`, `/companies/{tax_id}/dashboard` (pipeline de scoring alternativo, simulaciones)
- **Admin/Stats:** `/admin/stats/overview`, `/admin/stats/company/{tax_id}`
- **App Info:** `/app-info` (metadatos de despliegue)


## Flujo de análisis de riesgo (pipeline alternativo)
1. **Submit credit application:** tax_id + archivos + social_handle + referencias
2. **Ingest financials:** parseo y normalización de PDFs/Excels
3. **Social scraping:** snapshot de reputación digital
4. **NLP extraction:** análisis de sentimiento y temas
5. **Feature vector:** unificación de features (finanzas, reputación, referencias, etc.)
6. **Compute alt score:** matriz ponderada, clase de riesgo, límite de crédito
7. **Dashboard data:** score, contribuciones, estados, faltantes
8. **Simulate scenario:** simulación de escenarios y variación de score

Cada caso de uso es pequeño, testeable y orquestable secuencialmente.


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
1. Inicia la API y autentícate para obtener tu token (ver Quick start y endpoints de Auth).
2. Sube el archivo vía `POST /files` con `session_id` y el campo de formulario `upload` (multipart/form-data). Respuesta incluye `id` del archivo.
3. Envía un mensaje al agente con `POST /agent/message` incluyendo `file_ids: ["<id devuelto>"]`. El backend procesará e indexará el contenido para esa sesión y lo usará como contexto.

Tip: Puedes probar todo desde Swagger UI en `http://localhost:8080/docs`:
- Primero `POST /files` (subir)
- Luego `POST /agent/message` (enviar mensaje con `file_ids`)

¿Necesitas ingestión masiva desde una carpeta?
- Actualmente no hay un watcher de `data/docs`. Si lo necesitas, se puede añadir un script de ingestión por lotes que lea esa carpeta, extraiga texto con los mismos handlers y lo indexe por `session_id`.


## Próximos pasos sugeridos
- Añadir tests unitarios (mappers, use cases, servicios críticos)
- Incorporar métricas Prometheus y tracing OpenTelemetry
- Estrategia de feature flags para experimentos de prompts/ponderaciones

Para más detalles consulte [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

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