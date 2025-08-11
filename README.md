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

El sistema está diseñado siguiendo los principios de la **Arquitectura Limpia (Clean Architecture)** y el **Diseño Orientado al Dominio (DDD)**, lo que garantiza una alta cohesión, bajo acoplamiento y una excelente mantenibilidad.

- **`domain`**: La capa más interna. Contiene la lógica de negocio pura, las entidades (ej. `CreditApplication`, `Company`), los enums, las excepciones de negocio y las interfaces de los repositorios. No depende de ninguna otra capa.
- **`application`**: La capa de orquestación. Contiene los casos de uso (`use_cases`) que dirigen el flujo de las operaciones y los servicios de aplicación (`services`) que implementan la lógica específica. Depende únicamente de la capa de `domain`.
- **`infrastructure`**: La capa externa. Contiene las implementaciones concretas de las interfaces definidas en el dominio. Aquí se encuentran los clientes de bases de datos (MongoDB), los clientes de LLMs, los servicios de scraping (Playwright), el almacenamiento de archivos (GridFS) y la configuración del vector store (ChromaDB).
- **`api` (http)**: La capa de presentación. Expone los casos de uso al exterior a través de una API RESTful (FastAPI). Se encarga de la validación de datos de entrada (`schemas`), el enrutamiento y la serialización de las respuestas.
- **`dtos`**: Objetos de Transferencia de Datos utilizados para comunicar las diferentes capas de forma desacoplada.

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
