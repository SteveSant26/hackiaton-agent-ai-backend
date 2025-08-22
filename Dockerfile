# Dockerfile
FROM python:3.12-slim

# Config básicos de Python y SSL
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# Directorio de trabajo
WORKDIR /app

# Paquetes del sistema: certificados, Tesseract y utilidades comunes
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    ca-certificates \
    tesseract-ocr \
    libtesseract-dev \
    curl \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

# Dependencias Python (requirements primero para cacheo de capas)
COPY requirements.txt .
RUN python -m pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Si 'playwright' está instalado, descarga navegadores en build para evitar el banner en runtime.
# Usamos un comando compatible sin here-doc.
RUN python -c 'import importlib.util,sys; sys.exit(0 if importlib.util.find_spec("playwright") else 1)' \
    && python -m playwright install --with-deps chromium \
    || echo "Playwright no está en requirements; omito instalación de browsers."

# Limpieza
RUN apt-get clean && rm -rf /var/lib/apt/lists/*

# Copia del código
COPY . .

# Puerto por defecto (Cloud Run inyecta $PORT)
EXPOSE 8080
ENV PORT=8080

# Arranque de la app (host 0.0.0.0 y proxy headers para Cloud Run)
CMD ["sh","-c","uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips=*"]
