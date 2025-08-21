# Backend API para Análisis de Riesgo Financiero con IA

Este proyecto es un backend robusto y escalable construido con FastAPI que proporciona una solución integral para la evaluación de riesgo crediticio de Pequeñas y Medianas Empresas (PYMEs). La aplicación integra web scraping para la recolección de datos públicos, procesamiento de documentos financieros y modelos de lenguaje avanzados (LLMs) para generar análisis de riesgo y scores alternativos.

## ✨ Características Principales

-   **Arquitectura Limpia (Hexagonal):** Alta cohesión y bajo acoplamiento entre las capas de dominio, aplicación e infraestructura.
-   **Autenticación Segura:** Sistema de autenticación basado en JWT (JSON Web Tokens).
-   **Gestión de Empresas:** Creación, consulta y actualización de información de empresas, enriquecida con datos de fuentes públicas.
-   **Procesamiento de Documentos:** Capacidad para ingestar y procesar archivos (`.pdf`, `.xlsx`) para extraer datos financieros clave.
-   **Web Scraping Automatizado:** Módulo de scraping (con Playwright y BeautifulSoup) para obtener datos actualizados de portales como la Superintendencia de Compañías.
-   **Análisis de Riesgo con IA:** Utiliza modelos de lenguaje (OpenAI/LangChain) para analizar la información financiera y cualitativa, generando insights y resúmenes de riesgo.
-   **Scoring Alternativo:** Calcula un score de riesgo basado en un modelo propio, complementando los análisis tradicionales.
-   **API Auto-documentada:** Documentación interactiva de la API generada automáticamente por FastAPI (Swagger UI y ReDoc).

## 🏗️ Arquitectura

La aplicación sigue una **Arquitectura Limpia / Hexagonal** para asegurar una clara separación de responsabilidades y facilitar el mantenimiento y la escalabilidad.

-   **`domain`**: Contiene las entidades de negocio, interfaces de repositorios y lógica de dominio pura, sin dependencias de frameworks.
-   **`application`**: Orquesta los flujos de trabajo (Casos de Uso), contiene la lógica de la aplicación y los servicios que interactúan con herramientas externas (como los LLMs).
-   **`infrastructure`**: Implementa las interfaces definidas en el dominio. Aquí se encuentran las configuraciones de la base de datos (MongoDB con Beanie), los scrapers, y los servicios de logging y autenticación.
-   **`api`**: La capa de presentación (FastAPI), responsable de manejar las peticiones HTTP, la validación de datos (con Pydantic) y la serialización de respuestas.

Para más detalles, consulta el documento de [Arquitectura Detallada](./docs/Architecture.md).

## 🛠️ Stack Tecnológico

-   **Framework:** [FastAPI](https://fastapi.tiangolo.com/)
-   **Base de Datos:**
    -   [MongoDB](https://www.mongodb.com/) como base de datos principal.
    -   [Beanie ODM](https://github.com/roman-right/beanie) para la interacción con MongoDB.
    -   [ChromaDB](https://www.trychroma.com/) como Vector Store para embeddings.
-   **Autenticación:** [Passlib](https://passlib.readthedocs.io/en/stable/), [Bcrypt](https://pypi.org/project/bcrypt/), [python-jose](https://pypi.org/project/python-jose/) para JWT.
-   **Inteligencia Artificial y LLMs:**
    -   [OpenAI](https://openai.com/)
    -   [LangChain](https://www.langchain.com/)
    -   [Tiktoken](https://github.com/openai/tiktoken)
-   **Web Scraping:**
    -   [Playwright](https://playwright.dev/python/)
    -   [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
    -   [Requests](https://requests.readthedocs.io/en/latest/)
-   **Procesamiento de Datos y Documentos:**
    -   [Pandas](https://pandas.pydata.org/) & [NumPy](https://numpy.org/)
    -   [PDFPlumber](https://github.com/jsvine/pdfplumber) y [PyTesseract](https://pypi.org/project/pytesseract/) para extracción de datos de PDFs.
    -   [Openpyxl](https://openpyxl.readthedocs.io/en/stable/) para archivos Excel.
-   **Asincronía:** [Uvicorn](https://www.uvicorn.org/)
-   **Logging:** [Loguru](https://loguru.readthedocs.io/en/stable/)


## 🚀 Cómo Empezar

Sigue estos pasos para configurar y ejecutar el proyecto en tu entorno local.

### Prerrequisitos

-   Python 3.10 o superior
-   Una instancia de MongoDB en ejecución.
-   Credenciales de API para OpenAI.

### Instalación

1.  **Clona el repositorio:**
    ```bash
    git clone <URL-DEL-REPOSITORIO>
    cd backend
    ```

2.  **Crea y activa un entorno virtual:**
    ```bash
    python -m venv .venv
    source .venv/bin/activate  # En Windows: .venv\Scripts\activate
    ```

3.  **Instala las dependencias:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configura las variables de entorno:**
    Crea un archivo `.env` en la raíz del proyecto (puedes duplicar y renombrar `.env.example` si existe) y añade las siguientes variables:

    ```env
    # Configuración de la aplicación
    APP_NAME="Financial Risk API"
    ENVIRONMENT="development"
    DEBUG=True

    # Base de Datos (MongoDB)
    DB_CONNECTION_STRING="mongodb://user:password@host:port"
    DB_NAME="financial_risk_db"

    # JWT
    JWT_SECRET_KEY="tu_clave_secreta_muy_larga_y_segura"
    JWT_ALGORITHM="HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES=30

    # OpenAI
    OPENAI_API_KEY="tu_api_key_de_openai"

    # Otras configuraciones...
    ```

### Ejecución

Para iniciar la aplicación, utiliza Uvicorn:

```bash
uvicorn main:app --reload
```

La API estará disponible en `http://127.0.0.1:8000`.

## 📚 API Endpoints

La API está auto-documentada utilizando el estándar OpenAPI. Una vez que la aplicación esté en ejecución, puedes acceder a la documentación interactiva en:

-   **Swagger UI:** `http://127.0.0.1:8000/docs`
-   **ReDoc:** `http://127.0.0.1:8000/redoc`

Los principales grupos de endpoints incluyen:
-   `/auth`: Autenticación y gestión de tokens.
-   `/users`: Gestión de usuarios.
-   `/companies`: Gestión de información de empresas.
-   `/files`: Subida y procesamiento de documentos.
-   `/risk-analysis`: Endpoints para ejecutar los análisis de riesgo.

## 📁 Estructura del Proyecto

```
├── api/            # Routers de FastAPI y validación de datos HTTP.
├── application/    # Lógica de aplicación, casos de uso y servicios.
├── app_setup/      # Configuración inicial de la app FastAPI.
├── data/           # Datos auxiliares (documentos, stores, etc.).
├── domain/         # Entidades, interfaces y lógica de negocio pura.
├── dtos/           # Data Transfer Objects (Pydantic Schemas para la API).
├── infrastructure/ # Implementaciones concretas (DB, scrapers, etc.).
├── logs/           # Archivos de log.
├── main.py         # Punto de entrada de la aplicación.
├── requirements.txt# Dependencias del proyecto.
└── Dockerfile      # Configuración para contenedorización.
```

## 🤝 Contribuciones

Las contribuciones son bienvenidas. Por favor, sigue los siguientes pasos:
1.  Haz un Fork del proyecto.
2.  Crea una nueva rama (`git checkout -b feature/nueva-funcionalidad`).
3.  Realiza tus cambios y haz commit (`git commit -m \'\'\'Añade nueva funcionalidad\'\'\'`).
4.  Haz push a tu rama (`git push origin feature/nueva-funcionalidad`).
5.  Abre un Pull Request.

## 📄 Licencia

Este proyecto está bajo la Licencia MIT. Consulta el archivo `LICENSE` para más detalles.