FROM python:3.12-slim

# Config básicos de Python y SSL
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# Directorio de trabajo
WORKDIR /app

# Sistema: certs (TLS), Tesseract
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    ca-certificates \
    tesseract-ocr \
    libtesseract-dev \
    && rm -rf /var/lib/apt/lists/*

# Dependencias Python (asegúrate que tu requirements incluye pymongo[srv], dnspython, certifi)
COPY requirements.txt .
RUN python -m pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Código
COPY . .

# Puerto por defecto (Cloud Run inyecta $PORT)
EXPOSE 8080
ENV PORT=8080

# Importante: usar shell para expandir ${PORT} y corregir forwarded-allow-ips
CMD ["sh","-c","uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips=*"]
