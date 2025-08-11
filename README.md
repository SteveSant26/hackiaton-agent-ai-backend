<<<<<<< HEAD
# Backend de Análisis de Riesgo Crediticio

## 1. Descripción General

Este proyecto es un sistema de backend robusto y escalable diseñado para la evaluación y análisis de riesgo crediticio. La plataforma automatiza el procesamiento de solicitudes de crédito, desde la ingesta de documentos financieros hasta la generación de un score de riesgo alternativo, utilizando técnicas de Machine Learning, procesamiento de lenguaje natural (NLP) y scraping web.

El núcleo del sistema se centra en proporcionar una evaluación crediticia integral, combinando datos financieros tradicionales con información no estructurada y datos obtenidos de fuentes públicas para enriquecer el perfil de riesgo de las empresas solicitantes.

---

## 2. Características Principales

- **Procesamiento Automatizado de Solicitudes:** Orquesta el flujo completo de una solicitud de crédito.
- **Ingesta y Conversión de Documentos:** Soporta múltiples formatos de archivo (PDFs, imágenes) y los convierte a texto para su análisis.
- **Extracción de Datos con NLP:** Utiliza modelos de lenguaje para extraer información financiera y comercial clave de documentos no estructurados.
- **Scraping Web Inteligente:** Recopila datos relevantes de fuentes públicas (ej. SRI, Supercias) y redes sociales para complementar el análisis.
- **Motor de Scoring de Riesgo:**
  - Calcula un **score de riesgo tradicional** basado en estados financieros.
  - Genera un **score alternativo** utilizando datos no convencionales.
- **Análisis de Sentimiento y Comportamiento:** Evalúa la percepción pública y el comportamiento en línea de las empresas.
- **Vectorización y Aumento de Datos:** Emplea embeddings vectoriales para encontrar similitudes y enriquecer los datos para los modelos de IA.
- **Autenticación y Seguridad:** Gestión de usuarios y acceso seguro a los endpoints.
- **API para Dashboards:** Provee endpoints optimizados para la visualización de datos en un frontend.

---

## 3. Arquitectura del Software
=======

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

>>>>>>> 95cc7b6e127037d6afeb579400f0bfe21049573b

El sistema está diseñado siguiendo los principios de la **Arquitectura Limpia (Clean Architecture)** y el **Diseño Orientado al Dominio (DDD)**, lo que garantiza una alta cohesión, bajo acoplamiento y una excelente mantenibilidad.

<<<<<<< HEAD
- **`domain`**: La capa más interna. Contiene la lógica de negocio pura, las entidades (ej. `CreditApplication`, `Company`), los enums, las excepciones de negocio y las interfaces de los repositorios. No depende de ninguna otra capa.
- **`application`**: La capa de orquestación. Contiene los casos de uso (`use_cases`) que dirigen el flujo de las operaciones y los servicios de aplicación (`services`) que implementan la lógica específica. Depende únicamente de la capa de `domain`.
- **`infrastructure`**: La capa externa. Contiene las implementaciones concretas de las interfaces definidas en el dominio. Aquí se encuentran los clientes de bases de datos (MongoDB), los clientes de LLMs, los servicios de scraping (Playwright), el almacenamiento de archivos (GridFS) y la configuración del vector store (ChromaDB).
- **`api` (http)**: La capa de presentación. Expone los casos de uso al exterior a través de una API RESTful (FastAPI). Se encarga de la validación de datos de entrada (`schemas`), el enrutamiento y la serialización de las respuestas.
- **`dtos`**: Objetos de Transferencia de Datos utilizados para comunicar las diferentes capas de forma desacoplada.
=======
Para más detalles consulte [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
>>>>>>> 95cc7b6e127037d6afeb579400f0bfe21049573b

![Arquitectura](https://miro.medium.com/v2/resize:fit:1400/1*Z_n7i__bA1Iq1x3i2V5T2g.png)

---

## 4. Stack Tecnológico

- **Lenguaje:** Python 3.11+
- **Framework Principal:** FastAPI
- **Servidor ASGI:** Uvicorn
- **Base de Datos:** MongoDB (con Beanie como ODM)
- **Almacenamiento de Archivos:** Mongo GridFS
- **Base de Datos Vectorial:** ChromaDB
- **Web Scraping:** Playwright
- **Modelos de Lenguaje (LLM):** Integración con proveedores como OpenAI.
- **Contenerización:** Docker

*(Nota: Esta lista se basa en el análisis de la estructura del proyecto. Se recomienda revisar `requirements.txt` para obtener la lista completa y exacta de dependencias).*

---

## 5. Estructura del Proyecto

```
├───api/                # Módulos de la API (rutas, schemas)
├───app_setup/          # Configuración inicial de la app FastAPI (middlewares, lifespan)
├───application/        # Lógica de aplicación (casos de uso, servicios)
│   ├───use_cases/      # Endpoints de lógica de negocio
│   └───services/       # Servicios específicos (scoring, procesamiento de archivos)
├───data/               # Datos persistentes (documentos, resultados de scraping, etc.)
├───domain/             # Lógica de negocio central (entidades, repositorios)
│   ├───entities/
│   └───interfaces/
├───dtos/               # Data Transfer Objects
├───infrastructure/     # Implementaciones externas (DB, LLMs, scrapers)
│   ├───mongo/
│   ├───llm/
│   └───scrappers/
├───main.py             # Punto de entrada de la aplicación
├───Dockerfile          # Definición del contenedor Docker
├───requirements.txt    # Dependencias de Python
└───.env.example        # Archivo de ejemplo para variables de entorno
```

---

## 6. Instalación y Puesta en Marcha

### 6.1. Prerrequisitos

- Python 3.11 o superior
- Docker y Docker Compose (recomendado)
- Git

### 6.2. Configuración Local

1.  **Clonar el repositorio:**
    ```bash
    git clone <URL_DEL_REPOSITORIO>
    cd backend
    ```

2.  **Crear y activar un entorno virtual:**
    ```bash
    python -m venv .venv
    source .venv/bin/activate  # En Windows: .venv\Scripts\activate
    ```

3.  **Instalar dependencias:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configurar variables de entorno:**
    - Renombra el archivo `.env.example` a `.env`.
    - Completa las variables de entorno necesarias (credenciales de base de datos, API keys de LLMs, etc.).

### 6.3. Ejecución

#### Ejecutar con Uvicorn (Desarrollo)

Una vez que las dependencias estén instaladas y el `.env` configurado, puedes iniciar el servidor de desarrollo:

```bash
uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

La API estará disponible en `http://127.0.0.1:8080/docs`.

#### Ejecutar con Docker (Producción)

1.  **Construir la imagen de Docker:**
    ```bash
    docker build -t credit-risk-backend .
    ```

2.  **Ejecutar el contenedor:**
    Asegúrate de pasar las variables de entorno necesarias. Puedes hacerlo con un archivo `.env` y el flag `--env-file`.
    ```bash
    docker run -d -p 8080:8080 --env-file .env --name credit-risk-app credit-risk-backend
    ```

---
