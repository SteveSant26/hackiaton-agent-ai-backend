FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    # ←↓↓ 1) Ruta fija para navegadores de Playwright (persistente en la imagen)
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates tesseract-ocr libtesseract-dev curl gnupg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# 2) Crear la carpeta de browsers y dar permisos amplios (por si Cloud Run cambia el UID)
RUN mkdir -p /ms-playwright && chmod -R 777 /ms-playwright

# 3) Instalar dependencias de SO y el navegador Chromium EN ESA RUTA
#    (sin here-doc; compatible con Cloud Build)
RUN python -c 'import importlib.util,sys; sys.exit(0 if importlib.util.find_spec("playwright") else 1)' \
    && python -m playwright install-deps debian12 \
    && python -m playwright install chromium \
    || echo "Playwright no está en requirements; omito instalación de browsers."

# Limpieza
RUN apt-get clean && rm -rf /var/lib/apt/lists/*

# Código
COPY . .

EXPOSE 8080
ENV PORT=8080

CMD ["sh","-c","uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips=*"]
